import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { createServer } from "node:http";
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
  "protected media streams source bytes and closes interrupted streams",
  { timeout: 20000 },
  async (t) => {
    const id = randomUUID();
    const email = `media-${id}@example.test`;
    const outsiderEmail = `outsider-${id}@example.test`;
    const bytes = Buffer.from("0123456789");
    const key = "synthetic-media-test-key";
    let calls = 0;
    let mode = "normal";
    let disconnected;
    let interrupt;
    const upstream = createServer((req, res) => {
      calls++;
      assert.equal(req.url, `/api/audio/${id}/media?variant=source`);
      assert.equal(req.headers["x-api-key"], key);
      if (mode === "timeout") return;
      if (mode === "expired" || mode === "missing") {
        res.writeHead(mode === "expired" ? 410 : 404, {
          "Content-Type": "application/json",
        });
        res.end(
          JSON.stringify({
            error: {
              code: mode === "expired" ? "AUDIO_EXPIRED" : "AUDIO_NOT_FOUND",
              detail: "internal",
            },
          }),
        );
        return;
      }
      if (mode === "slow") {
        res.writeHead(200, {
          "Content-Type": "audio/wav",
          "Content-Length": bytes.length,
        });
        let offset = 0;
        res.write(bytes.subarray(offset, ++offset));
        const timer = setInterval(() => {
          res.write(bytes.subarray(offset, ++offset));
          if (offset === bytes.length) res.end();
        }, 180);
        res.once("close", () => clearInterval(timer));
        return;
      }
      if (mode === "unavailable") {
        req.socket.destroy();
        return;
      }
      if (mode === "interrupt" || mode === "disconnect" || mode === "stall") {
        res.writeHead(200, {
          "Content-Type": "video/mp4",
          "Content-Length": 40_000_000,
        });
        res.write(bytes);
        if (mode === "interrupt") interrupt = () => res.destroy();
        if (mode !== "interrupt") res.once("close", disconnected);
        return;
      }
      const range = req.headers.range;
      const selections = {
        "bytes=1-3": [1, 3],
        "bytes=8-": [8, 9],
        "bytes=-4": [6, 9],
      };
      const selection = selections[range];
      if (range && !selection) {
        res.writeHead(416, { "Content-Range": "bytes */10" });
        res.end("ignored upstream body");
        return;
      }
      const [first, last] = selection ?? [0, 9];
      res.writeHead(selection ? 206 : 200, {
        "Content-Type": selection ? "video/mp4" : "audio/wav",
        "Accept-Ranges": "bytes",
        "Content-Length": last - first + 1,
        "X-API-Key": key,
        ...(selection && { "Content-Range": `bytes ${first}-${last}/10` }),
      });
      res.end(bytes.subarray(first, last + 1));
    });
    upstream.listen(0, "127.0.0.1");
    await once(upstream, "listening");
    t.after(async () => {
      await stopApi();
      upstream.closeAllConnections();
      await new Promise((resolve) => upstream.close(resolve));
      const where = { email: { in: [email, outsiderEmail] } };
      const users = await db.user.findMany({ where });
      await db.meeting.deleteMany({
        where: { ownerId: { in: users.map((user) => user.id) } },
      });
      await db.user.deleteMany({ where });
      await db.authThrottle.deleteMany();
      await db.$disconnect();
    });
    await startApi({
      APP_AUDIO_ORIGIN: `http://127.0.0.1:${upstream.address().port}`,
      APP_AUDIO_API_KEY: key,
      APP_AUDIO_TIMEOUT_MS: "1000",
      APP_AUDIO_MEDIA_IDLE_TIMEOUT_MS: "750",
    });
    async function account(address) {
      const register = await fetch(`${api}/api/auth/register`, {
        method: "POST",
        headers: { Origin: origin, "Content-Type": "application/json" },
        body: JSON.stringify({
          email: address,
          name: "Media Test",
          password: "synthetic-media-password",
          pilot_code: pilotCode,
        }),
      });
      assert.equal(register.status, 201);
      return {
        id: (await register.json()).id,
        cookie: register.headers.get("set-cookie").split(";")[0],
      };
    }
    const owner = await account(email);
    const outsider = await account(outsiderEmail);
    const meeting = await db.meeting.create({
      data: {
        ownerId: owner.id,
        title: "Media test",
        anchorDate: new Date("2026-12-09"),
      },
    });
    const request = (cookie, range, signal) =>
      fetch(`${api}/api/meetings/${meeting.id}/media`, {
        headers: {
          ...(cookie && { Cookie: cookie }),
          ...(range && { Range: range }),
        },
        signal,
      });
    await expectError(await request(), 401, "AUTH_REQUIRED");
    await expectError(await request(outsider.cookie), 404, "MEETING_NOT_FOUND");
    await expectError(await request(owner.cookie), 404, "AUDIO_NOT_FOUND");
    assert.equal(calls, 0);
    await db.meetingAudio.create({
      data: {
        meetingId: meeting.id,
        audioId: id,
        retentionDays: 30,
        expiresAt: new Date(Date.now() + 600000),
      },
    });
    for (const [range, expected, contentRange] of [
      [undefined, "0123456789", null],
      ["bytes=1-3", "123", "bytes 1-3/10"],
      ["bytes=8-", "89", "bytes 8-9/10"],
      ["bytes=-4", "6789", "bytes 6-9/10"],
    ]) {
      const response = await request(owner.cookie, range);
      assert.equal(response.status, range ? 206 : 200);
      assert.equal(response.headers.get("Content-Range"), contentRange);
      assert.equal(
        response.headers.get("Content-Type"),
        range ? "video/mp4" : "audio/wav",
      );
      assert.equal(
        response.headers.get("Content-Length"),
        String(expected.length),
      );
      assert.equal(response.headers.get("Accept-Ranges"), "bytes");
      assert.equal(response.headers.get("Cache-Control"), "private, no-store");
      assert.equal(response.headers.get("X-API-Key"), null);
      assert.equal(await response.text(), expected);
    }
    for (const range of ["bytes=11-", "bytes=0-1,2-3", "invalid"]) {
      const response = await request(owner.cookie, range);
      assert.equal(response.status, 416);
      assert.equal(response.headers.get("Content-Range"), "bytes */10");
      assert.equal(await response.text(), "");
    }
    for (const failure of ["unavailable", "timeout"]) {
      mode = failure;
      await expectError(
        await request(owner.cookie),
        503,
        "SERVICE_UNAVAILABLE",
      );
    }
    mode = "disconnect";
    const upstreamClosed = new Promise((resolve) => {
      disconnected = resolve;
    });
    const abort = new AbortController();
    const streaming = await request(owner.cookie, undefined, abort.signal);
    assert.equal(streaming.status, 200);
    assert.deepEqual(
      Buffer.from((await streaming.body.getReader().read()).value),
      bytes,
    );
    abort.abort();
    await upstreamClosed;
    mode = "interrupt";
    const interrupted = await request(owner.cookie);
    assert.equal(interrupted.status, 200);
    interrupt();
    await assert.rejects(interrupted.arrayBuffer());

    mode = "slow";
    const slow = await request(owner.cookie);
    assert.equal(slow.status, 200);
    assert.deepEqual(Buffer.from(await slow.arrayBuffer()), bytes);

    mode = "stall";
    const stalledClosed = new Promise((resolve) => {
      disconnected = resolve;
    });
    const stalled = await request(owner.cookie);
    assert.equal(stalled.status, 200);
    await assert.rejects(stalled.arrayBuffer());
    await stalledClosed;

    mode = "expired";
    await expectError(await request(owner.cookie), 410, "AUDIO_EXPIRED");
    mode = "missing";
    await expectError(await request(owner.cookie), 404, "AUDIO_NOT_FOUND");
    const previousCalls = calls;
    await db.meetingAudio.update({
      where: { meetingId: meeting.id },
      data: { expiresAt: new Date(0) },
    });
    await expectError(await request(owner.cookie), 410, "AUDIO_EXPIRED");
    assert.equal(calls, previousCalls);
  },
);
