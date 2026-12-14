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

const fixture = JSON.parse(
  readFileSync(
    new URL(
      "../../audio/test/fixtures/contract-v2/transcript-v2-standard.json",
      import.meta.url,
    ),
  ),
);

test("completed Audio jobs classify and bound handoff failures durably", async (t) => {
  const upstream = createServer();
  let reads = 0;
  let dispatches = 0;
  let audioId;
  let upstreamId;
  let respond;
  upstream.on("request", (req, res) => {
    const send = (status, body, headers = {}) => {
      res.writeHead(status, { "Content-Type": "application/json", ...headers });
      res.end(JSON.stringify(body));
    };
    if (req.url === `/api/audio/jobs/${upstreamId}`) {
      return send(200, {
        audio_id: audioId,
        job_id: upstreamId,
        status: "completed",
        attempts: 1,
        progress: 100,
        error: null,
      });
    }
    if (req.url === `/api/audio/${audioId}/transcript`) {
      reads++;
      return respond(send);
    }
    if (req.method === "POST") dispatches++;
    return send(404, {});
  });
  upstream.listen(0, "127.0.0.1");
  await once(upstream, "listening");
  const env = {
    APP_AUDIO_ORIGIN: `http://127.0.0.1:${upstream.address().port}`,
    APP_AUDIO_API_KEY: "synthetic-handoff-key",
  };
  const email = `handoff-${randomUUID()}@example.test`;
  t.after(async () => {
    await stopApi();
    upstream.closeAllConnections();
    await new Promise((resolve) => upstream.close(resolve));
    const owner = await db.user.findUnique({ where: { email } });
    if (owner) {
      await db.meeting.deleteMany({ where: { ownerId: owner.id } });
      await db.user.delete({ where: { id: owner.id } });
    }
    await db.authThrottle.deleteMany();
    await db.$disconnect();
  });
  await startApi(env);
  const registration = await fetch(`${api}/api/auth/register`, {
    method: "POST",
    headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({
      email,
      name: "Handoff test",
      password: "synthetic-handoff-password",
      pilot_code: pilotCode,
    }),
  });
  assert.equal(registration.status, 201);
  const cookie = registration.headers.get("set-cookie").split(";")[0];
  const { id: ownerId } = await registration.json();
  const prisma = { client: db };
  const handoff = new ExtractionHandoffService(
    prisma,
    new MeetingAudioService(new MeetingsService(prisma), prisma),
  );

  async function newJob(title = "Handoff failure fixture") {
    audioId = randomUUID();
    upstreamId = randomUUID();
    reads = 0;
    const meeting = await db.meeting.create({
      data: {
        ownerId,
        title,
        anchorDate: new Date("2026-12-09"),
        audio: {
          create: {
            audioId,
            retentionDays: 30,
            expiresAt: new Date(Date.now() + 600_000),
          },
        },
        processingJob: {
          create: { upstreamId, pending: null, status: "running" },
        },
      },
      include: { processingJob: true },
    });
    const where = { meetingId: meeting.id };
    return {
      poll: () =>
        fetch(`${api}/api/meetings/${meeting.id}/processing`, {
          headers: { Cookie: cookie },
        }),
      retry: () =>
        fetch(`${api}/api/meetings/${meeting.id}/processing/retry`, {
          method: "POST",
          headers: { Cookie: cookie, Origin: origin },
        }),
      transcript: () =>
        fetch(`${api}/api/meetings/${meeting.id}/transcript`, {
          headers: { Cookie: cookie },
        }),
      job: () => db.processingJob.findUniqueOrThrow({ where }),
      revisions: () => db.transcriptRevision.count({ where }),
      expire: () =>
        db.meetingAudio.update({ where, data: { expiresAt: new Date(0) } }),
      allowRetry: () =>
        db.processingJob.update({
          where,
          data: { handoffRetryAt: new Date(0) },
        }),
      request: () => handoff.getPreparedRequest(ownerId, meeting.id),
      pin: (revisionId) =>
        db.processingJob.update({
          where,
          data: { transcriptRevisionId: revisionId },
        }),
      id: meeting.processingJob.id,
      meetingId: meeting.id,
    };
  }

  const valid = (send) => send(200, { ...fixture, audio_id: audioId });
  const invalid = (send) => send(200, { schema_version: 99 });
  const unavailable = (send) => send(503, {}, { "Retry-After": "30" });
  const restart = async () => {
    await stopApi();
    await startApi(env);
  };
  async function terminal(job, code) {
    const response = await job.poll();
    assert.equal(response.status, 200);
    const status = await response.json();
    assert.equal(status.job_id, job.id);
    assert.equal(status.status, "failed");
    assert.equal(status.stage, "transcription");
    assert.equal(status.progress, 59);
    assert.equal(status.error.code, code);
    assert.equal(status.error.retryable, false);
    const saved = await job.job();
    assert.equal(saved.audioCompleted, true);
    assert.equal(saved.transcriptRevisionId, null);
    assert.equal(saved.errorCode, code);
    assert.equal(saved.attempts, 1);
    await assert.rejects(job.request, { status: 409 });
  }

  await t.test("malformed payload is terminal across restart", async () => {
    const job = await newJob();
    respond = invalid;
    await expectError(await job.poll(), 502, "INVALID_AUDIO_TRANSCRIPT");
    await terminal(job, "INVALID_AUDIO_TRANSCRIPT");
    await restart();
    await terminal(job, "INVALID_AUDIO_TRANSCRIPT");
    await expectError(await job.retry(), 409, "RETRY_NOT_ALLOWED");
    assert.equal(reads, 1);
    assert.equal(await job.revisions(), 0);
  });

  await t.test(
    "temporary failure honors Retry-After and then pins valid data",
    async () => {
      const job = await newJob();
      respond = unavailable;
      const failed = await job.poll();
      assert.equal(failed.headers.get("retry-after"), "30");
      await expectError(failed, 503, "SERVICE_UNAVAILABLE");
      const waiting = await job.poll();
      assert.ok(Number(waiting.headers.get("retry-after")) > 0);
      await expectError(waiting, 503, "SERVICE_UNAVAILABLE");
      assert.equal(reads, 1);
      await job.allowRetry();
      respond = valid;
      const ready = await job.poll();
      assert.equal(ready.status, 200);
      assert.deepEqual(await ready.json(), {
        job_id: job.id,
        status: "running",
        stage: "extraction",
        progress: 60,
        error: null,
      });
      const saved = await job.job();
      assert.equal(saved.attempts, 1);
      assert.equal(await job.revisions(), 1);
      assert.equal(
        (await job.request()).transcript.revision_id,
        saved.transcriptRevisionId,
      );

      const other = await newJob();
      await other.pin(saved.transcriptRevisionId);
      await assert.rejects(
        other.request,
        (error) =>
          error.getStatus() === 409 &&
          error.getResponse().code === "EXTRACTION_HANDOFF_NOT_READY",
      );
    },
  );

  await t.test("recovery budget and cooldown survive restart", async () => {
    const job = await newJob();
    respond = unavailable;
    for (let failure = 1; failure <= 3; failure++) {
      await expectError(await job.poll(), 503, "SERVICE_UNAVAILABLE");
      if (failure < 3) {
        if (failure === 1) await restart();
        await expectError(await job.poll(), 503, "SERVICE_UNAVAILABLE");
        assert.equal(reads, failure);
        await job.allowRetry();
      }
    }
    await restart();
    await terminal(job, "TRANSCRIPT_RECOVERY_EXHAUSTED");
    await expectError(await job.retry(), 409, "RETRY_NOT_ALLOWED");
    assert.equal(reads, 3);
  });

  for (const first of ["success", "failure"]) {
    await t.test(
      `first committed ${first} wins against the stale response`,
      async () => {
        const job = await newJob();
        const entered = Promise.withResolvers();
        respond = entered.resolve;
        const stale = job.poll();
        const sendStale = await entered.promise;
        respond = first === "success" ? valid : invalid;
        const winner = await job.poll();
        if (first === "success") {
          assert.equal(winner.status, 200);
          assert.equal((await winner.json()).stage, "extraction");
          invalid(sendStale);
          const response = await stale;
          assert.equal(response.status, 200);
          assert.equal((await response.json()).stage, "extraction");
          assert.equal((await job.request()).request_id, job.id);
        } else {
          await expectError(winner, 502, "INVALID_AUDIO_TRANSCRIPT");
          valid(sendStale);
          const response = await stale;
          assert.equal(response.status, 200);
          assert.equal(
            (await response.json()).error.code,
            "INVALID_AUDIO_TRANSCRIPT",
          );
          await terminal(job, "INVALID_AUDIO_TRANSCRIPT");
        }
      },
    );
  }

  await t.test(
    "expiration while Audio is in flight denies the pin and later reads",
    async () => {
      const job = await newJob();
      const entered = Promise.withResolvers();
      respond = entered.resolve;
      const polling = job.poll();
      const send = await entered.promise;
      await job.expire();
      valid(send);
      await expectError(await polling, 410, "AUDIO_EXPIRED");
      await expectError(await job.transcript(), 410, "AUDIO_EXPIRED");
      await assert.rejects(job.request, { status: 410 });
      assert.equal((await job.job()).transcriptRevisionId, null);
    },
  );

  await t.test(
    "invalid stored metadata remains an internal error",
    async () => {
      const job = await newJob("x".repeat(201));
      respond = valid;
      await expectError(await job.poll(), 500, "INTERNAL_ERROR");
      const saved = await job.job();
      assert.equal(saved.status, "running");
      assert.equal(saved.errorCode, null);
      assert.equal(saved.transcriptRevisionId, null);
    },
  );

  assert.equal(dispatches, 0);
});
