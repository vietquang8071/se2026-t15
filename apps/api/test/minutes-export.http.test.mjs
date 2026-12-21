import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { test } from "node:test";
import { RetentionCleanupService } from "../dist/audio/retention-cleanup.service.js";
import {
  api,
  db,
  expectError,
  origin,
  pilotCode,
  startApi,
  stopApi,
} from "./http-fixture.mjs";

test("owner exports the same completed minutes before and after physical source cleanup", async (t) => {
  const owners = [];
  let upstreamCalls = 0;
  const upstream = createServer((_request, response) => {
    upstreamCalls++;
    response.writeHead(500).end();
  });
  upstream.listen(0, "127.0.0.1");
  await once(upstream, "listening");
  t.after(async () => {
    await stopApi();
    upstream.closeAllConnections();
    await new Promise((resolve) => upstream.close(resolve));
    await db.meeting.deleteMany({ where: { ownerId: { in: owners } } });
    await db.user.deleteMany({ where: { id: { in: owners } } });
    await db.authThrottle.deleteMany();
    await db.$disconnect();
  });
  await db.authThrottle.deleteMany();
  const upstreamOrigin = `http://127.0.0.1:${upstream.address().port}`;
  await startApi({
    APP_AUDIO_ORIGIN: upstreamOrigin,
    APP_AUDIO_API_KEY: "synthetic-export-audio",
    APP_LLM_ORIGIN: upstreamOrigin,
    APP_LLM_SERVICE_TOKEN: "synthetic-export-llm",
  });

  async function register() {
    const response = await fetch(`${api}/api/auth/register`, {
      method: "POST",
      headers: { Origin: origin, "Content-Type": "application/json" },
      body: JSON.stringify({
        email: `export-${randomUUID()}@example.test`,
        name: "Export fixture",
        password: "synthetic-export-password",
        pilot_code: pilotCode,
      }),
    });
    assert.equal(response.status, 201, await response.clone().text());
    const { id } = await response.json();
    owners.push(id);
    return { id, cookie: response.headers.get("set-cookie").split(";")[0] };
  }

  const owner = await register();
  const other = await register();
  const meeting = await db.meeting.create({
    data: {
      ownerId: owner.id,
      title: "Họp Đường sắt",
      anchorDate: new Date("2026-10-05"),
      participants: ["Ánh", "Minh"],
    },
  });
  const download = (account, id = meeting.id) =>
    fetch(`${api}/api/meetings/${id}/minutes/export`, {
      headers: account ? { Cookie: account.cookie } : {},
    });
  await expectError(await download(owner), 409, "MINUTES_NOT_READY");

  const audioId = randomUUID();
  await db.meetingAudio.create({
    data: {
      meetingId: meeting.id,
      audioId,
      retentionDays: 30,
      expiresAt: new Date("2099-01-01"),
    },
  });
  const revision = await db.transcriptRevision.create({
    data: {
      meetingId: meeting.id,
      sourceAudioId: audioId,
      revisionNumber: 1,
      language: "vi",
      sourceAudioStartSec: 0,
      timeline: "source",
      durationSec: 30,
      speakers: [],
      segments: [{ id: "private-transcript-text" }],
    },
  });
  const job = await db.processingJob.create({
    data: {
      meetingId: meeting.id,
      transcriptRevisionId: revision.id,
      status: "completed",
      pending: null,
      progress: 100,
      audioCompleted: true,
    },
  });
  const payload = JSON.parse(
    readFileSync(
      new URL(
        "../../llm-service/tests/fixtures/responses/full_valid_response.json",
        import.meta.url,
      ),
    ),
  );
  Object.assign(payload, {
    request_id: job.id,
    meeting_id: meeting.id,
    transcript_revision_id: revision.id,
    requested_modules: [
      "meeting_summary",
      "action_items",
      "decision_log",
      "open_issues",
    ],
  });
  payload.modules.follow_up_items = null;
  payload.modules.timeline_events = null;
  const existing = await db.extractionExecution.create({
    data: {
      meetingId: meeting.id,
      processingJobId: job.id,
      transcriptRevisionId: revision.id,
      configKey: "export-fixture",
      contractVersion: "1.0",
      requestedModules: payload.requested_modules,
      outputLanguage: "vi",
      status: "completed",
      completedAt: new Date(),
      response: payload,
    },
  });

  await expectError(await download(), 401, "AUTH_REQUIRED");
  await expectError(await download(other), 404, "MEETING_NOT_FOUND");
  await expectError(
    await download(owner, "missing-meeting"),
    404,
    "MEETING_NOT_FOUND",
  );

  const first = await download(owner);
  assert.equal(first.status, 200, await first.clone().text());
  assert.equal(
    first.headers.get("Content-Type"),
    "text/markdown; charset=utf-8",
  );
  assert.equal(first.headers.get("Cache-Control"), "private, no-store");
  const disposition = first.headers.get("Content-Disposition");
  assert.match(
    disposition,
    /^attachment; filename="bien-ban-Hop-Duong-sat\.md";/,
  );
  assert.equal(
    decodeURIComponent(disposition.split("UTF-8''")[1]),
    "bien-ban-Họp-Đường-sắt.md",
  );
  const markdown = await first.text();
  assert.deepEqual(markdown.match(/^## .+$/gm), [
    "## Tóm tắt cuộc họp",
    "## Công việc",
    "## Quyết định",
    "## Vấn đề còn mở",
  ]);
  for (const expected of [
    meeting.title,
    "Ánh, Minh",
    "ACT-001",
    "DEC-001",
    "ISS-001",
    existing.id,
    revision.id,
  ]) {
    assert.ok(markdown.includes(expected), expected);
  }
  assert.doesNotMatch(markdown, /private-transcript-text|\/api\/meetings\//);

  await db.meetingAudio.update({
    where: { meetingId: meeting.id },
    data: { expiresAt: new Date(0) },
  });
  await new RetentionCleanupService({ client: db }).runOnce();
  assert.equal(
    await db.transcriptRevision.count({ where: { meetingId: meeting.id } }),
    0,
  );
  const expired = await download(owner);
  assert.equal(expired.status, 200);
  assert.equal(await expired.text(), markdown);
  assert.deepEqual(
    await db.extractionExecution.findUniqueOrThrow({
      where: { id: existing.id },
    }),
    existing,
  );
  assert.equal(upstreamCalls, 0);
});
