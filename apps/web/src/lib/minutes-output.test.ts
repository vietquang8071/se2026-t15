import assert from "node:assert/strict";
import { test } from "node:test";
import { meetingApi, type Minutes } from "./meeting-api.ts";
import { markdownFilename, summaryText } from "./minutes-output.ts";

const summary = {
  title: "Họp",
  date: "2026-10-05",
  duration_minutes: 1,
  participants: [],
  overview: "Đã thống nhất nội dung.\nGiữ nguyên dòng thứ hai.",
  key_topics: [
    {
      topic: "Đường sắt",
      brief_discussion: "Trao đổi kế hoạch.",
      source_segment_ids: [],
      needs_review: false,
      review_reasons: [],
    },
  ],
  source_segment_ids: [],
  needs_review: false,
  review_reasons: [],
};
const minutes: Pick<Minutes, "modules" | "requested_modules"> = {
  modules: {
    meeting_summary: summary,
    action_items: [],
    decision_log: null,
    open_issues: null,
    follow_up_items: null,
    timeline_events: null,
  },
  requested_modules: ["meeting_summary", "action_items"],
};

test("copies only the persisted Vietnamese overview and topics with line breaks intact", () => {
  assert.equal(
    summaryText(minutes),
    [
      "Tóm tắt cuộc họp",
      summary.overview,
      "Chủ đề chính",
      "Chủ đề: Đường sắt\nThảo luận: Trao đổi kế hoạch.",
    ].join("\n\n"),
  );
  assert.equal(
    summaryText({ ...minutes, requested_modules: ["action_items"] }),
    null,
  );
  assert.equal(
    summaryText({
      ...minutes,
      modules: { ...minutes.modules, meeting_summary: null },
    }),
    null,
  );
});

test("uses an encoded Unicode attachment name and falls back to safe Markdown names", () => {
  assert.equal(
    markdownFilename(
      "attachment; filename=\"bien-ban.md\"; filename*=UTF-8''bien-ban-%C4%90%C6%B0%E1%BB%9Dng-s%E1%BA%AFt.md",
    ),
    "bien-ban-Đường-sắt.md",
  );
  assert.equal(
    markdownFilename(
      "attachment; filename=\"bien-ban-Hop.md\"; filename*=UTF-8''%broken",
    ),
    "bien-ban-Hop.md",
  );
  assert.equal(
    markdownFilename(
      "attachment; filename=\"../bad.md\"; filename*=UTF-8''..%2Fbad.md",
    ),
    "bien-ban.md",
  );
  assert.equal(markdownFilename(null), "bien-ban.md");
});

test("requests Markdown through the shared authenticated App client", async (context) => {
  const fetch = context.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response("Biên bản", {
        headers: { "Content-Type": "text/markdown; charset=utf-8" },
      }),
  );
  const controller = new AbortController();
  const response = await meetingApi("meeting id").exportMinutes(
    controller.signal,
  );
  assert.equal(await response.text(), "Biên bản");
  assert.equal(
    fetch.mock.calls[0].arguments[0],
    "/api/meetings/meeting%20id/minutes/export",
  );
  const init = fetch.mock.calls[0].arguments[1];
  assert.ok(init);
  assert.equal(init.credentials, "same-origin");
  assert.equal(init.cache, "no-store");
  assert.equal(init.redirect, "error");
});
