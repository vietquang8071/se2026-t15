import { AppApiError } from "./app-api.ts";
import type { Processing, RevisionEdit, Transcript } from "./meeting-api.ts";

export const errorCode = (error: unknown) =>
  error instanceof AppApiError ? error.code : "";
export async function readProcessing(
  read: (signal: AbortSignal) => Promise<Processing>,
  signal: AbortSignal,
) {
  signal.throwIfAborted();
  const observation = await read(signal);
  signal.throwIfAborted();
  return observation;
}

export const terminal = (job: Processing) =>
  job.status === "completed" ||
  job.status === "failed" ||
  job.status === "awaiting_review";
export const retryAllowed = (job: Processing | null) =>
  job?.status === "failed" &&
  job.stage === "transcription" &&
  job.error?.retryable === true;
export const sourceGone = (error: unknown) =>
  ["AUDIO_EXPIRED", "AUDIO_NOT_FOUND", "EXTRACTION_SOURCE_EXPIRED"].includes(
    errorCode(error),
  );

export function confirmedUploadRejection(error: unknown) {
  return (
    error instanceof AppApiError &&
    (error.uploadRejected ||
      (error.status >= 400 &&
        error.status < 500 &&
        ![408, 409].includes(error.status) &&
        !!error.code))
  );
}

const messages: Record<string, string> = {
  AUDIO_TOO_LONG: "Bản ghi vượt quá 60 phút.",
  AUDIO_TOO_LARGE: "Tệp vượt quá 100 MB.",
  INVALID_AUDIO: "Không đọc được nội dung bản ghi.",
  UNSUPPORTED_AUDIO_FORMAT: "Định dạng tệp không được hỗ trợ.",
  NO_SPEECH: "Không phát hiện lời nói trong bản ghi.",
  TRANSCRIPT_NOT_READY: "Bản chép lời chưa sẵn sàng.",
  TRANSCRIPT_NOT_FOUND: "Không tìm thấy phiên bản bản chép lời.",
  TRANSCRIPT_REVISION_NOT_FOUND: "Không tìm thấy phiên bản bản chép lời.",
  TRANSCRIPT_RECOVERY_EXHAUSTED: "Đã hết lượt thử tải bản chép lời.",
  INVALID_AUDIO_TRANSCRIPT: "Dữ liệu bản chép lời không hợp lệ.",
  EMPTY_TRANSCRIPT: "Bản chép lời không có nội dung lời nói để tạo biên bản.",
  EXTRACTION_IN_PROGRESS:
    "Đang tạo biên bản cho một phiên bản khác. Vui lòng chờ hoàn tất.",
  EXTRACTION_RETRY_SCHEDULED: "Đang chờ lượt tạo biên bản tiếp theo.",
  EXTRACTION_SOURCE_EXPIRED: "Nguồn tạo biên bản không còn khả dụng.",
  AUDIO_EXPIRED: "Bản ghi và bản chép lời đã hết hạn.",
  AUDIO_NOT_FOUND: "Không tìm thấy bản ghi nguồn.",
  AUDIO_UPLOAD_REQUEST_INVALID:
    "Không thể gửi bản ghi. Liên hệ bộ phận hỗ trợ.",
  AUDIO_JOB_NOT_FOUND: "Không tìm thấy lượt xử lý. Liên hệ bộ phận hỗ trợ.",
  SERVICE_UNAVAILABLE: "Dịch vụ tạm thời không khả dụng.",
  MINUTES_NOT_READY: "Biên bản chưa sẵn sàng.",
  MINUTES_CONFLICT: "Biên bản đã được cập nhật mới hơn. Bản nháp vẫn được giữ.",
  REVISION_CONFLICT: "Đã có phiên bản mới hơn. Bản nháp vẫn được giữ.",
  RETRY_NOT_ALLOWED: "Máy chủ không cho phép thử phiên âm lại.",
};

export function workflowMessage(code: string, fallback: string) {
  return messages[code] ?? fallback;
}

export type SourceTarget = {
  meetingId: string;
  revisionId: string;
  segmentId: string;
};

export function resolveSegment(transcript: Transcript, target: SourceTarget) {
  return transcript.revision_id === target.revisionId
    ? transcript.segments.find(({ id }) => id === target.segmentId)
    : undefined;
}

export function formatTimestamp(seconds: number) {
  if (!Number.isFinite(seconds) || seconds < 0) return "–";
  const ms = Math.round(seconds * 1000);
  return (
    [
      Math.floor(ms / 3600000),
      Math.floor(ms / 60000) % 60,
      Math.floor(ms / 1000) % 60,
    ]
      .map((part) => String(part).padStart(2, "0"))
      .join(":") +
    "." +
    String(ms % 1000).padStart(3, "0")
  );
}

export function formatClock(value: number | string) {
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (!trimmed) return "–";
    return trimmed.replace(/(\d{2}:\d{2}:\d{2})\.\d+$/, "$1");
  }
  if (!Number.isFinite(value) || value < 0) return "–";
  const totalSeconds = Math.floor(value);
  return [
    Math.floor(totalSeconds / 3600),
    Math.floor(totalSeconds / 60) % 60,
    totalSeconds % 60,
  ]
    .map((part) => String(part).padStart(2, "0"))
    .join(":");
}

export function seekSource(
  media: Pick<HTMLMediaElement, "readyState" | "duration" | "currentTime">,
  seconds: number,
) {
  if (media.readyState < 1) return false;
  if (!Number.isFinite(seconds) || seconds < 0 || seconds > media.duration)
    throw new RangeError();
  media.currentTime = seconds;
  return true;
}

type Draft = {
  speakers: Record<string, string>;
  segments: Record<string, { text?: string; speaker?: string }>;
};
export type { Draft };

export function draftFromEdit(edit: RevisionEdit): Draft {
  return {
    speakers: Object.fromEntries(
      edit.speaker_renames.map(({ speaker_id, name }) => [speaker_id, name]),
    ),
    segments: Object.fromEntries(
      edit.segment_edits.map(({ segment_id, text, speaker }) => [
        segment_id,
        { text, speaker },
      ]),
    ),
  };
}

export function moduleState(items: readonly unknown[] | null) {
  if (items === null) return "unrequested";
  return items.length === 0 ? "empty" : "populated";
}

export function hasTranscriptDraftChanges(base: Transcript, draft: Draft) {
  for (const { id, name } of base.speakers) {
    if (id === "unknown" || !(id in draft.speakers)) continue;
    if (draft.speakers[id].trim() !== name) return true;
  }
  for (const segment of base.segments) {
    const edit = draft.segments[segment.id];
    if (!edit) continue;
    if (edit.text !== undefined && edit.text.trim() !== segment.text)
      return true;
    if (edit.speaker !== undefined && edit.speaker !== segment.speaker)
      return true;
  }
  return false;
}

export function revisionPayload(base: Transcript, draft: Draft): RevisionEdit {
  const clean = (value: string, max: number) => {
    const result = value.trim().normalize("NFC");
    if (
      !result ||
      Array.from(result).length > max ||
      /[\x00-\x1f\x7f]/.test(value)
    )
      throw new Error(`Nhập từ 1 đến ${max} ký tự trên một dòng.`);
    return result;
  };
  if (!base.revision_id) throw new Error("Thiếu phiên bản gốc.");
  const speaker_renames = base.speakers.flatMap(({ id, name }) => {
    const next = draft.speakers[id];
    return id !== "unknown" && next !== undefined && next !== name
      ? [{ speaker_id: id, name: clean(next, 100) }]
      : [];
  });
  const segment_edits = base.segments.flatMap((segment) => {
    const edit = draft.segments[segment.id];
    if (!edit) return [];
    const text =
      edit.text !== undefined && edit.text !== segment.text
        ? clean(edit.text, 4000)
        : undefined;
    const speaker = edit.speaker !== segment.speaker ? edit.speaker : undefined;
    return text !== undefined || speaker !== undefined
      ? [{ segment_id: segment.id, text, speaker }]
      : [];
  });
  if (speaker_renames.length > 100 || segment_edits.length > 500)
    throw new Error("Mỗi lần lưu tối đa 100 tên và 500 đoạn.");
  if (!speaker_renames.length && !segment_edits.length)
    throw new Error("Chưa có thay đổi.");
  return { base_revision_id: base.revision_id, speaker_renames, segment_edits };
}
