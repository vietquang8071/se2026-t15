export type User = {
  id: string;
  name: string;
  email: string;
};

export type MeetingInput = {
  title: string;
  anchor_date: string;
  participants: string[];
};

export type Meeting = MeetingInput & {
  id: string;
  created_at: string;
  updated_at: string;
};

export type MinutesMatchSource =
  "summary" | "action_items" | "decision_log" | "open_issues";

export type MeetingMatch = {
  source: "title" | "transcript" | MinutesMatchSource;
  snippet: string;
  minutes_id: string | null;
  item_id: string | null;
  transcript_revision_id: string | null;
  segment_id: string | null;
  start_seconds: number | null;
  source_available: boolean | null;
};

export type MeetingResult = Meeting & { match?: MeetingMatch };

export type MeetingPage = {
  items: MeetingResult[];
  next_cursor: string | null;
};

export class AppApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: readonly string[];
  readonly retryAfterMs?: number;
  readonly uploadRejected: boolean;

  constructor(
    status: number,
    code: string,
    fields: readonly string[] = [],
    retryAfterMs?: number,
    uploadRejected = false,
  ) {
    super(code);
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.retryAfterMs = retryAfterMs;
    this.uploadRejected = uploadRejected;
  }
}

export function parseRetryAfter(value: string | null, now = Date.now()) {
  if (!value) return undefined;
  const delay = /^\d{1,9}$/.test(value)
    ? Number(value) * 1000
    : /^[A-Z][a-z]{2}, /.test(value)
      ? Date.parse(value) - now
      : NaN;
  return Number.isFinite(delay) ? Math.max(0, delay) : undefined;
}

export async function requestAppResponse(
  path: `/api/${string}`,
  {
    method = "GET",
    body,
    signal,
    timeoutMs = 15_000,
  }: {
    method?: "GET" | "POST" | "PATCH";
    body?: object;
    timeoutMs?: number;
    signal?: AbortSignal;
  } = {},
): Promise<Response> {
  const timeout = AbortSignal.timeout(timeoutMs);
  const multipart = body instanceof FormData;
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    headers:
      body && !multipart ? { "Content-Type": "application/json" } : undefined,
    body: multipart ? body : body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const envelope = await response.json().catch(() => null);
    const fields: string[] = [];
    if (Array.isArray(envelope?.errors)) {
      for (const error of envelope.errors) {
        if (typeof error?.field === "string") fields.push(error.field);
      }
    }
    throw new AppApiError(
      response.status,
      typeof envelope?.code === "string" ? envelope.code : "",
      fields,
      parseRetryAfter(response.headers.get("Retry-After")),
      envelope?.upload_rejected === true,
    );
  }
  return response;
}

export async function requestApp<T>(
  path: Parameters<typeof requestAppResponse>[0],
  options?: Parameters<typeof requestAppResponse>[1],
): Promise<T> {
  const response = await requestAppResponse(path, options);
  return response.status === 204 ? (undefined as T) : response.json();
}

export function connectionMessage(error: unknown, fallback: string) {
  if (error instanceof AppApiError) {
    return error.status >= 500 ? "Dịch vụ tạm thời không khả dụng." : fallback;
  }
  return "Không nhận được phản hồi từ máy chủ. Kiểm tra kết nối và thử lại.";
}
