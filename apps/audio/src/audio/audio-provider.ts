import { openAsBlob } from "node:fs";
import { stat } from "node:fs/promises";
import { setTimeout as delay } from "node:timers/promises";
import { AudioServiceError, positiveNumber } from "./audio-types.js";
import type { DiarizationResult } from "./audio-types.js";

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
  ): Promise<unknown>;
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

export function normalizeAssemblyAIResponse(
  payload: unknown,
): DiarizationResult {
  if (!payload || typeof payload !== "object") {
    throw new AudioServiceError("PROVIDER_INVALID_DIARIZATION", 502);
  }
  const data = payload as AssemblyAITranscriptPayload;
  const text = typeof data.text === "string" ? data.text : undefined;
  const utterances = Array.isArray(data.utterances) ? data.utterances : [];
  if (utterances.length > 0) {
    const segments = utterances.map((item) => {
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
      return {
        start: item.start / 1000,
        end: item.end / 1000,
        speaker,
        text: item.text,
      };
    });
    return { text, segments };
  }
  const words = Array.isArray(data.words) ? data.words : [];
  if (words.length > 0) {
    const grouped: DiarizationResult["segments"] = [];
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
      const speaker =
        typeof word.speaker === "string" && word.speaker.trim()
          ? word.speaker.trim()
          : "unknown";
      const start = word.start / 1000;
      const end = word.end / 1000;
      const last = grouped[grouped.length - 1];
      if (last && last.speaker === speaker) {
        last.end = Math.max(last.end, end);
        last.text = `${last.text} ${word.text}`.trim();
      } else {
        grouped.push({ start, end, speaker, text: word.text });
      }
    }
    return { text, segments: grouped };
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

      const createResponse = await fetch(`${base}/transcript`, {
        method: "POST",
        headers: {
          Authorization: key,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          audio_url: uploadBody.upload_url,
          speech_models: [ASSEMBLYAI_DIARIZATION_MODEL],
          language_code: "vi",
          speaker_labels: true,
          punctuate: true,
          format_text: true,
        }),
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
) {
  return activeSttProvider().transcribe(filePath, signal, beforeCall);
}
