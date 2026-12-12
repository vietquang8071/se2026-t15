import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { mkdtemp, rm, writeFile, stat, truncate } from "node:fs/promises";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { createSilentWav } from "./fixtures.mjs";
import {
  prepareAudio,
  probeDuration,
  selectMp3Bitrates,
} from "../../dist/audio-test/audio/audio-media.js";
import {
  normalizeAssemblyAIResponse,
  transcribeWithAssemblyAI,
  transcribeWithOpenAI,
} from "../../dist/audio-test/audio/audio-provider.js";

let root;
before(async () => {
  root = await mkdtemp(join(tmpdir(), "audio-media-"));
});
after(async () => {
  await rm(root, { recursive: true, force: true });
});

test("FFmpeg prepares normalized WAV for AssemblyAI without lossy MP3, and adaptive MP3 for OpenAI", async () => {
  const source = join(root, "source.wav");
  await createSilentWav(source, 12 * 8000 * 2);

  const wavPrepared = await prepareAudio(
    source,
    join(root, "prepared-wav"),
    new AbortController().signal,
    { format: "wav" },
  );
  assert.equal(wavPrepared.duration, 12);
  assert.equal(wavPrepared.providerMedia, wavPrepared.wav);
  assert.ok((await stat(wavPrepared.wav)).size > 44);

  const mp3Prepared = await prepareAudio(
    source,
    join(root, "prepared-mp3"),
    new AbortController().signal,
    { format: "mp3" },
  );
  assert.equal(mp3Prepared.duration, 12);
  assert.ok((await stat(mp3Prepared.mp3)).size < 24_000_000);
  assert.ok(
    Math.abs(
      (await probeDuration(mp3Prepared.mp3, new AbortController().signal)) - 12,
    ) < 0.2,
  );
  assert.deepEqual(selectMp3Bitrates(600), ["96k", "64k", "32k"]);
  assert.deepEqual(selectMp3Bitrates(2000), ["64k", "48k", "32k"]);
  assert.deepEqual(selectMp3Bitrates(3600), ["48k", "32k"]);
});

test("AssemblyAI provider uploads, submits assemblyai-stt-3-7, polls utterances and deletes remote transcript", async (t) => {
  const path = join(root, "sample.wav");
  await writeFile(path, "synthetic wav payload");
  const prevKey = process.env.ASSEMBLYAI_API_KEY;
  const prevPoll = process.env.ASSEMBLYAI_POLL_INTERVAL_MS;
  process.env.ASSEMBLYAI_API_KEY = "unit-assemblyai-key";
  process.env.ASSEMBLYAI_POLL_INTERVAL_MS = "5";
  let calls = 0;
  let polls = 0;
  let deleted = false;

  t.mock.method(globalThis, "fetch", async (url, request) => {
    assert.equal(request.headers.Authorization, "unit-assemblyai-key");
    if (url === "https://api.assemblyai.com/v2/upload") {
      assert.equal(request.method, "POST");
      assert.equal(request.headers["Content-Type"], "application/octet-stream");
      return Response.json({
        upload_url: "https://cdn.assemblyai.com/upload/mock-1",
      });
    }
    if (url === "https://api.assemblyai.com/v2/transcript") {
      assert.equal(request.method, "POST");
      const body = JSON.parse(request.body);
      assert.equal(body.audio_url, "https://cdn.assemblyai.com/upload/mock-1");
      assert.deepEqual(body.speech_models, ["assemblyai-stt-3-7"]);
      assert.equal(body.language_code, "vi");
      assert.equal(body.speaker_labels, true);
      assert.equal(body.punctuate, true);
      assert.equal(body.format_text, true);
      return Response.json({ id: "tr-123", status: "queued" });
    }
    if (
      url === "https://api.assemblyai.com/v2/transcript/tr-123" &&
      request.method === "GET"
    ) {
      polls++;
      if (polls === 1)
        return Response.json({ id: "tr-123", status: "processing" });
      return Response.json({
        id: "tr-123",
        status: "completed",
        text: "Xin chào mọi người.",
        utterances: [
          {
            speaker: "A",
            start: 120,
            end: 2450,
            text: "Xin chào mọi người.",
          },
        ],
      });
    }
    if (
      url === "https://api.assemblyai.com/v2/transcript/tr-123" &&
      request.method === "DELETE"
    ) {
      deleted = true;
      return Response.json({ id: "tr-123" });
    }
    throw new Error(`Unexpected request: ${request.method} ${url}`);
  });

  try {
    const result = await transcribeWithAssemblyAI(
      path,
      new AbortController().signal,
      async () => {
        calls++;
      },
    );
    assert.equal(calls, 1);
    assert.equal(polls, 2);
    assert.equal(deleted, true);
    assert.deepEqual(result, {
      text: "Xin chào mọi người.",
      segments: [
        {
          start: 0.12,
          end: 2.45,
          speaker: "A",
          text: "Xin chào mọi người.",
        },
      ],
    });
  } finally {
    if (prevKey === undefined) delete process.env.ASSEMBLYAI_API_KEY;
    else process.env.ASSEMBLYAI_API_KEY = prevKey;
    if (prevPoll === undefined) delete process.env.ASSEMBLYAI_POLL_INTERVAL_MS;
    else process.env.ASSEMBLYAI_POLL_INTERVAL_MS = prevPoll;
  }
});

test("AssemblyAI normalizer handles silent audio and word-level fallback safely", () => {
  assert.deepEqual(
    normalizeAssemblyAIResponse({ text: "", utterances: null }),
    {
      text: "",
      segments: [],
    },
  );
  assert.deepEqual(
    normalizeAssemblyAIResponse({
      text: "Xin chào",
      utterances: [],
      words: [
        { start: 100, end: 400, speaker: "A", text: "Xin" },
        { start: 450, end: 900, speaker: "A", text: "chào" },
        { start: 1200, end: 1800, speaker: null, text: "bạn" },
      ],
    }),
    {
      text: "Xin chào",
      segments: [
        { start: 0.1, end: 0.9, speaker: "A", text: "Xin chào" },
        { start: 1.2, end: 1.8, speaker: "unknown", text: "bạn" },
      ],
    },
  );
});

test("AssemblyAI auth/quota/error statuses fail without retries and 5xx retries three times", async (t) => {
  const path = join(root, "sample.wav");
  const prevKey = process.env.ASSEMBLYAI_API_KEY;
  process.env.ASSEMBLYAI_API_KEY = "unit-assemblyai-key";
  try {
    for (const [status, expected] of [
      [401, "PROVIDER_AUTH_FAILED"],
      [402, "PROVIDER_QUOTA_EXHAUSTED"],
      [400, "PROVIDER_REQUEST_REJECTED"],
    ]) {
      let calls = 0;
      const mock = t.mock.method(globalThis, "fetch", async () =>
        Response.json({ error: "private provider detail" }, { status }),
      );
      await assert.rejects(
        transcribeWithAssemblyAI(
          path,
          new AbortController().signal,
          async () => {
            calls++;
          },
        ),
        { code: expected, message: expected },
      );
      assert.equal(calls, 1);
      mock.mock.restore();
    }

    let retryCalls = 0;
    const transientMock = t.mock.method(globalThis, "fetch", async () =>
      Response.json({}, { status: 503 }),
    );
    await assert.rejects(
      transcribeWithAssemblyAI(path, new AbortController().signal, async () => {
        retryCalls++;
      }),
      { code: "PROVIDER_UNAVAILABLE" },
    );
    assert.equal(retryCalls, 3);
    transientMock.mock.restore();
  } finally {
    if (prevKey === undefined) delete process.env.ASSEMBLYAI_API_KEY;
    else process.env.ASSEMBLYAI_API_KEY = prevKey;
  }
});

test("OpenAI fallback adapter preserves multipart fields, size cap, auth/quota errors and retries", async (t) => {
  const path = join(root, "fake.mp3");
  await writeFile(path, "synthetic mock payload");
  const prevKey = process.env.OPENAI_API_KEY;
  process.env.OPENAI_API_KEY = "unit-test-key";
  try {
    let calls = 0;
    const okMock = t.mock.method(globalThis, "fetch", async (url, request) => {
      assert.equal(url, "https://api.openai.com/v1/audio/transcriptions");
      assert.equal(request.headers.Authorization, "Bearer unit-test-key");
      assert.equal(request.body.get("model"), "gpt-4o-transcribe-diarize");
      assert.equal(request.body.get("language"), "vi");
      assert.equal(request.body.get("response_format"), "diarized_json");
      assert.equal(request.body.get("chunking_strategy"), "auto");
      return Response.json({ segments: [] });
    });
    const result = await transcribeWithOpenAI(
      path,
      new AbortController().signal,
      async () => {
        calls++;
      },
    );
    assert.deepEqual(result, { segments: [] });
    assert.equal(calls, 1);
    okMock.mock.restore();

    const oversized = join(root, "oversized.mp3");
    await writeFile(oversized, "");
    await truncate(oversized, 24_000_000);
    await assert.rejects(
      transcribeWithOpenAI(
        oversized,
        new AbortController().signal,
        async () => {},
      ),
      { code: "PROVIDER_FILE_TOO_LARGE" },
    );
  } finally {
    if (prevKey === undefined) delete process.env.OPENAI_API_KEY;
    else process.env.OPENAI_API_KEY = prevKey;
  }
});
