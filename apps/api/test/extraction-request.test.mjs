import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  mapExtractionRequest,
  InvalidExtractionTranscript,
  InvalidExtractionContext,
  InvalidExtractionConfiguration,
  temporalExtraction,
} from "../dist/extraction/extraction-request.js";

const fixture = JSON.parse(
  readFileSync(
    new URL(
      "../../audio/test/fixtures/contract-v2/transcript-v2-mp4-offset-unknown.json",
      import.meta.url,
    ),
  ),
);
const meeting = {
  id: "meeting-1",
  title: "Họp dự án",
  anchorDate: new Date("2026-12-09T00:00:00Z"),
  participants: ["Minh", "Minh"],
};
const revision = { ...fixture, revision_id: "revision-1" };

test("maps source segments and unconfirmed participants deterministically", () => {
  const request = mapExtractionRequest(
    meeting,
    revision,
    "job-1",
    temporalExtraction,
  );
  assert.deepEqual(
    request,
    mapExtractionRequest(meeting, revision, "job-1", temporalExtraction),
  );
  assert.equal(request.request_id, "job-1");
  assert.equal(request.meeting.anchor_date, "2026-12-09");
  assert.equal(request.meeting.timezone, "Asia/Ho_Chi_Minh");
  assert.equal(request.meeting.duration_seconds, fixture.duration_sec);
  assert.equal(request.transcript.revision_id, "revision-1");
  assert.equal(request.transcript.language, "vi");
  assert.deepEqual(
    request.meeting.participants.map((p) => [p.display_name, p.speaker_ids]),
    [
      ["Minh", []],
      ["Minh", []],
    ],
  );
  assert.notEqual(
    request.meeting.participants[0].id,
    request.meeting.participants[1].id,
  );
  assert.deepEqual(
    request.transcript.segments,
    fixture.segments.map(({ speaker, ...segment }) => ({
      ...segment,
      speaker_id: speaker === "unknown" ? null : speaker,
    })),
  );
  assert.deepEqual(request.extraction, {
    output_language: "vi",
    requested_modules: ["meeting_summary", "action_items"],
  });
});

test("rejects invalid transcript input and returns no request for empty speech", () => {
  assert.equal(
    mapExtractionRequest(
      meeting,
      { ...revision, segments: [] },
      "job-1",
      temporalExtraction,
    ),
    null,
  );
  for (const change of [
    { timeline: "normalized" },
    { language: "Vietnamese" },
    { segments: [{ ...revision.segments[0], end: revision.duration_sec + 1 }] },
    { segments: [{ ...revision.segments[0], speaker: "missing" }] },
    { segments: [{ ...revision.segments[0], text: " " }] },
  ]) {
    assert.throws(
      () =>
        mapExtractionRequest(
          meeting,
          { ...revision, ...change },
          "job-1",
          temporalExtraction,
        ),
      InvalidExtractionTranscript,
    );
  }
});

test("rejects contract-invalid transcript boundaries with the transcript error", () => {
  const first = revision.segments[0];
  const later = { ...first, id: "later", start: 1, end: 2 };
  const invalid = [
    null,
    { revision_id: "" },
    { revision_id: "õ".repeat(129) },
    { language: "vi_VN" },
    { language: 12 },
    ...[0, -1, NaN, Infinity].map((duration_sec) => ({ duration_sec })),
    { speakers: [null] },
    { speakers: [{ id: "" }] },
    { speakers: [{ id: "x".repeat(129) }] },
    { segments: [null] },
    { segments: [first, first] },
    { segments: [later, { ...first, start: 0, end: 1 }] },
    ...[
      { id: "" },
      { id: "x".repeat(129) },
      { speaker: "not-in-transcript" },
      { start: -1 },
      { start: NaN },
      { end: Infinity },
      { end: first.start },
      { end: revision.duration_sec + 1 },
      { text: "\u0085" },
    ].map((change) => ({ segments: [{ ...first, ...change }] })),
  ];
  for (const change of invalid) {
    assert.throws(
      () =>
        mapExtractionRequest(
          meeting,
          change === null ? null : { ...revision, ...change },
          "job-1",
          temporalExtraction,
        ),
      InvalidExtractionTranscript,
    );
  }
});

test("validates stored metadata, identity and backend configuration separately", () => {
  for (const change of [
    { id: "" },
    { id: "x".repeat(129) },
    { title: "" },
    { title: " Title" },
    { title: "𐐀".repeat(201) },
    { anchorDate: new Date(NaN) },
    { anchorDate: new Date("0000-01-01") },
    { anchorDate: new Date("+010000-01-01") },
    { participants: [""] },
    { participants: ["x".repeat(201)] },
  ]) {
    assert.throws(
      () =>
        mapExtractionRequest(
          { ...meeting, ...change },
          revision,
          "job-1",
          temporalExtraction,
        ),
      InvalidExtractionContext,
    );
  }
  for (const id of ["", "x".repeat(129)]) {
    assert.throws(
      () => mapExtractionRequest(meeting, revision, id, temporalExtraction),
      InvalidExtractionContext,
    );
  }
  for (const configuration of [
    { requested_modules: [] },
    { requested_modules: ["action_items", "action_items"] },
    { requested_modules: ["follow_up_items"] },
    { requested_modules: ["unsupported"] },
    { output_language: "fr" },
  ]) {
    assert.throws(
      () =>
        mapExtractionRequest(meeting, revision, "job-1", {
          ...temporalExtraction,
          ...configuration,
        }),
      InvalidExtractionConfiguration,
    );
  }
});

test("accepts exact Unicode contract limits, overlapping source segments and long text", () => {
  const maxId = "𐐀".repeat(128);
  const name = "ắ".repeat(200);
  const text = "Tiếng Việt ".repeat(750);
  const request = mapExtractionRequest(
    {
      id: maxId,
      title: "𐐀".repeat(200),
      anchorDate: new Date("2024-02-29"),
      participants: [name, name],
    },
    {
      ...revision,
      revision_id: maxId,
      speakers: [{ id: maxId, name }],
      segments: [
        { id: maxId, start: 0.25, end: 1, speaker: maxId, text },
        { id: "b", start: 0.5, end: 1.25, speaker: maxId, text },
      ],
    },
    maxId,
    temporalExtraction,
  );
  assert.equal(request.meeting.anchor_date, "2024-02-29");
  assert.deepEqual(
    request.meeting.participants.map(({ id }) => id),
    ["participant-1", "participant-2"],
  );
  assert.deepEqual(request.transcript.segments[0], {
    id: maxId,
    start: 0.25,
    end: 1,
    speaker_id: maxId,
    text,
  });
  assert.equal(request.transcript.segments[1].start, 0.5);
});

test("maps renamed transcript speakers into participant speaker_ids without duplicating declared participants", () => {
  const renamed = {
    ...revision,
    revision_id: "revision-2",
    speakers: [
      { id: "speaker_1", name: "Minh" },
      { id: "speaker_2", name: "Chị Lan" },
      { id: "speaker_3", name: "speaker_3" },
      { id: "unknown", name: "Chưa xác định" },
    ],
    segments: [
      {
        id: "seg-1",
        start: 0.5,
        end: 2,
        speaker: "speaker_1",
        text: "Anh sẽ gửi báo cáo.",
      },
      {
        id: "seg-2",
        start: 2.1,
        end: 4,
        speaker: "speaker_2",
        text: "Chị chốt lịch nhé.",
      },
      {
        id: "seg-3",
        start: 4.2,
        end: 6,
        speaker: "speaker_3",
        text: "Vâng ạ.",
      },
      {
        id: "seg-4",
        start: 6.1,
        end: 7,
        speaker: "unknown",
        text: "Được rồi.",
      },
    ],
  };
  const request = mapExtractionRequest(
    { ...meeting, participants: ["Minh", "Hùng"] },
    renamed,
    "job-2",
    temporalExtraction,
  );
  assert.deepEqual(request.meeting.participants, [
    { id: "participant-1", display_name: "Minh", speaker_ids: ["speaker_1"] },
    { id: "participant-2", display_name: "Hùng", speaker_ids: [] },
    {
      id: "participant-3",
      display_name: "Chị Lan",
      speaker_ids: ["speaker_2"],
    },
  ]);
  assert.equal(request.transcript.segments[3].speaker_id, null);
});
