import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { createServer } from "node:http";
import { test } from "node:test";
import { api, db, expectError, origin, pilotCode, startApi, stopApi } from "./http-fixture.mjs";

test("owned multipart upload persists once under concurrent requests", { timeout: 15000 }, async (t) => {
  const key = "synthetic-internal-audio-service-key";
  const uploadId = randomUUID();
  const expiry = "2027-01-08T00:00:00.000Z";
  const received = [];
  let rejection;
  const upstream = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const form = await new Response(Buffer.concat(chunks), {
      headers: { "Content-Type": req.headers["content-type"] },
    }).formData();
    received.push({
      key: req.headers["x-api-key"],
      retention: form.get("retention_days"),
      bytes: await form.get("file").text(),
    });
    if (rejection) {
      res.writeHead(422, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: { code: rejection } }));
      return;
    }
    res.writeHead(201, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ audio_id: uploadId, retention_days: 60, expires_at: expiry }));
  });
  upstream.listen(0, "127.0.0.1");
  await once(upstream, "listening");
  const emails = [`upload-${randomUUID()}@example.test`, `upload-${randomUUID()}@example.test`];
  t.after(async () => {
    await stopApi();
    upstream.closeAllConnections();
    await new Promise((resolve) => upstream.close(resolve));
    const users = await db.user.findMany({ where: { email: { in: emails } } });
    await db.meeting.deleteMany({ where: { ownerId: { in: users.map(({ id }) => id) } } });
    await db.user.deleteMany({ where: { email: { in: emails } } });
    await db.authThrottle.deleteMany();
    await db.$disconnect();
  });
  const environment = {
    APP_AUDIO_ORIGIN: `http://127.0.0.1:${upstream.address().port}`,
    APP_AUDIO_API_KEY: key,
  };
  await startApi(environment);
  const json = { Origin: origin, "Content-Type": "application/json" };
  async function register(email) {
    const account = await fetch(`${api}/api/auth/register`, {
      method: "POST",
      headers: json,
      body: JSON.stringify({ email, name: "Upload Test", password: "synthetic-upload-password", pilot_code: pilotCode }),
    });
    assert.equal(account.status, 201);
    return account.headers.get("set-cookie").split(";")[0];
  }
  const cookie = await register(emails[0]);
  const outsider = await register(emails[1]);
  const meeting = await fetch(`${api}/api/meetings`, {
    method: "POST",
    headers: { ...json, Cookie: cookie },
    body: JSON.stringify({ title: "Upload test", anchor_date: "2026-12-09" }),
  });
  assert.equal(meeting.status, 201);
  const { id } = await meeting.json();
  function upload(auth, retention = "60", { filename = "sample.wav", bytes = "synthetic audio", meetingId = id } = {}) {
    const body = new FormData();
    if (retention !== null) body.set("retention_days", retention);
    if (filename) body.set("file", new Blob([bytes], { type: "audio/wav" }), filename);
    return fetch(`${api}/api/meetings/${meetingId}/audio`, {
      method: "POST",
      headers: { Origin: origin, ...(auth ? { Cookie: auth } : {}) },
      body,
    });
  }
  assert.equal((await upload()).status, 401);
  await expectError(await upload(cookie, "31"), 400, "INVALID_RETENTION_DAYS");
  await expectError(await upload(outsider), 404, "MEETING_NOT_FOUND");
  await expectError(await upload(cookie, "60", { meetingId: "missing" }), 404, "MEETING_NOT_FOUND");
  await expectError(await upload(cookie, null), 400, "INVALID_RETENTION_DAYS");
  await expectError(await upload(cookie, "60", { filename: null }), 400, "FILE_REQUIRED");
  await expectError(await upload(cookie, "60", { bytes: "" }), 400, "EMPTY_AUDIO");
  await expectError(await upload(cookie, "60", { filename: "sample.exe" }), 415, "UNSUPPORTED_AUDIO_FORMAT");
  assert.equal(received.length, 0);
  for (const code of ["INVALID_AUDIO", "AUDIO_TOO_LONG"]) {
    rejection = code;
    await expectError(await upload(cookie, "30"), 422, code);
    assert.equal(await db.meetingAudio.findUnique({ where: { meetingId: id } }), null);
  }
  assert.deepEqual(received.map(({ retention }) => retention), ["30", "30"]);
  rejection = undefined;
  received.length = 0;
  const responses = await Promise.all([upload(cookie), upload(cookie)]);
  const success = responses.find(({ status }) => status === 201);
  assert.ok(success);
  await expectError(responses.find((response) => response !== success), 409, "AUDIO_ALREADY_ATTACHED");
  assert.deepEqual(await success.json(), { audio_id: uploadId, retention_days: 60, expires_at: expiry });
  assert.deepEqual(received, [{ key, retention: "60", bytes: "synthetic audio" }]);
  await stopApi();
  await startApi(environment);
  await expectError(await upload(cookie), 409, "AUDIO_ALREADY_ATTACHED");
  const saved = await db.meetingAudio.findUniqueOrThrow({ where: { meetingId: id } });
  assert.equal(saved.audioId, uploadId);
  assert.equal(saved.expiresAt.toISOString(), expiry);
  assert.equal(received.length, 1);
});
