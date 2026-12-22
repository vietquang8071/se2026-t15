import type { ExtractionRequest } from "./extraction-request.js";
import { isLlmResponse } from "./llm-schema.js";

export class InvalidLlmResponse extends Error {}

const whitespace = /^[\p{White_Space}\u001c-\u001f]*$/u;
const utc =
  /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?(?:Z|\+00:00)$/;

function clockOrder(value: string) {
  const match = utc.exec(value);
  if (
    !match ||
    match[1].startsWith("0000") ||
    Number(match[2]) > 23 ||
    Number(match[3]) > 59 ||
    Number(match[4]) > 59
  )
    throw new InvalidLlmResponse();
  return (
    match.slice(1, 5).join("") + (match[5] ?? "").padEnd(6, "0").slice(0, 6)
  );
}

// Python's round rounds an exact halfway value to the even millisecond.
function timestamp(seconds: number) {
  const ms = seconds * 1000;
  const lower = Math.floor(ms);
  const rounded = ms - lower === 0.5 ? lower + (lower % 2) : Math.round(ms);
  return (
    [
      Math.floor(rounded / 3_600_000),
      Math.floor(rounded / 60_000) % 60,
      Math.floor(rounded / 1000) % 60,
    ]
      .map((part) => String(part).padStart(2, "0"))
      .join(":") +
    "." +
    String(rounded % 1000).padStart(3, "0")
  );
}

function durationMinutes(seconds: number) {
  const minutes = seconds / 60;
  // Exact half-cent ties representable in binary are odd multiples of 1/8.
  const cents = Math.floor(minutes * 100);
  return minutes % 0.25 === 0.125
    ? (cents + (cents % 2)) / 100
    : Number(minutes.toFixed(2));
}

function same(left: unknown, right: unknown) {
  return JSON.stringify(left) === JSON.stringify(right);
}

interface Source {
  source_segment_ids: string[];
}

interface Review {
  needs_review: boolean;
  review_reasons: string[];
}

interface Temporal extends Source {
  status: string;
  needs_review: boolean;
  resolved_date: string | null;
  start_date: string | null;
  end_date: string | null;
}

interface Artifact extends Source, Review {
  id: string;
  source_timestamp: string;
  due_date?: string | null;
  raw_due_expression?: string | null;
  due_date_resolution?: Temporal | null;
}

interface Action extends Artifact {
  task: string;
  owner: string | null;
  priority: string | null;
  context: string | null;
  due_date_source?: "ai" | "manual";
}

interface Decision extends Artifact {
  decision: string;
  rationale: string | null;
  alternatives_considered: string | null;
}

interface OpenIssue extends Artifact {
  issue_or_question: string;
  raised_by: string | null;
  blocker_severity: string | null;
}

interface KeyTopic extends Source, Review {
  topic: string;
  brief_discussion: string;
}

interface Summary extends Source, Review {
  title: string;
  date: string;
  duration_minutes: number;
  participants: string[];
  overview: string;
  key_topics: KeyTopic[];
}

type Modules = {
  meeting_summary: Summary | null;
  action_items: Action[] | null;
  decision_log: Decision[] | null;
  open_issues: OpenIssue[] | null;
  follow_up_items: null;
  timeline_events: null;
};

export interface ValidatedResponse {
  contract_version: "1.0";
  status: "completed";
  request_id: string;
  meeting_id: string;
  transcript_revision_id: string;
  requested_modules: string[];
  modules: Modules;
  processing: {
    started_at: string;
    completed_at: string;
    evidence_prompt_version: string | null;
  };
}

// Pydantic's nonblank and date validators include constraints outside JSON Schema.
function checkStrings(value: unknown) {
  if (typeof value === "string" && whitespace.test(value))
    throw new InvalidLlmResponse();
  if (value && typeof value === "object") {
    for (const [key, child] of Object.entries(value)) {
      if (
        [
          "date",
          "due_date",
          "resolved_date",
          "start_date",
          "end_date",
        ].includes(key) &&
        typeof child === "string" &&
        child.startsWith("0000")
      )
        throw new InvalidLlmResponse();
      checkStrings(child);
    }
  }
}

function unique(values: string[]) {
  if (new Set(values).size !== values.length) throw new InvalidLlmResponse();
}

function checkReview(value: Review) {
  unique(value.review_reasons);
  if (value.needs_review !== Boolean(value.review_reasons.length))
    throw new InvalidLlmResponse();
}

function checkTemporal(
  artifact: Artifact,
  checkSource: (source: Source) => number,
) {
  const resolution = artifact.due_date_resolution;
  if (!resolution) {
    if (artifact.due_date !== null || artifact.raw_due_expression !== null)
      throw new InvalidLlmResponse();
    return;
  }
  if (
    artifact.raw_due_expression === null ||
    artifact.due_date !== resolution.resolved_date ||
    resolution.source_segment_ids.some(
      (id) => !artifact.source_segment_ids.includes(id),
    )
  )
    throw new InvalidLlmResponse();
  checkSource(resolution);
  const {
    status,
    resolved_date: exact,
    start_date: start,
    end_date: end,
    needs_review: review,
  } = resolution;
  if (
    status === "exact_date"
      ? !exact || start || end || review
      : status === "date_range"
        ? exact || !start || !end || start > end || !review
        : exact || start || end || !review
  )
    throw new InvalidLlmResponse();
}

export function validateExtractionResponse(
  request: ExtractionRequest,
  value: unknown,
) {
  if (!isLlmResponse(value)) throw new InvalidLlmResponse();
  const response = value as unknown as ValidatedResponse;
  if (
    response.request_id !== request.request_id ||
    response.meeting_id !== request.meeting.id ||
    response.transcript_revision_id !== request.transcript.revision_id ||
    !same(response.requested_modules, request.extraction.requested_modules) ||
    clockOrder(response.processing.completed_at) <
      clockOrder(response.processing.started_at)
  ) {
    throw new InvalidLlmResponse();
  }
  checkStrings(response);
  for (const [key, module] of Object.entries(response.modules)) {
    if ((module !== null) !== response.requested_modules.includes(key))
      throw new InvalidLlmResponse();
  }
  const positions = new Map(
    request.transcript.segments.map((segment, index) => [segment.id, index]),
  );
  function checkSource(source: Source) {
    unique(source.source_segment_ids);
    let previous = -1;
    for (const id of source.source_segment_ids) {
      const position = positions.get(id);
      if (position === undefined || position < previous)
        throw new InvalidLlmResponse();
      previous = position;
    }
    return request.transcript.segments[
      positions.get(source.source_segment_ids[0])!
    ].start;
  }

  const summary = response.modules.meeting_summary;
  if (summary) {
    if (
      summary.title !== request.meeting.title ||
      summary.date !== request.meeting.anchor_date ||
      summary.duration_minutes !==
        durationMinutes(request.meeting.duration_seconds) ||
      !same(
        summary.participants,
        request.meeting.participants.map(
          (participant) => participant.display_name,
        ),
      )
    ) {
      throw new InvalidLlmResponse();
    }
    for (const item of [summary, ...summary.key_topics]) {
      checkReview(item);
      checkSource(item);
    }
  }
  for (const [prefix, items] of [
    ["ACT", response.modules.action_items],
    ["DEC", response.modules.decision_log],
    ["ISS", response.modules.open_issues],
  ] as const) {
    if (!items) continue;
    unique(items.map((item) => item.id));
    let previousStart = -1;
    for (const [index, item] of items.entries()) {
      checkReview(item);
      const start = checkSource(item);
      if (
        item.id !== `${prefix}-${String(index + 1).padStart(3, "0")}` ||
        start < previousStart ||
        item.source_timestamp !== timestamp(start)
      )
        throw new InvalidLlmResponse();
      previousStart = start;
      if (items === response.modules.action_items)
        checkTemporal(item, checkSource);
    }
  }
  return response;
}
