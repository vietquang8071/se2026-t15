import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { createServer } from "node:http";
import { test } from "node:test";
import { api, db, expectError, origin, pilotCode, startApi, stopApi } from "./http-fixture.mjs";

test("processing reconciles accepted requests, retries once and survives restart", { timeout: 20000 }, async (t) => {
  const audioId = randomUUID();
  const upstreamId = randomUUID();
  const email = `processing-${randomUUID()}@example.test`;
  let remote;
  let accepted = 0;
  let loseReply = true;
  const upstream = createServer((req, res) => {
    const send = (status, data) => {
      res.writeHead(status, { "Content-Type": "application/json" });
      res.end(JSON.stringify(data));
    };
    if (req.url === `/api/audio/${audioId}`) {
      return send(200, { audio_id: audioId, job_id: remote ? upstreamId : null, process_preconditions: true });
    }
    if (req.url === `/api/audio/jobs/${upstreamId}` && remote) {
      return send(200, { audio_id: audioId, job_id: upstreamId, ...remote });
    }
    if (req.url === `/api/audio/${audioId}/process`) {
      const condition = req.headers["x-audio-process-if"];
      if (remote ? remote.status !== "failed" || condition !== String(remote.attempts) : condition !== "new") {
        return send(409, { error: { code: "PROCESS_CONDITION_FAILED" } });
      }
      accepted++;
      remote = { status: "queued", progress: 0, attempts: accepted - 1, error: null };
      if (loseReply) {
        loseReply = false;
        req.socket.destroy();
        return;
      }
      return send(202, { audio_id: audioId, job_id: upstreamId, status: "queued" });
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
    await db.authThrottle.deleteMany();
    await db.$disconnect();
  });

  const env = {
    APP_AUDIO_ORIGIN: `http://127.0.0.1:${upstream.address().port}`,
    APP_AUDIO_API_KEY: "synthetic-processing-test-key",
  };
  await startApi(env);
  const register = await fetch(`${api}/api/auth/register`, {
    method: "POST",
    headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({ email, name: "Processing Test", password: "synthetic-processing-password", pilot_code: pilotCode }),
  });
  assert.equal(register.status, 201);
  const { id: ownerId } = await register.json();
  const cookie = register.headers.get("set-cookie").split(";")[0];
  const { id: meetingId } = await db.meeting.create({
    data: { ownerId, title: "Processing Test", anchorDate: new Date("2026-12-09") },
  });
  const request = (method = "GET", suffix = "", auth = true) => fetch(
    `${api}/api/meetings/${meetingId}/processing${suffix}`,
    { method, headers: { Origin: origin, ...(auth ? { Cookie: cookie } : {}) } },
  );
  await expectError(await request("POST", "", false), 401, "AUTH_REQUIRED");
  await expectError(await request("POST"), 404, "AUDIO_NOT_FOUND");
  await db.meetingAudio.create({
    data: { meetingId, audioId, retentionDays: 30, expiresAt: new Date(Date.now() + 600000) },
  });
  await expectError(await request(), 404, "JOB_NOT_FOUND");
  const starts = await Promise.all([request("POST"), request("POST")]);
  assert.deepEqual(starts.map(({ status }) => status).sort(), [202, 503]);
  const queued = await starts.find(({ status }) => status === 202).json();
  assert.equal(queued.status, "queued");
  assert.equal(accepted, 1);
  await stopApi();
  await startApi(env);
  assert.deepEqual(await (await request()).json(), queued);
  assert.equal((await db.processingJob.findUniqueOrThrow({ where: { meetingId } })).upstreamId, upstreamId);
  await expectError(await request("POST", "/retry"), 409, "RETRY_NOT_ALLOWED");
  remote = { status: "running", progress: 50, attempts: 1, error: null };
  assert.equal((await (await request()).json()).progress, 29);
  remote = { status: "failed", progress: 50, attempts: 1, error: "PROVIDER_UNAVAILABLE" };
  assert.equal((await (await request()).json()).error.retryable, true);
  assert.equal((await (await request("POST")).json()).status, "failed");
  assert.equal(accepted, 1);
  const retries = await Promise.all([request("POST", "/retry"), request("POST", "/retry")]);
  assert.deepEqual(retries.map(({ status }) => status).sort(), [202, 409]);
  assert.deepEqual(await retries.find(({ status }) => status === 202).json(), queued);
  assert.equal(accepted, 2);
  remote = { status: "completed", progress: 100, attempts: 2, error: null };
  assert.deepEqual(await (await request()).json(), {
    job_id: queued.job_id, status: "running", stage: "transcription", progress: 59, error: null,
  });
  await db.meetingAudio.update({ where: { meetingId }, data: { expiresAt: new Date(0) } });
  await expectError(await request(), 410, "AUDIO_EXPIRED");
});
