import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { RetentionCleanupService } from "../dist/audio/retention-cleanup.service.js";
import { MeetingAudioService } from "../dist/audio/meeting-audio.service.js";
import {
  ExtractionExecutionService,
  retryTime,
} from "../dist/extraction/extraction-execution.service.js";
import { ExtractionHandoffService } from "../dist/extraction/extraction-handoff.service.js";
import { ExtractionWorker } from "../dist/extraction/extraction-worker.js";
import { LlmClient, LlmFailure } from "../dist/extraction/llm-client.js";
import { validateExtractionResponse } from "../dist/extraction/llm-response.js";
import { MeetingsService } from "../dist/meetings/meetings.service.js";
import {
  api,
  db,
  expectError,
  origin,
  pilotCode,
  startApi,
  stopApi,
} from "./http-fixture.mjs";

const fixture = (kind, name) =>
  JSON.parse(
    readFileSync(
      new URL(
        `../../llm-service/tests/fixtures/${kind}/${name}.json`,
        import.meta.url,
      ),
    ),
  );
const sample = fixture("requests", "summary_actions_request");
const four = {
  output_language: "vi",
  requested_modules: [
    "meeting_summary",
    "action_items",
    "decision_log",
    "open_issues",
  ],
};
const speakers = [
  ...new Set(
    sample.transcript.segments.map(
      (segment) => segment.speaker_id ?? "unknown",
    ),
  ),
].map((id) => ({ id, name: id }));
const segments = sample.transcript.segments.map(
  ({ speaker_id, ...segment }) => ({
    ...segment,
    speaker: speaker_id ?? "unknown",
  }),
);

function responseFor(request) {
  const result = fixture("responses", "summary_actions_response");
  const summary = result.modules.meeting_summary;
  Object.assign(summary, {
    title: request.meeting.title,
    date: request.meeting.anchor_date,
    participants: request.meeting.participants.map((p) => p.display_name),
  });
  if (request.extraction.requested_modules.includes("decision_log")) {
    const { source_timestamp, source_segment_ids } =
      result.modules.action_items[0];
    result.modules.decision_log = [
      {
        id: "DEC-001",
        decision: "Chốt bản nháp.",
        rationale: null,
        alternatives_considered: null,
        source_timestamp,
        source_segment_ids,
        needs_review: false,
        review_reasons: [],
      },
    ];
    result.modules.open_issues = [];
  }
  return {
    ...result,
    request_id: request.request_id,
    meeting_id: request.meeting.id,
    transcript_revision_id: request.transcript.revision_id,
    requested_modules: request.extraction.requested_modules,
  };
}

async function until(fn) {
  for (let index = 0; index < 120; index++) {
    const result = await fn();
    if (result) return result;
    await delay(30);
  }
  assert.fail("Expected persisted extraction state");
}

test(
  "durable App extraction works through HTTP and across worker restarts",
  { timeout: 25000 },
  async (t) => {
    const accounts = [];
    const assets = new Map();
    const requests = [];
    let dispatches = 0;
    let respond = (_request, res, result) => res.end(JSON.stringify(result));
    const server = createServer(async (req, res) => {
      res.setHeader("Content-Type", "application/json");
      if (req.url === "/v1/extractions") {
        try {
          assert.equal(req.headers.authorization, "Bearer synthetic-llm-token");
          const parts = [];
          for await (const part of req) parts.push(part);
          const request = JSON.parse(Buffer.concat(parts));
          requests.push(request);
          return respond(request, res, responseFor(request));
        } catch {
          res.writeHead(500).end("{}");
          return;
        }
      }
      const [, asset, endpoint] =
        /^\/api\/audio\/(?:jobs\/)?([^/]+)(?:\/(.+))?$/.exec(req.url) ?? [];
      if (req.method === "POST") dispatches++;
      const item = assets.get(asset);
      if (!item) return res.writeHead(404).end("{}");
      if (endpoint === "transcript") {
        return res.end(
          JSON.stringify(
            item.invalid
              ? {}
              : {
                  schema_version: 2,
                  audio_id: asset,
                  timeline: "source",
                  language: "vi",
                  duration_sec: sample.meeting.duration_seconds,
                  source_audio_start_sec: 0,
                  warnings: [],
                  segments: item.empty ? [] : segments,
                  speakers: item.empty ? [] : speakers,
                },
          ),
        );
      }
      return res.end(
        JSON.stringify({
          status: "completed",
          job_id: item.jobId,
          audio_id: item.audioId,
          error: null,
          attempts: 1,
          progress: 100,
          process_preconditions: true,
        }),
      );
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    const serviceOrigin = `http://127.0.0.1:${server.address().port}`;
    const baseEnv = {
      APP_AUDIO_ORIGIN: serviceOrigin,
      APP_AUDIO_API_KEY: "synthetic-audio-key",
    };
    const activeEnv = {
      ...baseEnv,
      APP_LLM_ORIGIN: serviceOrigin,
      APP_LLM_SERVICE_TOKEN: "synthetic-llm-token",
      APP_LLM_TIMEOUT_MS: "2000",
    };
    t.after(async () => {
      await stopApi();
      server.closeAllConnections();
      await new Promise((resolve) => server.close(resolve));
      await db.meeting.deleteMany({ where: { ownerId: { in: accounts } } });
      await db.user.deleteMany({ where: { id: { in: accounts } } });
      await db.authThrottle.deleteMany();
      await db.$disconnect();
    });

    await startApi(activeEnv);
    async function register() {
      const response = await fetch(`${api}/api/auth/register`, {
        method: "POST",
        headers: { Origin: origin, "Content-Type": "application/json" },
        body: JSON.stringify({
          email: `app08-${randomUUID()}@example.test`,
          name: "App 08",
          password: "synthetic-password",
          pilot_code: pilotCode,
        }),
      });
      assert.equal(response.status, 201);
      const { id } = await response.json();
      accounts.push(id);
      return { id, cookie: response.headers.get("set-cookie").split(";")[0] };
    }
    const owner = await register();
    const outsider = await register();
    async function meeting(options = {}) {
      const audioId = randomUUID();
      const jobId = randomUUID();
      const item = { audioId, jobId, ...options };
      assets.set(audioId, item);
      assets.set(jobId, item);
      const { id, processingJob } = await db.meeting.create({
        data: {
          ownerId: owner.id,
          title: sample.meeting.title,
          anchorDate: new Date(sample.meeting.anchor_date),
          participants: ["Alex"],
          audio: {
            create: {
              audioId,
              retentionDays: 30,
              expiresAt: new Date(Date.now() + 600_000),
            },
          },
          processingJob: { create: { upstreamId: jobId, pending: null } },
        },
        include: { processingJob: true },
      });
      return {
        id,
        requestId: processingJob.id,
        audioId,
        request: (path, method = "GET", cookie = owner.cookie, body) =>
          fetch(`${api}/api/meetings/${id}/${path}`, {
            method,
            headers: {
              Cookie: cookie,
              Origin: origin,
              "Content-Type": "application/json",
            },
            ...(body ? { body: JSON.stringify(body) } : {}),
          }),
        execution: () =>
          db.extractionExecution.findFirst({
            where: { processingJobId: processingJob.id },
            orderBy: [{ createdAt: "desc" }, { id: "desc" }],
          }),
        expire: () =>
          db.meetingAudio.update({
            where: { meetingId: id },
            data: { expiresAt: new Date(0) },
          }),
      };
    }
    const restart = async (environment) => {
      await stopApi();
      await startApi(environment);
    };

    await t.test(
      "auto-dispatch, ownership, stable pin, and post-expiry reading",
      async () => {
        const job = await meeting();
        await expectError(
          await job.request("minutes"),
          409,
          "MINUTES_NOT_READY",
        );
        await expectError(
          await job.request("minutes", "GET", outsider.cookie),
          404,
          "MEETING_NOT_FOUND",
        );
        const called = Promise.withResolvers();
        const release = Promise.withResolvers();
        respond = async (_request, res, result) => {
          called.resolve();
          await release.promise;
          if (!res.destroyed) res.end(JSON.stringify(result));
        };
        for (const poll of await Promise.all([
          job.request("processing"),
          job.request("processing", "POST"),
          job.request("processing", "POST"),
        ])) {
          assert.ok([200, 202].includes(poll.status));
        }
        await called.promise;
        const snapshot = await job.execution();
        const revision = snapshot.transcriptRevisionId;
        assert.equal(snapshot.attempts, 1);
        const edit = await job.request(
          "transcript/revisions",
          "POST",
          owner.cookie,
          {
            base_revision_id: revision,
            segment_edits: [
              { segment_id: segments[0].id, text: "Edited after pin" },
            ],
          },
        );
        assert.equal(edit.status, 201);
        await expectError(
          await job.request("minutes"),
          409,
          "MINUTES_NOT_READY",
        );
        release.resolve();
        // No status polling is needed once the durable handoff is present.
        const done = await until(async () => {
          const result = await job.execution();
          return result?.status === "completed" && result;
        });
        assert.equal(
          requests.filter((r) => r.request_id === job.requestId).length,
          1,
        );
        assert.equal(requests.at(-1).transcript.revision_id, revision);
        assert.equal(
          requests.at(-1).transcript.segments[0].text,
          segments[0].text,
        );
        const state = await (await job.request("processing")).json();
        assert.deepEqual(state, {
          job_id: job.requestId,
          status: "completed",
          stage: "extraction",
          progress: 100,
          error: null,
        });
        await job.expire();
        const minutes = await job.request("minutes");
        assert.equal(minutes.status, 200);
        const result = await minutes.json();
        assert.equal(result.minutes_id, done.id);
        assert.equal(result.transcript_revision_id, revision);
        assert.deepEqual(result.modules, done.response.modules);
        await expectError(
          await job.request("transcript"),
          410,
          "AUDIO_EXPIRED",
        );
        await expectError(
          await job.request("minutes", "GET", outsider.cookie),
          404,
          "MEETING_NOT_FOUND",
        );
      },
    );

    await t.test(
      "no speech and terminal handoff never dispatch LLM",
      async () => {
        const count = requests.length;
        const empty = await meeting({ empty: true });
        const malformed = await meeting({ invalid: true });
        assert.equal(
          (await (await empty.request("processing")).json()).error.code,
          "NO_SPEECH",
        );
        await expectError(
          await malformed.request("processing"),
          502,
          "INVALID_AUDIO_TRANSCRIPT",
        );
        assert.equal(
          (await (await malformed.request("processing")).json()).error.code,
          "INVALID_AUDIO_TRANSCRIPT",
        );
        assert.equal(await empty.execution(), null);
        assert.equal(await malformed.execution(), null);
        assert.equal(requests.length, count);
      },
    );

    await t.test(
      "retry schedules cooldown, survives restart and reuses pinned request and configuration",
      async () => {
        const job = await meeting();
        respond = (_request, res) =>
          res.writeHead(503, { "Retry-After": "50" }).end(
            JSON.stringify({
              statusCode: 503,
              code: "PROVIDER_RATE_LIMIT",
              message: "private provider detail",
              request_id: job.requestId,
              retryable: true,
              retry_after_seconds: 30,
              errors: [],
            }),
          );
        await job.request("processing");
        const waiting = await until(async () => {
          const result = await job.execution();
          return result?.status === "waiting" && result;
        });
        assert.ok(+waiting.eligibleAt - Date.now() > 45_000);
        const scheduled = await (await job.request("processing")).json();
        assert.equal(scheduled.stage, "extraction");
        assert.equal(scheduled.error.code, "EXTRACTION_RETRY_SCHEDULED");
        await expectError(
          await job.request("processing/retry", "POST"),
          409,
          "RETRY_NOT_ALLOWED",
        );
        await restart(activeEnv);
        assert.equal(
          requests.filter((r) => r.request_id === job.requestId).length,
          1,
        );
        respond = (_request, res, result) => res.end(JSON.stringify(result));
        await db.extractionExecution.update({
          where: { id: waiting.id },
          data: { eligibleAt: new Date(0) },
        });
        await until(
          async () => (await job.execution())?.status === "completed",
        );
        const sent = requests.filter((r) => r.request_id === job.requestId);
        assert.equal(sent.length, 2);
        assert.deepEqual(sent[0], sent[1]);
        assert.equal((await job.execution()).attempts, 2);
      },
    );

    await t.test(
      "re-extracts edited transcript revision with mapped speaker names and preserves ownership/expiry",
      async () => {
        const job = await meeting();
        respond = (_request, res, result) => res.end(JSON.stringify(result));
        await job.request("processing");
        const first = await until(async () => {
          const result = await job.execution();
          return result?.status === "completed" && result;
        });
        const firstRevId = first.transcriptRevisionId;

        const editRes = await job.request(
          "transcript/revisions",
          "POST",
          owner.cookie,
          {
            base_revision_id: firstRevId,
            speaker_renames: [{ speaker_id: speakers[0].id, name: "Minh Anh" }],
            segment_edits: [
              {
                segment_id: segments[0].id,
                text: `${segments[0].text} (đã chốt với Minh Anh)`,
              },
            ],
          },
        );
        assert.equal(editRes.status, 201);
        const rev2 = await editRes.json();

        await expectError(
          await job.request("minutes/re-extract", "POST", outsider.cookie),
          404,
          "MEETING_NOT_FOUND",
        );

        const trigger = await job.request(
          "minutes/re-extract",
          "POST",
          owner.cookie,
          { revision_id: rev2.revision_id },
        );
        assert.equal(trigger.status, 202);
        const started = await trigger.json();
        assert.equal(started.stage, "extraction");
        assert.equal(started.status, "running");

        const second = await until(async () => {
          const result = await job.execution();
          return (
            result?.transcriptRevisionId === rev2.revision_id &&
            result?.status === "completed" &&
            result
          );
        });
        assert.notEqual(second.id, first.id);
        assert.ok(second.requestId && second.requestId !== job.requestId);

        const sentToLlm = requests.find(
          (r) => r.transcript.revision_id === rev2.revision_id,
        );
        assert.ok(sentToLlm, "Expected LLM request for revision 2");
        assert.equal(sentToLlm.request_id, second.requestId);
        assert.ok(
          sentToLlm.meeting.participants.some(
            (p) =>
              p.display_name === "Minh Anh" &&
              p.speaker_ids.includes(speakers[0].id),
          ),
        );
        assert.equal(
          sentToLlm.transcript.segments[0].text,
          `${segments[0].text} (đã chốt với Minh Anh)`,
        );

        const updatedMinutes = await (await job.request("minutes")).json();
        assert.equal(updatedMinutes.minutes_id, second.id);
        assert.equal(updatedMinutes.transcript_revision_id, rev2.revision_id);

        await job.expire();
        await expectError(
          await job.request("minutes/re-extract", "POST", owner.cookie),
          410,
          "AUDIO_EXPIRED",
        );
      },
    );

    await t.test(
      "pause_before_extraction stops for transcript review before first LLM call",
      async () => {
        const audioId = randomUUID();
        const jobId = randomUUID();
        assets.set(audioId, { audioId, jobId });
        assets.set(jobId, { audioId, jobId });
        const created = await db.meeting.create({
          data: {
            ownerId: owner.id,
            title: sample.meeting.title,
            anchorDate: new Date(sample.meeting.anchor_date),
            participants: [],
            audio: {
              create: {
                audioId,
                retentionDays: 30,
                expiresAt: new Date(Date.now() + 600_000),
              },
            },
          },
        });
        const req = (path, method = "GET", body) =>
          fetch(`${api}/api/meetings/${created.id}/${path}`, {
            method,
            headers: {
              Cookie: owner.cookie,
              Origin: origin,
              "Content-Type": "application/json",
            },
            ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
          });

        await expectError(
          await req("processing", "POST", { pause_before_extraction: "yes" }),
          400,
          "VALIDATION_ERROR",
        );

        const started = await req("processing", "POST", {
          pause_before_extraction: true,
        });
        assert.equal(started.status, 202);
        const paused = await started.json();
        assert.equal(paused.status, "awaiting_review");
        assert.equal(paused.stage, "transcription");
        assert.equal(paused.progress, 60);

        const beforeCount = requests.length;
        await delay(120);
        assert.equal(requests.length, beforeCount);
        await expectError(await req("minutes"), 409, "MINUTES_NOT_READY");

        const transcript = await (await req("transcript")).json();
        const editedRes = await req("transcript/revisions", "POST", {
          base_revision_id: transcript.revision_id,
          speaker_renames: [{ speaker_id: "speaker_1", name: "Sơn" }],
        });
        assert.equal(editedRes.status, 201);
        const rev2 = await editedRes.json();

        const trigger = await req("minutes/re-extract", "POST", {
          revision_id: rev2.revision_id,
        });
        assert.equal(trigger.status, 202);
        await until(async () => {
          const row = await db.extractionExecution.findFirst({
            where: {
              meetingId: created.id,
              transcriptRevisionId: rev2.revision_id,
              status: "completed",
            },
          });
          return row;
        });
        assert.equal(requests.length, beforeCount + 1);
        const sent = requests.at(-1);
        assert.equal(sent.transcript.revision_id, rev2.revision_id);
        assert.deepEqual(sent.meeting.participants, [
          {
            id: "participant-1",
            display_name: "Sơn",
            speaker_ids: ["speaker_1"],
          },
        ]);

        // Re-extracting an older revision is rejected to keep ProcessingJob and GET /minutes consistent.
        await expectError(
          await req("minutes/re-extract", "POST", {
            revision_id: transcript.revision_id,
          }),
          409,
          "REVISION_CONFLICT",
        );

        const minutes = await (await req("minutes")).json();
        assert.equal(minutes.transcript_revision_id, rev2.revision_id);
        assert.equal(minutes.edit_version, 0);

        // Edit and persist minutes fields, then verify optimistic locking, GET, Markdown export, search, validation, and isolation.
        const actionId = minutes.modules.action_items[0].id;
        await expectError(
          await req("minutes", "PATCH", {
            action_items: [{ id: actionId, owner: "Thiếu version" }],
          }),
          400,
          "VALIDATION_ERROR",
        );
        await expectError(
          await req("minutes", "PATCH", {
            base_minutes_id: minutes.minutes_id,
            base_version: minutes.edit_version,
            action_items: [{ id: actionId, due_date: "2026-02-30" }],
          }),
          400,
          "VALIDATION_ERROR",
        );
        await expectError(
          await fetch(`${api}/api/meetings/${created.id}/minutes`, {
            method: "PATCH",
            headers: {
              Cookie: outsider.cookie,
              Origin: origin,
              "Content-Type": "application/json",
            },
            body: JSON.stringify({
              base_minutes_id: minutes.minutes_id,
              base_version: minutes.edit_version,
              meeting_summary: { overview: "Không được phép" },
            }),
          }),
          404,
          "MEETING_NOT_FOUND",
        );

        const patchedRes = await req("minutes", "PATCH", {
          base_minutes_id: minutes.minutes_id,
          base_version: minutes.edit_version,
          meeting_summary: {
            overview: "Tóm tắt đã được biên tập lại cho buổi họp nhóm.",
          },
          action_items: [
            {
              id: actionId,
              task: "Hoàn thiện slide báo cáo quý",
              owner: "Sơn Nguyễn",
              due_date: "2026-10-15",
              priority: "High",
              context: "Đã chốt mốc thời gian mới",
            },
          ],
          decision_log: [
            {
              id: "DEC-001",
              decision: "Chốt mốc báo cáo vào sáng thứ Năm",
              rationale: "Đủ thời gian tổng hợp dữ liệu",
            },
          ],
        });
        assert.equal(patchedRes.status, 200);
        const patched = await patchedRes.json();
        assert.equal(patched.edit_version, 1);
        assert.equal(
          patched.modules.meeting_summary.overview,
          "Tóm tắt đã được biên tập lại cho buổi họp nhóm.",
        );
        assert.equal(patched.modules.action_items[0].owner, "Sơn Nguyễn");
        assert.equal(patched.modules.action_items[0].due_date, "2026-10-15");
        assert.equal(patched.modules.action_items[0].due_date_source, "manual");
        assert.equal(patched.modules.action_items[0].priority, "High");
        assert.equal(
          patched.modules.decision_log[0].decision,
          "Chốt mốc báo cáo vào sáng thứ Năm",
        );
        assert.deepEqual(
          patched.modules.action_items[0].source_segment_ids,
          minutes.modules.action_items[0].source_segment_ids,
        );

        // Stale base_version or stale base_minutes_id must return 409 MINUTES_CONFLICT.
        await expectError(
          await req("minutes", "PATCH", {
            base_minutes_id: minutes.minutes_id,
            base_version: 0,
            meeting_summary: { overview: "Bản nháp cũ" },
          }),
          409,
          "MINUTES_CONFLICT",
        );
        await expectError(
          await req("minutes", "PATCH", {
            base_minutes_id: "stale-minutes-id",
            base_version: patched.edit_version,
            meeting_summary: { overview: "Biên bản phiên bản cũ" },
          }),
          409,
          "MINUTES_CONFLICT",
        );

        const reloaded = await (await req("minutes")).json();
        assert.equal(reloaded.edit_version, 1);
        assert.equal(reloaded.modules.action_items[0].owner, "Sơn Nguyễn");
        const exported = await (await req("minutes/export")).text();
        assert.ok(exported.includes("Sơn Nguyễn"));
        assert.ok(exported.includes("Hạn (đã chỉnh sửa)"));
        assert.ok(exported.includes("Chốt mốc báo cáo vào sáng thứ Năm"));

        const searched = await fetch(
          `${api}/api/meetings?q=${encodeURIComponent("bien tap lai")}`,
          { headers: { Cookie: owner.cookie } },
        );
        assert.equal(searched.status, 200);
        const searchBody = await searched.json();
        assert.ok(
          searchBody.items.some((item) => item.id === created.id),
          "Edited minutes should be indexed by Vietnamese search",
        );
      },
    );

    await restart(baseEnv);
    const prisma = { client: db };
    const meetings = new MeetingsService(prisma);
    const handoff = new ExtractionHandoffService(
      prisma,
      new MeetingAudioService(meetings, prisma),
    );
    const config = {
      origin: serviceOrigin,
      token: "synthetic-llm-token",
      timeoutMs: 2000,
    };
    const executions = new ExtractionExecutionService(prisma, meetings, config);
    const worker = new ExtractionWorker(
      config,
      executions,
      handoff,
      new LlmClient(config),
      prisma,
    );

    await t.test(
      "four-module fixture, expiry and cleanup during dispatch, terminal validation failures",
      async () => {
        const grouped = await meeting();
        await grouped.request("processing");
        await executions.enqueue(four);
        // A later worker's default mask must never replace the stored configuration.
        await worker.runOnce();
        const groupedMinutes = await grouped.request("minutes");
        assert.equal(groupedMinutes.status, 200);
        assert.deepEqual(
          (await groupedMinutes.json()).requested_modules,
          four.requested_modules,
        );

        const expired = await meeting();
        await expired.request("processing");
        await executions.enqueue();
        await expired.expire();
        const count = requests.length;
        await worker.runOnce();
        assert.equal(requests.length, count);
        assert.equal(
          (await expired.execution()).errorCode,
          "EXTRACTION_SOURCE_EXPIRED",
        );

        const queued = await meeting();
        await queued.request("processing");
        await executions.enqueue();
        const discovered = Promise.withResolvers();
        const resume = Promise.withResolvers();
        const pausedClaim = new ExtractionExecutionService(
          {
            client: {
              extractionExecution: {
                findMany: async (args) => {
                  const rows = await db.extractionExecution.findMany(args);
                  discovered.resolve(rows);
                  await resume.promise;
                  return rows;
                },
              },
              $transaction: db.$transaction.bind(db),
            },
          },
          meetings,
          config,
        );
        const claiming = pausedClaim.claim();
        try {
          assert.ok(
            (await discovered.promise).some(
              ({ meetingId }) => meetingId === queued.id,
            ),
          );
          await queued.expire();
          await new RetentionCleanupService(prisma).runOnce();
        } finally {
          resume.resolve();
        }
        assert.equal(await claiming, null);
        assert.equal((await queued.execution()).attempts, 0);
        assert.equal(
          (await queued.execution()).errorCode,
          "EXTRACTION_SOURCE_EXPIRED",
        );

        const inflight = await meeting();
        await inflight.request("processing");
        const entered = Promise.withResolvers();
        const release = Promise.withResolvers();
        respond = async (_request, res, result) => {
          entered.resolve();
          await release.promise;
          res.end(JSON.stringify(result));
        };
        const work = worker.runOnce();
        await entered.promise;
        try {
          await inflight.expire();
          const cleanup = new RetentionCleanupService(prisma);
          await cleanup.runOnce();
          assert.equal(
            await db.transcriptRevision.count({
              where: { meetingId: inflight.id },
            }),
            0,
          );
          assert.equal((await inflight.execution()).status, "failed");
        } finally {
          release.resolve();
          await work;
        }
        assert.equal(
          await db.transcriptRevision.count({
            where: { meetingId: inflight.id },
          }),
          0,
        );
        assert.equal((await inflight.execution()).response, null);
        assert.equal(
          (await inflight.execution()).errorCode,
          "EXTRACTION_SOURCE_EXPIRED",
        );
        await expectError(
          await inflight.request("minutes"),
          409,
          "MINUTES_NOT_READY",
        );

        const invalid = await meeting();
        await invalid.request("processing");
        respond = (_request, res, result) =>
          res.end(
            JSON.stringify({ ...result, transcript_revision_id: "another" }),
          );
        await worker.runOnce();
        const failed = await invalid.execution();
        assert.equal(failed.status, "failed");
        assert.equal(failed.errorCode, "LLM_INVALID_RESPONSE");
        assert.equal(failed.response, null);
        await worker.runOnce();
        assert.equal(
          requests.filter((r) => r.request_id === invalid.requestId).length,
          1,
        );
        assert.equal((await invalid.request("transcript")).status, 200);
        const state = await (await invalid.request("processing")).json();
        assert.equal(state.stage, "extraction");
        assert.equal(state.status, "failed");
        await expectError(
          await invalid.request("processing/retry", "POST"),
          409,
          "RETRY_NOT_ALLOWED",
        );
      },
    );

    await t.test(
      "durable dedupe and fencing protect both commit orders after abandoned work",
      async () => {
        for (const staleFirst of [true, false]) {
          const job = await meeting();
          await job.request("processing");
          await Promise.all([executions.enqueue(), executions.enqueue()]);
          assert.equal(
            await db.extractionExecution.count({
              where: { meetingId: job.id },
            }),
            1,
          );
          const contenders = await Promise.all([
            executions.claim(),
            executions.claim(),
          ]);
          const old = contenders.find(Boolean);
          assert.equal(contenders.filter(Boolean).length, 1);
          const input = await handoff.getPreparedRequest(owner.id, job.id);
          const result = validateExtractionResponse(input, responseFor(input));
          // The prior owner is suspended at the point where it would receive its HTTP result.
          await db.extractionExecution.update({
            where: { id: old.id },
            data: { leaseUntil: new Date(0) },
          });
          const current = await executions.claim();
          assert.equal(current.attempts, 2);
          if (staleFirst)
            assert.equal(await executions.complete(old, result), false);
          const writes = await Promise.all([
            executions.complete(current, result),
            executions.complete(current, result),
          ]);
          assert.deepEqual(writes.sort(), [false, true]);
          if (!staleFirst)
            assert.equal(
              await executions.fail(old, new LlmFailure("LLM_TIMEOUT", true)),
              false,
            );
          assert.equal((await job.execution()).status, "completed");
          assert.equal((await job.execution()).id, old.id);
          assert.deepEqual((await job.execution()).response, result);
        }
      },
    );

    await t.test(
      "ambiguous HTTP timeout retries the same request with only one committed result",
      async () => {
        const job = await meeting();
        await job.request("processing");
        const short = { ...config, timeoutMs: 100 };
        const retryWorker = new ExtractionWorker(
          short,
          new ExtractionExecutionService(prisma, meetings, short),
          handoff,
          new LlmClient(short),
          prisma,
        );
        const received = Promise.withResolvers();
        respond = (_request, res) => {
          res.writeHead(200);
          res.write("{");
          received.resolve();
        };
        const timed = retryWorker.runOnce();
        await received.promise;
        await timed;
        const waiting = await job.execution();
        assert.equal(waiting.status, "waiting");
        assert.equal(waiting.errorCode, "LLM_TIMEOUT");
        await db.extractionExecution.update({
          where: { id: waiting.id },
          data: { eligibleAt: new Date(0) },
        });
        respond = (_request, res, result) => res.end(JSON.stringify(result));
        await retryWorker.runOnce();
        const sent = requests.filter((r) => r.request_id === job.requestId);
        assert.equal(sent.length, 2);
        assert.deepEqual(sent[0], sent[1]);
        assert.equal((await job.execution()).status, "completed");
        assert.equal(
          await db.extractionExecution.count({ where: { meetingId: job.id } }),
          1,
        );
      },
    );

    await t.test(
      "three failed attempts terminate without more dispatch",
      async () => {
        const job = await meeting();
        await job.request("processing");
        respond = (request, res) =>
          res.writeHead(504).end(
            JSON.stringify({
              statusCode: 504,
              code: "REQUEST_TIMEOUT",
              request_id: request.request_id,
              message: "private detail",
              retryable: true,
              retry_after_seconds: null,
              errors: [],
            }),
          );
        for (let attempt = 1; attempt <= 3; attempt++) {
          await worker.runOnce();
          const state = await job.execution();
          assert.equal(state.attempts, attempt);
          assert.equal(state.status, attempt < 3 ? "waiting" : "failed");
          if (attempt < 3)
            await db.extractionExecution.update({
              where: { id: state.id },
              data: { eligibleAt: new Date(0) },
            });
        }
        await worker.runOnce();
        assert.equal((await job.execution()).errorCode, "LLM_RETRY_EXHAUSTED");
        assert.equal(
          requests.filter((r) => r.request_id === job.requestId).length,
          3,
        );
      },
    );

    await t.test(
      "queue age leaves a full recovery window; concurrent claims establish one origin",
      async () => {
        const job = await meeting();
        await job.request("processing");
        await executions.enqueue();
        const ready = await job.execution();
        const oldCreation = new Date(Date.now() - 60 * 60_000);
        await db.extractionExecution.update({
          where: { id: ready.id },
          data: { createdAt: oldCreation },
        });
        const bothRead = Promise.withResolvers();
        let readers = 0;
        const claimant = new ExtractionExecutionService(
          {
            client: {
              extractionExecution: {
                findMany: async (args) => {
                  const rows = await db.extractionExecution.findMany(args);
                  if (++readers === 2) bothRead.resolve();
                  await bothRead.promise;
                  return rows;
                },
              },
              $transaction: db.$transaction.bind(db),
            },
          },
          meetings,
          config,
        );
        const before = Date.now();
        const claims = (
          await Promise.all([claimant.claim(), claimant.claim()])
        ).filter(Boolean);
        assert.equal(claims.length, 1);
        const [first] = claims;
        assert.equal(first.attempts, 1);
        assert.ok(+first.firstClaimedAt >= before);
        assert.deepEqual(
          (await job.execution()).firstClaimedAt,
          first.firstClaimedAt,
        );
        assert.deepEqual(first.createdAt, oldCreation);
        assert.equal(
          await executions.fail(first, new LlmFailure("LLM_TIMEOUT", true)),
          true,
        );
        const waiting = await job.execution();
        assert.equal(waiting.status, "waiting");
        assert.ok(+waiting.eligibleAt > +first.firstClaimedAt);
        assert.deepEqual(waiting.firstClaimedAt, first.firstClaimedAt);
        await db.extractionExecution.update({
          where: { id: ready.id },
          data: { eligibleAt: new Date(0) },
        });
        const second = await executions.claim();
        assert.equal(second.attempts, 2);
        assert.deepEqual(second.firstClaimedAt, first.firstClaimedAt);
        await db.extractionExecution.update({
          where: { id: ready.id },
          data: { leaseUntil: new Date(0) },
        });
        const restarted = new ExtractionExecutionService(
          prisma,
          meetings,
          config,
        );
        const third = await restarted.claim();
        assert.equal(third.attempts, 3);
        assert.deepEqual(third.firstClaimedAt, first.firstClaimedAt);
        assert.equal(
          await restarted.fail(third, new LlmFailure("LLM_TIMEOUT", true)),
          true,
        );
        assert.equal((await job.execution()).errorCode, "LLM_RETRY_EXHAUSTED");
      },
    );

    await t.test(
      "expired recovery window prevents redispatch but permits an active result",
      async () => {
        const requestsBefore = requests.length;
        const job = await meeting();
        await job.request("processing");
        await executions.enqueue();
        const first = await executions.claim();
        assert.equal(
          await executions.fail(first, new LlmFailure("LLM_TIMEOUT", true)),
          true,
        );
        await db.extractionExecution.update({
          where: { id: first.id },
          data: { firstClaimedAt: new Date(0), eligibleAt: new Date(0) },
        });
        await worker.runOnce();
        const terminal = await job.execution();
        assert.equal(terminal.attempts, 1);
        assert.equal(terminal.status, "failed");
        assert.equal(terminal.errorCode, "LLM_RETRY_WINDOW_EXCEEDED");
        assert.equal(
          (await (await job.request("processing")).json()).error.code,
          "LLM_RETRY_WINDOW_EXCEEDED",
        );
        assert.equal(requests.length, requestsBefore);

        const active = await meeting();
        await active.request("processing");
        await executions.enqueue();
        const claimed = await executions.claim();
        await db.extractionExecution.update({
          where: { id: claimed.id },
          data: { firstClaimedAt: new Date(0) },
        });
        const input = await handoff.getPreparedRequest(owner.id, active.id);
        assert.equal(
          await executions.complete(
            claimed,
            validateExtractionResponse(input, responseFor(input)),
          ),
          true,
        );
        assert.equal((await active.execution()).status, "completed");
        await active.expire();
        await worker.runOnce();
        assert.equal((await active.execution()).status, "completed");
        assert.equal(
          (
            await db.processingJob.findUniqueOrThrow({
              where: { id: active.requestId },
            })
          ).progress,
          100,
        );
        assert.equal((await active.request("minutes")).status, 200);
        assert.equal(requests.length, requestsBefore);
      },
    );

    await t.test(
      "expired and missing unqueued sources terminate while stale enqueue cannot resurrect them",
      async () => {
        const count = requests.length;
        const expired = await meeting();
        const missing = await meeting();
        for (const job of [expired, missing]) {
          const state = await (await job.request("processing")).json();
          assert.equal(state.stage, "extraction");
          assert.equal(await job.execution(), null);
        }
        const discovered = Promise.withResolvers();
        const release = Promise.withResolvers();
        const stale = new ExtractionExecutionService(
          {
            client: {
              processingJob: {
                findMany: async (args) => {
                  const jobs = await db.processingJob.findMany(args);
                  discovered.resolve(jobs);
                  await release.promise;
                  return jobs;
                },
              },
              $transaction: db.$transaction.bind(db),
            },
          },
          meetings,
          config,
        );
        const enqueuing = stale.enqueue();
        const candidates = await discovered.promise;
        assert.ok(
          candidates.some((candidate) => candidate.id === expired.requestId),
        );
        try {
          await expired.expire();
          await db.meetingAudio.delete({ where: { meetingId: missing.id } });
          await worker.runOnce();
        } finally {
          release.resolve();
          await enqueuing;
        }
        await worker.runOnce();
        for (const job of [expired, missing]) {
          const saved = await db.processingJob.findUniqueOrThrow({
            where: { id: job.requestId },
          });
          assert.equal(saved.status, "failed");
          assert.equal(saved.errorCode, "EXTRACTION_SOURCE_EXPIRED");
          assert.equal(saved.progress, 60);
          assert.ok(saved.transcriptRevisionId);
          assert.equal(await job.execution(), null);
          await expectError(
            await job.request("minutes"),
            409,
            "MINUTES_NOT_READY",
          );
        }
        assert.equal(requests.length, count);
      },
    );

    await t.test(
      "source expiration after request preparation prevents dispatch",
      async () => {
        const job = await meeting();
        await job.request("processing");
        const prepared = Promise.withResolvers();
        const release = Promise.withResolvers();
        const count = requests.length;
        const pausedWorker = new ExtractionWorker(
          config,
          executions,
          {
            getPreparedRequest: async (...args) => {
              const request = await handoff.getPreparedRequest(...args);
              prepared.resolve();
              await release.promise;
              return request;
            },
          },
          new LlmClient(config),
          prisma,
        );
        const work = pausedWorker.runOnce();
        await prepared.promise;
        try {
          await job.expire();
          await new RetentionCleanupService(prisma).runOnce();
        } finally {
          release.resolve();
          await work;
        }
        const terminal = await job.execution();
        assert.equal(terminal.status, "failed");
        assert.equal(terminal.errorCode, "EXTRACTION_SOURCE_EXPIRED");
        assert.equal(terminal.attempts, 1);
        assert.equal(terminal.response, null);
        assert.equal(requests.length, count);
      },
    );

    await t.test(
      "unknown setup failures abandon the claim and exhaust without contacting LLM",
      async () => {
        const job = await meeting();
        await job.request("processing");
        const count = requests.length;
        const failure = new Error("synthetic internal setup failure");
        const broken = new ExtractionWorker(
          config,
          executions,
          {
            getPreparedRequest: async () => {
              throw failure;
            },
          },
          new LlmClient(config),
          prisma,
        );
        let origin;
        for (let attempt = 1; attempt <= 3; attempt++) {
          await assert.rejects(broken.runOnce(), (error) => error === failure);
          const saved = await job.execution();
          origin ??= saved.firstClaimedAt;
          assert.deepEqual(saved.firstClaimedAt, origin);
          assert.equal(saved.processingJobId, job.requestId);
          assert.equal(saved.status, "running");
          assert.equal(saved.attempts, attempt);
          assert.equal(saved.response, null);
          await db.extractionExecution.update({
            where: { id: saved.id },
            data: { leaseUntil: new Date(0) },
          });
        }
        await broken.runOnce();
        assert.equal((await job.execution()).errorCode, "EXTRACTION_ABANDONED");
        assert.equal(
          (await (await job.request("processing")).json()).error.code,
          "EXTRACTION_ABANDONED",
        );
        assert.equal(requests.length, count);
      },
    );

    await t.test(
      "publication exceptions roll back the artifact and abandoned claims recover the same request",
      async () => {
        const job = await meeting();
        await job.request("processing");
        const error = new Error("synthetic publication failure");
        const client = {
          $queryRaw: db.$queryRaw.bind(db),
          processingJob: db.processingJob,
          extractionExecution: db.extractionExecution,
          $transaction: (fn) =>
            db.$transaction((tx) =>
              fn(
                new Proxy(tx, {
                  get(target, property) {
                    // Force failure after the execution update, before committing ProcessingJob.
                    if (property === "processingJob")
                      return new Proxy(target.processingJob, {
                        get(delegate, method) {
                          if (method === "update")
                            return async (args) => {
                              if (args.data.status === "completed") throw error;
                              return delegate.update(args);
                            };
                          return Reflect.get(delegate, method);
                        },
                      });
                    const value = Reflect.get(target, property);
                    return typeof value === "function"
                      ? value.bind(target)
                      : value;
                  },
                }),
              ),
            ),
        };
        const failing = new ExtractionExecutionService(
          { client },
          meetings,
          config,
        );
        respond = (_request, res, result) => res.end(JSON.stringify(result));
        for (const service of [
          {
            enqueue: executions.enqueue.bind(executions),
            claim: executions.claim.bind(executions),
            hasActiveSource: executions.hasActiveSource.bind(executions),
            complete: async () => {
              throw error;
            },
          },
          failing,
        ]) {
          const broken = new ExtractionWorker(
            config,
            service,
            handoff,
            new LlmClient(config),
            prisma,
          );
          await assert.rejects(broken.runOnce(), (reason) => reason === error);
          const abandoned = await job.execution();
          assert.equal(abandoned.status, "running");
          assert.equal(abandoned.response, null);
          assert.equal(abandoned.completedAt, null);
          assert.equal(
            (await (await job.request("processing")).json()).progress,
            60,
          );
          await expectError(
            await job.request("minutes"),
            409,
            "MINUTES_NOT_READY",
          );
          await db.extractionExecution.update({
            where: { id: abandoned.id },
            data: { leaseUntil: new Date(0) },
          });
        }
        const abandoned = await job.execution();
        await worker.runOnce();
        const sent = requests.filter(
          (request) => request.request_id === job.requestId,
        );
        assert.equal(sent.length, 3);
        assert.deepEqual(sent[1], sent[0]);
        assert.deepEqual(sent[2], sent[0]);
        const completed = await job.execution();
        assert.equal(completed.status, "completed");
        assert.deepEqual(completed.firstClaimedAt, abandoned.firstClaimedAt);
        assert.equal(completed.attempts, 3);
        assert.equal(
          await executions.complete(
            abandoned,
            validateExtractionResponse(sent[0], responseFor(sent[0])),
          ),
          false,
        );
        assert.equal(
          await db.extractionExecution.count({ where: { meetingId: job.id } }),
          1,
        );
        assert.equal(
          (await (await job.request("processing")).json()).progress,
          100,
        );
      },
    );

    assert.equal(dispatches, 0);
  },
);

test("retry delay is bounded and respects upstream deadline", () => {
  const now = new Date(0);
  const execution = { attempts: 2, firstClaimedAt: now };
  assert.equal(
    +retryTime(execution, new LlmFailure("LLM_TIMEOUT", true), now, () => 0.25),
    1250,
  );
  assert.equal(
    +retryTime(
      execution,
      new LlmFailure("LLM_PROVIDER_RATE_LIMIT", true, 70_000),
      now,
    ),
    70_000,
  );
  assert.equal(
    retryTime(
      execution,
      new LlmFailure("LLM_PROVIDER_RATE_LIMIT", true, 1_000_000),
      now,
    ),
    null,
  );
});
