import assert from "node:assert/strict";
import { test } from "node:test";
import {
  audioAccessError,
  audioJson,
  normalizeAudioRange,
  preCreationRejections,
  validateUpstreamTranscript,
} from "../dist/audio/audio-client.js";
import { canRetry, processingState } from "../dist/audio/processing.service.js";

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
