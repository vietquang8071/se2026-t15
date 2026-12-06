import type { MeetingInput } from "./app-api.ts";

export type MeetingErrors = Partial<Record<keyof MeetingInput, string>>;

const invalidText = /[\0\p{Cs}]/u;

export function parseMeetingForm(
  rawTitle: string,
  anchorDate: string,
  rawParticipants: string,
) {
  const title = rawTitle.trim();
  const participants = rawParticipants
    .split("\n")
    .map((name) => name.trim())
    .filter(Boolean);
  const errors: MeetingErrors = {};
  if (!title || [...title].length > 200 || invalidText.test(title)) {
    errors.title = "Tiêu đề phải từ 1 đến 200 ký tự hợp lệ.";
  }

  const date = new Date(`${anchorDate}T00:00:00.000Z`);
  if (
    !/^\d{4}-\d{2}-\d{2}$/.test(anchorDate) ||
    anchorDate.length !== 10 ||
    anchorDate.startsWith("0000") ||
    !Number.isFinite(date.getTime()) ||
    date.toISOString().slice(0, 10) !== anchorDate
  ) {
    errors.anchor_date = "Chọn ngày họp hợp lệ.";
  }

  if (participants.length > 50) {
    errors.participants = "Danh sách có tối đa 50 người tham gia.";
  } else if (
    participants.some(
      (name) => [...name].length > 100 || invalidText.test(name),
    )
  ) {
    errors.participants = "Mỗi tên có tối đa 100 ký tự hợp lệ.";
  }

  return { input: { title, anchor_date: anchorDate, participants }, errors };
}

export function meetingFieldErrors(fields: readonly string[]): MeetingErrors {
  const errors: MeetingErrors = {};
  for (const field of fields) {
    if (field === "title") errors.title = "Kiểm tra lại tiêu đề.";
    if (field === "anchor_date") errors.anchor_date = "Kiểm tra lại ngày họp.";
    if (field === "participants" || /^participants\[\d+\]$/.test(field)) {
      errors.participants = "Kiểm tra lại tên và số lượng người tham gia.";
    }
  }
  return errors;
}
