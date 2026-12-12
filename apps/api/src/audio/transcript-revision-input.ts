import {
  requireObject,
  unexpectedFields,
  validationError,
  type FieldError,
} from "../http/app-error.js";
import type {
  UpstreamTranscriptSegment,
  UpstreamTranscriptSpeaker,
} from "./audio-client.js";

const CONTROL_CHARS = /[\r\n\x00-\x1f\x7f]/;
const SPEAKER_ID_PATTERN = /^(unknown|speaker_[1-9]\d{0,3}|[a-z][a-z0-9_-]{0,63})$/;
const ALLOWED_BODY_FIELDS = [
  "base_revision_id",
  "speaker_renames",
  "segment_edits",
] as const;
const ALLOWED_RENAME_FIELDS = ["speaker_id", "name"] as const;
const ALLOWED_EDIT_FIELDS = [
  "segment_id",
  "speaker",
  "speaker_name",
  "text",
] as const;

export interface SpeakerRenameInput {
  speakerId: string;
  name: string;
}

export interface SegmentEditInput {
  segmentId: string;
  speaker?: string;
  speakerName?: string;
  text?: string;
}

export interface TranscriptRevisionInput {
  baseRevisionId?: string;
  speakerRenames: SpeakerRenameInput[];
  segmentEdits: SegmentEditInput[];
}

function codePointLength(value: string) {
  return Array.from(value).length;
}

export function parseTranscriptQuery(query: URLSearchParams): {
  revisionId?: string;
} {
  const errors: FieldError[] = [];
  const seen = new Set<string>();
  for (const [key] of query.entries()) {
    if (key !== "revision_id") {
      errors.push({ field: key, message: "Tham số truy vấn không được hỗ trợ." });
      continue;
    }
    if (seen.has(key)) {
      errors.push({ field: key, message: "Tham số không được lặp lại." });
    }
    seen.add(key);
  }
  const raw = query.get("revision_id");
  if (raw !== null) {
    const trimmed = raw.trim();
    if (!trimmed || trimmed.length > 128 || CONTROL_CHARS.test(trimmed)) {
      errors.push({
        field: "revision_id",
        message: "Mã phiên bản transcript không hợp lệ.",
      });
    }
    if (errors.length > 0) throw validationError(errors);
    return { revisionId: trimmed };
  }
  if (errors.length > 0) throw validationError(errors);
  return {};
}

export function parseTranscriptRevisionInput(
  body: unknown,
): TranscriptRevisionInput {
  const record = requireObject(body);
  const errors: FieldError[] = unexpectedFields(record, ALLOWED_BODY_FIELDS);

  let baseRevisionId: string | undefined;
  if (record.base_revision_id !== undefined) {
    if (
      typeof record.base_revision_id !== "string" ||
      !record.base_revision_id.trim() ||
      record.base_revision_id.trim().length > 128 ||
      CONTROL_CHARS.test(record.base_revision_id)
    ) {
      errors.push({
        field: "base_revision_id",
        message: "base_revision_id phải là chuỗi hợp lệ dài 1–128 ký tự.",
      });
    } else {
      baseRevisionId = record.base_revision_id.trim();
    }
  }

  const speakerRenames: SpeakerRenameInput[] = [];
  if (record.speaker_renames !== undefined) {
    if (
      !Array.isArray(record.speaker_renames) ||
      record.speaker_renames.length > 100
    ) {
      errors.push({
        field: "speaker_renames",
        message: "speaker_renames phải là mảng tối đa 100 mục.",
      });
    } else {
      const seenSpeakers = new Set<string>();
      for (let i = 0; i < record.speaker_renames.length; i++) {
        const item = record.speaker_renames[i];
        const prefix = `speaker_renames[${i}]`;
        if (!item || typeof item !== "object" || Array.isArray(item)) {
          errors.push({
            field: prefix,
            message: "Mục đổi tên người nói phải là một đối tượng JSON.",
          });
          continue;
        }
        const obj = item as Record<string, unknown>;
        for (const extra of unexpectedFields(obj, ALLOWED_RENAME_FIELDS)) {
          errors.push({
            field: `${prefix}.${extra.field}`,
            message: extra.message,
          });
        }
        const speakerId =
          typeof obj.speaker_id === "string" ? obj.speaker_id.trim() : "";
        if (
          !speakerId ||
          speakerId === "unknown" ||
          !SPEAKER_ID_PATTERN.test(speakerId)
        ) {
          errors.push({
            field: `${prefix}.speaker_id`,
            message: "Mã người nói không hợp lệ hoặc không thể đổi tên.",
          });
        } else if (seenSpeakers.has(speakerId)) {
          errors.push({
            field: `${prefix}.speaker_id`,
            message: "Mã người nói bị trùng trong cùng yêu cầu.",
          });
        } else {
          seenSpeakers.add(speakerId);
        }

        const name =
          typeof obj.name === "string" ? obj.name.normalize("NFC").trim() : "";
        const nameLen = codePointLength(name);
        if (
          typeof obj.name !== "string" ||
          nameLen < 1 ||
          nameLen > 100 ||
          CONTROL_CHARS.test(obj.name)
        ) {
          errors.push({
            field: `${prefix}.name`,
            message: "Tên người nói phải dài 1–100 ký tự và không chứa ký tự điều khiển.",
          });
        } else if (speakerId && speakerId !== "unknown") {
          speakerRenames.push({ speakerId, name });
        }
      }
    }
  }

  const segmentEdits: SegmentEditInput[] = [];
  if (record.segment_edits !== undefined) {
    if (
      !Array.isArray(record.segment_edits) ||
      record.segment_edits.length > 500
    ) {
      errors.push({
        field: "segment_edits",
        message: "segment_edits phải là mảng tối đa 500 mục.",
      });
    } else {
      const seenSegments = new Set<string>();
      for (let i = 0; i < record.segment_edits.length; i++) {
        const item = record.segment_edits[i];
        const prefix = `segment_edits[${i}]`;
        if (!item || typeof item !== "object" || Array.isArray(item)) {
          errors.push({
            field: prefix,
            message: "Mục chỉnh sửa segment phải là một đối tượng JSON.",
          });
          continue;
        }
        const obj = item as Record<string, unknown>;
        for (const extra of unexpectedFields(obj, ALLOWED_EDIT_FIELDS)) {
          errors.push({
            field: `${prefix}.${extra.field}`,
            message: extra.message,
          });
        }
        const segmentId =
          typeof obj.segment_id === "string" ? obj.segment_id.trim() : "";
        if (!segmentId || segmentId.length > 64 || CONTROL_CHARS.test(segmentId)) {
          errors.push({
            field: `${prefix}.segment_id`,
            message: "segment_id phải là chuỗi hợp lệ dài 1–64 ký tự.",
          });
        } else if (seenSegments.has(segmentId)) {
          errors.push({
            field: `${prefix}.segment_id`,
            message: "segment_id bị trùng trong cùng yêu cầu.",
          });
        } else {
          seenSegments.add(segmentId);
        }

        let speaker: string | undefined;
        if (obj.speaker !== undefined) {
          if (
            typeof obj.speaker !== "string" ||
            !SPEAKER_ID_PATTERN.test(obj.speaker.trim())
          ) {
            errors.push({
              field: `${prefix}.speaker`,
              message: "Mã người nói gán cho segment không hợp lệ.",
            });
          } else {
            speaker = obj.speaker.trim();
          }
        }

        let speakerName: string | undefined;
        if (obj.speaker_name !== undefined) {
          if (speaker === undefined || speaker === "unknown") {
            errors.push({
              field: `${prefix}.speaker_name`,
              message: "speaker_name yêu cầu speaker hợp lệ khác unknown.",
            });
          } else if (
            typeof obj.speaker_name !== "string" ||
            CONTROL_CHARS.test(obj.speaker_name)
          ) {
            errors.push({
              field: `${prefix}.speaker_name`,
              message: "Tên người nói không được chứa ký tự điều khiển.",
            });
          } else {
            const cleaned = obj.speaker_name.normalize("NFC").trim();
            const len = codePointLength(cleaned);
            if (len < 1 || len > 100) {
              errors.push({
                field: `${prefix}.speaker_name`,
                message: "Tên người nói phải dài 1–100 ký tự.",
              });
            } else {
              speakerName = cleaned;
            }
          }
        }

        let text: string | undefined;
        if (obj.text !== undefined) {
          if (typeof obj.text !== "string" || CONTROL_CHARS.test(obj.text)) {
            errors.push({
              field: `${prefix}.text`,
              message: "Nội dung segment không được chứa ký tự điều khiển hoặc xuống dòng.",
            });
          } else {
            const cleaned = obj.text.normalize("NFC").trim();
            const len = codePointLength(cleaned);
            if (len < 1 || len > 4000) {
              errors.push({
                field: `${prefix}.text`,
                message: "Nội dung segment sau trim phải dài 1–4000 ký tự.",
              });
            } else {
              text = cleaned;
            }
          }
        }

        if (obj.speaker === undefined && obj.text === undefined) {
          errors.push({
            field: prefix,
            message: "Mỗi mục chỉnh sửa segment phải thay đổi ít nhất speaker hoặc text.",
          });
        } else if (segmentId) {
          segmentEdits.push({
            segmentId,
            ...(speaker !== undefined && { speaker }),
            ...(speakerName !== undefined && { speakerName }),
            ...(text !== undefined && { text }),
          });
        }
      }
    }
  }

  if (
    errors.length === 0 &&
    speakerRenames.length === 0 &&
    segmentEdits.length === 0
  ) {
    errors.push({
      field: "body",
      message: "Cần ít nhất một thay đổi trong speaker_renames hoặc segment_edits.",
    });
  }

  if (errors.length > 0) throw validationError(errors);
  return { baseRevisionId, speakerRenames, segmentEdits };
}

export function applyTranscriptRevision(
  base: {
    speakers: readonly UpstreamTranscriptSpeaker[];
    segments: readonly UpstreamTranscriptSegment[];
  },
  input: TranscriptRevisionInput,
): {
  speakers: UpstreamTranscriptSpeaker[];
  segments: UpstreamTranscriptSegment[];
} {
  const errors: FieldError[] = [];
  const segmentIndex = new Map<string, number>();
  const nextSegments: UpstreamTranscriptSegment[] = base.segments.map(
    (segment, index) => {
      segmentIndex.set(segment.id, index);
      return { ...segment };
    },
  );

  const speakerNames = new Map<string, string>();
  for (const speaker of base.speakers) {
    speakerNames.set(speaker.id, speaker.name);
  }

  const introducedSpeakers = new Set<string>();
  for (let i = 0; i < input.segmentEdits.length; i++) {
    const edit = input.segmentEdits[i];
    const idx = segmentIndex.get(edit.segmentId);
    if (idx === undefined) {
      errors.push({
        field: `segment_edits[${i}].segment_id`,
        message: "Không tìm thấy segment tương ứng trong phiên bản gốc.",
      });
      continue;
    }
    const target = nextSegments[idx];
    if (edit.speaker !== undefined) {
      target.speaker = edit.speaker;
      introducedSpeakers.add(edit.speaker);
      if (edit.speaker === "unknown") {
        speakerNames.set("unknown", "Chưa xác định");
      } else if (edit.speakerName !== undefined) {
        speakerNames.set(edit.speaker, edit.speakerName);
      } else if (!speakerNames.has(edit.speaker)) {
        speakerNames.set(edit.speaker, edit.speaker);
      }
    }
    if (edit.text !== undefined) {
      target.text = edit.text;
    }
  }

  for (let i = 0; i < input.speakerRenames.length; i++) {
    const rename = input.speakerRenames[i];
    if (
      !speakerNames.has(rename.speakerId) &&
      !introducedSpeakers.has(rename.speakerId)
    ) {
      errors.push({
        field: `speaker_renames[${i}].speaker_id`,
        message: "Không tìm thấy người nói tương ứng trong bản chép lời.",
      });
      continue;
    }
    speakerNames.set(rename.speakerId, rename.name);
  }

  if (errors.length > 0) throw validationError(errors);

  // Rebuild speaker list deterministically by first segment appearance so every
  // active speaker maps cleanly to LLM ExtractionRequest participants/segments.
  const nextSpeakers: UpstreamTranscriptSpeaker[] = [];
  const seen = new Set<string>();
  for (const segment of nextSegments) {
    if (seen.has(segment.speaker)) continue;
    seen.add(segment.speaker);
    const name =
      segment.speaker === "unknown"
        ? "Chưa xác định"
        : (speakerNames.get(segment.speaker) ?? segment.speaker);
    nextSpeakers.push({ id: segment.speaker, name });
  }

  return { speakers: nextSpeakers, segments: nextSegments };
}
