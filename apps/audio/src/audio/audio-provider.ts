import { openAsBlob } from "node:fs";
import { stat } from "node:fs/promises";
import { setTimeout as delay } from "node:timers/promises";
import { AudioServiceError, positiveNumber } from "./audio-types.js";
import type {
  DiarizationResult,
  TranscriptionOptions,
} from "./audio-types.js";

export const OPENAI_MAX_BYTES = 24_000_000;
export const ASSEMBLYAI_MAX_BYTES = 2_200_000_000;
export const PROVIDER_MAX_BYTES = OPENAI_MAX_BYTES;
export const OPENAI_DIARIZATION_MODEL = "gpt-4o-transcribe-diarize";
export const ASSEMBLYAI_DIARIZATION_MODEL = "assemblyai-stt-3-7";
export const DIARIZATION_MODEL = ASSEMBLYAI_DIARIZATION_MODEL;

export type SttProviderName = "assemblyai" | "openai";

export interface SpeechDiarizationProvider {
  readonly id: SttProviderName;
  readonly model: string;
  readonly maxBytes: number;
  readonly mediaFormat: "wav" | "mp3";
  hasKey(): boolean;
  missingKeyCode(): string;
  transcribe(
    filePath: string,
    signal: AbortSignal,
    beforeCall: () => Promise<void>,
    options?: TranscriptionOptions,
  ): Promise<unknown>;
}

const CONTROL_CHARS = /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/;
const ALLOWED_PROCESS_OPTION_KEYS = new Set([
  "prompt",
  "keyterms",
  "speaker_options",
]);
const ALLOWED_SPEAKER_OPTION_KEYS = new Set([
  "min_speakers_expected",
  "max_speakers_expected",
]);

function normalizeKeytermList(raw: unknown): string[] {
  if (!Array.isArray(raw) || raw.length > 1000) {
    throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
  }
  const seen = new Set<string>();
  const terms: string[] = [];
  for (const item of raw) {
    if (typeof item !== "string" || CONTROL_CHARS.test(item)) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    const cleaned = item.normalize("NFC").replace(/\s+/g, " ").trim();
    if (!cleaned || cleaned.length > 100 || cleaned.split(" ").length > 6) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    if (!seen.has(cleaned)) {
      seen.add(cleaned);
      terms.push(cleaned);
    }
  }
  return terms;
}

export function parseProcessOptions(
  body: unknown,
): TranscriptionOptions | undefined {
  if (body === undefined || body === null) return undefined;
  if (typeof body !== "object" || Array.isArray(body)) {
    throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
  }
  const record = body as Record<string, unknown>;
  const keys = Object.keys(record);
  if (keys.length === 0) return undefined;
  if (keys.some((key) => !ALLOWED_PROCESS_OPTION_KEYS.has(key))) {
    throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
  }
  const options: TranscriptionOptions = {};
  if (record.prompt !== undefined) {
    if (typeof record.prompt !== "string" || CONTROL_CHARS.test(record.prompt)) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    const prompt = record.prompt.normalize("NFC").trim();
    if (prompt.length > 1500) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    if (prompt) options.prompt = prompt;
  }
  if (record.keyterms !== undefined) {
    const keyterms = normalizeKeytermList(record.keyterms);
    if (keyterms.length > 0) options.keyterms = keyterms;
  }
  if (record.speaker_options !== undefined) {
    if (
      !record.speaker_options ||
      typeof record.speaker_options !== "object" ||
      Array.isArray(record.speaker_options)
    ) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    const sp = record.speaker_options as Record<string, unknown>;
    if (Object.keys(sp).some((key) => !ALLOWED_SPEAKER_OPTION_KEYS.has(key))) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    const min = sp.min_speakers_expected;
    const max = sp.max_speakers_expected;
    if (
      min !== undefined &&
      (!Number.isInteger(min) || (min as number) < 1 || (min as number) > 20)
    ) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    if (
      max !== undefined &&
      (!Number.isInteger(max) || (max as number) < 1 || (max as number) > 20)
    ) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    if (
      typeof min === "number" &&
      typeof max === "number" &&
      min > max
    ) {
      throw new AudioServiceError("INVALID_PROCESS_OPTIONS", 400);
    }
    if (min !== undefined || max !== undefined) {
      options.speaker_options = {
        ...(typeof min === "number" && { min_speakers_expected: min }),
        ...(typeof max === "number" && { max_speakers_expected: max }),
      };
    }
  }
  return Object.keys(options).length > 0 ? options : undefined;
}

function envDefaultTranscriptionOptions(): {
  prompt?: string;
  keyterms: string[];
  disfluencies?: boolean;
} {
  const prompt = process.env.ASSEMBLYAI_PROMPT?.normalize("NFC").trim();
  const rawTerms = process.env.ASSEMBLYAI_KEYTERMS?.trim();
  const keyterms: string[] = [];
  if (rawTerms) {
    const seen = new Set<string>();
    for (const part of rawTerms.split(/[,\n]/)) {
      const cleaned = part.normalize("NFC").replace(/\s+/g, " ").trim();
      if (
        cleaned &&
        cleaned.length <= 100 &&
        cleaned.split(" ").length <= 6 &&
        !seen.has(cleaned) &&
        keyterms.length < 1000
      ) {
        seen.add(cleaned);
        keyterms.push(cleaned);
      }
    }
  }
  const rawDisfluencies = process.env.ASSEMBLYAI_DISFLUENCIES?.trim().toLowerCase();
  const disfluencies =
    rawDisfluencies === "false"
      ? false
      : rawDisfluencies === "true"
        ? true
        : undefined;
  return {
    prompt: prompt ? prompt.slice(0, 1500) : undefined,
    keyterms,
    disfluencies,
  };
}

export function sttProviderName(): SttProviderName {
  const raw = process.env.AUDIO_STT_PROVIDER?.trim().toLowerCase();
  if (!raw || raw === "assemblyai") return "assemblyai";
  if (raw === "openai") return "openai";
  throw new Error(`Invalid configuration: AUDIO_STT_PROVIDER`);
}

export function assemblyAIKey() {
  return process.env.ASSEMBLYAI_API_KEY?.trim();
}

export function openAIKey() {
  return (
    process.env.OPENAI_API_KEY?.trim() || process.env.OpenAI_API_KEY?.trim()
  );
}

function parseRetryAfterMs(response: Response) {
  const raw = response.headers.get("retry-after");
  if (!raw) return 0;
  const numeric = Number(raw);
  if (Number.isFinite(numeric) && numeric > 0) {
    return Math.min(30, numeric) * 1000;
  }
  const timestamp = Date.parse(raw);
  if (Number.isFinite(timestamp)) {
    const deltaSec = (timestamp - Date.now()) / 1000;
    if (deltaSec > 0) return Math.min(30, deltaSec) * 1000;
  }
  return 0;
}

function backoffWithJitter(attempt: number, retryAfterMs: number) {
  const base = 1000 * 2 ** attempt;
  const jitter = Math.floor(Math.random() * 250);
  return Math.max(retryAfterMs, base + jitter);
}

interface AssemblyAIWord {
  start?: unknown;
  end?: unknown;
  speaker?: unknown;
  text?: unknown;
}

interface ValidatedWord {
  startMs: number;
  endMs: number;
  speaker: string;
  text: string;
}

interface AssemblyAIUtterance {
  start?: unknown;
  end?: unknown;
  speaker?: unknown;
  text?: unknown;
  words?: AssemblyAIWord[];
}

interface AssemblyAITranscriptPayload {
  id?: unknown;
  status?: unknown;
  error?: unknown;
  text?: unknown;
  utterances?: AssemblyAIUtterance[] | null;
  words?: AssemblyAIWord[] | null;
}

const VIETNAMESE_CLAUSE_STARTERS = new Set([
  "nhưng",
  "tuy",
  "vì",
  "bởi",
  "nên",
  "còn",
  "đồng",
  "ngoài",
  "sau",
  "trước",
  "do",
  "thành",
  "chính",
  "tức",
  "ví",
  "nói",
  "một",
]);

function assemblyAIMaxSegmentSec() {
  return positiveNumber("ASSEMBLYAI_MAX_SEGMENT_SEC", 15, 60);
}

function isClauseStarterWord(text: string) {
  const cleaned = text
    .trim()
    .toLowerCase()
    .replace(/^[^a-zA-Z0-9\u00C0-\u1EF9]+|[^a-zA-Z0-9\u00C0-\u1EF9]+$/g, "");
  return VIETNAMESE_CLAUSE_STARTERS.has(cleaned);
}

function parseAssemblyAIWords(
  rawWords: AssemblyAIWord[] | undefined,
  fallbackSpeaker: string,
): ValidatedWord[] | null {
  if (!Array.isArray(rawWords) || rawWords.length === 0) return null;
  const parsed: ValidatedWord[] = [];
  for (const word of rawWords) {
    if (
      !word ||
      typeof word.start !== "number" ||
      typeof word.end !== "number" ||
      !Number.isFinite(word.start) ||
      !Number.isFinite(word.end) ||
      typeof word.text !== "string"
    ) {
      return null;
    }
    const text = word.text.trim();
    if (!text) continue;
    const speaker =
      typeof word.speaker === "string" && word.speaker.trim()
        ? word.speaker.trim()
        : fallbackSpeaker;
    parsed.push({
      startMs: word.start,
      endMs: Math.max(word.start, word.end),
      speaker,
      text,
    });
  }
  return parsed.length > 0 ? parsed : null;
}

/**
 * Splits overly long continuous utterances using real word-level acoustic timestamps
 * (sentence punctuation, real inter-word silence pauses, clause markers) without
 * fabricating or interpolating timestamps.
 */
export function splitWordsIntoSegments(
  words: ValidatedWord[],
  speaker: string,
  maxSegmentSec = assemblyAIMaxSegmentSec(),
): DiarizationResult["segments"] {
  if (words.length === 0) return [];
  const totalSec = (words[words.length - 1].endMs - words[0].startMs) / 1000;
  if (words.length < 2 || totalSec <= maxSegmentSec) {
    return [
      {
        start: words[0].startMs / 1000,
        end: words[words.length - 1].endMs / 1000,
        speaker,
        text: words.map((w) => w.text).join(" "),
      },
    ];
  }

  const hardCapSec = Math.min(25, Math.max(maxSegmentSec + 5, 18));
  const minSegSec = Math.min(4, maxSegmentSec / 2);
  const softWindowSec = Math.max(minSegSec + 2, maxSegmentSec - 3);
  const segments: DiarizationResult["segments"] = [];
  let startIdx = 0;

  while (startIdx < words.length) {
    const remainingSec =
      (words[words.length - 1].endMs - words[startIdx].startMs) / 1000;
    if (startIdx >= words.length - 1 || remainingSec <= maxSegmentSec) {
      segments.push({
        start: words[startIdx].startMs / 1000,
        end: words[words.length - 1].endMs / 1000,
        speaker,
        text: words
          .slice(startIdx)
          .map((w) => w.text)
          .join(" "),
      });
      break;
    }

    let chosenIdx = -1;
    let bestIdx = -1;
    let bestScore = -Infinity;

    for (let i = startIdx; i < words.length - 1; i++) {
      const durSec = (words[i].endMs - words[startIdx].startMs) / 1000;
      const tailSec =
        (words[words.length - 1].endMs - words[i + 1].startMs) / 1000;
      const hasPositiveSides =
        words[i].endMs > words[startIdx].startMs &&
        words[words.length - 1].endMs > words[i + 1].startMs;
      const gapMs = Math.max(0, words[i + 1].startMs - words[i].endMs);
      const endsSentence = /[.?!…]["”’)\]]*$/.test(words[i].text);
      const endsClause = /[,;:]["”’)\]]*$/.test(words[i].text);

      if (hasPositiveSides && tailSec >= 2.0) {
        if (endsSentence && durSec >= 5) {
          chosenIdx = i;
          break;
        }
        if (gapMs >= 450 && durSec >= 6) {
          chosenIdx = i;
          break;
        }
        if ((endsClause || gapMs >= 250) && durSec >= softWindowSec) {
          chosenIdx = i;
          break;
        }
      }

      if (hasPositiveSides && durSec >= minSegSec && durSec <= hardCapSec) {
        let score = 0;
        if (endsSentence) score += 100;
        else if (endsClause) score += 35;
        score += Math.min(60, gapMs / 5);
        if (isClauseStarterWord(words[i + 1].text)) score += 20;
        if (tailSec < 2.0) score -= 40;
        score +=
          (1 - Math.abs(durSec - maxSegmentSec) / Math.max(1, hardCapSec)) * 15;
        if (score > bestScore) {
          bestScore = score;
          bestIdx = i;
        }
      }

      if (durSec >= hardCapSec) {
        chosenIdx = bestIdx !== -1 ? bestIdx : i;
        break;
      }
    }

    if (chosenIdx === -1) {
      chosenIdx = bestIdx !== -1 ? bestIdx : words.length - 1;
    }

    segments.push({
      start: words[startIdx].startMs / 1000,
      end: words[chosenIdx].endMs / 1000,
      speaker,
      text: words
        .slice(startIdx, chosenIdx + 1)
        .map((w) => w.text)
        .join(" "),
    });
    startIdx = chosenIdx + 1;
  }

  return segments;
}

export function normalizeAssemblyAIResponse(
  payload: unknown,
  maxSegmentSec = assemblyAIMaxSegmentSec(),
): DiarizationResult {
  if (!payload || typeof payload !== "object") {
    throw new AudioServiceError("PROVIDER_INVALID_DIARIZATION", 502);
  }
  const data = payload as AssemblyAITranscriptPayload;
  const text = typeof data.text === "string" ? data.text : undefined;
  const utterances = Array.isArray(data.utterances) ? data.utterances : [];
  if (utterances.length > 0) {
    const segments: DiarizationResult["segments"] = [];
    for (const item of utterances) {
      if (
        !item ||
        typeof item.start !== "number" ||
        typeof item.end !== "number" ||
        !Number.isFinite(item.start) ||
        !Number.isFinite(item.end) ||
        typeof item.text !== "string"
      ) {
        throw new AudioServiceError("PROVIDER_INVALID_DIARIZATION", 502);
      }
      const speaker =
        typeof item.speaker === "string" && item.speaker.trim()
          ? item.speaker.trim()
          : "unknown";
      const durationSec = (item.end - item.start) / 1000;
      const utteranceWords =
        durationSec > maxSegmentSec
          ? parseAssemblyAIWords(item.words, speaker)
          : null;
      if (utteranceWords && utteranceWords.length >= 2) {
        segments.push(
          ...splitWordsIntoSegments(utteranceWords, speaker, maxSegmentSec),
        );
      } else {
        segments.push({
          start: item.start / 1000,
          end: item.end / 1000,
          speaker,
          text: item.text,
        });
      }
    }
    return { text, segments };
  }
  const words = Array.isArray(data.words) ? data.words : [];
  if (words.length > 0) {
    const runs: { speaker: string; words: ValidatedWord[] }[] = [];
    for (const word of words) {
      if (
        !word ||
        typeof word.start !== "number" ||
        typeof word.end !== "number" ||
        !Number.isFinite(word.start) ||
        !Number.isFinite(word.end) ||
        typeof word.text !== "string"
      ) {
        throw new AudioServiceError("PROVIDER_INVALID_DIARIZATION", 502);
      }
      const cleaned = word.text.trim();
      if (!cleaned) continue;
      const speaker =
        typeof word.speaker === "string" && word.speaker.trim()
          ? word.speaker.trim()
          : "unknown";
      const entry: ValidatedWord = {
        startMs: word.start,
        endMs: Math.max(word.start, word.end),
        speaker,
        text: cleaned,
      };
      const last = runs[runs.length - 1];
      if (last && last.speaker === speaker) {
        last.words.push(entry);
      } else {
        runs.push({ speaker, words: [entry] });
      }
    }
    const segments = runs.flatMap((run) =>
      splitWordsIntoSegments(run.words, run.speaker, maxSegmentSec),
    );
    return { text, segments };
  }
  return { text: text ?? "", segments: [] };
}

function assemblyAIBaseUrl() {
  return (
    process.env.ASSEMBLYAI_BASE_URL?.trim().replace(/\/+$/, "") ||
    "https://api.assemblyai.com/v2"
  );
}

/** Native fetch keeps provider calls explicit: no hidden SDK retries. */
export async function transcribeWithAssemblyAI(
  filePath: string,
  signal: AbortSignal,
  beforeCall: () => Promise<void>,
  options?: TranscriptionOptions,
): Promise<DiarizationResult> {
  const key = assemblyAIKey();
  if (!key) throw new AudioServiceError("PROVIDER_KEY_MISSING", 503);
  if ((await stat(filePath)).size >= ASSEMBLYAI_MAX_BYTES)
    throw new AudioServiceError("PROVIDER_FILE_TOO_LARGE", 422);

  const base = assemblyAIBaseUrl();
  const timeoutMs = positiveNumber("ASSEMBLYAI_TIMEOUT_MS", 600_000, 600_000);
  const pollIntervalMs = positiveNumber(
    "ASSEMBLYAI_POLL_INTERVAL_MS",
    2_000,
    15_000,
  );

  for (let attempt = 0; attempt < 3; attempt++) {
    signal.throwIfAborted();
    await beforeCall();
    let retryAfter = 0;
    let transcriptId: string | undefined;
    const deadline = AbortSignal.timeout(timeoutMs);
    const combinedSignal = AbortSignal.any([signal, deadline]);
    try {
      const uploadResponse = await fetch(`${base}/upload`, {
        method: "POST",
        headers: {
          Authorization: key,
          "Content-Type": "application/octet-stream",
        },
        body: await openAsBlob(filePath, {
          type: "application/octet-stream",
        }),
        signal: combinedSignal,
      });
      if (!uploadResponse.ok) {
        if (uploadResponse.status === 401 || uploadResponse.status === 403)
          throw new AudioServiceError("PROVIDER_AUTH_FAILED", 502);
        if (uploadResponse.status === 402)
          throw new AudioServiceError("PROVIDER_QUOTA_EXHAUSTED", 503);
        if (uploadResponse.status !== 429 && uploadResponse.status < 500)
          throw new AudioServiceError("PROVIDER_REQUEST_REJECTED", 502);
        retryAfter = parseRetryAfterMs(uploadResponse);
        throw new Error("transient_upload_error");
      }
      const uploadBody = (await uploadResponse.json().catch(() => null)) as {
        upload_url?: unknown;
      } | null;
      if (
        !uploadBody ||
        typeof uploadBody.upload_url !== "string" ||
        !uploadBody.upload_url
      ) {
        throw new AudioServiceError("PROVIDER_INVALID_RESPONSE", 502);
      }

      const envDefaults = envDefaultTranscriptionOptions();
      const prompt = options?.prompt ?? envDefaults.prompt;
      const mergedKeyterms = [
        ...new Set([...(options?.keyterms ?? []), ...envDefaults.keyterms]),
      ].slice(0, 1000);
      const createPayload: Record<string, unknown> = {
        audio_url: uploadBody.upload_url,
        speech_models: [ASSEMBLYAI_DIARIZATION_MODEL],
        language_code: "vi",
        speaker_labels: true,
        punctuate: true,
        format_text: true,
      };
      if (prompt) createPayload.prompt = prompt;
      if (mergedKeyterms.length > 0)
        createPayload.keyterms_prompt = mergedKeyterms;
      if (options?.speaker_options)
        createPayload.speaker_options = options.speaker_options;
      if (envDefaults.disfluencies !== undefined)
        createPayload.disfluencies = envDefaults.disfluencies;

      const createResponse = await fetch(`${base}/transcript`, {
        method: "POST",
        headers: {
          Authorization: key,
          "Content-Type": "application/json",
        },
        body: JSON.stringify(createPayload),
        signal: combinedSignal,
      });
      if (!createResponse.ok) {
        if (createResponse.status === 401 || createResponse.status === 403)
          throw new AudioServiceError("PROVIDER_AUTH_FAILED", 502);
        if (createResponse.status === 402)
          throw new AudioServiceError("PROVIDER_QUOTA_EXHAUSTED", 503);
        if (createResponse.status !== 429 && createResponse.status < 500)
          throw new AudioServiceError("PROVIDER_REQUEST_REJECTED", 502);
        retryAfter = parseRetryAfterMs(createResponse);
        throw new Error("transient_create_error");
      }
      let current = (await createResponse
        .json()
        .catch(() => null)) as AssemblyAITranscriptPayload | null;
      if (!current || typeof current.id !== "string" || !current.id) {
        throw new AudioServiceError("PROVIDER_INVALID_RESPONSE", 502);
      }
      transcriptId = current.id;

      while (current.status !== "completed" && current.status !== "error") {
        await delay(pollIntervalMs, undefined, { signal: combinedSignal });
        const pollResponse = await fetch(
          `${base}/transcript/${encodeURIComponent(transcriptId)}`,
          {
            method: "GET",
            headers: { Authorization: key },
            signal: combinedSignal,
          },
        );
        if (!pollResponse.ok) {
          if (pollResponse.status === 401 || pollResponse.status === 403)
            throw new AudioServiceError("PROVIDER_AUTH_FAILED", 502);
          if (pollResponse.status === 402)
            throw new AudioServiceError("PROVIDER_QUOTA_EXHAUSTED", 503);
          if (pollResponse.status !== 429 && pollResponse.status < 500)
            throw new AudioServiceError("PROVIDER_REQUEST_REJECTED", 502);
          retryAfter = parseRetryAfterMs(pollResponse);
          throw new Error("transient_poll_error");
        }
        current = (await pollResponse
          .json()
          .catch(() => null)) as AssemblyAITranscriptPayload | null;
        if (!current || typeof current.status !== "string") {
          throw new AudioServiceError("PROVIDER_INVALID_RESPONSE", 502);
        }
      }

      if (current.status === "error") {
        throw new AudioServiceError("PROVIDER_REQUEST_REJECTED", 502);
      }
      return normalizeAssemblyAIResponse(current);
    } catch (error) {
      if (signal.aborted) throw signal.reason;
      if (error instanceof AudioServiceError) throw error;
    } finally {
      if (transcriptId) {
        await fetch(`${base}/transcript/${encodeURIComponent(transcriptId)}`, {
          method: "DELETE",
          headers: { Authorization: key },
          signal: AbortSignal.timeout(5_000),
        }).catch(() => undefined);
      }
    }
    if (attempt === 2) throw new AudioServiceError("PROVIDER_UNAVAILABLE", 503);
    await delay(backoffWithJitter(attempt, retryAfter), undefined, { signal });
  }
  throw new AudioServiceError("PROVIDER_UNAVAILABLE", 503);
}

/** Native fetch keeps provider calls explicit: no hidden SDK retries. */
export async function transcribeWithOpenAI(
  filePath: string,
  signal: AbortSignal,
  beforeCall: () => Promise<void>,
): Promise<unknown> {
  const key = openAIKey();
  if (!key) throw new AudioServiceError("OPENAI_KEY_MISSING", 503);
  if ((await stat(filePath)).size >= OPENAI_MAX_BYTES)
    throw new AudioServiceError("PROVIDER_FILE_TOO_LARGE", 422);
  for (let attempt = 0; attempt < 3; attempt++) {
    signal.throwIfAborted();
    const form = new FormData();
    form.set(
      "file",
      await openAsBlob(filePath, { type: "audio/mpeg" }),
      "audio.mp3",
    );
    form.set("model", OPENAI_DIARIZATION_MODEL);
    form.set("language", "vi");
    form.set("response_format", "diarized_json");
    form.set("chunking_strategy", "auto");
    await beforeCall();
    let retryAfter = 0;
    try {
      const timeout = AbortSignal.timeout(
        positiveNumber("OPENAI_TIMEOUT_MS", 600_000, 600_000),
      );
      const response = await fetch(
        "https://api.openai.com/v1/audio/transcriptions",
        {
          method: "POST",
          body: form,
          headers: { Authorization: `Bearer ${key}` },
          signal: AbortSignal.any([signal, timeout]),
        },
      );
      if (response.ok) {
        try {
          return await response.json();
        } catch {
          throw new AudioServiceError("PROVIDER_INVALID_RESPONSE", 502);
        }
      }
      // Never put raw provider error bodies (potential private data) in logs.
      const body = (await response.json().catch(() => ({}))) as {
        error?: { code?: string };
      };
      if (response.status === 401 || response.status === 403)
        throw new AudioServiceError("PROVIDER_AUTH_FAILED", 502);
      if (body.error?.code === "insufficient_quota")
        throw new AudioServiceError("PROVIDER_QUOTA_EXHAUSTED", 503);
      if (response.status !== 429 && response.status < 500)
        throw new AudioServiceError("PROVIDER_REQUEST_REJECTED", 502);
      retryAfter = parseRetryAfterMs(response);
    } catch (error) {
      if (signal.aborted) throw signal.reason;
      if (error instanceof AudioServiceError) throw error;
    }
    if (attempt === 2) throw new AudioServiceError("PROVIDER_UNAVAILABLE", 503);
    await delay(backoffWithJitter(attempt, retryAfter), undefined, {
      signal,
    });
  }
  throw new AudioServiceError("PROVIDER_UNAVAILABLE", 503);
}

export const assemblyAIProvider: SpeechDiarizationProvider = {
  id: "assemblyai",
  model: ASSEMBLYAI_DIARIZATION_MODEL,
  maxBytes: ASSEMBLYAI_MAX_BYTES,
  mediaFormat: "wav",
  hasKey: () => Boolean(assemblyAIKey()),
  missingKeyCode: () => "PROVIDER_KEY_MISSING",
  transcribe: transcribeWithAssemblyAI,
};

export const openAIProvider: SpeechDiarizationProvider = {
  id: "openai",
  model: OPENAI_DIARIZATION_MODEL,
  maxBytes: OPENAI_MAX_BYTES,
  mediaFormat: "mp3",
  hasKey: () => Boolean(openAIKey()),
  missingKeyCode: () => "OPENAI_KEY_MISSING",
  transcribe: transcribeWithOpenAI,
};

export function activeSttProvider(): SpeechDiarizationProvider {
  return sttProviderName() === "openai" ? openAIProvider : assemblyAIProvider;
}

export function transcribeWithDiarization(
  filePath: string,
  signal: AbortSignal,
  beforeCall: () => Promise<void>,
  options?: TranscriptionOptions,
) {
  return activeSttProvider().transcribe(filePath, signal, beforeCall, options);
}
