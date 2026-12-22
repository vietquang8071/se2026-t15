import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  validateExtractionResponse,
  InvalidLlmResponse,
} from "../dist/extraction/llm-response.js";

function fixture(kind, name) {
  return JSON.parse(
    readFileSync(
      new URL(
        `../../llm-service/tests/fixtures/${kind}/${name}.json`,
        import.meta.url,
      ),
    ),
  );
}
const request = fixture("requests", "summary_actions_request");
const result = fixture("responses", "summary_actions_response");

test("validates historical verifier metadata and a draft with an empty list", () => {
  assert.deepEqual(validateExtractionResponse(request, result), result);
  const historical = structuredClone(result);
  historical.processing.evidence_prompt_version = "evidence-v1.4";
  assert.deepEqual(validateExtractionResponse(request, historical), historical);
  const empty = structuredClone(result);
  empty.modules.action_items = [];
  assert.deepEqual(validateExtractionResponse(request, empty), empty);
});

test("rejects wrong identities, masks, artifact schema and evidence", () => {
  for (const mutate of [
    (r) => (r.contract_version = "2"),
    (r) => (r.request_id = "another"),
    (r) => (r.meeting_id = "another"),
    (r) => (r.transcript_revision_id = "another"),
    (r) => r.requested_modules.reverse(),
    (r) => delete r.modules.follow_up_items,
    (r) => delete r.processing.evidence_prompt_version,
    (r) => (r.modules.action_items = null),
    (r) => (r.modules.open_issues = []),
    (r) => (r.modules.action_items[0].extra = "unexpected"),
    (r) => (r.modules.action_items[0].id = "ACT-002"),
    (r) => (r.modules.action_items[0].source_segment_ids = ["newer-only"]),
    (r) => (r.modules.action_items[0].source_timestamp = "00:00:00.000"),
    (r) => (r.modules.action_items[0].needs_review = true),
    (r) =>
      (r.modules.action_items[0].due_date_resolution.resolved_date =
        "2026-02-30"),
    (r) => (r.modules.action_items[0].due_date_resolution.needs_review = true),
    (r) => (r.processing.completed_at = "2020-01-01T00:00:00Z"),
    (r) => (r.processing.model_id = " "),
    (r) => (r.modules.meeting_summary.title = "Other title"),
    (r) => {
      const first = r.modules.action_items[0];
      const later = request.transcript.segments.find(
        (segment) => segment.id === "seg-a2",
      );
      const ms = Math.round(later.start * 1000);
      r.modules.action_items.unshift({
        ...first,
        id: "ACT-002",
        due_date: null,
        raw_due_expression: null,
        due_date_resolution: null,
        source_segment_ids: [later.id],
        source_timestamp: new Date(ms).toISOString().slice(11, 23),
      });
    },
  ]) {
    const invalid = structuredClone(result);
    mutate(invalid);
    assert.throws(
      () => validateExtractionResponse(request, invalid),
      InvalidLlmResponse,
    );
  }
});

test("requires transcript order for sources with tied start times", () => {
  const tiedRequest = structuredClone(request);
  tiedRequest.transcript.segments[1].start =
    tiedRequest.transcript.segments[0].start;
  const tiedResult = structuredClone(result);
  tiedResult.modules.meeting_summary.source_segment_ids = ["seg-a1", "seg-a2"];
  assert.deepEqual(
    validateExtractionResponse(tiedRequest, tiedResult),
    tiedResult,
  );
  tiedResult.modules.meeting_summary.source_segment_ids.reverse();
  assert.throws(
    () => validateExtractionResponse(tiedRequest, tiedResult),
    InvalidLlmResponse,
  );
});

test("validates four supported modules without populating deferred slots", () => {
  const fourRequest = structuredClone(request);
  const four = structuredClone(result);
  fourRequest.extraction.requested_modules.push("decision_log", "open_issues");
  four.requested_modules = fourRequest.extraction.requested_modules;
  four.modules.decision_log = [
    {
      id: "DEC-001",
      decision: "Chốt bản nháp.",
      rationale: null,
      alternatives_considered: null,
      source_timestamp: "00:00:12.500",
      source_segment_ids: ["seg-a1"],
      needs_review: false,
      review_reasons: [],
    },
  ];
  four.modules.open_issues = [
    {
      id: "ISS-001",
      issue_or_question: "Còn thiếu gì?",
      raised_by: null,
      blocker_severity: "Low",
      status: "Unresolved",
      source_timestamp: "00:00:12.500",
      source_segment_ids: ["seg-a1"],
      needs_review: false,
      review_reasons: [],
    },
  ];
  assert.deepEqual(validateExtractionResponse(fourRequest, four), four);
});
