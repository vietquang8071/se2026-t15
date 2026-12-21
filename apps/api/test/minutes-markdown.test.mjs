import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  formatMinutesMarkdown,
  markdownDisposition,
} from "../dist/meetings/minutes-markdown.js";

const meeting = {
  title: "Họp Đường sắt",
  anchor_date: "2026-10-05",
  participants: ["Ánh", "Minh"],
};

function minutes(name) {
  return {
    ...JSON.parse(
      readFileSync(
        new URL(
          `../../llm-service/tests/fixtures/responses/${name}_response.json`,
          import.meta.url,
        ),
      ),
    ),
    minutes_id: "minutes-01",
    persisted_at: new Date("2026-10-05T03:00:00.000Z"),
  };
}

test("formats four persisted modules in contract order with historical provenance", () => {
  const saved = minutes("full_valid");
  saved.modules.decision_log[0].alternatives_considered = "Dùng phiên bản khác";
  saved.modules.action_items[0].context = "Chuẩn bị bản tiếng Việt";
  const output = formatMinutesMarkdown(meeting, saved);
  assert.equal(formatMinutesMarkdown(meeting, saved), output);
  assert.deepEqual(output.match(/^## .+$/gm), [
    "## Tóm tắt cuộc họp",
    "## Công việc",
    "## Quyết định",
    "## Vấn đề còn mở",
  ]);
  for (const expected of [
    "**Tiêu đề:** Họp Đường sắt",
    "**Ngày họp:** 2026-10-05",
    "**Người tham gia:** Ánh, Minh",
    "**Mã biên bản:** minutes-01",
    "**Thời điểm lưu:** 2026-10-05T03:00:00.000Z",
    "**Phiên bản bản chép lời:** transcript-r3",
    "seg-007",
    "00:14:12.000",
    "Kế hoạch demo và deploy",
    "Cần xác nhận khoảng ngày",
    "Chuẩn bị bản tiếng Việt",
    "### ACT-001",
    "**Hạn:** 2026-10-09",
    "thứ Sáu này",
    "### DEC-001",
    "Dùng phiên bản khác",
    "Có timestamp",
    "### ISS-001",
    "**Người nêu:** Alex",
  ]) {
    assert.ok(output.includes(expected), expected);
  }
  assert.doesNotMatch(output, /FLW-001|EVT-001/);
});

test("distinguishes two-module minutes, empty requested lists, and unresolved dates", () => {
  const saved = minutes("summary_actions");
  const action = saved.modules.action_items[0];
  const output = formatMinutesMarkdown(meeting, saved);
  assert.doesNotMatch(output, /^## (Quyết định|Vấn đề còn mở)$/m);
  assert.match(output, /Gửi bản ghi chú/);
  action.owner = null;
  action.due_date = null;
  action.raw_due_expression = "tuần kế tiếp";
  action.due_date_resolution = {
    status: "date_range",
    resolved_date: null,
    start_date: "2026-10-12",
    end_date: "2026-10-18",
    needs_review: true,
    source_segment_ids: ["seg-a1"],
  };
  assert.match(
    formatMinutesMarkdown(meeting, saved),
    /\*\*Hạn:\*\* 2026-10-12 – 2026-10-18/,
  );
  action.due_date_resolution = {
    ...action.due_date_resolution,
    status: "unresolved",
    start_date: null,
    end_date: null,
  };
  const unresolved = formatMinutesMarkdown(meeting, saved);
  assert.match(unresolved, /\*\*Phụ trách:\*\* Chưa xác định/);
  assert.match(unresolved, /\*\*Hạn:\*\* Chưa xác định/);
  assert.match(unresolved, /tuần kế tiếp/);
  assert.doesNotMatch(unresolved, /\*\*Ngữ cảnh:|2026-10-12|2026-10-18/);
  const empty = formatMinutesMarkdown(meeting, minutes("empty_results"));
  assert.equal(empty.match(/Không có mục nào\./g)?.length, 3);
});

test("escapes multiline Markdown and raw HTML, including autolinks and literal entities", () => {
  const saved = minutes("summary_actions");
  saved.modules.meeting_summary.overview = [
    "Xin chào <b>Hà Nội</b> &lt;code&gt;",
    "# Đề mục giả",
    "- danh sách giả",
    "![ảnh](https://example.test/x) [vào](javascript:alert)",
    "www.example.test mail@example.test example.net https://example.test/``path",
    "`code` **text** | bảng",
    "  giữ thụt dòng",
  ].join("\r\n");
  const output = formatMinutesMarkdown(meeting, saved);
  assert.ok(
    output.includes(
      "Xin chào &lt;b&gt;Hà Nội&lt;/b&gt; &amp;lt;code&amp;gt;  \n  \\# Đề mục giả  \n  \\- danh sách giả",
    ),
  );
  assert.ok(output.includes("` ![ảnh](https://example.test/x) `"));
  assert.ok(output.includes("` [vào](javascript:alert) `"));
  assert.ok(
    output.includes(
      "` www.example.test ` ` mail@example.test ` ` example.net `",
    ),
  );
  assert.ok(output.includes("``` https://example.test/``path ```"));
  assert.ok(output.includes("\\`code\\` \\*\\*text\\*\\* \\| bảng"));
  assert.ok(output.includes("&#32;&#32;giữ thụt dòng"));
  assert.doesNotMatch(output, /<\/?b>/);
});

test("preserves long plain tokens and interior whitespace as literal text", () => {
  const saved = minutes("summary_actions");
  const overview = `${"a".repeat(300_000)}${" ".repeat(20_000)}tiếng Việt`;
  saved.modules.meeting_summary.overview = overview;
  assert.ok(formatMinutesMarkdown(meeting, saved).includes(overview));
});

test("constructs safe Unicode and ASCII attachment names", () => {
  const disposition = markdownDisposition('Họp Đường sắt"\r\n../Báo cáo');
  assert.equal(
    disposition.split("; ")[1],
    'filename="bien-ban-Hop-Duong-sat-Bao-cao.md"',
  );
  assert.equal(
    decodeURIComponent(disposition.split("UTF-8''")[1]),
    "bien-ban-Họp-Đường-sắt-Báo-cáo.md",
  );
  assert.doesNotMatch(disposition, /[\r\n\\/]/);
  assert.equal(
    markdownDisposition("./"),
    "attachment; filename=\"bien-ban.md\"; filename*=UTF-8''bien-ban.md",
  );
});
