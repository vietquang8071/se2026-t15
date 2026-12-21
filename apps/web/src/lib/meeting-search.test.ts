import assert from "node:assert/strict";
import { test } from "node:test";
import type { MeetingResult } from "./app-api.ts";
import type { Minutes } from "./meeting-api.ts";
import {
  appendMeetingPage,
  meetingSearchPath,
  readMatchTarget,
  readMeetingSearch,
  resolveMinutesMatch,
  resultHref,
  validateMeetingSearch,
} from "./meeting-search.ts";

const search = { q: "Đường & sắt", from: "2028-02-29", to: "2028-02-29" };
const meeting: MeetingResult = {
  id: "meeting-1",
  title: "Điều phối",
  anchor_date: "2028-02-29",
  participants: [],
  created_at: "",
  updated_at: "",
  match: {
    source: "transcript",
    snippet: "<b>Đường sắt</b>",
    transcript_revision_id: "r + 1",
    segment_id: "seg & 1",
    source_available: true,
    start_seconds: 42,
    minutes_id: null,
    item_id: null,
  },
};

test("validates calendar ranges and counts Unicode code points after trimming", () => {
  assert.equal(validateMeetingSearch(search), "");
  assert.equal(
    validateMeetingSearch({ ...search, q: ` ${"😀".repeat(200)} ` }),
    "",
  );
  assert.match(
    validateMeetingSearch({ ...search, q: "😀".repeat(201) }),
    /200/,
  );
  assert.match(
    validateMeetingSearch({ ...search, from: "2027-02-29" }),
    /hợp lệ/,
  );
  assert.match(
    validateMeetingSearch({ ...search, to: "2028-02-28" }),
    /bắt đầu/,
  );
});

test("preserves raw search scope and an opaque cursor across requests", () => {
  const params = new URL(meetingSearchPath(search, "a+/=&"), "http://localhost")
    .searchParams;
  assert.deepEqual(readMeetingSearch(params), search);
  assert.equal(params.get("cursor"), "a+/=&");
  assert.equal(params.get("limit"), "20");
});

test("retains ordering and deduplicates both overlapping and repeated entries", () => {
  const next = { ...meeting, id: "meeting-2" };
  assert.deepEqual(appendMeetingPage([meeting], [meeting, next, next]), [
    meeting,
    next,
  ]);
});

test("uses revision and segment together and ignores timestamps from the search result", () => {
  const params = new URL(resultHref(meeting, search), "http://localhost")
    .searchParams;
  assert.deepEqual(readMeetingSearch(params), search);
  assert.deepEqual(readMatchTarget(meeting.id, params), {
    source: "transcript",
    target: {
      meetingId: meeting.id,
      revisionId: "r + 1",
      segmentId: "seg & 1",
    },
  });
  assert.equal(params.has("start_seconds"), false);
  const unavailable = {
    ...meeting,
    match: { ...meeting.match!, source_available: false },
  };
  const unavailableParams = new URL(
    resultHref(unavailable, search),
    "http://localhost",
  ).searchParams;
  assert.deepEqual(readMatchTarget(meeting.id, unavailableParams), {
    source: "transcript",
    target: null,
  });
});

test("selects artifacts only in the matching persisted record and falls back to the module", () => {
  const saved = {
    minutes_id: "minutes-1",
    modules: {
      meeting_summary: {},
      action_items: [{ id: "ACT-001" }],
      decision_log: [],
      open_issues: null,
    },
  } as unknown as Minutes;
  const target = {
    source: "action_items",
    minutesId: "minutes-1",
    itemId: "ACT-001",
    evidenceUnavailable: false,
  } as const;
  assert.deepEqual(resolveMinutesMatch(saved, target), {
    module: "action_items",
    item: "ACT-001",
    stale: false,
    evidenceUnavailable: false,
  });
  assert.equal(
    resolveMinutesMatch(saved, { ...target, evidenceUnavailable: true })
      .evidenceUnavailable,
    true,
  );
  assert.deepEqual(
    resolveMinutesMatch(saved, { ...target, itemId: "ACT-999" }),
    {
      module: "action_items",
      item: null,
      stale: true,
      evidenceUnavailable: false,
    },
  );
  assert.deepEqual(
    resolveMinutesMatch(saved, { ...target, minutesId: "other" }),
    {
      module: "action_items",
      item: null,
      stale: true,
      evidenceUnavailable: false,
    },
  );
  assert.deepEqual(
    resolveMinutesMatch(saved, { ...target, source: "summary", itemId: null }),
    { module: "summary", item: null, stale: false, evidenceUnavailable: false },
  );
  assert.deepEqual(
    resolveMinutesMatch(saved, { ...target, source: "open_issues" }),
    { module: null, item: null, stale: true, evidenceUnavailable: false },
  );
});
