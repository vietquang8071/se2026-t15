import { execFile } from "node:child_process";
import { mkdir, rm, stat } from "node:fs/promises";
import { join } from "node:path";
import { promisify } from "node:util";
import { AudioServiceError, positiveNumber } from "./audio-types.js";
import { OPENAI_MAX_BYTES } from "./audio-provider.js";

const exec = promisify(execFile);

export async function ffmpeg(args: string[], signal: AbortSignal) {
  try {
    await exec(
      process.env.FFMPEG_PATH ?? "ffmpeg",
      [
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-protocol_whitelist",
        "file,pipe",
        "-threads",
        "1",
        "-y",
        ...args,
      ],
      {
        signal,
        timeout: positiveNumber("AUDIO_FFMPEG_TIMEOUT_MS", 180_000, 600_000),
        maxBuffer: 256 * 1024,
      },
    );
  } catch (error) {
    if (signal.aborted) throw signal.reason;
    const failure = error as NodeJS.ErrnoException & { killed?: boolean };
    throw new AudioServiceError(
      failure.code === "ENOENT" || failure.code === "EACCES"
        ? "AUDIO_TOOL_UNAVAILABLE"
        : failure.killed
          ? "AUDIO_PROCESSING_TIMEOUT"
          : "AUDIO_PROCESSING_FAILED",
      503,
    );
  }
}

export async function probeDuration(path: string, signal: AbortSignal) {
  let stdout: string;
  try {
    ({ stdout } = await exec(
      process.env.FFPROBE_PATH ?? "ffprobe",
      [
        "-v",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        path,
      ],
      { signal, timeout: 10_000, maxBuffer: 64 * 1024 },
    ));
  } catch (error) {
    if (signal.aborted) throw signal.reason;
    const failure = error as NodeJS.ErrnoException & { killed?: boolean };
    throw new AudioServiceError(
      failure.code === "ENOENT" || failure.code === "EACCES"
        ? "AUDIO_TOOL_UNAVAILABLE"
        : failure.killed
          ? "AUDIO_PROCESSING_TIMEOUT"
          : "INVALID_PROCESSED_DURATION",
      failure.code === "ENOENT" || failure.code === "EACCES" || failure.killed
        ? 503
        : 422,
    );
  }
  let duration: number;
  try {
    duration = Number(JSON.parse(stdout).format?.duration);
  } catch {
    throw new AudioServiceError("INVALID_PROCESSED_DURATION", 422);
  }
  if (!Number.isFinite(duration) || duration <= 0 || duration > 3600.1)
    throw new AudioServiceError("INVALID_PROCESSED_DURATION", 422);
  return duration;
}

export function selectMp3Bitrates(durationSeconds: number): string[] {
  if (durationSeconds <= 1500) return ["96k", "64k", "32k"];
  if (durationSeconds <= 2400) return ["64k", "48k", "32k"];
  return ["48k", "32k"];
}

export interface PrepareAudioOptions {
  format?: "wav" | "mp3";
  skipProviderMedia?: boolean;
}

export async function prepareAudio(
  source: string,
  directory: string,
  signal: AbortSignal,
  options: PrepareAudioOptions = {},
) {
  await mkdir(directory, { recursive: true });
  const wav = join(directory, "normalized.wav");
  const hasExistingWav = await stat(wav)
    .then((info) => info.isFile() && info.size > 44)
    .catch(() => false);
  if (!options.skipProviderMedia || !hasExistingWav) {
    await ffmpeg(
      [
        "-i",
        source,
        "-map",
        "0:a:0",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        wav,
      ],
      signal,
    );
  }
  const duration = await probeDuration(wav, signal);
  const format = options.format ?? "mp3";
  if (options.skipProviderMedia || format === "wav") {
    return { wav, mp3: wav, providerMedia: wav, duration };
  }

  const mp3 = join(directory, "diarization.mp3");
  // Keep one provider request with adaptive bitrate while staying under OpenAI's cap.
  for (const bitrate of selectMp3Bitrates(duration)) {
    await ffmpeg(
      [
        "-i",
        wav,
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "libmp3lame",
        "-b:a",
        bitrate,
        mp3,
      ],
      signal,
    );
    if ((await stat(mp3)).size < OPENAI_MAX_BYTES) {
      return { wav, mp3, providerMedia: mp3, duration };
    }
  }
  await rm(mp3, { force: true });
  throw new AudioServiceError("PROVIDER_FILE_TOO_LARGE", 422);
}
