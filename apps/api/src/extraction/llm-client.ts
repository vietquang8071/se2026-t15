import { Injectable } from "@nestjs/common";
import {
  parseRequestedModules,
  type ExtractionModule,
  type ExtractionRequest,
} from "./extraction-request.js";
import { isLlmError } from "./llm-schema.js";

const maxResponseBytes = 4 * 1024 * 1024;
const statuses = {
  VALIDATION_ERROR: 400,
  UNSUPPORTED_CONTRACT_VERSION: 400,
  AUTHENTICATION_REQUIRED: 401,
  SERVICE_FORBIDDEN: 403,
  PAYLOAD_TOO_LARGE: 413,
  TRANSCRIPT_TOO_LONG: 413,
  EMPTY_TRANSCRIPT: 422,
  CAPACITY_LIMIT: 429,
  PROVIDER_FAILURE: 502,
  INVALID_STRUCTURED_OUTPUT: 502,
  UNVERIFIED_EVIDENCE: 502,
  PROVIDER_RATE_LIMIT: 503,
  PROVIDER_CONFIGURATION_ERROR: 503,
  PROVIDER_TIMEOUT: 504,
  REQUEST_TIMEOUT: 504,
  INTERNAL_ERROR: 500,
} as const;
const transient = new Set([
  "CAPACITY_LIMIT",
  "PROVIDER_FAILURE",
  "PROVIDER_RATE_LIMIT",
  "PROVIDER_TIMEOUT",
  "REQUEST_TIMEOUT",
  "INTERNAL_ERROR",
]);

export class LlmFailure extends Error {
  constructor(
    readonly code: string,
    readonly retryable = false,
    readonly retryAfterMs = 0,
  ) {
    super(code);
  }
}

@Injectable()
export class LlmConfig {
  readonly origin?: string;
  readonly token?: string;
  readonly timeoutMs: number;
  readonly requestedModules: readonly ExtractionModule[];

  constructor() {
    const origin = process.env.APP_LLM_ORIGIN;
    const token = process.env.APP_LLM_SERVICE_TOKEN;
    const rawTimeout = process.env.APP_LLM_TIMEOUT_MS ?? "315000";
    this.timeoutMs = Number(rawTimeout);
    if (
      !/^\d+$/.test(rawTimeout) ||
      this.timeoutMs < 1 ||
      this.timeoutMs > 600000
    ) {
      throw new Error("Invalid APP_LLM_TIMEOUT_MS.");
    }
    this.requestedModules = parseRequestedModules(
      process.env.APP_LLM_REQUESTED_MODULES,
    );
    if (!origin && !token) return;
    const url = URL.parse(origin ?? "");
    if (
      !url ||
      !["http:", "https:"].includes(url.protocol) ||
      url.href !== url.origin + "/" ||
      !token ||
      !/^[\x21-\x7e]+$/.test(token)
    ) {
      throw new Error("Invalid App LLM configuration.");
    }
    this.origin = url.origin;
    this.token = token;
  }
}

export function parseRetryAfter(header: string | null, now: number) {
  if (!header) return null;
  if (/^\d+$/.test(header)) return Number(header) * 1000;
  const absolute = new Date(header);
  return absolute.toUTCString() === header
    ? Math.max(0, absolute.getTime() - now)
    : null;
}

function upstreamError(
  status: number,
  payload: unknown,
  requestId: string,
  header: string | null,
) {
  if (!isLlmError(payload)) return new LlmFailure("LLM_HTTP_ERROR");
  const error = payload as {
    statusCode: number;
    code: keyof typeof statuses;
    request_id: string | null;
    message: string;
    errors: { path: string; message: string }[];
    retryable: boolean;
    retry_after_seconds: number | null;
  };
  const blank = /^[\p{White_Space}\u001c-\u001f]*$/u;
  const permitted = transient.has(error.code);
  if (
    error.statusCode !== status ||
    statuses[error.code] !== status ||
    (error.request_id !== null && error.request_id !== requestId) ||
    blank.test(error.message) ||
    error.errors.some(
      (item) => blank.test(item.path) || blank.test(item.message),
    ) ||
    (error.retryable && !permitted) ||
    (!error.retryable && error.retry_after_seconds !== null)
  ) {
    return new LlmFailure("LLM_HTTP_ERROR");
  }
  const headerDelay = parseRetryAfter(header, Date.now());
  const retryAfterMs = Math.max(
    headerDelay ?? 0,
    (error.retry_after_seconds ?? 0) * 1000,
  );
  return new LlmFailure(
    `LLM_${error.code}`,
    permitted && error.retryable,
    retryAfterMs,
  );
}

async function readJson(response: Response): Promise<unknown> {
  if (!response.body) throw new LlmFailure("LLM_INVALID_RESPONSE");
  const reader = response.body.getReader();
  try {
    const decoder = new TextDecoder("utf-8", { fatal: true });
    let bytes = 0;
    let text = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      bytes += value.length;
      if (bytes > maxResponseBytes)
        throw new LlmFailure("LLM_RESPONSE_TOO_LARGE");
      try {
        text += decoder.decode(value, { stream: true });
      } catch {
        throw new LlmFailure("LLM_INVALID_RESPONSE");
      }
    }
    try {
      return JSON.parse(text + decoder.decode());
    } catch {
      throw new LlmFailure("LLM_INVALID_RESPONSE");
    }
  } finally {
    void reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

@Injectable()
export class LlmClient {
  constructor(private readonly config: LlmConfig) {}

  async extract(request: ExtractionRequest, shutdown: AbortSignal) {
    if (!this.config.origin || !this.config.token)
      throw new LlmFailure("LLM_NOT_CONFIGURED");
    const timeout = AbortSignal.timeout(this.config.timeoutMs);
    const signal = AbortSignal.any([timeout, shutdown]);
    let response: Response;
    try {
      response = await fetch(new URL("/v1/extractions", this.config.origin), {
        method: "POST",
        redirect: "manual",
        signal,
        headers: {
          Authorization: `Bearer ${this.config.token}`,
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify(request),
      });
    } catch {
      throw new LlmFailure(
        timeout.aborted ? "LLM_TIMEOUT" : "LLM_CONNECTION_FAILURE",
        true,
      );
    }
    if (response.status >= 300 && response.status < 400) {
      void response.body?.cancel().catch(() => undefined);
      throw new LlmFailure("LLM_UNEXPECTED_REDIRECT");
    }

    let payload: unknown;
    try {
      payload = await readJson(response);
    } catch (error) {
      if (
        response.status >= 400 &&
        response.status < 500 &&
        ![408, 429].includes(response.status)
      )
        throw new LlmFailure("LLM_HTTP_ERROR");
      if (error instanceof LlmFailure) throw error;
      throw new LlmFailure(
        timeout.aborted ? "LLM_TIMEOUT" : "LLM_INTERRUPTED_RESPONSE",
        true,
      );
    }
    if (response.status !== 200) {
      throw upstreamError(
        response.status,
        payload,
        request.request_id,
        response.headers.get("retry-after"),
      );
    }
    return payload;
  }
}
