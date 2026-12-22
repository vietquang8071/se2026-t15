import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  applyMinutesEdit,
  parseMinutesEditInput,
} from "../dist/extraction/minutes-edit-input.js";
import { formatMinutesMarkdown } from "../dist/meetings/minutes-markdown.js";

function sampleMinutes() {
  return JSON.parse(
    readFileSync(
      new URL(
        "../../llm-service/tests/fixtures/responses/summary_actions_response.json",
        import.meta.url,
      ),
    ),
  );
}

test("deadline edit marks manual override while keeping AI temporal provenance and clean Markdown", () => {
  const base = sampleMinutes();
  const original = base.modules.action_items[0];
  assert.equal(original.due_date, "2026-10-09");
  assert.equal(original.due_date_resolution.resolved_date, "2026-10-09");

  const updated = applyMinutesEdit(base, {
    base_minutes_id: "min-1",
    base_version: 0,
    action_items: [{ id: original.id, due_date: "2026-10-15" }],
  });
  const edited = updated.modules.action_items[0];
  assert.equal(edited.due_date, "2026-10-15");
  assert.equal(edited.due_date_source, "manual");
  assert.equal(edited.raw_due_expression, original.raw_due_expression);
  assert.deepEqual(edited.due_date_resolution, original.due_date_resolution);

  const md = formatMinutesMarkdown(
    { title: "Planning", anchor_date: "2026-10-05", participants: ["Alex"] },
    {
      ...updated,
      minutes_id: "min-1",
      edit_version: 1,
      persisted_at: new Date("2026-10-05T10:00:00Z"),
    },
  );
  assert.ok(md.includes("- **Hạn (đã chỉnh sửa):** 2026-10-15"));
  assert.ok(md.includes("- **Thời hạn AI trích xuất từ bản ghi:**"));
  assert.ok(!md.includes("- **Rà soát thời hạn:** Cần xác nhận"));

  // Restoring to AI resolved date removes manual override flag.
  const reverted = applyMinutesEdit(updated, {
    base_minutes_id: "min-1",
    base_version: 1,
    action_items: [{ id: original.id, due_date: "2026-10-09" }],
  });
  assert.equal(reverted.modules.action_items[0].due_date_source, undefined);
});

test("review flags remain intact when unchanged owner or deadline is submitted or summary is edited", () => {
  const base = sampleMinutes();
  const item = base.modules.action_items[0];
  item.owner = "Alex";
  item.needs_review = true;
  item.review_reasons = ["owner_unconfirmed", "temporal_unresolved"];

  const sameOwner = applyMinutesEdit(base, {
    base_minutes_id: "min-1",
    base_version: 0,
    meeting_summary: { overview: "Tóm tắt mới" },
    action_items: [{ id: item.id, owner: "Alex", due_date: item.due_date }],
  });
  assert.deepEqual(sameOwner.modules.action_items[0].review_reasons, [
    "owner_unconfirmed",
    "temporal_unresolved",
  ]);
  assert.equal(sameOwner.modules.action_items[0].needs_review, true);

  const changedOwner = applyMinutesEdit(base, {
    base_minutes_id: "min-1",
    base_version: 0,
    action_items: [{ id: item.id, owner: "Nguyễn Minh Anh" }],
  });
  assert.deepEqual(changedOwner.modules.action_items[0].review_reasons, [
    "temporal_unresolved",
  ]);
  assert.equal(changedOwner.modules.action_items[0].needs_review, true);

  assert.throws(
    () =>
      parseMinutesEditInput({
        meeting_summary: { overview: "Thiếu base_minutes_id" },
      }),
    (err) => err?.getStatus?.() === 400,
  );
});

for (const [status, reason] of [
  ["unresolved", "temporal_unresolved"],
  ["date_range", "date_range_needs_confirmation"],
]) {
  test(`clearing a manual deadline restores ${status} review and evidence`, () => {
    const base = sampleMinutes();
    const item = base.modules.action_items[0];
    item.due_date = null;
    const warnings = status === "date_range" ? ["claim_uncertain"] : [];
    item.review_reasons = [reason, ...warnings];
    item.needs_review = true;
    Object.assign(item.due_date_resolution, {
      status,
      resolved_date: null,
      needs_review: true,
      start_date: status === "date_range" ? "2026-10-06" : null,
      end_date: status === "date_range" ? "2026-10-08" : null,
    });
    const edit = (minutes, due_date) =>
      applyMinutesEdit(minutes, {
        base_minutes_id: "min-1",
        base_version: 0,
        action_items: [{ id: item.id, due_date }],
      });
    const manual = edit(base, "2026-10-15");
    assert.deepEqual(manual.modules.action_items[0].review_reasons, warnings);
    assert.equal(
      manual.modules.action_items[0].needs_review,
      warnings.length > 0,
    );
    const restored = edit(manual, null);
    const action = restored.modules.action_items[0];
    assert.equal(action.due_date_source, undefined);
    assert.deepEqual(action.due_date_resolution, item.due_date_resolution);
    assert.deepEqual(action.review_reasons, [...warnings, reason]);
    assert.equal(action.needs_review, true);
    const md = formatMinutesMarkdown(
      { title: "Planning", anchor_date: "2026-10-05", participants: [] },
      {
        ...restored,
        minutes_id: "min-1",
        edit_version: 2,
        persisted_at: new Date(),
      },
    );
    assert.ok(md.includes("**Rà soát thời hạn:** Cần xác nhận"));
    assert.ok(
      md.includes(
        status === "date_range"
          ? "Cần xác nhận khoảng ngày"
          : "Chưa xác định thời hạn",
      ),
    );
  });
}

test("an absent resolution distinguishes rejected evidence from no deadline", () => {
  for (const reasons of [[], ["temporal_unresolved"]]) {
    const base = sampleMinutes();
    const item = base.modules.action_items[0];
    Object.assign(item, {
      due_date: null,
      raw_due_expression: null,
      due_date_resolution: null,
      review_reasons: reasons,
      needs_review: !!reasons.length,
    });
    let minutes = base;
    for (const due_date of ["2026-10-15", null]) {
      minutes = applyMinutesEdit(minutes, {
        base_minutes_id: "min-1",
        base_version: 0,
        action_items: [{ id: item.id, due_date }],
      });
    }
    assert.deepEqual(minutes.modules.action_items[0].review_reasons, reasons);
    assert.equal(
      minutes.modules.action_items[0].needs_review,
      !!reasons.length,
    );
  }
});

test("reject invalid creates, forged metadata and ambiguous operations atomically", () => {
  const base = sampleMinutes();
  const saved = structuredClone(base);
  const create = { id: `M-${crypto.randomUUID()}`, op: "create", task: "New" };
  const id = base.modules.action_items[0].id;
  for (const action_items of [
    [{ ...create, task: undefined }],
    [{ ...create, task: " " }],
    [{ ...create, due_date: "2027-02-29" }],
    [{ ...create, source_segment_ids: ["fake"] }],
    [{ ...create, origin: "ai" }],
    [{ ...create, id }],
    [create, create],
    [{ id, op: "delete", task: "x" }],
    [
      { id, op: "delete" },
      { id, task: "x" },
    ],
    [{ id: "missing", op: "delete" }],
    [{ id, op: "bad" }],
  ]) {
    assert.throws(
      () =>
        applyMinutesEdit(
          base,
          parseMinutesEditInput({
            base_minutes_id: "m",
            base_version: 0,
            action_items,
          }),
        ),
      (e) => e.getStatus() === 400,
    );
  }
  assert.deepEqual(base, saved);
});

test("topic indices address the base snapshot and surviving AI evidence is retained", () => {
  const base = sampleMinutes();
  const topics = base.modules.meeting_summary.key_topics;
  topics.push({ ...topics[0], topic: "second" });
  const result = applyMinutesEdit(
    base,
    parseMinutesEditInput({
      base_minutes_id: "m",
      base_version: 0,
      meeting_summary: {
        key_topics: [
          { op: "delete", index: 0 },
          { index: 1, topic: "edited" },
        ],
      },
      action_items: [
        { op: "create", id: `M-${crypto.randomUUID()}`, task: "x" },
      ],
    }),
  );
  assert.deepEqual(result.modules.meeting_summary.key_topics[0], {
    ...topics[1],
    id: "topic-1",
    topic: "edited",
  });
  assert.deepEqual(
    result.modules.action_items[0],
    base.modules.action_items[0],
  );
});
