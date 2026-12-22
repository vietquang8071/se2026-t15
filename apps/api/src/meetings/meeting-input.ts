import {
  requireObject,
  unexpectedFields,
  validationError,
} from "../http/app-error.js";
import type { FieldError } from "../http/app-error.js";

function parseAnchorDate(value: unknown) {
  if (
    typeof value !== "string" ||
    value.length !== 10 ||
    !/^\d{4}-\d{2}-\d{2}$/.test(value) ||
    value.startsWith("0000")
  ) {
    return undefined;
  }
  const date = new Date(`${value}T00:00:00.000Z`);
  if (
    Number.isFinite(date.getTime()) &&
    date.toISOString().slice(0, 10) === value
  ) {
    return date;
  }
}

function trimmedText(value: unknown, maximum: number) {
  if (typeof value !== "string") return undefined;
  const text = value.trim();
  // PostgreSQL text requires valid Unicode and cannot store U+0000.
  if (
    !text ||
    text.includes("\u0000") ||
    /\p{Surrogate}/u.test(text) ||
    [...text].length > maximum
  ) {
    return undefined;
  }
  return text;
}

function parseParticipants(value: unknown, errors: FieldError[]) {
  const participants: string[] = [];
  if (value === undefined) return participants;
  if (!Array.isArray(value) || value.length > 50) {
    errors.push({
      field: "participants",
      message: "Danh sách có tối đa 50 tên.",
    });
    return participants;
  }
  for (const [index, participant] of value.entries()) {
    const name = trimmedText(participant, 100);
    if (name === undefined) {
      errors.push({
        field: `participants[${index}]`,
        message: "Tên phải là văn bản hợp lệ, dài từ 1 đến 100 ký tự.",
      });
    } else {
      participants.push(name);
    }
  }
  return participants;
}

export function parseMeeting(body: unknown) {
  const input = requireObject(body);
  const errors = unexpectedFields(input, [
    "title",
    "anchor_date",
    "participants",
  ]);
  const title = trimmedText(input.title, 200);
  if (title === undefined) {
    errors.push({
      field: "title",
      message: "Tiêu đề phải là văn bản hợp lệ, dài từ 1 đến 200 ký tự.",
    });
  }
  const anchorDate = parseAnchorDate(input.anchor_date);
  if (anchorDate === undefined) {
    errors.push({
      field: "anchor_date",
      message: "Ngày họp phải có dạng YYYY-MM-DD và tồn tại trong lịch.",
    });
  }
  const participants = parseParticipants(input.participants, errors);
  if (title === undefined || anchorDate === undefined || errors.length) {
    throw validationError(errors);
  }
  return { title, anchorDate, participants };
}

function parseCursor(token: string, scope: string | undefined) {
  if (
    token.length > (scope === undefined ? 512 : 4096) ||
    !/^[A-Za-z0-9_-]+$/.test(token)
  )
    return undefined;
  const bytes = Buffer.from(token, "base64url");
  if (bytes.toString("base64url") !== token) return undefined;
  let data: unknown;
  try {
    data = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    return undefined;
  }
  if (
    !data ||
    typeof data !== "object" ||
    Object.keys(data).length !== (scope === undefined ? 2 : 3)
  ) {
    return undefined;
  }
  if (!("anchor_date" in data) || !("id" in data)) return undefined;
  if (scope !== undefined && (!("scope" in data) || data.scope !== scope))
    return undefined;
  const anchorDate = parseAnchorDate(data.anchor_date);
  const id = data.id;
  if (
    anchorDate &&
    typeof id === "string" &&
    id.length === 25 &&
    /^c[a-z0-9]{24}$/.test(id)
  ) {
    return { anchorDate, id };
  }
}

export function parseMeetingPage(query: URLSearchParams) {
  const errors: FieldError[] = [];
  const seen = new Set<string>();
  let limit = 20;
  let cursorToken: string | undefined;
  let q: string | undefined;
  let from: Date | undefined;
  let to: Date | undefined;
  for (const [field, value] of query) {
    if (seen.has(field)) {
      errors.push({ field, message: "Tham số chỉ được xuất hiện một lần." });
      continue;
    }
    seen.add(field);
    switch (field) {
      case "limit":
        limit = Number(value);
        if (/[^0-9]/.test(value) || limit < 1 || limit > 20) {
          errors.push({
            field,
            message: "Giới hạn phải là số nguyên từ 1 đến 20.",
          });
        }
        break;
      case "cursor":
        cursorToken = value;
        break;
      case "q":
        if (value.trim()) {
          q = trimmedText(value, 200)?.normalize("NFC").replace(/\s+/gu, " ");
          if (!q || [...q].length > 200)
            errors.push({
              field,
              message: "Từ khóa phải là văn bản hợp lệ, tối đa 200 ký tự.",
            });
        }
        break;
      case "from":
      case "to": {
        const date = parseAnchorDate(value);
        if (!date)
          errors.push({
            field,
            message: "Ngày phải có dạng YYYY-MM-DD và tồn tại trong lịch.",
          });
        if (field === "from") from = date;
        else to = date;
        break;
      }
      default:
        errors.push({ field, message: "Tham số này không được hỗ trợ." });
    }
  }
  if (from && to && from > to)
    errors.push({
      field: "to",
      message: "Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.",
    });
  const scope =
    q || from || to
      ? JSON.stringify([q ?? null, from ?? null, to ?? null])
      : undefined;
  const cursor =
    cursorToken === undefined ? undefined : parseCursor(cursorToken, scope);
  if (cursorToken !== undefined && !cursor)
    errors.push({ field: "cursor", message: "Cursor không hợp lệ." });
  if (errors.length) throw validationError(errors);
  return { limit, cursor, q, from, to, scope };
}
