import "reflect-metadata";
import assert from "node:assert/strict";
import { execFile, spawn } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { once } from "node:events";
import { openAsBlob } from "node:fs";
import { mkdtemp, readFile, readdir, rm } from "node:fs/promises";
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
      stage: "transcription",
      progress: 59,
      error: null,
    });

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
    assert.deepEqual(await readdir(audio.incoming), []);
  },
);
