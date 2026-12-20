import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { test } from "node:test";
import { MeetingAudioService } from "../dist/audio/meeting-audio.service.js";
import { ExtractionHandoffService } from "../dist/extraction/extraction-handoff.service.js";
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

test(
  "processing reconciles accepted requests, retries once and survives restart",
  { timeout: 20000 },
  async (t) => {
    let audioId = randomUUID();
    let upstreamId = randomUUID();
    const email = `processing-${randomUUID()}@example.test`;
    const outsiderEmail = `outsider-${randomUUID()}@example.test`;
    let remote;
    let accepted = 0;
    let requests = 0;
    let loseReply = true;
    let rejectDispatch = false;
    let dispatches = 0;
    let accessFailure;
    let transcriptReads = 0;
    let concurrentReads;
    const fixture = JSON.parse(
      readFileSync(
        new URL(
          "../../audio/test/fixtures/contract-v2/transcript-v2-standard.json",
          import.meta.url,
        ),
      ),
    );
    let transcript = fixture;
    const upstream = createServer((req, res) => {
      requests++;
      const send = (status, data) => {
        res.writeHead(status, { "Content-Type": "application/json" });
        res.end(JSON.stringify(data));
      };
      if (accessFailure?.path === req.url)
        return send(accessFailure.status, {
          error: { code: accessFailure.code, detail: "internal" },
        });
      if (req.url === `/api/audio/${audioId}`) {
        return send(200, {
          audio_id: audioId,
          job_id: remote ? upstreamId : null,
          process_preconditions: true,
        });
      }
      if (req.url === `/api/audio/jobs/${upstreamId}` && remote) {
        return send(200, { audio_id: audioId, job_id: upstreamId, ...remote });
      }
      if (req.url === `/api/audio/${audioId}/transcript`) {
        transcriptReads++;
        const respond = () => send(200, { ...transcript, audio_id: audioId });
        if (concurrentReads) {
          concurrentReads.push(respond);
          if (concurrentReads.length === 2) {
            const both = concurrentReads;
            concurrentReads = undefined;
            both.forEach((reply) => reply());
          }
          return;
        }
        return respond();
      }
      if (req.url === `/api/audio/${audioId}/process`) {
        dispatches++;
        if (rejectDispatch) return send(503, {});
        const condition = req.headers["x-audio-process-if"];
        if (
          remote
            ? remote.status !== "failed" ||
              condition !== String(remote.attempts)
            : condition !== "new"
        ) {
          return send(409, { error: { code: "PROCESS_CONDITION_FAILED" } });
        }
        accepted++;
        remote = {
          status: "queued",
          progress: 0,
          attempts: accepted - 1,
          error: null,
        };
        if (loseReply) {
          loseReply = false;
          req.socket.destroy();
          return;
        }
        return send(202, {
          audio_id: audioId,
          job_id: upstreamId,
          status: "queued",
        });
      }
      send(404, {});
    });
    upstream.listen(0, "127.0.0.1");
    await once(upstream, "listening");
    t.after(async () => {
      await stopApi();
      upstream.closeAllConnections();
      await new Promise((resolve) => upstream.close(resolve));
      const user = await db.user.findUnique({ where: { email } });
      if (user) {
        await db.meeting.deleteMany({ where: { ownerId: user.id } });
        await db.user.delete({ where: { id: user.id } });
      }
      await db.user.deleteMany({ where: { email: outsiderEmail } });
      await db.authThrottle.deleteMany();
      await db.$disconnect();
    });

    const env = {
      APP_AUDIO_ORIGIN: `http://127.0.0.1:${upstream.address().port}`,
      APP_AUDIO_API_KEY: "synthetic-processing-test-key",
    };
    await startApi(env);
    async function account(email) {
      const response = await fetch(`${api}/api/auth/register`, {
        method: "POST",
        headers: { Origin: origin, "Content-Type": "application/json" },
        body: JSON.stringify({
          email,
          name: "Processing Test",
          password: "synthetic-processing-password",
          pilot_code: pilotCode,
        }),
      });
      assert.equal(response.status, 201);
      return {
        id: (await response.json()).id,
        cookie: response.headers.get("set-cookie").split(";")[0],
      };
    }
    const { id: ownerId, cookie } = await account(email);
    const outsider = await account(outsiderEmail);
    let { id: meetingId } = await db.meeting.create({
      data: {
        ownerId,
        title: "Processing Test",
        anchorDate: new Date("2026-12-09"),
      },
    });
    const request = (method = "GET", suffix = "", auth = cookie) =>
      fetch(`${api}/api/meetings/${meetingId}/processing${suffix}`, {
        method,
        headers: { Origin: origin, ...(auth ? { Cookie: auth } : {}) },
      });
    await expectError(await request("POST", "", false), 401, "AUTH_REQUIRED");
    await expectError(await request("POST"), 404, "AUDIO_NOT_FOUND");
    await db.meetingAudio.create({
      data: {
        meetingId,
        audioId,
        retentionDays: 30,
        expiresAt: new Date(Date.now() + 600000),
      },
    });
    await expectError(await request(), 404, "JOB_NOT_FOUND");
    for (const [method, suffix] of [
      ["POST", ""],
      ["GET", ""],
      ["POST", "/retry"],
    ]) {
      await expectError(
        await request(method, suffix, outsider.cookie),
        404,
        "MEETING_NOT_FOUND",
      );
    }
    assert.equal(requests, 0);
    const starts = await Promise.all([request("POST"), request("POST")]);
    assert.deepEqual(starts.map(({ status }) => status).sort(), [202, 503]);
    const queued = await starts.find(({ status }) => status === 202).json();
    assert.equal(queued.status, "queued");
    assert.equal(accepted, 1);
    await stopApi();
    await startApi(env);
    assert.deepEqual(await (await request()).json(), queued);
    assert.equal(
      (await db.processingJob.findUniqueOrThrow({ where: { meetingId } }))
        .upstreamId,
      upstreamId,
    );
    await expectError(
      await request("POST", "/retry"),
      409,
      "RETRY_NOT_ALLOWED",
    );
    remote = { status: "running", progress: 50, attempts: 1, error: null };
    assert.equal((await (await request()).json()).progress, 29);
    await expectError(
      await request("POST", "/retry"),
      409,
      "RETRY_NOT_ALLOWED",
    );
    remote.progress = 101;
    await expectError(await request(), 503, "SERVICE_UNAVAILABLE");
    assert.equal(
      (await db.processingJob.findUniqueOrThrow({ where: { meetingId } }))
        .progress,
      29,
    );
    remote = {
      status: "failed",
      progress: 50,
      attempts: 1,
      error: "PROVIDER_UNAVAILABLE",
    };
    assert.equal((await (await request()).json()).error.retryable, true);
    assert.equal((await (await request("POST")).json()).status, "failed");
    assert.equal(accepted, 1);
    const retries = await Promise.all([
      request("POST", "/retry"),
      request("POST", "/retry"),
    ]);
    assert.deepEqual(retries.map(({ status }) => status).sort(), [202, 409]);
    assert.deepEqual(
      await retries.find(({ status }) => status === 202).json(),
      queued,
    );
    assert.equal(accepted, 2);
    remote = { status: "completed", progress: 100, attempts: 2, error: null };
    for (const [status, code] of [
      [410, "AUDIO_EXPIRED"],
      [409, "TRANSCRIPT_NOT_READY"],
    ]) {
      accessFailure = {
        path: `/api/audio/${audioId}/transcript`,
        status,
        code,
      };
      await expectError(await request(), status, code);
    }
    accessFailure = undefined;
    await expectError(await request(), 503, "SERVICE_UNAVAILABLE");
    assert.equal(
      await db.transcriptRevision.count({ where: { meetingId } }),
      0,
    );
    await db.processingJob.update({
      where: { meetingId },
      data: { handoffRetryAt: new Date(0) },
    });
    concurrentReads = [];
    const polls = await Promise.all([request(), request()]);
    assert.deepEqual(
      polls.map(({ status }) => status),
      [200, 200],
    );
    const ready = {
      job_id: queued.job_id,
      status: "running",
      stage: "extraction",
      progress: 60,
      error: null,
    };
    for (const poll of polls) assert.deepEqual(await poll.json(), ready);
    const revision = await db.transcriptRevision.findFirstOrThrow({
      where: { meetingId },
    });
    const pinned = () =>
      db.processingJob.findUniqueOrThrow({ where: { meetingId } });
    assert.equal(
      await db.transcriptRevision.count({ where: { meetingId } }),
      1,
    );
    assert.equal((await pinned()).transcriptRevisionId, revision.id);
    await expectError(
      await request("GET", "", outsider.cookie),
      404,
      "MEETING_NOT_FOUND",
    );
    const edit = await fetch(
      `${api}/api/meetings/${meetingId}/transcript/revisions`,
      {
        method: "POST",
        headers: {
          Cookie: cookie,
          Origin: origin,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          base_revision_id: revision.id,
          segment_edits: [
            { segment_id: fixture.segments[0].id, text: "Nội dung chỉnh sửa" },
          ],
        }),
      },
    );
    assert.equal(edit.status, 201);
    const prisma = { client: db };
    const prepared = new ExtractionHandoffService(
      prisma,
      new MeetingAudioService(new MeetingsService(prisma), prisma),
    );
    const payload = await prepared.getPreparedRequest(ownerId, meetingId);
    assert.equal(payload.request_id, ready.job_id);
    assert.equal(payload.transcript.revision_id, revision.id);
    assert.equal(payload.transcript.segments[0].text, fixture.segments[0].text);
    await assert.rejects(
      () => prepared.getPreparedRequest(outsider.id, meetingId),
      { status: 404 },
    );
    const readsAfterPin = transcriptReads;
    await stopApi();
    await startApi(env);
    assert.deepEqual(await (await request()).json(), ready);
    assert.deepEqual(await (await request("POST")).json(), ready);
    await expectError(
      await request("POST", "/retry"),
      409,
      "RETRY_NOT_ALLOWED",
    );
    assert.equal((await pinned()).transcriptRevisionId, revision.id);
    assert.equal((await pinned()).id, ready.job_id);
    assert.equal(transcriptReads, readsAfterPin);
    assert.deepEqual(
      await prepared.getPreparedRequest(ownerId, meetingId),
      payload,
    );
    await db.meetingAudio.update({
      where: { meetingId },
      data: { expiresAt: new Date(0) },
    });
    await expectError(await request(), 410, "AUDIO_EXPIRED");

    for (const [error, attempts, expectedCode] of [
      ["PROVIDER_AUTH_FAILED", 1, "TRANSCRIPTION_FAILED"],
      ["PROVIDER_UNAVAILABLE", 3, "SERVICE_UNAVAILABLE"],
    ]) {
      audioId = randomUUID();
      upstreamId = randomUUID();
      ({ id: meetingId } = await db.meeting.create({
        data: {
          ownerId,
          title: "Failed processing",
          anchorDate: new Date("2026-12-09"),
          audio: {
            create: {
              audioId,
              retentionDays: 30,
              expiresAt: new Date(Date.now() + 600000),
            },
          },
        },
      }));
      remote = { status: "failed", progress: 50, attempts, error };
      const failed = await request("POST");
      assert.equal(failed.status, 202);
      const job = await failed.json();
      assert.equal(job.status, "failed");
      assert.equal(job.error.code, expectedCode);
      assert.equal(job.error.retryable, false);
      await expectError(
        await request("POST", "/retry"),
        409,
        "RETRY_NOT_ALLOWED",
      );
      assert.equal(accepted, 2);
    }
    audioId = randomUUID();
    upstreamId = randomUUID();
    remote = undefined;
    ({ id: meetingId } = await db.meeting.create({
      data: {
        ownerId,
        title: "Pending processing",
        anchorDate: new Date("2026-12-09"),
        audio: {
          create: {
            audioId,
            retentionDays: 30,
            expiresAt: new Date(Date.now() + 600000),
          },
        },
      },
    }));
    for (const [path, condition] of [
      ["", "new"],
      ["/retry", "1"],
    ]) {
      if (path) {
        remote = {
          status: "failed",
          progress: 50,
          attempts: 1,
          error: "PROVIDER_UNAVAILABLE",
        };
        assert.equal((await (await request()).json()).error.retryable, true);
      }
      rejectDispatch = true;
      await expectError(
        await request("POST", path),
        503,
        "SERVICE_UNAVAILABLE",
      );
      const pending = await db.processingJob.findUniqueOrThrow({
        where: { meetingId },
      });
      assert.equal(pending.pending, condition);
      await stopApi();
      await startApi(env);
      rejectDispatch = false;
      const count = dispatches;
      for (let index = 0; index < 2; index++) {
        const read = await request();
        assert.equal(read.status, 200);
        const view = await read.json();
        assert.equal(view.job_id, pending.id);
        assert.equal(view.recovery_available, true);
      }
      assert.equal(dispatches, count);
      const denied = await fetch(
        `${api}/api/meetings/${meetingId}/processing`,
        {
          method: "POST",
          headers: { Cookie: cookie, Origin: "http://untrusted.test" },
        },
      );
      await expectError(denied, 403, "CSRF_ORIGIN_MISMATCH");
      assert.equal(dispatches, count);
      const before = accepted;
      const resumed = await request("POST");
      assert.equal(resumed.status, 202);
      const resumedView = await resumed.json();
      assert.equal(resumedView.job_id, pending.id);
      assert.equal(resumedView.recovery_available, undefined);
      assert.equal(accepted, before + 1);
      assert.equal((await request("POST")).status, 202);
      assert.equal(dispatches, count + 1);
    }
    accessFailure = {
      path: `/api/audio/jobs/${upstreamId}`,
      status: 404,
      code: "JOB_NOT_FOUND",
    };
    await expectError(await request(), 502, "AUDIO_JOB_NOT_FOUND");
    // The App expiration is still in the future while Audio rejects access.
    for (const [status, code] of [
      [410, "AUDIO_EXPIRED"],
      [404, "AUDIO_NOT_FOUND"],
    ]) {
      accessFailure = { path: `/api/audio/jobs/${upstreamId}`, status, code };
      await expectError(await request(), status, code);
    }
    accessFailure = undefined;
    for (const empty of [false, true]) {
      audioId = randomUUID();
      upstreamId = randomUUID();
      remote = { status: "completed", progress: 100, attempts: 1, error: null };
      transcript = empty ? { ...fixture, speakers: [], segments: [] } : fixture;
      ({ id: meetingId } = await db.meeting.create({
        data: {
          ownerId,
          title: "Handoff regression",
          anchorDate: new Date("2026-12-09"),
          audio: {
            create: {
              audioId,
              retentionDays: 30,
              expiresAt: new Date(Date.now() + 600000),
            },
          },
        },
      }));
      const url = `${api}/api/meetings/${meetingId}/transcript`;
      let expectedId;
      if (!empty) {
        const base = await (
          await fetch(url, { headers: { Cookie: cookie } })
        ).json();
        const edit = await fetch(`${url}/revisions`, {
          method: "POST",
          headers: {
            Cookie: cookie,
            Origin: origin,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            base_revision_id: base.revision_id,
            segment_edits: [
              {
                segment_id: fixture.segments[0].id,
                text: "Đã sửa trước handoff",
              },
            ],
          }),
        });
        assert.equal(edit.status, 201);
        expectedId = (await edit.json()).revision_id;
      }
      const reads = transcriptReads;
      const start = await request("POST");
      assert.equal(start.status, 202);
      const job = await start.json();
      if (empty) {
        const original = await db.transcriptRevision.findFirstOrThrow({
          where: { meetingId },
        });
        assert.deepEqual(original.segments, []);
        expectedId = original.id;
      }
      assert.equal((await pinned()).transcriptRevisionId, expectedId);
      assert.equal(job.status, empty ? "failed" : "running");
      assert.equal(job.stage, empty ? "transcription" : "extraction");
      assert.equal(job.progress, empty ? 59 : 60);
      assert.equal(job.error?.code, empty ? "NO_SPEECH" : undefined);
      if (empty) {
        assert.equal(job.error.retryable, false);
        assert.equal(
          await prepared.getPreparedRequest(ownerId, meetingId),
          null,
        );
      }
      assert.deepEqual(await (await request()).json(), job);
      assert.equal(transcriptReads, reads + Number(empty));
    }
  },
);
