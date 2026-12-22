import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { openAsBlob } from "node:fs";
import { mkdtemp, readdir, rm, truncate, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createServer, request as httpRequest } from "node:http";
import { setTimeout as delay } from "node:timers/promises";
import { test } from "node:test";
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
  "owned multipart upload persists once under concurrent requests",
  { timeout: 25000 },
  async (t) => {
    const key = "synthetic-internal-audio-service-key";
    let uploadId;
    const committed = new Map();
    let lookups = 0;
    const expiry = "2027-01-08T00:00:00.000Z";
    const received = [];
    let rejection;
    let retryAfter = "2";
    let failPersistenceFor;
    let deletions = 0;
    const temporary = await mkdtemp(join(tmpdir(), "app-upload-fixture-"));
    t.after(() => rm(temporary, { recursive: true, force: true }));
    const upstream = createServer(async (req, res) => {
      if (req.method === "GET") {
        lookups++;
        const asset = committed.get(req.url.split("/").at(-1));
        res.writeHead(asset ? 200 : 404, {
          "Content-Type": "application/json",
        });
        res.end(
          JSON.stringify(asset ?? { error: { code: "AUDIO_NOT_FOUND" } }),
        );
        return;
      }
      if (req.method === "DELETE") {
        assert.equal(req.url, `/api/audio/${uploadId}`);
        assert.equal(req.headers["x-api-key"], key);
        deletions++;
        res.writeHead(204).end();
        return;
      }
      uploadId = req.headers["x-audio-upload-id"];
      assert.match(uploadId, /^[0-9a-f-]{36}$/);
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
      if (rejection === "COMMITTED") {
        committed.set(uploadId, {
          audio_id: uploadId,
          retention_days: Number(form.get("retention_days")),
          expires_at: expiry,
        });
        req.socket.destroy();
        return;
      }
      if (rejection === "UPSTREAM_5XX") {
        res.writeHead(502, { "Retry-After": "4" }).end("private gateway data");
        return;
      }
      if (rejection === "TIMEOUT") return;
      if (rejection === "CONNECTION") {
        req.socket.destroy();
        return;
      }
      if (rejection === "MALFORMED") {
        res.writeHead(201).end("invalid JSON");
        return;
      }
      if (failPersistenceFor)
        await db.meetingAudio.delete({
          where: { meetingId: failPersistenceFor },
        });
      if (rejection === "UPLOAD_BUSY") {
        res.writeHead(429, {
          "Content-Type": "application/json",
          "Retry-After": retryAfter,
        });
        res.end(JSON.stringify({ error: { code: rejection } }));
        return;
      }
      if (rejection === "INVALID_MULTIPART") {
        res.writeHead(400, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ error: { code: rejection } }));
        return;
      }
      if (rejection) {
        res.writeHead(422, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ error: { code: rejection } }));
        return;
      }
      res.writeHead(201, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          audio_id: uploadId,
          retention_days: 60,
          expires_at: expiry,
        }),
      );
    });
    upstream.listen(0, "127.0.0.1");
    await once(upstream, "listening");
    const emails = [
      `upload-${randomUUID()}@example.test`,
      `upload-${randomUUID()}@example.test`,
    ];
    t.after(async () => {
      await stopApi();
      upstream.closeAllConnections();
      await new Promise((resolve) => upstream.close(resolve));
      const users = await db.user.findMany({
        where: { email: { in: emails } },
      });
      await db.meeting.deleteMany({
        where: { ownerId: { in: users.map(({ id }) => id) } },
      });
      await db.user.deleteMany({ where: { email: { in: emails } } });
      await db.authThrottle.deleteMany();
      await db.$disconnect();
    });
    const environment = {
      APP_AUDIO_ORIGIN: `http://127.0.0.1:${upstream.address().port}`,
      APP_AUDIO_API_KEY: key,
      APP_AUDIO_TIMEOUT_MS: "750",
      TMPDIR: temporary,
    };
    await startApi(environment);
    const json = { Origin: origin, "Content-Type": "application/json" };
    async function register(email) {
      const account = await fetch(`${api}/api/auth/register`, {
        method: "POST",
        headers: json,
        body: JSON.stringify({
          email,
          name: "Upload Test",
          password: "synthetic-upload-password",
          pilot_code: pilotCode,
        }),
      });
      assert.equal(account.status, 201);
      return account.headers.get("set-cookie").split(";")[0];
    }
    const cookie = await register(emails[0]);
    const outsider = await register(emails[1]);
    async function newMeeting() {
      const meeting = await fetch(`${api}/api/meetings`, {
        method: "POST",
        headers: { ...json, Cookie: cookie },
        body: JSON.stringify({
          title: "Upload test",
          anchor_date: "2026-12-09",
        }),
      });
      assert.equal(meeting.status, 201);
      return (await meeting.json()).id;
    }
    const id = await newMeeting();
    function upload(
      auth,
      retention = "60",
      {
        filename = "sample.wav",
        bytes = "synthetic audio",
        meetingId = id,
      } = {},
    ) {
      const body = new FormData();
      if (retention !== null) body.set("retention_days", retention);
      if (filename)
        body.set(
          "file",
          bytes instanceof Blob
            ? bytes
            : new Blob([bytes], { type: "audio/wav" }),
          filename,
        );
      return fetch(`${api}/api/meetings/${meetingId}/audio`, {
        method: "POST",
        headers: { Origin: origin, ...(auth ? { Cookie: auth } : {}) },
        body,
      });
    }
    const attachment = (auth, meetingId = id) =>
      fetch(`${api}/api/meetings/${meetingId}/audio`, {
        headers: auth ? { Cookie: auth } : {},
      });
    await expectError(await attachment(), 401, "AUTH_REQUIRED");
    await expectError(await attachment(outsider), 404, "MEETING_NOT_FOUND");
    assert.deepEqual(await (await attachment(cookie)).json(), {
      status: "absent",
    });
    assert.equal((await upload()).status, 401);
    await expectError(
      await upload(cookie, "31"),
      400,
      "INVALID_RETENTION_DAYS",
    );
    await expectError(await upload(outsider), 404, "MEETING_NOT_FOUND");
    await expectError(
      await upload(cookie, "60", { meetingId: "missing" }),
      404,
      "MEETING_NOT_FOUND",
    );
    await expectError(
      await upload(cookie, null),
      400,
      "INVALID_RETENTION_DAYS",
    );
    await expectError(
      await upload(cookie, "60", { filename: null }),
      400,
      "FILE_REQUIRED",
    );
    await expectError(
      await upload(cookie, "60", { bytes: "" }),
      400,
      "EMPTY_AUDIO",
    );
    await expectError(
      await upload(cookie, "60", { filename: "sample.exe" }),
      415,
      "UNSUPPORTED_AUDIO_FORMAT",
    );
    assert.equal(received.length, 0);
    const sparse = join(temporary, "large.wav");
    await writeFile(sparse, "");
    for (const size of [100_000_001, 101_000_001]) {
      await truncate(sparse, size);
      const bytes = await openAsBlob(sparse, { type: "audio/wav" });
      await expectError(
        await upload(cookie, "60", { bytes }),
        413,
        "AUDIO_TOO_LARGE",
      );
    }
    assert.equal(received.length, 0);
    for (const code of ["INVALID_AUDIO", "AUDIO_TOO_LONG"]) {
      rejection = code;
      await expectError(await upload(cookie, "30"), 422, code);
      assert.equal(
        await db.meetingAudio.findUnique({ where: { meetingId: id } }),
        null,
      );
    }
    rejection = "INVALID_MULTIPART";
    const upstreamMalformed = await upload(cookie, "30");
    assert.equal(
      (await upstreamMalformed.clone().json()).upload_rejected,
      true,
    );
    await expectError(upstreamMalformed, 502, "AUDIO_UPLOAD_REQUEST_INVALID");
    assert.equal(
      await db.meetingAudio.findUnique({ where: { meetingId: id } }),
      null,
    );
    assert.deepEqual(
      received.map(({ retention }) => retention),
      ["30", "30", "30"],
    );
    for (const code of ["TIMEOUT", "CONNECTION", "MALFORMED", "UPSTREAM_5XX"]) {
      rejection = code;
      const meetingId = await newMeeting();
      const ambiguous = await upload(cookie, "60", { meetingId });
      assert.equal((await ambiguous.clone().json()).upload_rejected, undefined);
      if (code === "UPSTREAM_5XX")
        assert.equal(ambiguous.headers.get("retry-after"), "4");
      await expectError(ambiguous, 503, "SERVICE_UNAVAILABLE");
      assert.deepEqual(await (await attachment(cookie, meetingId)).json(), {
        status: "reserved",
      });
      const requestCount = received.length;
      await expectError(
        await upload(cookie, "60", { meetingId }),
        409,
        "AUDIO_ALREADY_ATTACHED",
      );
      assert.equal(received.length, requestCount);
    }
    rejection = "COMMITTED";
    const recoveryMeeting = await newMeeting();
    await expectError(
      await upload(cookie, "60", { meetingId: recoveryMeeting }),
      503,
      "SERVICE_UNAVAILABLE",
    );
    const beforeLookup = lookups;
    await expectError(
      await attachment(outsider, recoveryMeeting),
      404,
      "MEETING_NOT_FOUND",
    );
    assert.equal(lookups, beforeLookup);
    const writes = received.length;
    const reconciled = await Promise.all([
      attachment(cookie, recoveryMeeting),
      attachment(cookie, recoveryMeeting),
      attachment(cookie, recoveryMeeting),
    ]);
    for (const response of reconciled) {
      assert.equal(response.status, 200);
      const state = await response.json();
      assert.equal(state.status, "attached");
      assert.equal(state.expires_at, expiry);
    }
    assert.equal(
      (
        await db.meetingAudio.findUnique({
          where: { meetingId: recoveryMeeting },
        })
      ).audioId,
      uploadId,
    );
    const afterLookup = lookups;
    assert.equal(
      (await (await attachment(cookie, recoveryMeeting)).json()).status,
      "attached",
    );
    assert.equal(lookups, afterLookup);
    await expectError(
      await upload(cookie, "60", { meetingId: recoveryMeeting }),
      409,
      "AUDIO_ALREADY_ATTACHED",
    );
    assert.equal(received.length, writes);
    assert.equal(committed.size, 1);
    rejection = undefined;
    failPersistenceFor = await newMeeting();
    await expectError(
      await upload(cookie, "60", { meetingId: failPersistenceFor }),
      500,
      "INTERNAL_ERROR",
    );
    assert.equal(deletions, 1);
    failPersistenceFor = undefined;
    assert.deepEqual(await readdir(temporary), ["large.wav"]);
    received.length = 0;
    const stagingDirectories = async () =>
      (await readdir(temporary)).filter((name) =>
        name.startsWith("meeting-upload-"),
      );
    async function waitForStaging(count) {
      for (let attempt = 0; attempt < 100; attempt++) {
        if ((await stagingDirectories()).length === count) return;
        await delay(20);
      }
      assert.fail(`Expected ${count} staging directories`);
    }
    function beginMultipart(meetingId) {
      const request = httpRequest(`${api}/api/meetings/${meetingId}/audio`, {
        method: "POST",
        headers: {
          Cookie: cookie,
          Origin: origin,
          "Content-Type": "multipart/form-data; boundary=fixture",
        },
      });
      request.on("error", () => undefined);
      t.after(() => request.destroy());
      request.write(
        '--fixture\r\nContent-Disposition: form-data; name="file"; filename="sample.wav"\r\nContent-Type: audio/wav\r\n\r\npartial',
      );
      return request;
    }
    const disconnected = beginMultipart(await newMeeting());
    const malformed = beginMultipart(await newMeeting());
    await waitForStaging(2);
    await expectError(await upload(cookie), 503, "SERVICE_UNAVAILABLE");
    assert.equal(received.length, 0);
    assert.equal((await stagingDirectories()).length, 2);
    disconnected.destroy();
    await waitForStaging(1);
    const parserFailure = once(malformed, "response");
    malformed.end();
    const [badMultipart] = await parserFailure;
    assert.equal(badMultipart.statusCode, 400);
    badMultipart.resume();
    await waitForStaging(0);
    rejection = "UPLOAD_BUSY";
    const busy = await upload(cookie);
    assert.equal(busy.headers.get("Retry-After"), "2");
    assert.equal((await busy.clone().json()).upload_rejected, true);
    await expectError(busy, 503, "SERVICE_UNAVAILABLE");
    assert.equal(
      await db.meetingAudio.findUnique({ where: { meetingId: id } }),
      null,
    );
    retryAfter = new Date(Date.now() + 10_000).toUTCString();
    const busyWithDate = await upload(cookie);
    const seconds = Number(busyWithDate.headers.get("Retry-After"));
    assert.ok(seconds > 0 && seconds <= 10);
    assert.equal((await busyWithDate.clone().json()).upload_rejected, true);
    await expectError(busyWithDate, 503, "SERVICE_UNAVAILABLE");
    rejection = undefined;
    received.length = 0;
    const responses = await Promise.all([upload(cookie), upload(cookie)]);
    const success = responses.find(({ status }) => status === 201);
    assert.ok(success);
    await expectError(
      responses.find((response) => response !== success),
      409,
      "AUDIO_ALREADY_ATTACHED",
    );
    assert.deepEqual(await success.json(), {
      audio_id: uploadId,
      retention_days: 60,
      expires_at: expiry,
    });
    assert.deepEqual(received, [
      { key, retention: "60", bytes: "synthetic audio" },
    ]);
    await stopApi();
    await startApi(environment);
    await expectError(await upload(cookie), 409, "AUDIO_ALREADY_ATTACHED");
    const saved = await db.meetingAudio.findUniqueOrThrow({
      where: { meetingId: id },
    });
    assert.equal(saved.audioId, uploadId);
    assert.equal(saved.expiresAt.toISOString(), expiry);
    assert.equal(received.length, 1);
    const projection = { expires_at: expiry, retention_days: 60 };
    const active = await (await attachment(cookie)).json();
    assert.deepEqual(active, {
      status: "attached",
      ...projection,
      expires_in_ms: active.expires_in_ms,
    });
    assert.ok(
      Math.abs(active.expires_in_ms - (Date.parse(expiry) - Date.now())) < 2000,
    );
    await db.meetingAudio.update({
      where: { meetingId: id },
      data: { expiresAt: new Date(0) },
    });
    assert.deepEqual(await (await attachment(cookie)).json(), {
      ...projection,
      status: "expired",
      expires_at: new Date(0).toISOString(),
      expires_in_ms: 0,
    });
    await expectError(await attachment(outsider), 404, "MEETING_NOT_FOUND");
  },
);
