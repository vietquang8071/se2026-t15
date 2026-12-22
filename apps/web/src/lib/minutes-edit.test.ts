import assert from "node:assert/strict";
import { test } from "node:test";
import type { Minutes } from "./meeting-api.ts";
import {
  buildMinutesPatch,
  draftFromMinutes,
  rebaseMinutesDraft,
} from "./minutes-edit.ts";

const sampleMinutes: Minutes = {
  minutes_id: "min-100",
  edit_version: 2,
  persisted_at: "2026-10-05T10:00:10Z",
  contract_version: "1.0",
  status: "completed",
  meeting_id: "meet-1",
  transcript_revision_id: "rev-2",
  request_id: "req-1",
  requested_modules: [
    "meeting_summary",
    "action_items",
    "decision_log",
    "open_issues",
  ],
  processing: {
    provider: "openrouter",
    model_id: "test-model",
    prompt_version: "1",
    evidence_prompt_version: null,
    started_at: "2026-10-05T10:00:00Z",
    completed_at: "2026-10-05T10:00:10Z",
    token_usage: { input_tokens: 100, output_tokens: 50 },
  },
  modules: {
    meeting_summary: {
      title: "Họp thử nghiệm",
      date: "2026-10-05",
      duration_minutes: 10,
      participants: ["Alex", "Sơn"],
      overview: "Tóm tắt ban đầu.",
      key_topics: [
        {
          topic: "Chủ đề 1",
          brief_discussion: "Nội dung 1.",
          source_segment_ids: ["SEG-0001"],
          needs_review: false,
          review_reasons: [],
        },
      ],
      source_segment_ids: ["SEG-0001"],
      needs_review: false,
      review_reasons: [],
    },
    action_items: [
      {
        id: "ACT-001",
        task: "Gửi tài liệu",
        owner: "Alex",
        due_date: "2026-10-09",
        raw_due_expression: "thứ Sáu này",
        priority: "Medium",
        context: null,
        due_date_resolution: {
          status: "exact_date",
          resolved_date: "2026-10-09",
          start_date: null,
          end_date: null,
          needs_review: false,
          source_segment_ids: ["SEG-0001"],
        },
        source_timestamp: "00:00:12.000",
        source_segment_ids: ["SEG-0001"],
        needs_review: true,
        review_reasons: ["owner_unconfirmed"],
      },
    ],
    decision_log: [
      {
        id: "DEC-001",
        decision: "Chốt lịch họp",
        rationale: null,
        alternatives_considered: null,
        source_timestamp: "00:00:12.000",
        source_segment_ids: ["SEG-0001"],
        needs_review: false,
        review_reasons: [],
      },
    ],
    open_issues: [
      {
        id: "ISS-001",
        issue_or_question: "Cần xác nhận ngân sách",
        raised_by: "Sơn",
        blocker_severity: "High",
        status: "Unresolved",
        source_timestamp: "00:00:12.000",
        source_segment_ids: ["SEG-0001"],
        needs_review: false,
        review_reasons: [],
      },
    ],
    follow_up_items: null,
    timeline_events: null,
  },
};

test("buildMinutesPatch returns null when no fields changed", () => {
  const draft = draftFromMinutes(sampleMinutes);
  assert.equal(buildMinutesPatch(sampleMinutes, draft), null);
});

test("editing summary sends only meeting_summary and never touches action_items", () => {
  const draft = draftFromMinutes(sampleMinutes);
  draft.overview = "  Tóm tắt đã cập nhật.  ";
  const patch = buildMinutesPatch(sampleMinutes, draft);
  assert.deepEqual(patch, {
    base_minutes_id: "min-100",
    base_version: 2,
    meeting_summary: {
      overview: "Tóm tắt đã cập nhật.",
    },
  });
});

test("editing one field on an action item omits untouched owner and due_date", () => {
  const draft = draftFromMinutes(sampleMinutes);
  draft.actionItems[0].task = "Gửi tài liệu bản cuối";
  const patch = buildMinutesPatch(sampleMinutes, draft);
  assert.deepEqual(patch, {
    base_minutes_id: "min-100",
    base_version: 2,
    action_items: [
      {
        id: "ACT-001",
        task: "Gửi tài liệu bản cuối",
      },
    ],
  });
});

test("recovery only patches local changes against the latest version", () => {
  const latest = structuredClone(sampleMinutes);
  latest.edit_version = 3;
  latest.modules.meeting_summary!.overview = "Remote";
  latest.modules.meeting_summary!.key_topics[0].topic = "Remote topic";
  latest.modules.action_items![0].task = "Remote task";
  latest.modules.open_issues![0].raised_by = "Alex";
  const draft = draftFromMinutes(sampleMinutes);
  draft.keyTopics[0].brief_discussion = "New discussion";
  draft.actionItems[0].owner = "";
  draft.decisionLog[0].rationale = "New reason";
  const result = rebaseMinutesDraft(sampleMinutes, draft, latest)!;
  assert.deepEqual(result.overlaps, []);
  assert.deepEqual(buildMinutesPatch(latest, result.draft), {
    base_minutes_id: latest.minutes_id,
    base_version: 3,
    meeting_summary: {
      key_topics: [{ index: 0, brief_discussion: "New discussion" }],
    },
    action_items: [{ id: "ACT-001", owner: null }],
    decision_log: [{ id: "DEC-001", rationale: "New reason" }],
  });
});

test("recovery flags divergent fields only and rejects replacement minutes", () => {
  const latest = structuredClone(sampleMinutes);
  latest.modules.action_items![0].owner = "Remote";
  latest.modules.meeting_summary!.overview = "Same";
  const draft = draftFromMinutes(sampleMinutes);
  draft.overview = "Same";
  draft.actionItems[0].owner = "Local";
  const result = rebaseMinutesDraft(sampleMinutes, draft, latest)!;
  assert.deepEqual(result.overlaps, ["ACT-001 · owner"]);
  assert.equal(result.draft.actionItems[0].owner, "Local");
  latest.minutes_id = "replacement";
  assert.equal(rebaseMinutesDraft(sampleMinutes, draft, latest), null);
});

test("adding and deleting all four kinds uses the existing patch and leaves the base intact", () => {
  const draft = draftFromMinutes(sampleMinutes);
  const ids = Array.from({ length: 4 }, () => `M-${crypto.randomUUID()}`);
  draft.keyTopics[0].id = ids[0];
  draft.actionItems[0].id = ids[1];
  draft.decisionLog[0].id = ids[2];
  draft.openIssues[0].id = ids[3];
  const patch = buildMinutesPatch(sampleMinutes, draft)!;
  const groups = [
    patch.meeting_summary!.key_topics!,
    patch.action_items!,
    patch.decision_log!,
    patch.open_issues!,
  ];
  for (const [i, rows] of groups.entries()) {
    assert.equal(rows[0].op, "create");
    assert.equal(rows[0].id, ids[i]);
    assert.equal(rows[1].op, "delete");
    assert.ok(!("source_segment_ids" in rows[0]));
  }
  assert.deepEqual(groups[0][1], { op: "delete", index: 0 });
  assert.equal(
    buildMinutesPatch(sampleMinutes, draftFromMinutes(sampleMinutes)),
    null,
  );
});

test("independent additions survive while matching deletions converge", () => {
  const latest = structuredClone(sampleMinutes);
  const draft = draftFromMinutes(sampleMinutes);
  latest.modules.action_items!.push({
    ...latest.modules.action_items![0],
    id: "remote",
  });
  draft.actionItems.push({ ...draft.actionItems[0], id: "local" });
  draft.decisionLog = [];
  latest.modules.decision_log = [];
  latest.modules.open_issues = [];
  const result = rebaseMinutesDraft(sampleMinutes, draft, latest)!;
  assert.deepEqual(result.overlaps, []);
  assert.deepEqual(
    result.draft.actionItems.map((r) => r.id),
    ["ACT-001", "remote", "local"],
  );
  assert.deepEqual(result.draft.openIssues, []);
  assert.deepEqual(result.draft.decisionLog, []);
});

test("delete/edit, edit/delete and same-ID creations all require resolution", () => {
  const latest = structuredClone(sampleMinutes);
  const draft = draftFromMinutes(sampleMinutes);
  latest.modules.action_items![0].owner = "Remote";
  draft.actionItems = [];
  latest.modules.decision_log = [];
  draft.decisionLog[0].decision = "Restore";
  latest.modules.open_issues!.push({
    ...latest.modules.open_issues![0],
    id: "same",
  });
  draft.openIssues.push({
    ...draft.openIssues[0],
    id: "same",
    raised_by: "local",
  });
  const result = rebaseMinutesDraft(sampleMinutes, draft, latest)!;
  assert.equal(result.overlaps.length, 3);
  const patch = buildMinutesPatch(latest, result.resolve())!;
  assert.deepEqual(patch.action_items, [{ op: "delete", id: "ACT-001" }]);
  assert.equal(patch.decision_log![0].op, "create");
  assert.match(patch.decision_log![0].id, /^M-/);
  assert.equal(patch.decision_log![0].decision, "Restore");
  assert.deepEqual(patch.open_issues, [{ id: "same", raised_by: "local" }]);
});

test("deleting a preceding topic does not redirect edits", () => {
  const base = structuredClone(sampleMinutes);
  const topics = base.modules.meeting_summary!.key_topics;
  topics.push({ ...topics[0], topic: "next" });
  const draft = draftFromMinutes(base);
  draft.keyTopics[1].topic = "local";
  const latest = structuredClone(base);
  latest.modules.meeting_summary!.key_topics = [
    { ...topics[1], id: "topic-1" },
  ];
  const result = rebaseMinutesDraft(base, draft, latest)!;
  assert.deepEqual(result.overlaps, []);
  assert.deepEqual(
    buildMinutesPatch(latest, result.draft)?.meeting_summary?.key_topics,
    [{ index: 0, topic: "local" }],
  );
});
