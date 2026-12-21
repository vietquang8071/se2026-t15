import type {
  MeetingMatch,
  MeetingResult,
  MinutesMatchSource,
} from "./app-api.ts";
import type { Minutes } from "./meeting-api.ts";
import type { SourceTarget } from "./meeting-workflow.ts";
import { isCalendarDate } from "./meeting-validation.ts";

export const matchLabels = {
  title: "Tiêu đề",
  transcript: "Bản chép lời",
  summary: "Tóm tắt cuộc họp",
  action_items: "Công việc",
  decision_log: "Quyết định",
  open_issues: "Vấn đề còn mở",
} satisfies Record<MeetingMatch["source"], string>;

const searchFields = ["q", "from", "to"] as const;
export type MeetingSearch = Record<(typeof searchFields)[number], string>;

export function readMeetingSearch(
  params: Pick<URLSearchParams, "get">,
): MeetingSearch {
  return {
    q: params.get("q")?.trim() ?? "",
    from: params.get("from") ?? "",
    to: params.get("to") ?? "",
  };
}

export function validateMeetingSearch({ q, from, to }: MeetingSearch) {
  if ([...q.trim()].length > 200 || /[\0\p{Cs}]/u.test(q))
    return "Từ khóa phải có tối đa 200 ký tự hợp lệ.";
  if ((from && !isCalendarDate(from)) || (to && !isCalendarDate(to)))
    return "Chọn ngày lọc hợp lệ.";
  if (from && to && from > to)
    return "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.";
  return "";
}

export function searchParams(search: MeetingSearch) {
  const params = new URLSearchParams();
  for (const field of searchFields) {
    if (search[field]) params.set(field, search[field]);
  }
  return params;
}

export function historyHref(params: URLSearchParams) {
  return params.size ? `/?${params}` : "/";
}

export function meetingSearchPath(
  search: MeetingSearch,
  cursor: string | null,
): `/api/${string}` {
  const params = searchParams(search);
  params.set("limit", "20");
  if (cursor !== null) params.set("cursor", cursor);
  return `/api/meetings?${params}`;
}

export function appendMeetingPage(
  current: MeetingResult[],
  incoming: MeetingResult[],
) {
  const seen = new Set(current.map(({ id }) => id));
  return [
    ...current,
    ...incoming.filter(({ id }) => {
      if (seen.has(id)) return false;
      seen.add(id);
      return true;
    }),
  ];
}

type MinutesTarget = {
  source: MinutesMatchSource;
  minutesId: string;
  itemId: string | null;
  evidenceUnavailable: boolean;
};

export type MatchTarget =
  { source: "transcript"; target: SourceTarget | null } | MinutesTarget;

export function resultHref(meeting: MeetingResult, search: MeetingSearch) {
  const params = searchParams(search);
  const match = meeting.match;
  if (match?.source === "transcript") {
    params.set("match", match.source);
    if (
      match.source_available &&
      match.transcript_revision_id &&
      match.segment_id
    ) {
      params.set("revision", match.transcript_revision_id);
      params.set("segment", match.segment_id);
    }
  } else if (match && match.source !== "title" && match.minutes_id) {
    params.set("match", match.source);
    params.set("minutes", match.minutes_id);
    if (match.item_id) params.set("item", match.item_id);
    if (match.source_available === false) params.set("evidence", "unavailable");
  }
  return `/meetings/${encodeURIComponent(meeting.id)}${params.size ? `?${params}` : ""}`;
}

export function readMatchTarget(
  meetingId: string,
  params: URLSearchParams,
): MatchTarget | undefined {
  const source = params.get("match");
  if (source === "transcript") {
    const revisionId = params.get("revision");
    const segmentId = params.get("segment");
    return {
      source,
      target:
        revisionId && segmentId ? { meetingId, revisionId, segmentId } : null,
    };
  }
  if (
    source === "summary" ||
    source === "action_items" ||
    source === "decision_log" ||
    source === "open_issues"
  ) {
    return {
      source,
      minutesId: params.get("minutes") ?? "",
      itemId: params.get("item"),
      evidenceUnavailable: params.get("evidence") === "unavailable",
    };
  }
}

export function resolveMinutesMatch(minutes: Minutes, target: MinutesTarget) {
  const { source, minutesId, itemId } = target;
  const content =
    minutes.modules[source === "summary" ? "meeting_summary" : source];
  const sameRecord = minutes.minutes_id === minutesId;
  const item =
    sameRecord &&
    Array.isArray(content) &&
    content.some(({ id }) => id === itemId)
      ? itemId
      : null;
  return {
    module: content ? source : null,
    item,
    stale: !sameRecord || !content || (!!itemId && !item),
    evidenceUnavailable: sameRecord && target.evidenceUnavailable,
  };
}
