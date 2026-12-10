import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import {
  buildTranscript,
  validateDiarization,
} from "../../dist/audio-test/audio/audio-transcript.js";
import { exportTranscript } from "../../dist/audio-test/audio/audio-export.js";

async function readFixture(name) {
  return JSON.parse(
    await readFile(
      new URL(`../fixtures/contract-v2/${name}`, import.meta.url),
      "utf8",
    ),
  );
}

function mapAudioV2ToLlmExtractionRequest(
  audioTranscript,
  {
    requestId = "req-aud01-contract-check",
    meetingId = "cmh00000000000000000000001",
    title = "Họp rà soát tích hợp tuần 2",
    anchorDate = "2026-12-09",
    timezone = "Asia/Ho_Chi_Minh",
    revisionId = "rev-0001",
    participants = [],
    requestedModules = ["meeting_summary", "action_items"],
  } = {},
) {
  if (!audioTranscript.segments.length) return null;
  return {
    contract_version: "1.0",
    request_id: requestId,
    meeting: {
      id: meetingId,
      title: title.trim(),
      anchor_date: anchorDate,
      timezone,
      duration_seconds: audioTranscript.duration_sec,
      participants,
    },
    transcript: {
      revision_id: revisionId,
      language: audioTranscript.language,
      segments: audioTranscript.segments.map((segment) => ({
        id: segment.id,
        start: segment.start,
        end: segment.end,
        speaker_id: segment.speaker === "unknown" ? null : segment.speaker,
        text: segment.text,
      })),
    },
    extraction: {
      output_language: "vi",
      requested_modules: requestedModules,
    },
  };
}

function assertValidLlmExtractionRequestV1(request) {
  assert.equal(request.contract_version, "1.0");
  assert.ok(
    typeof request.request_id === "string" &&
      request.request_id.trim().length >= 1 &&
      request.request_id.length <= 128,
  );
  assert.ok(
    Number.isFinite(request.meeting.duration_seconds) &&
      request.meeting.duration_seconds > 0,
  );
  assert.match(
    request.transcript.language,
    /^(?:[A-Za-z]{2,3}|mul)(?:-[A-Za-z0-9]{2,8})*$/,
  );
  assert.ok(request.transcript.segments.length >= 1);

  const ids = new Set();
  let previousStart = -Infinity;
  for (const segment of request.transcript.segments) {
    assert.ok(!ids.has(segment.id), `duplicate segment ID: ${segment.id}`);
    ids.add(segment.id);
    assert.ok(segment.id.trim().length >= 1 && segment.id.length <= 128);
    assert.ok(Number.isFinite(segment.start) && segment.start >= 0);
    assert.ok(
      Number.isFinite(segment.end) &&
        segment.end > segment.start &&
        segment.end <= request.meeting.duration_seconds,
    );
    assert.ok(segment.start >= previousStart);
    previousStart = segment.start;
    assert.ok(
      segment.speaker_id === null ||
        (typeof segment.speaker_id === "string" &&
          segment.speaker_id !== "unknown" &&
          segment.speaker_id.trim().length >= 1),
    );
    assert.ok(
      typeof segment.text === "string" && segment.text.trim().length > 0,
    );
  }

  const mappedSpeakers = new Map();
  for (const participant of request.meeting.participants) {
    for (const speakerId of participant.speaker_ids) {
      assert.notEqual(speakerId, "unknown");
      assert.ok(
        !mappedSpeakers.has(speakerId) ||
          mappedSpeakers.get(speakerId) === participant.id,
      );
      mappedSpeakers.set(speakerId, participant.id);
    }
  }
}

test("AUD-01 standard, MP4-offset/unknown and empty-speech fixtures match runtime builder output", async () => {
  const [standard, mp4Offset, emptySpeech] = await Promise.all([
    readFixture("transcript-v2-standard.json"),
    readFixture("transcript-v2-mp4-offset-unknown.json"),
    readFixture("transcript-v2-empty-speech.json"),
  ]);

  assert.deepEqual(
    buildTranscript(
      "00000000-0000-0000-0000-000000000010",
      45,
      0,
      validateDiarization(
        {
          segments: [
            {
              start: 1.2,
              end: 6.5,
              speaker: "A",
              text: "Chào mọi người, hôm nay nhóm rà lại kế hoạch tích hợp tuần hai.",
            },
            {
              start: 6.8,
              end: 13.4,
              speaker: "B",
              text: "Em sẽ hoàn thiện bản hợp đồng API trước thứ Sáu này.",
            },
            {
              start: 13,
              end: 15.2,
              speaker: "A",
              text: "Nhớ kiểm tra thêm giới hạn dung lượng file một trăm mê.",
            },
            {
              start: 16,
              end: 22.5,
              speaker: "B",
              text: "Chốt dùng một model diarization để giữ nhãn người nói nhất quán.",
            },
          ],
        },
        45,
      ),
    ),
    standard,
  );

  assert.deepEqual(
    buildTranscript(
      "00000000-0000-0000-0000-000000000011",
      32.5,
      0.25,
      validateDiarization(
        {
          segments: [
            {
              start: 0.5,
              end: 4,
              speaker: "speaker_0",
              text: "Bản ghi MP4 này bắt đầu hình trước tiếng không phẩy hai mươi lăm giây.",
            },
            {
              start: 4.5,
              end: 7.25,
              speaker: "unknown",
              text: "Có tiếng nói ngắn chưa rõ người phát biểu.",
            },
            {
              start: 8,
              end: 14.75,
              speaker: "speaker_1",
              text: "Tuần sau nhóm kiểm tra tua video về đúng mốc nguồn.",
            },
          ],
        },
        32.25,
      ),
    ),
    mp4Offset,
  );

  assert.deepEqual(
    buildTranscript(
      "00000000-0000-0000-0000-000000000012",
      15,
      0,
      validateDiarization({ text: "", segments: [] }, 15),
    ),
    emptySpeech,
  );
});

test("AUD-01 fixtures map cleanly to LLM Contract v1 ExtractionRequest invariants", async () => {
  const [standard, mp4Offset, emptySpeech] = await Promise.all([
    readFixture("transcript-v2-standard.json"),
    readFixture("transcript-v2-mp4-offset-unknown.json"),
    readFixture("transcript-v2-empty-speech.json"),
  ]);

  const mappedStandard = mapAudioV2ToLlmExtractionRequest(standard, {
    participants: [
      {
        id: "participant-1",
        display_name: "Minh",
        speaker_ids: ["speaker_1"],
      },
    ],
  });
  assertValidLlmExtractionRequestV1(mappedStandard);
  assert.equal(mappedStandard.transcript.segments[2].start, 13);
  assert.ok(
    mappedStandard.transcript.segments[2].start <
      mappedStandard.transcript.segments[1].end,
    "speaker overlap remains valid under non-decreasing start order",
  );

  const mappedMp4 = mapAudioV2ToLlmExtractionRequest(mp4Offset);
  assertValidLlmExtractionRequestV1(mappedMp4);
  assert.equal(mappedMp4.transcript.segments[0].start, 0.75);
  assert.equal(mappedMp4.transcript.segments[1].speaker_id, null);
  assert.equal(mappedMp4.transcript.segments[2].speaker_id, "speaker_2");

  assert.equal(mapAudioV2ToLlmExtractionRequest(emptySpeech), null);
});

test("AUD-01 metadata, job/error and export contracts stay consistent", async () => {
  const [uploadMp4, jobExamples, standard, mp4Offset, emptySpeech] =
    await Promise.all([
      readFixture("audio-upload-mp4-offset.json"),
      readFixture("job-and-error-examples.json"),
      readFixture("transcript-v2-standard.json"),
      readFixture("transcript-v2-mp4-offset-unknown.json"),
      readFixture("transcript-v2-empty-speech.json"),
    ]);

  assert.equal(uploadMp4.process_preconditions, true);
  assert.equal(
    uploadMp4.source.audio_start_sec,
    mp4Offset.source_audio_start_sec,
  );
  assert.equal(
    Date.parse(uploadMp4.expires_at) - Date.parse(uploadMp4.created_at),
    uploadMp4.retention_days * 86400_000,
  );
  assert.deepEqual(jobExamples.retryable_worker_error_codes, [
    "PROVIDER_UNAVAILABLE",
    "AUDIO_PROCESSING_TIMEOUT",
  ]);
  assert.equal(jobExamples.http_errors.upload_busy.headers["Retry-After"], "2");

  for (const transcript of [standard, mp4Offset, emptySpeech]) {
    for (const format of ["json", "txt", "srt", "md", "xlsx", "pdf"]) {
      const output = await exportTranscript(transcript, format);
      assert.ok(output.byteLength >= 0);
      if (format !== "txt" && format !== "srt") {
        assert.ok(output.byteLength > 0);
      }
    }
  }
});
