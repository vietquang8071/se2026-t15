import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  mapExtractionRequest,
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
    assert.throws(() =>
      mapExtractionRequest(
        meeting,
        { ...revision, ...change },
        "job-1",
        temporalExtraction,
      ),
    );
  }
});
