import assert from "node:assert/strict";
import { test } from "node:test";
import { audioJson, normalizeAudioRange } from "../dist/audio/audio-client.js";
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
