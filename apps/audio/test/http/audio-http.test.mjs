import "reflect-metadata";
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import {
  mkdir,
  mkdtemp,
  readFile,
  readdir,
  rm,
  access,
  writeFile,
} from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { randomBytes, randomUUID } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";
import pg from "pg";
import { NestFactory } from "@nestjs/core";
import { AppModule } from "../../dist/app.module.js";
import { AudioService } from "../../dist/audio/audio.service.js";
import { generateAudioFixtures, createSilentWav } from "../audio/fixtures.mjs";

let app, service, base, root, fixtures, admin;
const database = `audio_test_${process.pid}_${randomBytes(4).toString("hex")}`;
const headers = { "X-API-Key": "audio-http-test-key-at-least-24-characters" };
const fakeProvider = async (_path, signal, beforeCall) => {
  signal.throwIfAborted();
  await beforeCall();
  return {
    segments: [{ speaker: "A", text: "Xin chào", start: 0.05, end: 0.4 }],
  };
};

async function start() {
  app = await NestFactory.create(AppModule, { logger: false });
  await app.listen(0, "127.0.0.1");
  service = app.get(AudioService);
  service.provider = fakeProvider;
  base = await app.getUrl();
}

before(async () => {
  root = await mkdtemp(join(tmpdir(), "audio-http-"));
  fixtures = await generateAudioFixtures(root);
  const url = new URL(
    process.env.AUDIO_DATABASE_URL ?? process.env.DATABASE_URL,
  );
  url.pathname = "/postgres";
  admin = new pg.Client({ connectionString: url.toString() });
  await admin.connect();
  await admin.query(`CREATE DATABASE "${database}"`);
  url.pathname = `/${database}`;
  process.env.AUDIO_DATABASE_URL = url.toString();
  process.env.AUDIO_STORAGE_DIR = join(root, "media");
  process.env.AUDIO_API_KEY = headers["X-API-Key"];
  process.env.AUDIO_STT_PROVIDER = "assemblyai";
  process.env.ASSEMBLYAI_API_KEY = "offline-test-no-real-provider";
  process.env.OPENAI_API_KEY = "offline-test-no-real-provider";
  const db = new pg.Client({ connectionString: url.toString() });
  await db.connect();
  await db.query(
    await readFile(
      new URL(
        "../../prisma/migrations/20261025113317_init_audio_service/migration.sql",
        import.meta.url,
      ),
      "utf8",
    ),
  );
  await db.end();
  await start();
});

after(async () => {
  if (app) await app.close();
  if (admin) {
    await admin.query(`DROP DATABASE IF EXISTS "${database}" WITH (FORCE)`);
    await admin.end();
  }
  if (root) await rm(root, { recursive: true, force: true });
});

function request(path, options = {}) {
  return fetch(base + path, {
    ...options,
    headers: { ...headers, ...options.headers },
  });
}
async function upload(
  path = fixtures.wav,
  filename = "meeting.wav",
  retention = "30",
  uploadId,
) {
  const form = new FormData();
  form.set("file", new Blob([await readFile(path)]), filename);
  if (retention !== undefined) form.set("retention_days", retention);
  return request("/api/audio", {
    method: "POST",
    body: form,
    headers: uploadId ? { "X-Audio-Upload-Id": uploadId } : undefined,
  });
}
test("caller-provided upload identity is validated and cannot replace a source", async () => {
  const invalid = await upload(fixtures.wav, "identity.wav", "30", "invalid");
  assert.equal(invalid.status, 400);
  assert.equal((await invalid.json()).error.code, "INVALID_UPLOAD_ID");

  const id = randomUUID();
  const initial = await upload(fixtures.wav, "identity.wav", "30", id);
  assert.equal(initial.status, 201);
  assert.equal((await initial.json()).audio_id, id);
  const duplicate = await upload(fixtures.wav, "different.wav", "60", id);
  assert.equal(duplicate.status, 500);
  const metadata = await request(`/api/audio/${id}`);
  assert.equal(metadata.status, 200);
  assert.equal((await metadata.json()).retention_days, 30);
  assert.equal((await request(`/api/audio/${id}/media`)).status, 200);
  assert.equal(
    (await request(`/api/audio/${id}`, { method: "DELETE" })).status,
    204,
  );
});

test("upload preserves the source when PostgreSQL commits but acknowledgement is lost", async (t) => {
  const id = randomUUID();
  const db = service.db;
  const fault = new Proxy(
    {},
    {
      get(_target, property) {
        if (property === "$transaction") {
          return async (...args) => {
            await db.$transaction(...args);
            throw new Error("synthetic lost database acknowledgement");
          };
        }
        return db[property];
      },
    },
  );
  const injected = t.mock.getter(service, "db", () => fault);
  assert.equal((await upload(fixtures.wav, "lost.wav", "30", id)).status, 500);
  injected.mock.restore();
  assert.equal(await db.audioAsset.count({ where: { id } }), 1);
  assert.deepEqual(
    await readFile(join(service.root, id, "source")),
    await readFile(fixtures.wav),
  );
  assert.equal((await request(`/api/audio/${id}`)).status, 200);
  const media = await request(`/api/audio/${id}/media`);
  assert.equal(media.status, 200);
  await media.arrayBuffer();
  assert.equal(
    (await request(`/api/audio/${id}`, { method: "DELETE" })).status,
    204,
  );
});

test("upload cleans up when the database rejects the insert before commit", async () => {
  const id = randomUUID();
  const db = service.db;
  await db.$executeRaw`ALTER TABLE "AudioAsset" ADD CONSTRAINT upload_fixture_rejected CHECK ("originalName" <> 'rejected.wav')`;
  try {
    assert.equal(
      (await upload(fixtures.wav, "rejected.wav", "30", id)).status,
      500,
    );
    assert.equal(await db.audioAsset.count({ where: { id } }), 0);
    assert.deepEqual(await readdir(service.incoming), []);
    await assert.rejects(access(join(service.root, id)), { code: "ENOENT" });
  } finally {
    await db.$executeRaw`ALTER TABLE "AudioAsset" DROP CONSTRAINT upload_fixture_rejected`;
  }
});

test("startup waits for unresolved inserts before sweeping upload sources", async () => {
  const id = randomUUID();
  const orphan = randomUUID();
  const committedPath = join(service.root, id, "source");
  const orphanDirectory = join(service.root, orphan);
  await app.close();
  await mkdir(join(service.root, id));
  await mkdir(orphanDirectory);
  const wav = await readFile(fixtures.wav);
  await writeFile(committedPath, wav);
  await writeFile(join(orphanDirectory, "source"), wav);
  const writer = new pg.Client({
    connectionString: process.env.AUDIO_DATABASE_URL,
  });
  await writer.connect();
  let starting;
  try {
    await writer.query("BEGIN");
    await writer.query(
      `INSERT INTO "AudioAsset" ("id", "originalName", "sourceKey", "metadata", "retentionDays", "expiresAt")
       VALUES ($1, 'pending.wav', $2, $3, 30, NOW() + INTERVAL '30 days')`,
      [id, `${id}/source`, { size_bytes: wav.length, mime_type: "audio/wav" }],
    );
    starting = start();
    // Observe the actual PostgreSQL lock wait before committing the insert.
    let waiting = false;
    for (let attempt = 0; attempt < 100; attempt++) {
      const { rowCount } = await admin.query(
        `SELECT 1 FROM pg_stat_activity
         WHERE datname = $1 AND wait_event_type = 'Lock'
           AND query LIKE '%LOCK TABLE "AudioAsset" IN SHARE MODE%'`,
        [database],
      );
      if (rowCount) {
        waiting = true;
        break;
      }
      await delay(25);
    }
    assert.ok(waiting, "startup orphan sweep must wait for the pending insert");
    await writer.query("COMMIT");
  } finally {
    await writer.end();
    await starting;
  }
  assert.deepEqual(await readFile(committedPath), wav);
  await assert.rejects(access(orphanDirectory), { code: "ENOENT" });
  assert.equal((await request(`/api/audio/${id}`)).status, 200);
  assert.equal(
    (await request(`/api/audio/${id}`, { method: "DELETE" })).status,
    204,
  );
});

async function poll(id) {
  for (let i = 0; i < 100; i++) {
    const result = await (await request(`/api/audio/jobs/${id}`)).json();
    if (["completed", "failed"].includes(result.status)) return result;
    await delay(100);
  }
  throw new Error("job polling timeout");
}

test("audio service runs independently and rejects unauthenticated upload/metadata", async () => {
  assert.equal((await (await fetch(base + "/health")).json()).service, "audio");
  assert.equal((await fetch(base + "/api/audio/invalid")).status, 401);
  assert.equal(
    (await fetch(base + "/api/audio", { method: "POST" })).status,
    401,
  );
});

test("HTTP upload and worker pipeline support all five formats and persist UTC 30/60-day metadata without leaking storage paths", async () => {
  for (const [index, extension] of [
    "wav",
    "mp3",
    "m4a",
    "webm",
    "mp4",
  ].entries()) {
    const retention = index % 2 === 0 ? "60" : "30";
    const response = await upload(
      fixtures[extension],
      `meeting.${extension}`,
      retention,
    );
    assert.equal(response.status, 201);
    const data = await response.json();
    assert.equal(data.process_preconditions, true);
    assert.equal(
      new Date(data.expires_at) - new Date(data.created_at),
      Number(retention) * 86400000,
    );
    assert.equal(data.source.format, extension);
    assert.ok(!JSON.stringify(data).includes(root));
    const path = `/api/audio/${data.audio_id}`;
    assert.equal((await request(path)).status, 200);
    const started = await (
      await request(`${path}/process`, {
        method: "POST",
        headers: { "X-Audio-Process-If": "new" },
      })
    ).json();
    const job = await poll(started.job_id);
    assert.equal(job.status, "completed", `${extension}: ${job.error}`);
    const transcript = await (await request(`${path}/transcript`)).json();
    assert.equal(transcript.schema_version, 2);
    assert.equal(transcript.segments.length, 1);
    assert.equal(
      (await request(`${path}/media?variant=normalized`)).status,
      200,
    );
    assert.equal((await request(path, { method: "DELETE" })).status, 204);
  }
});

test("invalid retention, malformed media, empty/over-60m files, malformed multipart and busy admission return contract errors without leftovers", async () => {
  const beforeCount = await service.db.audioAsset.count();
  for (const retention of ["", "31", "30.0", "-1"])
    assert.equal((await upload(fixtures.wav, "x.wav", retention)).status, 400);
  assert.equal((await upload(fixtures.wav, "fake.mp3")).status, 415);
  assert.equal((await upload(fixtures.noAudioMp4, "silent.mp4")).status, 422);
  assert.equal((await request("/api/audio", { method: "POST" })).status, 400);
  assert.equal((await request("/api/audio/invalid")).status, 404);

  const emptyBlobResponse = await request("/api/audio", {
    method: "POST",
    body: (() => {
      const form = new FormData();
      form.set("file", new Blob([]), "empty.wav");
      form.set("retention_days", "30");
      return form;
    })(),
  });
  assert.equal(emptyBlobResponse.status, 400);
  assert.equal((await emptyBlobResponse.json()).error.code, "EMPTY_AUDIO");

  const overSixtyMin = join(root, "over-60m.wav");
  await createSilentWav(overSixtyMin, 3601 * 8000 * 2, 8000);
  const tooLongResponse = await upload(overSixtyMin, "over-60m.wav", "30");
  assert.equal(tooLongResponse.status, 422);
  assert.equal((await tooLongResponse.json()).error.code, "AUDIO_TOO_LONG");
  await rm(overSixtyMin, { force: true });

  for (const [contentType, body] of [
    ["multipart/form-data", "missing-boundary-payload"],
    [
      "multipart/form-data; boundary=brokenboundary",
      '--brokenboundary\r\nContent-Disposition: form-data; name="file"; filename="cut.wav"\r\nContent-Type: audio/wav\r\n\r\ntruncated',
    ],
  ]) {
    const malformed = await request("/api/audio", {
      method: "POST",
      headers: { "Content-Type": contentType },
      body,
    });
    assert.equal(malformed.status, 400);
    assert.equal((await malformed.json()).error.code, "INVALID_MULTIPART");
  }

  service.uploads = 2;
  try {
    const busy = await upload(fixtures.wav, "busy.wav", "30");
    assert.equal(busy.status, 429);
    assert.equal(busy.headers.get("retry-after"), "2");
    assert.equal((await busy.json()).error.code, "UPLOAD_BUSY");
  } finally {
    service.uploads = 0;
  }

  assert.equal(await service.db.audioAsset.count(), beforeCount);
  assert.deepEqual(await readdir(service.incoming), []);
});

test("MP4 audio start offset is applied exactly once to v2 segments", async () => {
  const uploaded = await (
    await upload(fixtures.offsetMp4, "offset.mp4")
  ).json();
  assert.ok(uploaded.source.audio_start_sec > 0);
  const path = `/api/audio/${uploaded.audio_id}`;
  const started = await (
    await request(path + "/process", { method: "POST" })
  ).json();
  const job = await poll(started.job_id);
  assert.equal(job.status, "completed", job.error);
  const transcript = await (await request(path + "/transcript")).json();
  assert.equal(transcript.schema_version, 2);
  assert.equal(
    transcript.source_audio_start_sec,
    uploaded.source.audio_start_sec,
  );
  assert.ok(
    Math.abs(
      transcript.segments[0].start - (0.05 + uploaded.source.audio_start_sec),
    ) < 1e-9,
  );
  assert.ok(
    Math.abs(
      transcript.segments[0].end - (0.4 + uploaded.source.audio_start_sec),
    ) < 1e-9,
  );
  await request(path, { method: "DELETE" });
});

test("HTTP honors the inclusive 100 MB limit and removes oversized temporary uploads", async () => {
  const source = join(root, "limit.wav");
  await createSilentWav(source, 100_000_000 - 44, 25000);
  const response = await upload(source, "limit.wav");
  assert.equal(response.status, 201);
  const asset = await response.json();
  assert.equal(asset.source.size_bytes, 100_000_000);
  await request(`/api/audio/${asset.audio_id}`, { method: "DELETE" });
  await createSilentWav(source, 100_000_002 - 44, 25000);
  assert.equal((await upload(source, "limit.wav")).status, 413);
  assert.deepEqual(await readdir(service.incoming), []);
  await rm(source);
});

test("process is idempotent, job completes, speaker edits persist and every export downloads", async () => {
  const uploaded = await (await upload()).json();
  const path = `/api/audio/${uploaded.audio_id}`;
  assert.equal((await request(path + "/transcript")).status, 409);
  const results = await Promise.all(
    Array.from({ length: 3 }, () =>
      request(path + "/process", { method: "POST" }).then((r) => r.json()),
    ),
  );
  assert.ok(results.every((r) => r.job_id === results[0].job_id));
  const job = await poll(results[0].job_id);
  assert.equal(job.status, "completed", job.error);
  assert.equal(job.provider_calls, 1);
  const transcript = await (await request(path + "/transcript")).json();
  assert.equal(transcript.text, "Xin chào");
  assert.equal(transcript.schema_version, 2);
  assert.equal("words" in transcript.segments[0], false);
  assert.equal(transcript.segments[0].speaker, "speaker_1");
  assert.equal(
    (
      await request(path + "/speakers/speaker_1", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: "Sơn" }),
      })
    ).status,
    200,
  );
  assert.equal(
    (
      await request(path + "/speakers/speaker_1", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: "\n" }),
      })
    ).status,
    400,
  );
  assert.equal(
    (await (await request(path + "/transcript")).json()).speakers[0].name,
    "Sơn",
  );
  for (const format of ["json", "txt", "srt", "md", "xlsx", "pdf"]) {
    const response = await request(path + `/export?format=${format}`);
    assert.equal(response.status, 200);
    assert.ok((await response.arrayBuffer()).byteLength > 0);
  }
  for (const invalidExport of [
    "?format=",
    "?format=toString",
    "?format=constructor",
    "?format=json&format=md",
    "?format[]=json",
  ]) {
    const badExport = await request(path + `/export${invalidExport}`);
    assert.equal(badExport.status, 400);
    assert.equal((await badExport.json()).error.code, "INVALID_EXPORT_FORMAT");
  }
  const sourceBytes = await readFile(fixtures.wav);
  const range = await request(path + "/media", {
    headers: { Range: "bytes=0-15" },
  });
  assert.equal(range.status, 206);
  assert.deepEqual(
    Buffer.from(await range.arrayBuffer()),
    sourceBytes.subarray(0, 16),
  );
  const openEnded = await request(path + "/media", {
    headers: { Range: "bytes=24-" },
  });
  assert.equal(openEnded.status, 206);
  assert.equal(
    openEnded.headers.get("content-range"),
    `bytes 24-${sourceBytes.length - 1}/${sourceBytes.length}`,
  );
  assert.deepEqual(
    Buffer.from(await openEnded.arrayBuffer()),
    sourceBytes.subarray(24),
  );
  const suffixRange = await request(path + "/media", {
    headers: { Range: "bytes=-16" },
  });
  assert.equal(suffixRange.status, 206);
  assert.deepEqual(
    Buffer.from(await suffixRange.arrayBuffer()),
    sourceBytes.subarray(sourceBytes.length - 16),
  );
  const headMedia = await request(path + "/media", { method: "HEAD" });
  assert.equal(headMedia.status, 200);
  assert.equal(
    headMedia.headers.get("content-length"),
    String(sourceBytes.length),
  );
  assert.equal((await headMedia.arrayBuffer()).byteLength, 0);
  assert.equal((await request(path + "/media?variant=normalized")).status, 200);
  assert.equal((await request(path + "/media?variant=")).status, 400);
  for (const invalidRange of [
    "bytes=1000000000-",
    "bytes=-0",
    "bytes=20-10",
    "bytes=0-3, 4-7",
    "items=0-10",
  ]) {
    const rejected = await request(path + "/media", {
      headers: { Range: invalidRange },
    });
    assert.equal(rejected.status, 416, invalidRange);
    assert.equal(
      rejected.headers.get("content-range"),
      `bytes */${sourceBytes.length}`,
    );
    assert.equal((await rejected.arrayBuffer()).byteLength, 0);
  }
  await app.close();
  app = undefined;
  await start();
  assert.equal(
    (await (await request(path + "/transcript")).json()).speakers[0].name,
    "Sơn",
  );
  assert.equal((await request(path, { method: "DELETE" })).status, 204);
  assert.equal(
    await service.db.audioJob.count({ where: { audioId: uploaded.audio_id } }),
    0,
  );
  await assert.rejects(access(join(service.root, uploaded.audio_id)));
});

test("retry reuses a persisted diarization checkpoint without another provider call", async () => {
  const uploaded = await (await upload()).json();
  const path = `/api/audio/${uploaded.audio_id}`;
  const asset = await service.db.audioAsset.findUniqueOrThrow({
    where: { id: uploaded.audio_id },
  });
  await service.db.audioAsset.update({
    where: { id: uploaded.audio_id },
    data: { metadata: { ...asset.metadata, audio_start_sec: 999 } },
  });
  const started = await (
    await request(path + "/process", { method: "POST" })
  ).json();
  const failed = await poll(started.job_id);
  assert.equal(failed.status, "failed");
  const checkpoint = await service.db.audioJob.findUnique({
    where: { id: started.job_id },
  });
  assert.ok(checkpoint.checkpoints.diarization);
  assert.equal(checkpoint.providerCalls, 1);
  await service.db.audioAsset.update({
    where: { id: uploaded.audio_id },
    data: { metadata: asset.metadata },
  });
  service.provider = async () => {
    throw new Error("provider must not be called");
  };
  await request(path + "/process", { method: "POST" });
  const job = await poll(started.job_id);
  assert.equal(job.status, "completed", job.error);
  assert.equal(job.provider_calls, 1);
  assert.equal(job.attempts, 2);
  service.provider = fakeProvider;
  await request(path, { method: "DELETE" });
});

test("expiry refuses transcript/media immediately and cleanup deletes transcript, jobs and files", async () => {
  const uploaded = await (await upload()).json();
  const path = `/api/audio/${uploaded.audio_id}`;
  await service.db.audioAsset.update({
    where: { id: uploaded.audio_id },
    data: {
      expiresAt: new Date(Date.now() - 1000),
      transcript: { private: "must disappear" },
    },
  });
  for (const suffix of ["", "/transcript", "/media", "/export?format=json"])
    assert.equal((await request(path + suffix)).status, 410);
  const expiredRename = await request(path + "/speakers/speaker_1", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: "Sơn" }),
  });
  assert.equal(expiredRename.status, 410);
  assert.equal((await expiredRename.json()).error.code, "AUDIO_EXPIRED");
  await service.cleanup();
  assert.equal(
    await service.db.audioAsset.count({ where: { id: uploaded.audio_id } }),
    0,
  );
  await assert.rejects(access(join(service.root, uploaded.audio_id)));
});

test("DELETE aborts active provider work and no output is resurrected", async () => {
  const uploaded = await (await upload()).json();
  const path = `/api/audio/${uploaded.audio_id}`;
  let entered;
  const running = new Promise((resolve) => {
    entered = resolve;
  });
  service.provider = async (_path, signal, beforeCall) => {
    await beforeCall();
    entered();
    await delay(60000, undefined, { signal });
  };
  await request(path + "/process", { method: "POST" });
  await Promise.race([
    running,
    delay(5000).then(() => {
      throw new Error("provider never started");
    }),
  ]);
  assert.equal((await request(path, { method: "DELETE" })).status, 204);
  service.provider = fakeProvider;
  await delay(100);
  assert.equal((await request(path + "/transcript")).status, 404);
  await assert.rejects(access(join(service.root, uploaded.audio_id)));
});

test("startup recovers an interrupted v2 job using its checkpoint", async () => {
  const uploaded = await (await upload()).json();
  const assetId = uploaded.audio_id;
  const job = await service.db.audioJob.create({
    data: {
      audioId: assetId,
      status: "running",
      stage: "building_transcript",
      attempts: 1,
      providerCalls: 1,
      checkpoints: {
        _configuration: JSON.stringify({
          version: 2,
          provider: "assemblyai",
          model: "assemblyai-stt-3-7",
        }),
        diarization: {
          segments: [{ speaker: "A", text: "Xin chào", start: 0.05, end: 0.4 }],
        },
      },
    },
  });
  await app.close();
  app = undefined;
  await start();
  service.provider = async () => {
    throw new Error("checkpoint should be reused");
  };
  const result = await poll(job.id);
  assert.equal(result.status, "completed", result.error);
  assert.equal(result.provider_calls, 1);
  service.provider = fakeProvider;
  await request(`/api/audio/${assetId}`, { method: "DELETE" });
});

test("legacy unfinished checkpoints fail explicitly and preserve existing media and checkpoint", async () => {
  const uploaded = await (await upload()).json();
  const job = await service.db.audioJob.create({
    data: {
      audioId: uploaded.audio_id,
      status: "queued",
      checkpoints: { whisper_0: { text: "legacy" } },
    },
  });
  const result = await poll(job.id);
  assert.equal(result.status, "failed");
  assert.equal(result.error, "LEGACY_PIPELINE_CHECKPOINT");
  assert.equal(result.provider_calls, 0);
  const saved = await service.db.audioJob.findUnique({ where: { id: job.id } });
  assert.deepEqual(saved.checkpoints, { whisper_0: { text: "legacy" } });
  assert.equal(
    (await request(`/api/audio/${uploaded.audio_id}/media`)).status,
    200,
  );
  await request(`/api/audio/${uploaded.audio_id}`, { method: "DELETE" });
});

test("legacy failed and interrupted jobs keep their checkpoints when retried or recovered", async () => {
  for (const status of ["failed", "running"]) {
    const uploaded = await (await upload()).json();
    const path = `/api/audio/${uploaded.audio_id}`;
    const checkpoints = {
      _configuration: JSON.stringify({
        transcription: "whisper-1",
        diarization: "gpt-4o-transcribe-diarize",
        chunkSeconds: 600,
        overlapSeconds: 2,
      }),
      diarization: { segments: [] },
    };
    const job = await service.db.audioJob.create({
      data: {
        audioId: uploaded.audio_id,
        status,
        stage: "diarizing",
        attempts: 1,
        providerCalls: 2,
        checkpoints,
      },
    });
    if (status === "failed") {
      await request(path + "/process", { method: "POST" });
    } else {
      await app.close();
      app = undefined;
      await start();
    }
    const result = await poll(job.id);
    assert.equal(result.status, "failed");
    assert.equal(result.error, "LEGACY_PIPELINE_CHECKPOINT");
    assert.equal(result.provider_calls, 2);
    assert.deepEqual(
      (await service.db.audioJob.findUnique({ where: { id: job.id } }))
        .checkpoints,
      checkpoints,
    );
    assert.equal((await request(path + "/media")).status, 200);
    await request(path, { method: "DELETE" });
  }
});

test("historical completed version-1 transcript remains retrievable, renameable and exportable", async () => {
  const uploaded = await (await upload()).json();
  const path = `/api/audio/${uploaded.audio_id}`;
  const legacy = {
    schema_version: 1,
    audio_id: uploaded.audio_id,
    language: "vi",
    timeline: "source",
    source_audio_start_sec: 0,
    duration_sec: 1,
    text: "Xin chào",
    speakers: [{ id: "speaker_1", name: "speaker_1" }],
    segments: [
      {
        id: "SEG-0001",
        start: 0,
        end: 0.5,
        speaker: "speaker_1",
        text: "Xin chào",
        words: [{ word: "Xin", start: 0, end: 0.2, speaker: "speaker_1" }],
      },
    ],
    warnings: [],
    models: { transcription: "legacy", diarization: "legacy" },
  };
  await service.db.audioAsset.update({
    where: { id: uploaded.audio_id },
    data: { status: "completed", transcript: legacy },
  });
  await service.db.audioJob.create({
    data: {
      audioId: uploaded.audio_id,
      status: "completed",
      stage: "completed",
      checkpoints: { whisper_0: { text: "legacy" } },
    },
  });
  assert.deepEqual(await (await request(path + "/transcript")).json(), legacy);
  assert.equal(
    (
      await request(path + "/speakers/speaker_1", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: "Sơn" }),
      })
    ).status,
    200,
  );
  for (const format of ["json", "txt", "srt", "md", "xlsx", "pdf"])
    assert.equal(
      (await request(path + `/export?format=${format}`)).status,
      200,
    );
  assert.equal(
    (await (await request(path + "/transcript")).json()).schema_version,
    1,
  );
  assert.equal(
    (await (await request(path + "/process", { method: "POST" })).json())
      .status,
    "completed",
  );
  await request(path, { method: "DELETE" });
});

test("configuration changes never reuse checkpoints from a different chunk/model layout", async () => {
  const uploaded = await (await upload()).json();
  const job = await service.db.audioJob.create({
    data: {
      audioId: uploaded.audio_id,
      status: "queued",
      checkpoints: { _configuration: "different-configuration" },
    },
  });
  const result = await poll(job.id);
  assert.equal(result.status, "failed");
  assert.equal(result.error, "JOB_CONFIGURATION_CHANGED");
  assert.equal(result.provider_calls, 0);
  await request(`/api/audio/${uploaded.audio_id}`, { method: "DELETE" });
});

test("job retry cap stops repeated paid processing", async () => {
  const uploaded = await (await upload()).json();
  await service.db.audioJob.create({
    data: { audioId: uploaded.audio_id, status: "failed", attempts: 3 },
  });
  const response = await request(`/api/audio/${uploaded.audio_id}/process`, {
    method: "POST",
  });
  assert.equal(response.status, 409);
  assert.equal((await response.json()).error.code, "JOB_RETRY_LIMIT");
  await request(`/api/audio/${uploaded.audio_id}`, { method: "DELETE" });
});

test("conditional process cannot replay an initial or retry attempt", async () => {
  const uploaded = await (await upload()).json();
  const audioId = uploaded.audio_id;
  try {
    const job = await service.db.audioJob.create({
      data: { audioId, status: "failed", attempts: 2 },
    });
    const process = (condition) =>
      request(`/api/audio/${audioId}/process`, {
        method: "POST",
        headers: { "X-Audio-Process-If": condition },
      });
    for (const condition of ["new", "1"]) {
      const response = await process(condition);
      assert.equal(response.status, 409);
      assert.equal(
        (await response.json()).error.code,
        "PROCESS_CONDITION_FAILED",
      );
    }
    const results = await Promise.all([process("2"), process("2")]);
    assert.deepEqual(results.map(({ status }) => status).sort(), [202, 409]);
    assert.equal((await poll(job.id)).attempts, 3);
  } finally {
    await request(`/api/audio/${audioId}`, { method: "DELETE" });
  }
});

test("database session lock prevents two audio workers owning the same storage", async () => {
  const other = new pg.Client({
    connectionString: process.env.AUDIO_DATABASE_URL,
  });
  await other.connect();
  try {
    const result = await other.query(
      "SELECT pg_try_advisory_lock(202615,1) AS acquired",
    );
    assert.equal(result.rows[0].acquired, false);
  } finally {
    await other.end();
  }
});

test("process accepts validated optional prompt/keyterms/speaker_options and rejects invalid options", async () => {
  const uploaded = await (await upload()).json();
  const audioId = uploaded.audio_id;
  try {
    const bad = await request(`/api/audio/${audioId}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        keyterms: ["mot hai ba bon nam sau bay"],
      }),
    });
    assert.equal(bad.status, 400);
    assert.equal((await bad.json()).error.code, "INVALID_PROCESS_OPTIONS");

    let receivedOptions;
    service.provider = async (_file, _signal, beforeCall, options) => {
      await beforeCall();
      receivedOptions = options;
      return {
        text: "Spiderum gọi vốn",
        segments: [
          { speaker: "A", text: "Spiderum gọi vốn", start: 0.05, end: 0.5 },
        ],
      };
    };
    const started = await request(`/api/audio/${audioId}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        prompt: "Cuộc họp về Spiderum",
        keyterms: ["Spiderum", "Reapra"],
        speaker_options: { min_speakers_expected: 2, max_speakers_expected: 3 },
      }),
    });
    assert.equal(started.status, 202);
    const done = await poll((await started.json()).job_id);
    assert.equal(done.status, "completed", done.error);
    assert.deepEqual(receivedOptions, {
      prompt: "Cuộc họp về Spiderum",
      keyterms: ["Spiderum", "Reapra"],
      speaker_options: { min_speakers_expected: 2, max_speakers_expected: 3 },
    });
  } finally {
    service.provider = fakeProvider;
    await request(`/api/audio/${audioId}`, { method: "DELETE" });
  }
});

test("bounded worker pool runs two jobs concurrently and DELETE cancels only the targeted job", async () => {
  const first = await (await upload()).json();
  const second = await (await upload()).json();
  let inFlight = 0;
  let maxInFlight = 0;
  let releaseBoth;
  const bothStarted = new Promise((resolveBoth) => {
    releaseBoth = resolveBoth;
  });
  let finishSecond;
  const secondGate = new Promise((resolveSecond) => {
    finishSecond = resolveSecond;
  });
  const activeSignals = new Map();

  service.provider = async (filePath, signal, beforeCall) => {
    await beforeCall();
    inFlight++;
    maxInFlight = Math.max(maxInFlight, inFlight);
    const isFirst = filePath.includes(first.audio_id);
    activeSignals.set(isFirst ? first.audio_id : second.audio_id, signal);
    if (inFlight >= 2) releaseBoth();
    try {
      if (isFirst) {
        await new Promise((_resolve, reject) => {
          signal.addEventListener("abort", () => reject(signal.reason), {
            once: true,
          });
        });
      } else {
        await secondGate;
      }
      return {
        text: "Job hai hoàn tất",
        segments: [
          { speaker: "A", text: "Job hai hoàn tất", start: 0.05, end: 0.5 },
        ],
      };
    } finally {
      inFlight--;
    }
  };

  try {
    const job1 = await (
      await request(`/api/audio/${first.audio_id}/process`, { method: "POST" })
    ).json();
    const job2 = await (
      await request(`/api/audio/${second.audio_id}/process`, { method: "POST" })
    ).json();
    await Promise.race([
      bothStarted,
      new Promise((_, reject) =>
        setTimeout(
          () => reject(new Error("jobs did not run concurrently")),
          10_000,
        ),
      ),
    ]);
    assert.equal(maxInFlight, 2);

    const del = await request(`/api/audio/${first.audio_id}`, {
      method: "DELETE",
    });
    assert.equal(del.status, 204);
    assert.equal(activeSignals.get(first.audio_id)?.aborted, true);
    assert.equal(activeSignals.get(second.audio_id)?.aborted, false);

    finishSecond();
    const result2 = await poll(job2.job_id);
    assert.equal(result2.status, "completed", result2.error);
    assert.equal((await request(`/api/audio/jobs/${job1.job_id}`)).status, 404);
  } finally {
    finishSecond();
    service.provider = fakeProvider;
    await request(`/api/audio/${first.audio_id}`, { method: "DELETE" });
    await request(`/api/audio/${second.audio_id}`, { method: "DELETE" });
  }
});
