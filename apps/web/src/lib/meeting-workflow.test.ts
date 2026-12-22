import assert from "node:assert/strict";
import { test } from "node:test";
import { AppApiError, parseRetryAfter } from "./app-api.ts";
import { meetingApi, type Transcript } from "./meeting-api.ts";
import {
  confirmedUploadRejection,
  draftFromEdit,
  formatClock,
  hasTranscriptDraftChanges,
  moduleState,
  formatTimestamp,
  readProcessing,
  resolveSegment,
  retryAllowed,
  revisionPayload,
  seekSource,
  sourceGone,
  terminal,
  workflowMessage,
} from "./meeting-workflow.ts";

test("multipart upload uses browser boundary and propagates cancellation and error metadata", async (t) => {
  const signal = new AbortController();
  t.mock.method(
    globalThis,
    "fetch",
    async (path: string, init: RequestInit) => {
      assert.equal(path, "/api/meetings/owned/audio");
      const request = new Request(`http://localhost${path}`, init);
      assert.match(
        request.headers.get("Content-Type") ?? "",
        /^multipart\/form-data; boundary=/,
      );
      const body = await request.formData();
      assert.equal(body.get("retention_days"), "60");
      assert.equal(await (body.get("file") as File).text(), "test");
      assert.equal(init.credentials, "same-origin");
      assert.equal(init.redirect, "error");
      assert.equal(init.cache, "no-store");
      signal.abort();
      assert.equal(request.signal.aborted, true);
      return Response.json(
        { code: "SERVICE_UNAVAILABLE" },
        { status: 503, headers: { "Retry-After": "2" } },
      );
    },
  );
  await assert.rejects(
    meetingApi("owned").upload(
      new File(["test"], "audio.wav"),
      60,
      signal.signal,
    ),
    (error: AppApiError) =>
      error.code === "SERVICE_UNAVAILABLE" &&
      error.retryAfterMs === 2000 &&
      !confirmedUploadRejection(error),
  );
  assert.equal(
    confirmedUploadRejection(new AppApiError(422, "INVALID_AUDIO")),
    true,
  );
  assert.equal(
    confirmedUploadRejection(new AppApiError(409, "AUDIO_ALREADY_ATTACHED")),
    false,
  );
  assert.equal(confirmedUploadRejection(new TypeError()), false);
});

test("Retry-After supports delta-seconds and HTTP dates", () => {
  assert.equal(parseRetryAfter("0"), 0);
  assert.equal(parseRetryAfter("2"), 2000);
  assert.equal(
    parseRetryAfter(
      "Wed, 21 Oct 2015 07:28:00 GMT",
      Date.UTC(2015, 9, 21, 7, 27),
    ),
    60_000,
  );
  assert.equal(parseRetryAfter("Wed, 21 Oct 2015 07:28:00 GMT"), 0);
  assert.equal(parseRetryAfter("1.5"), undefined);
  assert.equal(parseRetryAfter(null), undefined);
});

test("terminal and retry states follow the server, including extraction cooldown", () => {
  const failed = {
    job_id: "job",
    status: "failed" as const,
    stage: "transcription" as const,
    progress: 29,
    error: { code: "SERVICE_UNAVAILABLE", message: "", retryable: true },
  };
  assert.equal(terminal(failed), true);
  assert.equal(retryAllowed(failed), true);
  assert.equal(retryAllowed({ ...failed, stage: "extraction" }), false);
  assert.equal(
    retryAllowed({ ...failed, error: { ...failed.error, retryable: false } }),
    false,
  );
  assert.equal(
    terminal({
      ...failed,
      stage: "extraction",
      status: "running",
      progress: 60,
    }),
    false,
  );
  assert.equal(
    terminal({
      ...failed,
      stage: "extraction",
      status: "completed",
      progress: 100,
    }),
    true,
  );
  assert.match(workflowMessage("EXTRACTION_RETRY_SCHEDULED", ""), /Đang chờ/);
  assert.equal(sourceGone(new AppApiError(410, "AUDIO_EXPIRED")), true);
  assert.equal(sourceGone(new AppApiError(404, "TRANSCRIPT_NOT_FOUND")), false);
});

const transcript: Transcript = {
  revision_id: "r1",
  revision_number: 1,
  parent_revision_id: null,
  created_at: "",
  timeline: "source",
  language: "vi",
  duration_sec: 25,
  source_audio_start_sec: 0.5,
  warnings: [],
  speakers: [
    { id: "speaker_1", name: "Minh" },
    { id: "speaker_2", name: "An" },
  ],
  segments: [
    {
      id: "SEG-0001",
      start: 12.5,
      end: 13,
      text: "Bản gốc.",
      speaker: "speaker_1",
    },
  ],
};

test("edits contain only intended fields against the displayed base", () => {
  assert.deepEqual(
    revisionPayload(transcript, {
      speakers: { speaker_1: "Minh", speaker_2: "Ánh" },
      segments: { "SEG-0001": { text: " Bản sửa. ", speaker: "speaker_2" } },
    }),
    {
      base_revision_id: "r1",
      speaker_renames: [{ speaker_id: "speaker_2", name: "Ánh" }],
      segment_edits: [
        { segment_id: "SEG-0001", text: "Bản sửa.", speaker: "speaker_2" },
      ],
    },
  );
  assert.throws(
    () =>
      revisionPayload(
        { ...transcript, revision_id: "" },
        { speakers: {}, segments: {} },
      ),
    /Thiếu phiên bản/,
  );
  assert.throws(
    () =>
      revisionPayload(transcript, {
        speakers: {},
        segments: { "SEG-0001": { text: "x\ny" } },
      }),
    /một dòng/,
  );
  assert.equal(
    hasTranscriptDraftChanges(transcript, { speakers: {}, segments: {} }),
    false,
  );
  assert.equal(
    hasTranscriptDraftChanges(transcript, {
      speakers: { speaker_1: "  Minh  " },
      segments: {},
    }),
    false,
  );
  assert.equal(
    hasTranscriptDraftChanges(transcript, {
      speakers: { speaker_1: "Sơn" },
      segments: {},
    }),
    true,
  );
  assert.equal(
    hasTranscriptDraftChanges(transcript, {
      speakers: {},
      segments: { "SEG-0001": { text: "Nội dung mới" } },
    }),
    true,
  );
});

test("evidence resolves only against the pinned revision and seeks source seconds unchanged", () => {
  const target = { meetingId: "m", revisionId: "r1", segmentId: "SEG-0001" };
  assert.equal(
    resolveSegment({ ...transcript, revision_id: "r2" }, target),
    undefined,
  );
  assert.equal(
    resolveSegment(transcript, { ...target, segmentId: "missing" }),
    undefined,
  );
  const segment = resolveSegment(transcript, target)!;
  assert.equal(formatTimestamp(segment.start), "00:00:12.500");
  assert.equal(formatTimestamp(3600.001), "01:00:00.001");
  assert.equal(formatClock(segment.start), "00:00:12");
  assert.equal(formatClock(3600.999), "01:00:00");
  assert.equal(formatClock("00:01:38.060"), "00:01:38");
  assert.equal(formatClock("00:07:55"), "00:07:55");
  assert.equal(formatClock(-1), "–");
  const player = { readyState: 0, duration: 25, currentTime: 0 };
  assert.equal(seekSource(player, segment.start), false);
  player.readyState = 1;
  assert.equal(seekSource(player, segment.start), true);
  assert.equal(player.currentTime, 12.5);
});

test("an aborted observation cannot return stale state after a new request", async () => {
  const previous = new AbortController();
  const current = new AbortController();
  const job = {
    job_id: "job",
    status: "completed",
    stage: "extraction",
    progress: 100,
    error: null,
  } as const;
  const pending = Promise.withResolvers<typeof job>();
  const old = readProcessing((signal) => {
    assert.equal(signal, previous.signal);
    return pending.promise;
  }, previous.signal);
  previous.abort();
  assert.equal(await readProcessing(async () => job, current.signal), job);
  pending.resolve(job);
  await assert.rejects(old, { name: "AbortError" });
  await assert.rejects(
    readProcessing(
      async () => assert.fail("should not dispatch"),
      previous.signal,
    ),
    { name: "AbortError" },
  );
});

test("conflict reconciliation keeps only submitted intent and requires an explicit new base", () => {
  const intended = revisionPayload(transcript, {
    speakers: { speaker_1: "Minh" },
    segments: { "SEG-0001": { text: "Bản nháp" } },
  });
  const draft = draftFromEdit(intended);
  const newer = {
    ...transcript,
    revision_id: "r2",
    speakers: [{ id: "speaker_1", name: "Tên mới" }],
  };
  assert.equal(revisionPayload(transcript, draft).base_revision_id, "r1");
  const reconciled = revisionPayload(newer, draft);
  assert.equal(reconciled.base_revision_id, "r2");
  assert.deepEqual(reconciled.speaker_renames, []);
  assert.equal(reconciled.segment_edits[0].text, "Bản nháp");
});

test("null module slots differ from valid empty and populated lists", () => {
  assert.equal(moduleState(null), "unrequested");
  assert.equal(moduleState([]), "empty");
  assert.equal(moduleState([{ id: "ACT-001" }]), "populated");
});

test("only an explicit rejection marker makes an upload 503 retryable after reconciliation", async (t) => {
  const serviceUnavailable = { code: "SERVICE_UNAVAILABLE" };
  const fetchMock = t.mock.method(globalThis, "fetch", async () =>
    Response.json(
      { ...serviceUnavailable, upload_rejected: true },
      { status: 503 },
    ),
  );
  const api = meetingApi("owned");
  const file = new File(["recording"], "test.wav");
  const signal = new AbortController().signal;
  await assert.rejects(api.upload(file, 30, signal), (error: unknown) =>
    confirmedUploadRejection(error),
  );
  fetchMock.mock.mockImplementation(async () =>
    Response.json(serviceUnavailable, { status: 503 }),
  );
  await assert.rejects(
    api.upload(file, 30, signal),
    (error: unknown) => !confirmedUploadRejection(error),
  );
});
