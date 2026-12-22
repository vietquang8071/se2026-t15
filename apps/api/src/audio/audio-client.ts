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
export const preCreationRejections = {
  UPLOAD_BUSY: 429,
  INVALID_MULTIPART: 400,
  INVALID_AUDIO_PATH: 400,
  INVALID_UPLOAD_ID: 400,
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

export class ConfirmedUploadRejection extends AppError {
  constructor(response?: Response, invalidMultipart = false) {
    const header = response?.headers.get("retry-after");
    const date = header ? new Date(header) : undefined;
    const dateDelay =
      date && date.toUTCString() === header
        ? Math.max(0, Math.ceil((date.getTime() - Date.now()) / 1000))
        : undefined;
    super(
      invalidMultipart ? 502 : 503,
      invalidMultipart ? "AUDIO_UPLOAD_REQUEST_INVALID" : "SERVICE_UNAVAILABLE",
      invalidMultipart
        ? "Không thể gửi bản ghi sang dịch vụ audio."
        : "Dịch vụ audio chưa sẵn sàng.",
      [],
      invalidMultipart
        ? undefined
        : (unavailable(response).retryAfter ?? dateDelay),
    );
  }

  override getResponse() {
    return { ...(super.getResponse() as object), upload_rejected: true };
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
  maxBytes = 65536,
  onReadError?: () => never,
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
      if (bytes > maxBytes) return null;
      json += decoder.decode(value, { stream: true });
    }
    try {
      const value: unknown = JSON.parse(json + decoder.decode());
      return value && typeof value === "object" && !Array.isArray(value)
        ? (value as Record<string, unknown>)
        : null;
    } catch {
      return null;
    }
  } catch {
    return onReadError ? onReadError() : null;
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

export class AudioSourceGone extends AppError {}

export function audioAccessError(
  response: Response,
  data: Record<string, unknown> | null,
  assetScoped = false,
) {
  const code = errorCode(data);
  if (response.status === 410 && code === "AUDIO_EXPIRED") {
    const ErrorType = assetScoped ? AudioSourceGone : AppError;
    return new ErrorType(410, "AUDIO_EXPIRED", "Tệp audio đã hết hạn.");
  }
  if (
    response.status === 404 &&
    (code === "AUDIO_NOT_FOUND" || code === "MEDIA_NOT_FOUND")
  ) {
    const ErrorType =
      assetScoped && code === "AUDIO_NOT_FOUND" ? AudioSourceGone : AppError;
    return new ErrorType(404, "AUDIO_NOT_FOUND", "Không tìm thấy tệp audio.");
  }
  if (response.status === 409 && code === "TRANSCRIPT_NOT_READY") {
    return new AppError(
      409,
      "TRANSCRIPT_NOT_READY",
      "Bản chép lời chưa sẵn sàng.",
    );
  }
  if (
    response.status === 503 &&
    (code === "PROVIDER_KEY_MISSING" || code === "OPENAI_KEY_MISSING")
  ) {
    return new AppError(
      503,
      "SERVICE_UNAVAILABLE",
      "Dịch vụ phiên âm chưa được cấu hình đầy đủ.",
    );
  }
  return unavailable(response);
}

export interface UpstreamTranscriptSpeaker {
  id: string;
  name: string;
}

export interface UpstreamTranscriptSegment {
  id: string;
  start: number;
  end: number;
  speaker: string;
  text: string;
}

export interface UpstreamAudioTranscript {
  schema_version: 2;
  audio_id: string;
  language: string;
  timeline: "source";
  source_audio_start_sec: number;
  duration_sec: number;
  speakers: UpstreamTranscriptSpeaker[];
  segments: UpstreamTranscriptSegment[];
  warnings: string[];
}

export function invalidAudioTranscript() {
  return new AppError(
    502,
    "INVALID_AUDIO_TRANSCRIPT",
    "Dữ liệu bản chép lời từ Audio không hợp lệ.",
  );
}

export function validateUpstreamTranscript(
  audioId: string,
  data: Record<string, unknown> | null,
): UpstreamAudioTranscript {
  if (
    !data ||
    data.schema_version !== 2 ||
    data.audio_id !== audioId ||
    typeof data.language !== "string" ||
    !data.language.trim() ||
    data.timeline !== "source" ||
    typeof data.source_audio_start_sec !== "number" ||
    !Number.isFinite(data.source_audio_start_sec) ||
    data.source_audio_start_sec < 0 ||
    typeof data.duration_sec !== "number" ||
    !Number.isFinite(data.duration_sec) ||
    data.duration_sec <= 0 ||
    !Array.isArray(data.speakers) ||
    !Array.isArray(data.segments) ||
    !Array.isArray(data.warnings)
  ) {
    throw invalidAudioTranscript();
  }
  const speakers: UpstreamTranscriptSpeaker[] = [];
  const speakerIds = new Set<string>();
  for (const item of data.speakers) {
    if (
      !item ||
      typeof item !== "object" ||
      Array.isArray(item) ||
      typeof (item as Record<string, unknown>).id !== "string" ||
      typeof (item as Record<string, unknown>).name !== "string"
    ) {
      throw invalidAudioTranscript();
    }
    const id = ((item as Record<string, unknown>).id as string).trim();
    const name = ((item as Record<string, unknown>).name as string).trim();
    if (!id || !name || speakerIds.has(id)) throw invalidAudioTranscript();
    speakerIds.add(id);
    speakers.push({ id, name });
  }
  const segments: UpstreamTranscriptSegment[] = [];
  const segmentIds = new Set<string>();
  let previousStart = -1;
  for (const item of data.segments) {
    if (!item || typeof item !== "object" || Array.isArray(item)) {
      throw invalidAudioTranscript();
    }
    const seg = item as Record<string, unknown>;
    if (
      typeof seg.id !== "string" ||
      !seg.id.trim() ||
      segmentIds.has(seg.id.trim()) ||
      typeof seg.start !== "number" ||
      !Number.isFinite(seg.start) ||
      typeof seg.end !== "number" ||
      !Number.isFinite(seg.end) ||
      seg.start < 0 ||
      seg.start >= seg.end ||
      seg.end > data.duration_sec ||
      seg.start < previousStart ||
      typeof seg.speaker !== "string" ||
      !seg.speaker.trim() ||
      !speakerIds.has(seg.speaker.trim()) ||
      typeof seg.text !== "string" ||
      !seg.text.trim()
    ) {
      throw invalidAudioTranscript();
    }
    previousStart = seg.start;
    segmentIds.add(seg.id.trim());
    segments.push({
      id: seg.id.trim(),
      start: seg.start,
      end: seg.end,
      speaker: seg.speaker.trim(),
      text: seg.text.normalize("NFC").trim(),
    });
  }
  const warnings: string[] = [];
  for (const warning of data.warnings) {
    if (typeof warning !== "string") throw invalidAudioTranscript();
    warnings.push(warning);
  }
  return {
    schema_version: 2,
    audio_id: audioId,
    language: data.language.trim(),
    timeline: "source",
    source_audio_start_sec: data.source_audio_start_sec,
    duration_sec: data.duration_sec,
    speakers,
    segments,
    warnings,
  };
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
    policy: {
      headersOnly?: boolean;
      preflightError?: () => AppError;
      transportError?: () => AppError;
    } = {},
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
      throw policy.preflightError?.() ?? unavailable();
    }

    const headers = new Headers(init.headers);
    try {
      headers.set("X-API-Key", key);
    } catch {
      throw policy.preflightError?.() ?? unavailable();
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
    uploadId: string,
    signal: AbortSignal,
  ) {
    const body = new FormData();
    body.set("file", await openAsBlob(path, { type: mime }), name);
    body.set("retention_days", String(days));
    const response = await this.request(
      "/api/audio",
      {
        method: "POST",
        body,
        signal,
        headers: { "X-Audio-Upload-Id": uploadId },
      },
      {
        preflightError: () => new ConfirmedUploadRejection(),
        transportError: () => new AmbiguousUploadError(),
      },
    );
    const data = await audioJson(response);
    if (!response.ok) {
      const code = errorCode(data);
      if (typeof code === "string" && uploadErrors[code] === response.status) {
        throw new AppError(response.status, code, "Tệp audio không hợp lệ.");
      }
      if (
        response.status === 401 ||
        (response.status === 503 &&
          data?.statusCode === 503 &&
          data.message === "Audio service requires restart") ||
        Object.entries(preCreationRejections).some(
          ([known, status]) => code === known && status === response.status,
        )
      )
        throw new ConfirmedUploadRejection(
          response,
          code === "INVALID_MULTIPART",
        );
      throw new AmbiguousUploadError(response);
    }
    const asset =
      response.status === 201 && this.uploadedAsset(data, uploadId, days);
    if (!asset) throw new AmbiguousUploadError(response);
    return asset;
  }

  async findUploadedAsset(uploadId: string, days: number) {
    const response = await this.request(
      `/api/audio/${encodeURIComponent(uploadId)}`,
    );
    const data = await audioJson(response);
    return response.status === 200
      ? this.uploadedAsset(data, uploadId, days)
      : null;
  }

  private uploadedAsset(
    data: Record<string, unknown> | null,
    uploadId: string,
    days: number,
  ) {
    const expiry = data?.expires_at;
    if (
      data?.audio_id !== uploadId ||
      data.retention_days !== days ||
      typeof expiry !== "string" ||
      !Number.isFinite(Date.parse(expiry))
    )
      return null;
    return { audioId: uploadId, expiresAt: new Date(expiry) };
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
      throw audioAccessError(response, data, true);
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
      throw audioAccessError(response, data, true);
    }
  }

  async processingJob(audioId: string, jobId: string) {
    const response = await this.request(
      `/api/audio/jobs/${encodeURIComponent(jobId)}`,
    );
    const data = await audioJson(response);
    if (response.status === 404 && errorCode(data) === "JOB_NOT_FOUND") {
      throw new AppError(
        502,
        "AUDIO_JOB_NOT_FOUND",
        "Không tìm thấy lượt xử lý tại dịch vụ audio.",
      );
    }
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

  async transcript(audioId: string): Promise<UpstreamAudioTranscript> {
    const response = await this.request(
      `/api/audio/${encodeURIComponent(audioId)}/transcript`,
    );
    const data = await audioJson(response, 10_000_000, () => {
      throw unavailable(response);
    });
    if (!response.ok) {
      throw audioAccessError(response, data, true);
    }
    return validateUpstreamTranscript(audioId, data);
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
