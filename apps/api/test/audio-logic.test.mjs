import assert from "node:assert/strict";
import { once } from "node:events";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import {
  AmbiguousUploadError,
  AudioClient,
  ConfirmedUploadRejection,
  audioAccessError,
  audioJson,
  normalizeAudioRange,
  preCreationRejections,
  validateUpstreamTranscript,
} from "../dist/audio/audio-client.js";
import { canRetry, processingState } from "../dist/audio/processing.service.js";
import {
  applyTranscriptRevision,
  parseTranscriptQuery,
  parseTranscriptRevisionInput,
} from "../dist/audio/transcript-revision-input.js";

test("processing progress reserves extraction and App completion for later stages", () => {
  assert.deepEqual(
    processingState({
      status: "completed",
      progress: 100,
      attempts: 1,
      error: null,
    }),
    {
      status: "running",
      progress: 59,
      audioCompleted: true,
      attempts: 1,
      errorCode: null,
    },
  );
  assert.equal(
    processingState({ status: "running", progress: 50, attempts: 1 }).progress,
    29,
  );
});

test("retry requires failed transient work and a remaining attempt", () => {
  for (const [status, error, attempts, retryable] of [
    ["failed", "PROVIDER_UNAVAILABLE", 1, true],
    ["failed", "AUDIO_PROCESSING_TIMEOUT", 2, true],
    ["failed", "PROVIDER_UNAVAILABLE", 3, false],
    ["failed", "PROVIDER_AUTH_FAILED", 1, false],
    ["running", null, 1, false],
    ["queued", null, 0, false],
  ]) {
    assert.equal(
      canRetry(processingState({ status, progress: 10, attempts, error })),
      retryable,
    );
  }
});

test("the upstream JSON reader rejects malformed, non-object and oversized payloads", async () => {
  assert.deepEqual(await audioJson(new Response('{"ok":true}')), { ok: true });
  for (const body of ["{", "[]", '"string"', `{"p":"${"x".repeat(65537)}"}`]) {
    assert.equal(await audioJson(new Response(body)), null);
  }
});

test("only single byte ranges reach Audio unchanged", () => {
  for (const range of ["bytes=0-100", "bytes=200-", "bytes=-50"]) {
    assert.equal(normalizeAudioRange(range), range);
  }
  for (const range of ["bytes=0-1,2-3", "items=0-10", "bytes=", ""]) {
    assert.equal(normalizeAudioRange(range), "bytes=-");
  }
});

test("audio client recognizes INVALID_MULTIPART pre-creation rejection and PROVIDER_KEY_MISSING / TRANSCRIPT_NOT_READY access errors", () => {
  assert.equal(preCreationRejections.INVALID_MULTIPART, 400);

  for (const code of ["PROVIDER_KEY_MISSING", "OPENAI_KEY_MISSING"]) {
    const err = audioAccessError(new Response(null, { status: 503 }), {
      error: { code },
    });
    assert.equal(err.getStatus(), 503);
    assert.equal(err.getResponse().code, "SERVICE_UNAVAILABLE");
    assert.match(err.getResponse().message, /chưa được cấu hình/);
  }

  const notReady = audioAccessError(new Response(null, { status: 409 }), {
    error: { code: "TRANSCRIPT_NOT_READY" },
  });
  assert.equal(notReady.getStatus(), 409);
  assert.equal(notReady.getResponse().code, "TRANSCRIPT_NOT_READY");

  const valid = validateUpstreamTranscript("aud-1", {
    schema_version: 2,
    audio_id: "aud-1",
    language: "vi",
    timeline: "source",
    source_audio_start_sec: 0.25,
    duration_sec: 10,
    speakers: [{ id: "speaker_1", name: "speaker_1" }],
    segments: [
      {
        id: "SEG-0001",
        start: 0.5,
        end: 2.5,
        speaker: "speaker_1",
        text: "  Xin chào  ",
      },
    ],
    warnings: [],
  });
  assert.equal(valid.segments[0].text, "Xin chào");
  assert.throws(() =>
    validateUpstreamTranscript("aud-1", {
      schema_version: 2,
      audio_id: "aud-1",
      language: "vi",
      timeline: "source",
      source_audio_start_sec: 0,
      duration_sec: 10,
      speakers: [],
      segments: [
        { id: "SEG-0001", start: 5, end: 2, speaker: "speaker_1", text: "bad" },
      ],
      warnings: [],
    }),
  );
});

test("transcript revision parser and immutable transform support per-segment speaker split and light text edits", () => {
  assert.deepEqual(parseTranscriptQuery(new URLSearchParams()), {});
  assert.deepEqual(
    parseTranscriptQuery(new URLSearchParams("revision_id=rev_1")),
    { revisionId: "rev_1" },
  );
  assert.throws(() => parseTranscriptQuery(new URLSearchParams("foo=1")));
  assert.throws(() =>
    parseTranscriptQuery(new URLSearchParams("revision_id=a&revision_id=b")),
  );

  for (const badBody of [
    {},
    { unknown_field: true },
    { speaker_renames: [{ speaker_id: "unknown", name: "X" }] },
    { segment_edits: [{ segment_id: "SEG-0001" }] },
    { segment_edits: [{ segment_id: "SEG-0001", text: "line1\nline2" }] },
    {
      segment_edits: [
        { segment_id: "SEG-0001", speaker: "unknown", speaker_name: "Bad" },
      ],
    },
  ]) {
    assert.throws(() =>
      parseTranscriptRevisionInput({ base_revision_id: "rev_1", ...badBody }),
    );
  }

  const base = {
    speakers: [
      { id: "speaker_1", name: "speaker_1" },
      { id: "speaker_2", name: "speaker_2" },
    ],
    segments: [
      {
        id: "SEG-0001",
        start: 0.5,
        end: 4.2,
        speaker: "speaker_1",
        text: "Chào mừng đến với Spyroom",
      },
      {
        id: "SEG-0002",
        start: 4.5,
        end: 9.0,
        speaker: "speaker_2",
        text: "Chị là Hiền",
      },
      {
        id: "SEG-0003",
        start: 9.4,
        end: 14.0,
        speaker: "speaker_2",
        text: "Còn mình là Thu",
      },
    ],
  };

  const parsed = parseTranscriptRevisionInput({
    base_revision_id: "rev_1",
    speaker_renames: [
      { speaker_id: "speaker_1", name: "Việt Anh" },
      { speaker_id: "speaker_2", name: "Chị Hiền" },
    ],
    segment_edits: [
      { segment_id: "SEG-0001", text: "Chào mừng đến với Spiderum" },
      {
        segment_id: "SEG-0003",
        speaker: "speaker_3",
        speaker_name: "Chị Thu",
      },
    ],
  });
  const next = applyTranscriptRevision(base, parsed);

  // Base remains completely untouched (immutable)
  assert.equal(base.speakers.length, 2);
  assert.equal(base.segments[0].text, "Chào mừng đến với Spyroom");
  assert.equal(base.segments[2].speaker, "speaker_2");

  // Next revision splits speaker_2 -> speaker_3 and keeps exact timestamps
  assert.deepEqual(next.speakers, [
    { id: "speaker_1", name: "Việt Anh" },
    { id: "speaker_2", name: "Chị Hiền" },
    { id: "speaker_3", name: "Chị Thu" },
  ]);
  assert.deepEqual(next.segments[0], {
    id: "SEG-0001",
    start: 0.5,
    end: 4.2,
    speaker: "speaker_1",
    text: "Chào mừng đến với Spiderum",
  });
  assert.equal(next.segments[2].speaker, "speaker_3");
  assert.equal(next.segments[2].start, 9.4);
  assert.equal(next.segments[2].end, 14.0);
});

test("audio upload classifies guard 401 and unavailable 503 as confirmed rejections without sticking reserved", async (t) => {
  let reply = (_req, res) => res.writeHead(401).end("{}");
  const server = createServer(async (req, res) => {
    for await (const chunk of req) void chunk;
    reply(req, res);
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const dir = mkdtempSync(join(tmpdir(), "audio-client-guard-"));
  const sample = join(dir, "sample.wav");
  writeFileSync(sample, Buffer.from("RIFF0000WAVE"));
  const original = {
    APP_AUDIO_ORIGIN: process.env.APP_AUDIO_ORIGIN,
    APP_AUDIO_API_KEY: process.env.APP_AUDIO_API_KEY,
  };
  t.after(() => {
    server.closeAllConnections();
    server.close();
    rmSync(dir, { recursive: true, force: true });
    for (const [key, value] of Object.entries(original)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  });
  process.env.APP_AUDIO_ORIGIN = `http://127.0.0.1:${server.address().port}`;
  process.env.APP_AUDIO_API_KEY = "synthetic-audio-key";
  const client = new AudioClient();
  const attempt = () =>
    client.upload(
      sample,
      "sample.wav",
      "audio/wav",
      30,
      "11111111-1111-4111-8111-111111111111",
      new AbortController().signal,
    );

  reply = (_req, res) =>
    res.writeHead(401, { "Content-Type": "application/json" }).end(
      JSON.stringify({
        statusCode: 401,
        message: "Invalid audio service API key",
        error: "Unauthorized",
      }),
    );
  await assert.rejects(
    attempt(),
    (error) => error instanceof ConfirmedUploadRejection,
  );

  reply = (_req, res) =>
    res.writeHead(503, { "Content-Type": "application/json" }).end(
      JSON.stringify({
        statusCode: 503,
        message: "Audio service requires restart",
        error: "Service Unavailable",
      }),
    );
  await assert.rejects(
    attempt(),
    (error) => error instanceof ConfirmedUploadRejection,
  );

  reply = (_req, res) =>
    res
      .writeHead(503, { "Content-Type": "application/json" })
      .end(
        JSON.stringify({ statusCode: 503, message: "Upstream proxy error" }),
      );
  await assert.rejects(
    attempt(),
    (error) => error instanceof AmbiguousUploadError,
  );
});
