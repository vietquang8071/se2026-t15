import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { generateAudioFixtures } from "../test/audio/fixtures.mjs";

const base = (
  process.env.AUDIO_BASE_URL ??
  `http://127.0.0.1:${process.env.AUDIO_PORT || 3002}`
).replace(/\/+$/, "");
const apiKey = process.env.AUDIO_API_KEY ?? "";
if (!apiKey) {
  throw new Error("AUDIO_API_KEY is required to verify the Audio service");
}

// Paid provider runs are opt-in: pass --with-process to exercise POST /process
// on one synthetic offset-MP4 fixture against a live OpenAI-configured target.
const withProcess = process.argv.includes("--with-process");
const headers = { "X-API-Key": apiKey };

async function request(path, options = {}) {
  return fetch(base + path, {
    ...options,
    headers: { ...headers, ...options.headers },
    signal: AbortSignal.timeout(180_000),
  });
}

async function uploadFile(filePath, filename, retention = "30") {
  const form = new FormData();
  form.set("file", new Blob([await readFile(filePath)]), filename);
  if (retention !== undefined) form.set("retention_days", retention);
  return request("/api/audio", { method: "POST", body: form });
}

const workDir = await mkdtemp(join(tmpdir(), "audio-staging-verify-"));
const createdIds = new Set();

try {
  const health = await fetch(`${base}/health`, {
    signal: AbortSignal.timeout(10_000),
  });
  assert.equal(health.status, 200, "GET /health must return 200");
  assert.equal((await health.json()).service, "audio");

  const unauth = await fetch(`${base}/api/audio`, {
    method: "POST",
    signal: AbortSignal.timeout(10_000),
  });
  assert.equal(unauth.status, 401, "Missing X-API-Key must return 401");

  const fixtures = await generateAudioFixtures(workDir);
  const corruptPath = join(workDir, "corrupt.wav");
  await writeFile(corruptPath, "not-valid-wav-bytes");
  const emptyPath = join(workDir, "empty.wav");
  await writeFile(emptyPath, "");

  assert.equal((await uploadFile(emptyPath, "empty.wav", "30")).status, 400);
  assert.equal(
    (await uploadFile(corruptPath, "corrupt.wav", "30")).status,
    422,
  );
  assert.equal(
    (await uploadFile(fixtures.wav, "bad-retention.wav", "15")).status,
    400,
  );
  assert.equal(
    (await uploadFile(fixtures.noAudioMp4, "silent.mp4", "30")).status,
    422,
  );

  for (const [index, format] of [
    "wav",
    "mp3",
    "m4a",
    "webm",
    "mp4",
  ].entries()) {
    const retention = index % 2 === 0 ? "30" : "60";
    const filePath = format === "mp4" ? fixtures.offsetMp4 : fixtures[format];
    const original = await readFile(filePath);
    const response = await uploadFile(filePath, `verify.${format}`, retention);
    assert.equal(response.status, 201, `Upload failed for ${format}`);
    const asset = await response.json();
    createdIds.add(asset.audio_id);
    assert.equal(asset.process_preconditions, true);
    assert.equal(asset.source.format, format);
    assert.equal(
      Date.parse(asset.expires_at) - Date.parse(asset.created_at),
      Number(retention) * 86400_000,
    );

    const partial = await request(`/api/audio/${asset.audio_id}/media`, {
      headers: { Range: "bytes=0-15" },
    });
    assert.equal(partial.status, 206);
    assert.deepEqual(
      Buffer.from(await partial.arrayBuffer()),
      original.subarray(0, 16),
    );
    const invalidRange = await request(`/api/audio/${asset.audio_id}/media`, {
      headers: { Range: "bytes=999999999-" },
    });
    assert.equal(invalidRange.status, 416);
    assert.equal(
      invalidRange.headers.get("content-range"),
      `bytes */${original.length}`,
    );

    if (withProcess && format === "mp4") {
      const [first, second] = await Promise.all([
        request(`/api/audio/${asset.audio_id}/process`, {
          method: "POST",
        }).then((r) => r.json()),
        request(`/api/audio/${asset.audio_id}/process`, {
          method: "POST",
        }).then((r) => r.json()),
      ]);
      assert.equal(first.job_id, second.job_id);
      let job;
      const deadline = Date.now() + 10 * 60_000;
      do {
        if (Date.now() > deadline)
          throw new Error(`Timed out polling job ${first.job_id}`);
        await delay(1500);
        job = await (await request(`/api/audio/jobs/${first.job_id}`)).json();
      } while (!["completed", "failed"].includes(job.status));
      assert.equal(job.status, "completed", `Job failed: ${job.error}`);
      const transcript = await (
        await request(`/api/audio/${asset.audio_id}/transcript`)
      ).json();
      assert.equal(transcript.schema_version, 2);
      assert.equal(
        transcript.source_audio_start_sec,
        asset.source.audio_start_sec,
      );
    }

    const removed = await request(`/api/audio/${asset.audio_id}`, {
      method: "DELETE",
    });
    assert.equal(removed.status, 204);
    createdIds.delete(asset.audio_id);
    assert.equal((await request(`/api/audio/${asset.audio_id}`)).status, 404);
  }

  console.log(
    JSON.stringify(
      {
        status: "ok",
        target: base,
        formats_verified: ["wav", "mp3", "m4a", "webm", "mp4"],
        worker_process_exercised: withProcess,
      },
      null,
      2,
    ),
  );
} finally {
  for (const id of createdIds) {
    await request(`/api/audio/${id}`, { method: "DELETE" }).catch(
      () => undefined,
    );
  }
  await rm(workDir, { recursive: true, force: true });
}
