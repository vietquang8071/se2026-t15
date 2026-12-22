import "reflect-metadata";
import assert from "node:assert/strict";
import { execFile, spawn } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { once } from "node:events";
import { openAsBlob } from "node:fs";
import { mkdtemp, readFile, readdir, rename, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { NestFactory } from "@nestjs/core";
import pg from "pg";
import {
  api,
  databaseUrl,
  db,
  freePort,
  pilotCode,
  startApi,
  stopApi,
} from "../../../api/test/http-fixture.mjs";
import { AppModule } from "../../dist/app.module.js";
import { AudioService } from "../../dist/audio/audio.service.js";
import { createSilentWav } from "../audio/fixtures.mjs";

const run = promisify(execFile);
const digest = (data) => createHash("sha256").update(data).digest("hex");
const web = fileURLToPath(new URL("../../../web/", import.meta.url));

test(
  "real Next rewrite, App API, Audio storage and worker work offline",
  { timeout: 240000 },
  async (t) => {
    const runId = randomUUID().replaceAll("-", "");
    const emails = ["owner", "other"].map(
      (role) => `${role}-${runId}@example.test`,
    );
    const audioDatabase = `audio_${runId}_test`;
    const adminUrl = new URL(databaseUrl);
    adminUrl.pathname = "/postgres";
    adminUrl.search = "";
    const admin = new pg.Client({ connectionString: adminUrl.href });
    const root = await mkdtemp(join(tmpdir(), "app-audio-test-"));
    const key = "synthetic-cross-service-audio-key";
    const webPort = await freePort();
    const webOrigin = `http://127.0.0.1:${webPort}`;
    let audioApp;
    let next;
    let adminConnected = false;
    let databaseCreated = false;
    t.after(async () => {
      try {
        if (next && next.exitCode === null && next.signalCode === null) {
          const exited = once(next, "exit");
          next.kill("SIGTERM");
          const kill = setTimeout(() => next.kill("SIGKILL"), 5000);
          try {
            await exited;
          } finally {
            clearTimeout(kill);
          }
        }
        await stopApi();
        await audioApp?.close();
      } finally {
        try {
          const where = { email: { in: emails } };
          const accounts = await db.user.findMany({ where });
          await db.meeting.deleteMany({
            where: { ownerId: { in: accounts.map(({ id }) => id) } },
          });
          await db.user.deleteMany({ where });
          await db.authThrottle.deleteMany();
        } finally {
          await db.$disconnect();
          if (databaseCreated)
            await admin.query(`DROP DATABASE "${audioDatabase}" WITH (FORCE)`);
          if (adminConnected) await admin.end();
          await rm(root, { force: true, recursive: true });
        }
      }
    });

    await admin.connect();
    adminConnected = true;
    await admin.query(`CREATE DATABASE "${audioDatabase}"`);
    databaseCreated = true;
    adminUrl.pathname = `/${audioDatabase}`;
    const storage = join(root, "media");
    Object.assign(process.env, {
      AUDIO_DATABASE_URL: adminUrl.href,
      AUDIO_STORAGE_DIR: storage,
      AUDIO_API_KEY: key,
      AUDIO_STT_PROVIDER: "assemblyai",
      ASSEMBLYAI_API_KEY: "synthetic-test-provider-disabled",
      OPENAI_API_KEY: "synthetic-test-provider-disabled",
    });
    await run("pnpm", ["db:deploy"], { timeout: 30000 });
    audioApp = await NestFactory.create(AppModule, {
      logger: ["error", "warn"],
    });
    const audio = audioApp.get(AudioService);
    let providerCalls = 0;
    audio.provider = async (_path, signal, beforeCall) => {
      signal.throwIfAborted();
      await beforeCall();
      providerCalls++;
      return {
        segments: [{ speaker: "A", text: "Xin chào", start: 0.05, end: 0.4 }],
      };
    };
    let dropUploadResponse = false;
    let audioUploadPosts = 0;
    let droppedAudioId;
    audioApp.use((req, res, next) => {
      if (req.method === "POST" && req.path === "/api/audio") {
        audioUploadPosts++;
        if (dropUploadResponse) {
          const send = res.json.bind(res);
          res.json = (payload) => {
            if (res.statusCode !== 201) return send(payload);
            assert.equal(req.complete, true);
            assert.equal(res.headersSent, false);
            dropUploadResponse = false;
            droppedAudioId = payload.audio_id;
            // The real controller only serializes its 201 after upload commits.
            res.destroy();
            return res;
          };
        }
      }
      next();
    });
    await audioApp.listen(0, "127.0.0.1");
    await startApi({
      APP_AUDIO_ORIGIN: await audioApp.getUrl(),
      APP_AUDIO_API_KEY: key,
      WEB_ORIGIN: webOrigin,
      SESSION_TTL_SECONDS: "600",
    });

    const webEnv = {
      ...process.env,
      API_ORIGIN: api,
      NODE_ENV: "production",
      NEXT_TELEMETRY_DISABLED: "1",
    };
    try {
      await run("pnpm", ["build"], { cwd: web, env: webEnv, timeout: 120000 });
    } catch (error) {
      throw new Error(`Next build failed: ${error.stdout}\n${error.stderr}`, {
        cause: error,
      });
    }
    const nextBin = join(web, "node_modules/next/dist/bin/next");
    next = spawn(
      process.execPath,
      [nextBin, "start", "--hostname", "127.0.0.1", "--port", String(webPort)],
      {
        cwd: web,
        env: webEnv,
        stdio: ["ignore", "inherit", "inherit"],
      },
    );
    let ready = false;
    for (let attempt = 0; attempt < 100; attempt++) {
      assert.equal(next.exitCode, null);
      const health = await fetch(`${webOrigin}/sign-in`, {
        signal: AbortSignal.timeout(1000),
      }).catch(() => null);
      await health?.body?.cancel();
      if (health?.ok) {
        ready = true;
        break;
      }
      await delay(50);
    }
    assert.ok(ready, "Next server did not become ready");

    const json = { "Content-Type": "application/json", Origin: webOrigin };
    async function register(email) {
      const response = await fetch(`${webOrigin}/api/auth/register`, {
        method: "POST",
        headers: json,
        body: JSON.stringify({
          email,
          name: "Integration Test",
          password: "synthetic-integration-password",
          pilot_code: pilotCode,
        }),
      });
      assert.equal(response.status, 201, await response.clone().text());
      return response.headers.get("set-cookie").split(";")[0];
    }
    const owner = await register(emails[0]);
    const other = await register(emails[1]);
    const created = await fetch(`${webOrigin}/api/meetings`, {
      method: "POST",
      headers: { ...json, Cookie: owner },
      body: JSON.stringify({
        title: "Synthetic recording",
        anchor_date: "2026-12-09",
      }),
    });
    assert.equal(created.status, 201);
    const { id } = await created.json();
    const meeting = `${webOrigin}/api/meetings/${id}`;
    const wav = join(root, "synthetic.wav");
    await createSilentWav(wav, 11 * 1024 * 1024);
    const original = await readFile(wav);
    const body = new FormData();
    body.set("retention_days", "30");
    body.set(
      "file",
      await openAsBlob(wav, { type: "audio/wav" }),
      "synthetic.wav",
    );
    const headers = { Origin: webOrigin, Cookie: owner };
    const upload = await fetch(`${meeting}/audio`, {
      method: "POST",
      headers,
      body,
    });
    assert.equal(upload.status, 201, await upload.clone().text());
    const uploaded = await upload.json();
    const row = await db.meetingAudio.findUniqueOrThrow({
      where: { meetingId: id },
    });
    assert.equal(row.audioId, uploaded.audio_id);
    assert.equal(row.expiresAt.toISOString(), uploaded.expires_at);
    assert.equal(row.retentionDays, 30);
    assert.equal(
      digest(await readFile(join(storage, row.audioId, "source"))),
      digest(original),
    );

    const start = await fetch(`${meeting}/processing`, {
      method: "POST",
      headers,
    });
    assert.equal(start.status, 202, await start.clone().text());
    const initial = await start.json();
    let worker;
    for (let attempt = 0; attempt < 200; attempt++) {
      worker = await audio.db.audioJob.findUnique({
        where: { audioId: row.audioId },
      });
      if (["completed", "failed"].includes(worker?.status)) break;
      await delay(100);
    }
    assert.equal(worker?.status, "completed", worker?.errorCode);
    assert.equal(providerCalls, 1);
    const poll = await fetch(`${meeting}/processing`, { headers });
    assert.equal(poll.status, 200);
    assert.deepEqual(await poll.json(), {
      job_id: initial.job_id,
      status: "running",
      stage: "extraction",
      progress: 60,
      error: null,
    });

    // Polling pins Revision 1 before any transcript endpoint is called.
    const pinned = await db.processingJob.findUniqueOrThrow({
      where: { meetingId: id },
    });
    assert.ok(pinned.transcriptRevisionId);
    // Create Revision 2 with per-segment speaker split and text edit via Next.js rewrite.
    const rev1Res = await fetch(`${meeting}/transcript`, { headers });
    assert.equal(rev1Res.status, 200, await rev1Res.clone().text());
    const rev1 = await rev1Res.json();
    assert.equal(rev1.revision_number, 1);
    assert.equal(rev1.revision_id, pinned.transcriptRevisionId);
    assert.equal(rev1.segments.length, 1);
    assert.equal(rev1.segments[0].text, "Xin chào");

    const rev2Res = await fetch(`${meeting}/transcript/revisions`, {
      method: "POST",
      headers: { ...json, Cookie: owner },
      body: JSON.stringify({
        base_revision_id: rev1.revision_id,
        segment_edits: [
          {
            segment_id: rev1.segments[0].id,
            speaker: "speaker_2",
            speaker_name: "Thành viên B",
            text: "Xin chào nhóm dự án",
          },
        ],
      }),
    });
    assert.equal(rev2Res.status, 201, await rev2Res.clone().text());
    const rev2 = await rev2Res.json();
    assert.equal(rev2.revision_number, 2);
    assert.equal(rev2.parent_revision_id, rev1.revision_id);
    assert.equal(rev2.segments[0].speaker, "speaker_2");
    assert.equal(rev2.segments[0].text, "Xin chào nhóm dự án");
    assert.equal(rev2.segments[0].start, rev1.segments[0].start);
    assert.equal(rev2.segments[0].end, rev1.segments[0].end);

    // Revision 1 in App and raw transcript in Audio Service remain immutable
    const rev1Check = await (
      await fetch(
        `${meeting}/transcript?revision_id=${encodeURIComponent(rev1.revision_id)}`,
        { headers },
      )
    ).json();
    assert.equal(rev1Check.segments[0].text, "Xin chào");
    const audioDirect = await audio.transcript(row.audioId);
    assert.equal(audioDirect.segments[0].text, "Xin chào");

    const full = await fetch(`${meeting}/media`, { headers });
    assert.equal(full.status, 200);
    assert.equal(
      digest(Buffer.from(await full.arrayBuffer())),
      digest(original),
    );
    const partial = await fetch(`${meeting}/media`, {
      headers: { ...headers, Range: "bytes=0-1023" },
    });
    assert.equal(partial.status, 206);
    assert.equal(
      partial.headers.get("Content-Range"),
      `bytes 0-1023/${original.length}`,
    );
    assert.deepEqual(
      Buffer.from(await partial.arrayBuffer()),
      original.subarray(0, 1024),
    );
    const suffix = await fetch(`${meeting}/media`, {
      headers: { ...headers, Range: "bytes=-512" },
    });
    assert.equal(suffix.status, 206);
    assert.equal(
      suffix.headers.get("Content-Range"),
      `bytes ${original.length - 512}-${original.length - 1}/${original.length}`,
    );
    assert.deepEqual(
      Buffer.from(await suffix.arrayBuffer()),
      original.subarray(original.length - 512),
    );
    for (const invalidRange of ["bytes=999999999-", "bytes=-0"]) {
      const unsatisfiable = await fetch(`${meeting}/media`, {
        headers: { ...headers, Range: invalidRange },
      });
      assert.equal(unsatisfiable.status, 416, invalidRange);
      assert.equal(
        unsatisfiable.headers.get("Content-Range"),
        `bytes */${original.length}`,
      );
      assert.equal((await unsatisfiable.arrayBuffer()).byteLength, 0);
    }
    const forbidden = await fetch(`${meeting}/media`, {
      headers: { Cookie: other },
    });
    assert.equal(forbidden.status, 404);
    await forbidden.body.cancel();

    await db.meetingAudio.update({
      where: { meetingId: id },
      data: { expiresAt: new Date(0) },
    });
    const expired = await fetch(`${meeting}/media`, { headers });
    assert.equal(expired.status, 410);
    await expired.body.cancel();
    await audio.db.audioAsset.update({
      where: { id: row.audioId },
      data: { expiresAt: new Date(0) },
    });
    await audio.cleanup();
    assert.equal(
      await audio.db.audioAsset.findUnique({ where: { id: row.audioId } }),
      null,
    );

    // AUD-03 & AUD-04: 60-day MP4 with audio_start_sec offset, source-timeline
    // transcript alignment, open-ended/invalid Range proxy and cross-service expiry.
    const offsetMp4 = join(root, "offset.mp4");
    await run(
      "ffmpeg",
      [
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=black:size=16x16:rate=10:duration=1",
        "-itsoffset",
        "0.25",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=16000:duration=0.5",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-shortest",
        offsetMp4,
      ],
      { timeout: 15000 },
    );
    const mp4Original = await readFile(offsetMp4);
    const createdMp4Meeting = await fetch(`${webOrigin}/api/meetings`, {
      method: "POST",
      headers: { ...json, Cookie: owner },
      body: JSON.stringify({
        title: "MP4 offset meeting",
        anchor_date: "2026-12-10",
      }),
    });
    assert.equal(createdMp4Meeting.status, 201);
    const { id: mp4MeetingId } = await createdMp4Meeting.json();
    const mp4Meeting = `${webOrigin}/api/meetings/${mp4MeetingId}`;
    const mp4Body = new FormData();
    mp4Body.set("retention_days", "60");
    mp4Body.set(
      "file",
      await openAsBlob(offsetMp4, { type: "video/mp4" }),
      "offset.mp4",
    );
    const mp4Upload = await fetch(`${mp4Meeting}/audio`, {
      method: "POST",
      headers,
      body: mp4Body,
    });
    assert.equal(mp4Upload.status, 201, await mp4Upload.clone().text());
    const mp4Uploaded = await mp4Upload.json();
    const mp4Row = await db.meetingAudio.findUniqueOrThrow({
      where: { meetingId: mp4MeetingId },
    });
    assert.equal(mp4Row.retentionDays, 60);
    assert.equal(mp4Row.expiresAt.toISOString(), mp4Uploaded.expires_at);
    const mp4Asset = await audio.db.audioAsset.findUniqueOrThrow({
      where: { id: mp4Row.audioId },
    });
    assert.equal(
      mp4Asset.expiresAt.getTime() - mp4Asset.createdAt.getTime(),
      60 * 86400_000,
    );

    const mp4Start = await fetch(`${mp4Meeting}/processing`, {
      method: "POST",
      headers,
    });
    assert.equal(mp4Start.status, 202);
    let mp4Worker;
    for (let attempt = 0; attempt < 200; attempt++) {
      mp4Worker = await audio.db.audioJob.findUnique({
        where: { audioId: mp4Row.audioId },
      });
      if (["completed", "failed"].includes(mp4Worker?.status)) break;
      await delay(100);
    }
    assert.equal(mp4Worker?.status, "completed", mp4Worker?.errorCode);
    assert.equal(providerCalls, 2);
    const persistedMp4Transcript = (
      await audio.db.audioAsset.findUniqueOrThrow({
        where: { id: mp4Row.audioId },
      })
    ).transcript;
    assert.equal(persistedMp4Transcript.schema_version, 2);
    assert.ok(persistedMp4Transcript.source_audio_start_sec > 0);
    assert.ok(
      Math.abs(
        persistedMp4Transcript.segments[0].start -
          (0.05 + persistedMp4Transcript.source_audio_start_sec),
      ) < 1e-9,
    );

    const mp4Full = await fetch(`${mp4Meeting}/media`, { headers });
    assert.equal(mp4Full.status, 200);
    assert.equal(mp4Full.headers.get("Content-Type"), "video/mp4");
    assert.equal(
      digest(Buffer.from(await mp4Full.arrayBuffer())),
      digest(mp4Original),
    );
    const mp4OpenRange = await fetch(`${mp4Meeting}/media`, {
      headers: { ...headers, Range: "bytes=64-" },
    });
    assert.equal(mp4OpenRange.status, 206);
    assert.equal(
      mp4OpenRange.headers.get("Content-Range"),
      `bytes 64-${mp4Original.length - 1}/${mp4Original.length}`,
    );
    assert.deepEqual(
      Buffer.from(await mp4OpenRange.arrayBuffer()),
      mp4Original.subarray(64),
    );
    const mp4InvalidRange = await fetch(`${mp4Meeting}/media`, {
      headers: { ...headers, Range: "bytes=20-10" },
    });
    assert.equal(mp4InvalidRange.status, 416);
    assert.equal(
      mp4InvalidRange.headers.get("Content-Range"),
      `bytes */${mp4Original.length}`,
    );
    assert.equal((await mp4InvalidRange.arrayBuffer()).byteLength, 0);

    // Upstream Audio expiry denies App playback immediately, and physical cleanup
    // purges Audio transcript/jobs while App meeting metadata remains accessible.
    await audio.db.audioAsset.update({
      where: { id: mp4Row.audioId },
      data: { expiresAt: new Date(0) },
    });
    const upstreamExpired = await fetch(`${mp4Meeting}/media`, { headers });
    assert.equal(upstreamExpired.status, 410);
    await upstreamExpired.body.cancel();
    await audio.cleanup();
    assert.equal(
      await audio.db.audioAsset.findUnique({ where: { id: mp4Row.audioId } }),
      null,
    );
    assert.equal(
      await audio.db.audioJob.count({ where: { audioId: mp4Row.audioId } }),
      0,
    );
    const upstreamPurged = await fetch(`${mp4Meeting}/media`, { headers });
    assert.equal(upstreamPurged.status, 410);
    const purgedAtAudio = await fetch(
      `${await audioApp.getUrl()}/api/audio/${mp4Row.audioId}/media`,
      {
        headers: { "X-API-Key": key },
      },
    );
    assert.equal(purgedAtAudio.status, 404);
    await purgedAtAudio.body.cancel();
    await upstreamPurged.body.cancel();
    await db.meetingAudio.update({
      where: { meetingId: mp4MeetingId },
      data: { expiresAt: new Date(0) },
    });
    assert.equal((await fetch(`${mp4Meeting}/media`, { headers })).status, 410);
    assert.equal(
      (await fetch(`${mp4Meeting}/processing`, { headers })).status,
      410,
    );
    const survivingMeeting = await fetch(mp4Meeting, { headers });
    assert.equal(survivingMeeting.status, 200);
    assert.equal((await survivingMeeting.json()).id, mp4MeetingId);

    await t.test(
      "reconciles one real Audio commit after the 201 is lost",
      async () => {
        async function request(label, url, options) {
          try {
            return await fetch(url, options);
          } catch (error) {
            const code = error.cause?.code;
            const reason =
              typeof code === "string" && /^[A-Z0-9_]{1,40}$/.test(code)
                ? code
                : "fetch failed";
            throw new Error(
              `${label}: ${reason}; Audio POST count=${audioUploadPosts}, 201 dropped=${droppedAudioId !== undefined}`,
            );
          }
        }
        const createdRecovery = await request(
          "create recovery meeting",
          `${webOrigin}/api/meetings`,
          {
            method: "POST",
            headers: { ...json, Cookie: owner },
            body: JSON.stringify({
              title: "Lost Audio response",
              anchor_date: "2026-12-11",
            }),
          },
        );
        assert.equal(createdRecovery.status, 201);
        const { id: recoveryId } = await createdRecovery.json();
        const endpoint = `${webOrigin}/api/meetings/${recoveryId}`;
        const uploadAgain = (label) =>
          request(label, `${endpoint}/audio`, {
            method: "POST",
            headers,
            body,
          });
        const attachment = (label) =>
          request(label, `${endpoint}/audio`, { headers });
        const countBefore = await audio.db.audioAsset.count();
        const postsBefore = audioUploadPosts;

        dropUploadResponse = true;
        const lost = await uploadAgain(
          "initial upload with lost Audio response",
        );
        assert.equal(
          lost.status,
          503,
          "initial upload with lost Audio response",
        );
        const error = await lost.json();
        assert.equal(error.code, "SERVICE_UNAVAILABLE");
        assert.equal(error.upload_rejected, undefined);
        const reserved = await db.meetingAudio.findUniqueOrThrow({
          where: { meetingId: recoveryId },
        });
        assert.equal(reserved.audioId, null);
        assert.equal(reserved.expiresAt, null);
        assert.equal(droppedAudioId, reserved.uploadId);
        assert.equal(await audio.db.audioAsset.count(), countBefore + 1);
        const asset = await audio.db.audioAsset.findUniqueOrThrow({
          where: { id: reserved.uploadId },
        });
        const blocked = await uploadAgain("duplicate upload while reserved");
        assert.equal(blocked.status, 409, "duplicate upload while reserved");
        assert.equal((await blocked.json()).code, "AUDIO_ALREADY_ATTACHED");

        const denied = await request(
          "outsider attachment lookup",
          `${endpoint}/audio`,
          {
            headers: { Cookie: other },
          },
        );
        assert.equal(denied.status, 404);
        await denied.body.cancel();
        const source = join(storage, asset.sourceKey);
        const aside = join(storage, asset.id, "source-away");
        await rename(source, aside);
        try {
          const unavailable = await attachment(
            "reconcile while source is missing",
          );
          assert.equal(unavailable.status, 200);
          assert.deepEqual(await unavailable.json(), { status: "reserved" });
          assert.equal(
            (
              await db.meetingAudio.findUniqueOrThrow({
                where: { meetingId: recoveryId },
              })
            ).audioId,
            null,
          );
        } finally {
          await rename(aside, source);
        }

        for (const response of await Promise.all([
          attachment("first concurrent reconciliation"),
          attachment("second concurrent reconciliation"),
        ])) {
          assert.equal(response.status, 200);
          const observed = await response.json();
          assert.equal(observed.status, "attached");
          assert.equal(observed.expires_at, asset.expiresAt.toISOString());
        }
        assert.equal(
          (await (await attachment("repeat reconciliation")).json()).status,
          "attached",
        );
        const attached = await db.meetingAudio.findUniqueOrThrow({
          where: { meetingId: recoveryId },
        });
        assert.equal(attached.audioId, asset.id);
        const media = await request(
          "read reconciled media range",
          `${endpoint}/media`,
          {
            headers: { ...headers, Range: "bytes=0-1023" },
          },
        );
        assert.equal(media.status, 206);
        assert.equal(media.headers.get("Content-Type"), "audio/wav");
        assert.equal(
          media.headers.get("Content-Range"),
          `bytes 0-1023/${original.length}`,
        );
        assert.deepEqual(
          Buffer.from(await media.arrayBuffer()),
          original.subarray(0, 1024),
        );
        const repeated = await uploadAgain(
          "duplicate upload after reconciliation",
        );
        assert.equal(
          repeated.status,
          409,
          "duplicate upload after reconciliation",
        );
        assert.equal((await repeated.json()).code, "AUDIO_ALREADY_ATTACHED");
        assert.equal(audioUploadPosts, postsBefore + 1);
        assert.equal(await audio.db.audioAsset.count(), countBefore + 1);
        assert.equal(providerCalls, 2);
      },
    );

    assert.deepEqual(await readdir(audio.incoming), []);
  },
);
