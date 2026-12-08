import { Injectable } from "@nestjs/common";
import { openAsBlob } from "node:fs";
import { AppError } from "../http/app-error.js";

const uploadErrors: Record<string, number> = {
  FILE_REQUIRED: 400,
  EMPTY_AUDIO: 400,
  INVALID_RETENTION_DAYS: 400,
  AUDIO_TOO_LARGE: 413,
  UNSUPPORTED_AUDIO_FORMAT: 415,
  INVALID_AUDIO: 422,
  AUDIO_TOO_LONG: 422,
  INVALID_SOURCE_TIMELINE: 422,
};

// Only explicit, documented errors emitted before asset creation qualify.
const preCreationRejections = {
  UPLOAD_BUSY: 429,
  INVALID_AUDIO_PATH: 400,
  LIMIT_PART_COUNT: 400,
  LIMIT_FILE_COUNT: 400,
  LIMIT_FIELD_COUNT: 400,
  LIMIT_FIELD_KEY: 400,
  LIMIT_FIELD_VALUE: 400,
  LIMIT_UNEXPECTED_FILE: 400,
  AUDIO_INSPECTION_TIMEOUT: 503,
  AUDIO_TOOL_UNAVAILABLE: 503,
} as const;

export class AmbiguousUploadError extends AppError {
  constructor(response?: Response) {
    const error = unavailable(response);
    super(
      503,
      "SERVICE_UNAVAILABLE",
      "Dịch vụ audio chưa sẵn sàng.",
      [],
      error.retryAfter,
    );
  }
}

export function unavailable(response?: Response) {
  const value = response?.headers.get("retry-after");
  const seconds = value && /^\d{1,9}$/.test(value) ? Number(value) : undefined;
  return new AppError(
    503,
    "SERVICE_UNAVAILABLE",
    "Dịch vụ audio chưa sẵn sàng.",
    [],
    seconds,
  );
}

export async function audioJson(
  response: Response,
): Promise<Record<string, unknown> | null> {
  if (!response.body) return null;
  const reader = response.body.getReader();
  try {
    const decoder = new TextDecoder();
    let bytes = 0;
    let json = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > 65536) return null;
      json += decoder.decode(value, { stream: true });
    }
    const value: unknown = JSON.parse(json + decoder.decode());
    return value && typeof value === "object" && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : null;
  } catch {
    return null;
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

function errorCode(data: Record<string, unknown> | null) {
  const error = data?.error;
  return error && typeof error === "object" && "code" in error
    ? error.code
    : undefined;
}

export function audioAccessError(
  response: Response,
  data: Record<string, unknown> | null,
) {
  const code = errorCode(data);
  if (response.status === 410 && code === "AUDIO_EXPIRED") {
    return new AppError(410, "AUDIO_EXPIRED", "Tệp audio đã hết hạn.");
  }
  if (
    response.status === 404 &&
    (code === "AUDIO_NOT_FOUND" || code === "MEDIA_NOT_FOUND")
  ) {
    return new AppError(404, "AUDIO_NOT_FOUND", "Không tìm thấy tệp audio.");
  }
  return unavailable(response);
}

function isAudioId(value: unknown): value is string {
  return typeof value === "string" && /^[a-zA-Z0-9_-]{1,128}$/.test(value);
}

export function normalizeAudioRange(range: string) {
  return /^bytes=(?:\d+-\d*|-\d+)$/.test(range) ? range : "bytes=-";
}

@Injectable()
export class AudioClient {
  private async request(
    path: string,
    init: RequestInit = {},
    policy: { headersOnly?: boolean; transportError?: () => AppError } = {},
  ) {
    const origin = URL.parse(process.env.APP_AUDIO_ORIGIN ?? "");
    const key = process.env.APP_AUDIO_API_KEY;
    const timeout = Number(process.env.APP_AUDIO_TIMEOUT_MS ?? 120000);
    if (
      !origin ||
      !["http:", "https:"].includes(origin.protocol) ||
      origin.href !== origin.origin + "/" ||
      !key ||
      !Number.isInteger(timeout) ||
      timeout < 1 ||
      timeout > 600000 ||
      init.signal?.aborted
    ) {
      throw unavailable();
    }

    const headers = new Headers(init.headers);
    try {
      headers.set("X-API-Key", key);
    } catch {
      throw unavailable();
    }
    const headerController = policy.headersOnly
      ? new AbortController()
      : undefined;
    const timer = headerController
      ? setTimeout(() => headerController.abort(), timeout)
      : undefined;
    const deadline = headerController?.signal ?? AbortSignal.timeout(timeout);
    try {
      return await fetch(new URL(path, origin), {
        ...init,
        headers,
        redirect: "error",
        signal: init.signal
          ? AbortSignal.any([deadline, init.signal])
          : deadline,
      });
    } catch {
      throw policy.transportError?.() ?? unavailable();
    } finally {
      clearTimeout(timer);
    }
  }

  async upload(
    path: string,
    name: string,
    mime: string,
    days: number,
    signal: AbortSignal,
  ) {
    const body = new FormData();
    body.set("file", await openAsBlob(path, { type: mime }), name);
    body.set("retention_days", String(days));
    const response = await this.request(
      "/api/audio",
      { method: "POST", body, signal },
      { transportError: () => new AmbiguousUploadError() },
    );
    const data = await audioJson(response);
    if (!response.ok) {
      const code = errorCode(data);
      if (typeof code === "string" && uploadErrors[code] === response.status) {
        throw new AppError(response.status, code, "Tệp audio không hợp lệ.");
      }
      if (
        Object.entries(preCreationRejections).some(
          ([known, status]) => code === known && status === response.status,
        )
      )
        throw unavailable(response);
      throw new AmbiguousUploadError(response);
    }
    const id = data?.audio_id;
    const expiry = data?.expires_at;
    if (
      response.status !== 201 ||
      !isAudioId(id) ||
      data?.retention_days !== days ||
      typeof expiry !== "string" ||
      !Number.isFinite(Date.parse(expiry))
    ) {
      throw new AmbiguousUploadError(response);
    }
    return { audioId: id, expiresAt: new Date(expiry) };
  }

  async processingJobId(audioId: string) {
    const response = await this.request(
      `/api/audio/${encodeURIComponent(audioId)}`,
    );
    const data = await audioJson(response);
    if (
      !response.ok ||
      data?.audio_id !== audioId ||
      data.process_preconditions !== true ||
      (data.job_id !== null && !isAudioId(data.job_id))
    ) {
      throw audioAccessError(response, data);
    }
    return data.job_id;
  }

  async process(audioId: string, condition: string) {
    const response = await this.request(
      `/api/audio/${encodeURIComponent(audioId)}/process`,
      {
        method: "POST",
        headers: { "X-Audio-Process-If": condition },
      },
    );
    const data = await audioJson(response);
    if (
      response.status === 409 &&
      errorCode(data) === "PROCESS_CONDITION_FAILED"
    )
      return;
    if (
      response.status !== 202 ||
      data?.audio_id !== audioId ||
      !isAudioId(data.job_id) ||
      (data.status !== "queued" &&
        data.status !== "running" &&
        data.status !== "completed")
    ) {
      throw audioAccessError(response, data);
    }
  }

  async processingJob(audioId: string, jobId: string) {
    const response = await this.request(
      `/api/audio/jobs/${encodeURIComponent(jobId)}`,
    );
    const data = await audioJson(response);
    if (!response.ok || data?.job_id !== jobId || data.audio_id !== audioId) {
      throw audioAccessError(response, data);
    }
    const { status, progress, attempts, error } = data;
    if (
      (status !== "queued" &&
        status !== "running" &&
        status !== "failed" &&
        status !== "completed") ||
      typeof progress !== "number" ||
      !Number.isInteger(progress) ||
      progress < 0 ||
      progress > 100 ||
      typeof attempts !== "number" ||
      !Number.isInteger(attempts) ||
      attempts < 0 ||
      attempts > 3 ||
      (status === "failed" && (typeof error !== "string" || attempts === 0))
    ) {
      throw unavailable();
    }
    return { status, progress, attempts, error };
  }

  media(audioId: string, range: string | undefined, signal: AbortSignal) {
    return this.request(
      `/api/audio/${encodeURIComponent(audioId)}/media?variant=source`,
      {
        headers: {
          "Accept-Encoding": "identity",
          ...(range !== undefined && {
            Range: normalizeAudioRange(range),
          }),
        },
        signal,
      },
      { headersOnly: true },
    );
  }

  async delete(id: string) {
    const response = await this.request(
      `/api/audio/${encodeURIComponent(id)}`,
      {
        method: "DELETE",
      },
    );
    await response.body?.cancel();
    if (response.status !== 204 && response.status !== 404) throw unavailable();
  }
}
