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
