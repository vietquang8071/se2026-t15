import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";

const fixture = (path) =>
  JSON.parse(
    readFileSync(
      new URL(`../../llm-service/tests/fixtures/${path}.json`, import.meta.url),
    ),
  );
const sample = fixture("requests/summary_actions_request");
const directory = mkdtempSync(join(tmpdir(), "app-browser-media-"));
process.on("exit", () => {
  rmSync(directory, { recursive: true, force: true });
  rmSync(process.env.APP_E2E_FIXTURES, { force: true });
});

function media(args, name) {
  const path = join(directory, name);
  execFileSync("ffmpeg", ["-v", "error", ...args, path]);
  return readFileSync(path);
}

const sound = "sine=frequency=300:sample_rate=16000:duration=29";
const wav = media(
  ["-f", "lavfi", "-i", sound + ",apad=pad_dur=1"],
  "sample.wav",
);
const mp4 = media(
  [
    "-f",
    "lavfi",
    "-i",
    "color=black:size=160x90:rate=12:duration=30",
    "-itsoffset",
    "0.5",
    "-f",
    "lavfi",
    "-i",
    sound,
    "-c:v",
    "libx264",
    "-c:a",
    "aac",
    "-movflags",
    "+faststart",
  ],
  "sample.mp4",
);
const offset = Number(
  execFileSync(
    "ffprobe",
    [
      "-v",
      "error",
      "-select_streams",
      "a:0",
      "-show_entries",
      "stream=start_time",
      "-of",
      "csv=p=0",
      join(directory, "sample.mp4"),
    ],
    { encoding: "utf8" },
  ),
);
assert.ok(offset > 0);
const assets = new Map();
const busyUploads = new Set();
const extractionAttempts = new Set();
const extractionCounts = new Map();

function send(res, status, body, headers = {}) {
  res
    .writeHead(status, { "Content-Type": "application/json", ...headers })
    .end(JSON.stringify(body));
}

async function bytes(req) {
  const parts = [];
  for await (const part of req) parts.push(part);
  return Buffer.concat(parts);
}

function stream(req, res, item) {
  const data = item.bytes;
  const range = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range ?? "");
  const start = range ? Number(range[1]) : 0;
  const end = range?.[2]
    ? Math.min(Number(range[2]), data.length - 1)
    : data.length - 1;
  const slice = data.subarray(start, end + 1);
  res
    .writeHead(range ? 206 : 200, {
      "Content-Type": item.video ? "video/mp4" : "audio/wav",
      "Accept-Ranges": "bytes",
      "Content-Length": slice.length,
      ...(range && { "Content-Range": `bytes ${start}-${end}/${data.length}` }),
    })
    .end(slice);
}

async function handle(req, res) {
  const url = new URL(req.url, "http://localhost");
  if (url.pathname === "/v1/extractions") {
    assert.equal(req.headers.authorization, "Bearer synthetic-browser-llm");
    const request = JSON.parse(await bytes(req));
    const meetingId = request.meeting.id;
    extractionCounts.set(meetingId, (extractionCounts.get(meetingId) ?? 0) + 1);
    if (
      request.meeting.title === "Lịch thử lại" &&
      !extractionAttempts.has(request.request_id)
    ) {
      extractionAttempts.add(request.request_id);
      return send(
        res,
        429,
        {
          statusCode: 429,
          code: "CAPACITY_LIMIT",
          request_id: request.request_id,
          message: "Fixture busy",
          errors: [],
          retryable: true,
          retry_after_seconds: 3,
        },
        { "Retry-After": "3" },
      );
    }
    const result = fixture("responses/summary_actions_response");
    Object.assign(result.modules.meeting_summary, {
      title: request.meeting.title,
      date: request.meeting.anchor_date,
      participants: request.meeting.participants.map(
        (participant) => participant.display_name,
      ),
    });
    return send(res, 200, {
      ...result,
      request_id: request.request_id,
      meeting_id: request.meeting.id,
      transcript_revision_id: request.transcript.revision_id,
    });
  }

  // Test-only control on an ephemeral loopback port, accessed by the test runner.
  if (url.pathname === "/stats" && req.method === "GET") {
    return send(res, 200, {
      assets: [...assets.values()].filter(
        ({ name }) => name === url.searchParams.get("file"),
      ).length,
      extractions: extractionCounts.get(url.searchParams.get("meeting")) ?? 0,
    });
  }
  if (url.pathname === "/control" && req.method === "POST") {
    const asset = url.searchParams.get("asset");
    const item = assets.get(asset);
    if (!item) return send(res, 404, {});
    if (url.searchParams.get("status") === "deleted") {
      assets.delete(asset);
      return send(res, 200, {});
    }
    assert.ok(
      [
        "completed",
        "running",
        "temporary",
        "failed",
        "cooldown",
        "unsent",
      ].includes(url.searchParams.get("status")),
    );
    item.state = url.searchParams.get("status");
    return send(res, 200, {});
  }

  assert.equal(req.headers["x-api-key"], "synthetic-browser-audio");
  if (url.pathname === "/api/audio" && req.method === "POST") {
    const form = await new Response(await bytes(req), {
      headers: { "Content-Type": req.headers["content-type"] },
    }).formData();
    const file = form.get("file");
    const video = file.name.endsWith(".mp4");
    const asset = req.headers["x-audio-upload-id"];
    assert.match(asset, /^[0-9a-f-]{36}$/);
    const retention_days = Number(form.get("retention_days"));
    const uploaded = Buffer.from(await file.arrayBuffer());
    assert.deepEqual(uploaded, video ? mp4 : wav);
    if (file.name.startsWith("busy-") && !busyUploads.has(file.name)) {
      busyUploads.add(file.name);
      return send(
        res,
        429,
        { error: { code: "UPLOAD_BUSY" } },
        { "Retry-After": "3" },
      );
    }
    if (file.name === "invalid-multipart.wav")
      return send(res, 400, { error: { code: "INVALID_MULTIPART" } });
    if (file.name === "ambiguous.wav") {
      req.socket.destroy();
      return;
    }
    assets.set(asset, {
      video,
      bytes: uploaded,
      name: file.name,
      state: "running",
      attempts: 0,
      id: randomUUID(),
    });
    return send(res, 201, {
      audio_id: asset,
      retention_days,
      expires_at: new Date(Date.now() + 86400_000).toISOString(),
    });
  }

  const [, , , asset, action] = url.pathname.split("/");
  const entry =
    asset === "jobs"
      ? [...assets].find(([, item]) => item.id === action)
      : [asset, assets.get(asset)];
  const [audio_id, item] = entry ?? [];
  if (!item) return send(res, 404, { error: { code: "AUDIO_NOT_FOUND" } });
  const job_id = item.attempts ? item.id : null;
  if (!action)
    return send(res, 200, { audio_id, job_id, process_preconditions: true });
  if (asset === "jobs") {
    if (item.name === "missing-job.wav")
      return send(res, 404, { error: { code: "JOB_NOT_FOUND" } });
    if (item.state === "cooldown") {
      item.state = "running";
      return send(
        res,
        503,
        { error: { code: "PROVIDER_UNAVAILABLE" } },
        { "Retry-After": "2" },
      );
    }
    const failed = item.state === "temporary" || item.state === "failed";
    return send(res, 200, {
      audio_id,
      job_id,
      attempts: item.attempts,
      status: failed ? "failed" : item.state,
      progress: item.state === "completed" ? 100 : 50,
      error: failed
        ? item.state === "temporary"
          ? "PROVIDER_UNAVAILABLE"
          : "INVALID_AUDIO"
        : null,
    });
  }
  if (action === "process") {
    if (item.state === "unsent") {
      item.state = "running";
      return send(res, 503, { error: { code: "PROVIDER_UNAVAILABLE" } });
    }
    assert.equal(
      req.headers["x-audio-process-if"],
      item.attempts ? String(item.attempts) : "new",
    );
    item.attempts++;
    item.state = "running";
    return send(res, 202, { audio_id, job_id: item.id, status: "queued" });
  }
  if (action === "transcript") {
    if (item.state !== "completed")
      return send(res, 409, { error: { code: "TRANSCRIPT_NOT_READY" } });
    if (item.name.startsWith("invalid")) return send(res, 200, {});
    const empty = item.name.startsWith("silent");
    return send(res, 200, {
      schema_version: 2,
      audio_id,
      timeline: "source",
      language: "vi",
      duration_sec: 30,
      source_audio_start_sec: item.video ? offset : 0,
      speakers: empty ? [] : [{ id: "speaker_1", name: "Alex" }],
      warnings: [],
      segments: empty
        ? []
        : sample.transcript.segments.map(({ speaker_id, ...segment }) => ({
            ...segment,
            speaker: speaker_id,
          })),
    });
  }
  if (action === "media") return stream(req, res, item);
  return send(res, 404, {});
}

const server = createServer((req, res) => {
  void handle(req, res).catch((error) => {
    console.error(error);
    if (!res.headersSent) send(res, 500, {});
    else res.destroy();
  });
});
server.listen(0, "127.0.0.1");
await once(server, "listening");
const origin = `http://127.0.0.1:${server.address().port}`;
writeFileSync(
  process.env.APP_E2E_FIXTURES,
  JSON.stringify({ origin, directory }),
);
const child = spawn(process.execPath, ["../api/dist/main.js"], {
  stdio: "inherit",
  env: {
    ...process.env,
    APP_AUDIO_ORIGIN: origin,
    APP_AUDIO_API_KEY: "synthetic-browser-audio",
    APP_LLM_ORIGIN: origin,
    APP_LLM_SERVICE_TOKEN: "synthetic-browser-llm",
    APP_LLM_TIMEOUT_MS: "5000",
    APP_LLM_REQUESTED_MODULES: "meeting_summary,action_items",
  },
});
for (const signal of ["SIGINT", "SIGTERM"])
  process.on(signal, () => child.kill(signal));
const [code, signal] = await once(child, "exit");
server.closeAllConnections();
server.close();
process.exitCode = code ?? (signal === "SIGTERM" ? 0 : 1);
