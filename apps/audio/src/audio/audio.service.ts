import {
  Injectable,
  Logger,
  OnModuleDestroy,
  OnModuleInit,
} from "@nestjs/common";
import { randomUUID } from "node:crypto";
import { mkdir, open, readdir, rename, rm } from "node:fs/promises";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import pg from "pg";
import { Prisma } from "../generated/prisma/client.js";
import { PrismaService } from "../prisma.service.js";
import { inspectAudio } from "./audio-inspection.js";
import type { AudioMetadata } from "./audio-inspection.js";
import { AudioServiceError, positiveNumber } from "./audio-types.js";
import type { AudioTranscript, TranscriptionOptions } from "./audio-types.js";
import { prepareAudio } from "./audio-media.js";
import { activeSttProvider } from "./audio-provider.js";
import type { SpeechDiarizationProvider } from "./audio-provider.js";
import { buildTranscript, validateDiarization } from "./audio-transcript.js";

function json(value: unknown): Prisma.InputJsonValue {
  return JSON.parse(JSON.stringify(value));
}

function positiveInteger(name: string, fallback: number, max: number) {
  const value = positiveNumber(name, fallback, max);
  if (!Number.isInteger(value)) {
    throw new Error(`Invalid configuration: ${name}`);
  }
  return value;
}

interface ActiveJob {
  audioId: string;
  controller: AbortController;
  done: Promise<void>;
}

@Injectable()
export class AudioService implements OnModuleInit, OnModuleDestroy {
  readonly root = resolve(
    process.env.AUDIO_STORAGE_DIR ??
      fileURLToPath(new URL("../../../../data/audio", import.meta.url)),
  );
  readonly incoming = join(this.root, "incoming");
  private readonly logger = new Logger(AudioService.name);
  private lock?: pg.Client;
  private timer?: NodeJS.Timeout;
  private tickPromise?: Promise<void>;
  private lastCleanupAt = 0;
  private stopping = false;
  private readonly activeJobs = new Map<string, ActiveJob>();
  private activePrepares = 0;
  private readonly prepareWaiters: Array<() => void> = [];
  provider?: SpeechDiarizationProvider["transcribe"];
  uploads = 0;

  constructor(private readonly prisma: PrismaService) {}
  get db() {
    return this.prisma.client;
  }
  get available() {
    return !this.stopping && Boolean(this.lock);
  }
  get sttProvider(): SpeechDiarizationProvider {
    return activeSttProvider();
  }
  private get workerConcurrency() {
    return positiveInteger("AUDIO_WORKER_CONCURRENCY", 3, 8);
  }
  private get prepareConcurrency() {
    return positiveInteger("AUDIO_PREPARE_CONCURRENCY", 2, 4);
  }

  private async acquirePrepareSlot(signal: AbortSignal): Promise<() => void> {
    signal.throwIfAborted();
    if (this.activePrepares >= this.prepareConcurrency) {
      await new Promise<void>((resolveSlot, rejectSlot) => {
        const onAbort = () => {
          const idx = this.prepareWaiters.indexOf(grant);
          if (idx !== -1) this.prepareWaiters.splice(idx, 1);
          rejectSlot(signal.reason);
        };
        const grant = () => {
          signal.removeEventListener("abort", onAbort);
          resolveSlot();
        };
        signal.addEventListener("abort", onAbort, { once: true });
        this.prepareWaiters.push(grant);
      });
    }
    this.activePrepares++;
    let released = false;
    return () => {
      if (released) return;
      released = true;
      this.activePrepares = Math.max(0, this.activePrepares - 1);
      const next = this.prepareWaiters.shift();
      if (next) next();
    };
  }

  private abortAllJobs() {
    for (const active of this.activeJobs.values()) {
      active.controller.abort();
    }
  }

  private logEvent(
    level: "log" | "warn" | "error",
    event: string,
    fields: Record<string, string | number | boolean | null | undefined>,
  ) {
    this.logger[level](
      JSON.stringify({
        event,
        service: "audio",
        ...fields,
      }),
    );
  }

  async onModuleInit() {
    if (!process.env.AUDIO_API_KEY || process.env.AUDIO_API_KEY.length < 24)
      throw new Error("AUDIO_API_KEY must contain at least 24 characters");
    // One service instance owns this database/storage. Holding a session lock
    // makes restart recovery and delete-vs-worker ordering explicit and safe.
    this.lock = new pg.Client({
      connectionString: process.env.AUDIO_DATABASE_URL,
    });
    await this.lock.connect();
    const result = await this.lock.query(
      "SELECT pg_try_advisory_lock(202615, 1) AS acquired",
    );
    if (!result.rows[0].acquired) {
      await this.lock.end();
      throw new Error(
        "Another audio service instance already owns this database",
      );
    }
    const handleLockLost = () => {
      if (this.stopping) return;
      this.stopping = true;
      this.abortAllJobs();
      this.logEvent("error", "worker_lock_lost", {});
    };
    this.lock.on("error", handleLockLost);
    this.lock.on("end", handleLockLost);
    await mkdir(this.incoming, { recursive: true });
    for (const file of await readdir(this.incoming))
      await rm(join(this.incoming, file), { recursive: true, force: true });
    await this.db.audioJob.updateMany({
      where: { status: "running" },
      data: { status: "queued", stage: "recovered" },
    });
    this.timer = setInterval(() => {
      if (!this.tickPromise)
        this.tickPromise = this.tick().finally(() => {
          this.tickPromise = undefined;
        });
    }, 1000);
    this.timer.unref();
    await this.cleanup();
    // Reconcile files written before a crash but never committed to the DB.
    for (const id of await readdir(this.root)) {
      if (
        this.isId(id) &&
        !(await this.db.audioAsset.findUnique({
          where: { id },
          select: { id: true },
        }))
      )
        await this.db.$transaction(
          async (tx) => {
            // Wait for any unresolved insert to commit or roll back before unlinking its source.
            await tx.$executeRaw`LOCK TABLE "AudioAsset" IN SHARE MODE`;
            if (
              !(await tx.audioAsset.findUnique({
                where: { id },
                select: { id: true },
              }))
            ) {
              await rm(join(this.root, id), { recursive: true, force: true });
            }
          },
          { isolationLevel: Prisma.TransactionIsolationLevel.ReadCommitted },
        );
    }
  }

  async onModuleDestroy() {
    this.stopping = true;
    if (this.timer) clearInterval(this.timer);
    this.abortAllJobs();
    await this.tickPromise;
    await Promise.allSettled(
      [...this.activeJobs.values()].map((active) => active.done),
    );
    await this.lock?.end();
  }

  private isId(id: string) {
    return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
      id,
    );
  }

  async get(id: string) {
    if (!this.isId(id)) throw new AudioServiceError("AUDIO_NOT_FOUND", 404);
    const asset = await this.db.audioAsset.findUnique({ where: { id } });
    if (!asset || asset.status === "deleted")
      throw new AudioServiceError("AUDIO_NOT_FOUND", 404);
    if (asset.expiresAt <= new Date())
      throw new AudioServiceError("AUDIO_EXPIRED", 410);
    return asset;
  }

  async upload(
    file: Express.Multer.File,
    retention: unknown,
    signal?: AbortSignal,
    id: string = randomUUID(),
  ) {
    const startedAt = Date.now();
    try {
      if (retention !== "30" && retention !== "60")
        throw new AudioServiceError("INVALID_RETENTION_DAYS", 400);
      const metadata = await inspectAudio(
        {
          filePath: file.path,
          originalName: file.originalname,
          mimeType: file.mimetype,
        },
        this.incoming,
        {
          ffmpegPath: process.env.FFMPEG_PATH,
          ffprobePath: process.env.FFPROBE_PATH,
          signal,
        },
      );
      const directory = join(this.root, id);
      await mkdir(directory);
      let commitPossible = false;
      try {
        await this.db.$transaction(async (tx) => {
          const createdAt = new Date();
          await tx.audioAsset.create({
            data: {
              id,
              originalName: file.originalname.slice(0, 255),
              sourceKey: `${id}/source`,
              metadata: json(metadata),
              retentionDays: Number(retention),
              createdAt,
              expiresAt: new Date(
                createdAt.getTime() + Number(retention) * 86400_000,
              ),
            },
          });
          await rename(file.path, join(directory, "source"));
          // Prisma requests COMMIT only after this callback returns successfully.
          commitPossible = true;
        });
      } catch (error) {
        if (commitPossible) {
          this.logEvent("warn", "audio_upload_commit_unknown", {
            audio_id: id,
          });
        } else {
          await rm(directory, { recursive: true, force: true });
        }
        throw error;
      }
      this.logEvent("log", "audio_uploaded", {
        audio_id: id,
        format: metadata.format,
        size_bytes: metadata.size_bytes,
        duration_sec: metadata.duration_sec,
        retention_days: Number(retention),
        duration_ms: Date.now() - startedAt,
      });
      return this.publicMetadata(id);
    } finally {
      await rm(file.path, { force: true });
    }
  }

  async publicMetadata(id: string) {
    const asset = await this.get(id);
    const expectedSize = (asset.metadata as unknown as AudioMetadata | null)
      ?.size_bytes;
    try {
      const source = await open(join(this.root, asset.sourceKey), "r");
      try {
        const info = await source.stat();
        if (
          !info.isFile() ||
          info.size <= 0 ||
          (typeof expectedSize === "number" && info.size !== expectedSize)
        ) {
          throw new AudioServiceError("MEDIA_NOT_FOUND", 404);
        }
      } finally {
        await source.close();
      }
    } catch {
      throw new AudioServiceError("MEDIA_NOT_FOUND", 404);
    }
    const job = await this.db.audioJob.findUnique({ where: { audioId: id } });
    return {
      audio_id: id,
      status: asset.status,
      source: asset.metadata,
      retention_days: asset.retentionDays,
      created_at: asset.createdAt,
      expires_at: asset.expiresAt,
      job_id: job?.id ?? null,
      process_preconditions: true,
    };
  }

  async process(
    id: string,
    condition?: string,
    options?: TranscriptionOptions,
  ) {
    await this.get(id);
    const stt = this.sttProvider;
    if (!stt.hasKey()) throw new AudioServiceError(stt.missingKeyCode(), 503);
    return this.db.$transaction(async (tx) => {
      // Lock the asset so DELETE and concurrent process requests serialize.
      await tx.$queryRaw`SELECT id FROM "AudioAsset" WHERE id = ${id}::uuid FOR UPDATE`;
      const asset = await tx.audioAsset.findUnique({ where: { id } });
      if (!asset || asset.status === "deleted")
        throw new AudioServiceError("AUDIO_NOT_FOUND", 404);
      if (asset.expiresAt <= new Date())
        throw new AudioServiceError("AUDIO_EXPIRED", 410);
      let job = await tx.audioJob.findUnique({ where: { audioId: id } });
      if (
        condition !== undefined &&
        (condition === "new"
          ? job !== null
          : job?.status !== "failed" || job.attempts !== Number(condition))
      ) {
        throw new AudioServiceError("PROCESS_CONDITION_FAILED", 409);
      }
      if (job?.status === "failed") {
        if (job.attempts >= 3)
          throw new AudioServiceError("JOB_RETRY_LIMIT", 409);
        const existingCheckpoints =
          job.checkpoints &&
          typeof job.checkpoints === "object" &&
          !Array.isArray(job.checkpoints)
            ? { ...(job.checkpoints as Record<string, unknown>) }
            : {};
        if (options && !existingCheckpoints.diarization) {
          existingCheckpoints._options = options;
        }
        job = await tx.audioJob.update({
          where: { id: job.id },
          data: {
            status: "queued",
            stage: "queued",
            errorCode: null,
            ...(options &&
              !existingCheckpoints.diarization && {
                checkpoints: json(existingCheckpoints),
              }),
          },
        });
      }
      if (!job) {
        job = await tx.audioJob.create({
          data: {
            audioId: id,
            ...(options && { checkpoints: json({ _options: options }) }),
          },
        });
      }
      return { job_id: job.id, audio_id: id, status: job.status };
    });
  }

  async job(id: string) {
    if (!this.isId(id)) throw new AudioServiceError("JOB_NOT_FOUND", 404);
    const job = await this.db.audioJob.findUnique({ where: { id } });
    if (!job) throw new AudioServiceError("JOB_NOT_FOUND", 404);
    await this.get(job.audioId);
    return {
      job_id: id,
      audio_id: job.audioId,
      status: job.status,
      stage: job.stage,
      progress: job.progress,
      attempts: job.attempts,
      provider_calls: job.providerCalls,
      error: job.errorCode,
      created_at: job.createdAt,
      updated_at: job.updatedAt,
      transcript_url:
        job.status === "completed"
          ? `/api/audio/${job.audioId}/transcript`
          : null,
    };
  }

  async transcript(id: string): Promise<AudioTranscript> {
    const asset = await this.get(id);
    if (!asset.transcript)
      throw new AudioServiceError("TRANSCRIPT_NOT_READY", 409);
    return asset.transcript as unknown as AudioTranscript;
  }

  async renameSpeaker(id: string, speakerId: string, name: unknown) {
    await this.get(id);
    if (
      typeof name !== "string" ||
      !name.trim() ||
      name.length > 100 ||
      /[\r\n\x00-\x1f\x7f]/.test(name)
    )
      throw new AudioServiceError("INVALID_SPEAKER_NAME", 400);
    return this.db.$transaction(async (tx) => {
      await tx.$queryRaw`SELECT id FROM "AudioAsset" WHERE id = ${id}::uuid FOR UPDATE`;
      const asset = await tx.audioAsset.findUnique({ where: { id } });
      if (!asset || asset.status === "deleted")
        throw new AudioServiceError("AUDIO_NOT_FOUND", 404);
      if (asset.expiresAt <= new Date())
        throw new AudioServiceError("AUDIO_EXPIRED", 410);
      if (!asset.transcript)
        throw new AudioServiceError("TRANSCRIPT_NOT_READY", 409);
      const transcript = asset.transcript as unknown as AudioTranscript;
      const speaker = transcript.speakers.find((item) => item.id === speakerId);
      if (!speaker) throw new AudioServiceError("SPEAKER_NOT_FOUND", 404);
      speaker.name = name.trim();
      await tx.audioAsset.update({
        where: { id },
        data: { transcript: json(transcript) },
      });
      return transcript.speakers;
    });
  }

  async remove(id: string) {
    if (!this.isId(id)) throw new AudioServiceError("AUDIO_NOT_FOUND", 404);
    await this.db.$transaction(async (tx) => {
      await tx.$queryRaw`SELECT id FROM "AudioAsset" WHERE id = ${id}::uuid FOR UPDATE`;
      const asset = await tx.audioAsset.findUnique({ where: { id } });
      if (!asset) throw new AudioServiceError("AUDIO_NOT_FOUND", 404);
      await tx.audioAsset.update({
        where: { id },
        data: { status: "deleted", transcript: Prisma.DbNull },
      });
    });
    const active = this.activeJobs.get(id);
    if (active) {
      active.controller.abort();
      await active.done;
    }
    await rm(join(this.root, id), { recursive: true, force: true });
    await this.db.audioAsset.deleteMany({ where: { id, status: "deleted" } });
  }

  async cleanup() {
    const assets = await this.db.audioAsset.findMany({
      where: {
        OR: [{ expiresAt: { lte: new Date() } }, { status: "deleted" }],
      },
      select: { id: true },
    });
    for (const asset of assets) {
      try {
        await this.remove(asset.id);
      } catch (error) {
        if (!(error instanceof AudioServiceError && error.status === 404))
          this.logger.error("Audio cleanup failed; will retry");
      }
    }
  }

  private async tick() {
    if (this.stopping) return;
    try {
      // Expiry reads are blocked immediately in get(); run physical cleanup every 30s.
      const now = Date.now();
      if (now - this.lastCleanupAt >= 30_000) {
        this.lastCleanupAt = now;
        await this.cleanup();
      }
      const slots = this.workerConcurrency - this.activeJobs.size;
      if (this.stopping || slots <= 0) return;
      const activeIds = [...this.activeJobs.keys()];
      const jobs = await this.db.audioJob.findMany({
        where: {
          status: "queued",
          ...(activeIds.length > 0 && { audioId: { notIn: activeIds } }),
        },
        orderBy: { createdAt: "asc" },
        take: slots,
      });
      for (const job of jobs) {
        if (this.stopping || this.activeJobs.has(job.audioId)) continue;
        const controller = new AbortController();
        const done = this.run(job.id, job.audioId, controller.signal);
        const entry: ActiveJob = { audioId: job.audioId, controller, done };
        this.activeJobs.set(job.audioId, entry);
        void done.finally(() => {
          if (this.activeJobs.get(job.audioId) === entry) {
            this.activeJobs.delete(job.audioId);
          }
        });
      }
    } catch {
      this.logger.error("Audio worker tick failed; will retry");
    }
  }

  private async run(jobId: string, audioId: string, signal: AbortSignal) {
    let preparedByThisRun = false;
    try {
      const asset = await this.get(audioId);
      const metadata = asset.metadata as unknown as AudioMetadata;
      const previous = await this.db.audioJob.findUniqueOrThrow({
        where: { id: jobId },
      });
      if (previous.attempts >= 3)
        throw new AudioServiceError("JOB_RETRY_LIMIT", 409);
      await this.db.audioAsset.updateMany({
        where: { id: audioId, status: { not: "deleted" } },
        data: { status: "processing" },
      });
      const job = await this.db.audioJob.update({
        where: { id: jobId },
        data: {
          status: "running",
          stage: "preparing",
          attempts: { increment: 1 },
          progress: 5,
        },
      });
      const stt = this.sttProvider;
      const checkpoints = job.checkpoints as Record<string, unknown>;
      const configuration = JSON.stringify({
        version: 2,
        provider: stt.id,
        model: stt.model,
      });
      // A legacy checkpoint must never be treated as a v2 response.
      const checkpointKeys = Object.keys(checkpoints).filter(
        (key) => key !== "_options",
      );
      if (
        checkpointKeys.some((key) => key.startsWith("whisper_")) ||
        (checkpointKeys.length > 0 && !checkpoints._configuration)
      )
        throw new AudioServiceError("LEGACY_PIPELINE_CHECKPOINT", 409);
      if (
        checkpoints._configuration &&
        checkpoints._configuration !== configuration
      ) {
        let oldConfiguration: unknown;
        try {
          oldConfiguration = JSON.parse(String(checkpoints._configuration));
        } catch {
          /* Invalid configuration is incompatible. */
        }
        if (
          oldConfiguration &&
          typeof oldConfiguration === "object" &&
          "transcription" in oldConfiguration
        )
          throw new AudioServiceError("LEGACY_PIPELINE_CHECKPOINT", 409);
        throw new AudioServiceError("JOB_CONFIGURATION_CHANGED", 409);
      }
      checkpoints._configuration = configuration;
      await this.db.audioJob.update({
        where: { id: jobId },
        data: { checkpoints: json(checkpoints) },
      });
      const directory = join(this.root, audioId, "processed");
      signal.throwIfAborted();
      preparedByThisRun = true;
      const prepareStartedAt = Date.now();
      const releasePrepare = await this.acquirePrepareSlot(signal);
      let prepared;
      try {
        prepared = await prepareAudio(
          join(this.root, asset.sourceKey),
          directory,
          signal,
          {
            format: stt.mediaFormat,
            skipProviderMedia: Boolean(checkpoints.diarization),
          },
        );
      } finally {
        releasePrepare();
      }
      this.logEvent("log", "job_stage_prepared", {
        audio_id: audioId,
        job_id: jobId,
        provider: stt.id,
        model: stt.model,
        reused_checkpoint: Boolean(checkpoints.diarization),
        duration_ms: Date.now() - prepareStartedAt,
      });
      const beforeCall = async () => {
        signal.throwIfAborted();
        await this.get(audioId);
        await this.db.audioJob.update({
          where: { id: jobId },
          data: { providerCalls: { increment: 1 } },
        });
      };
      const save = async (key: string, result: unknown) => {
        signal.throwIfAborted();
        await this.get(audioId);
        checkpoints[key] = result;
        await this.db.audioJob.update({
          where: { id: jobId },
          data: { checkpoints: json(checkpoints) },
        });
      };
      await this.db.audioJob.update({
        where: { id: jobId },
        data: { stage: "transcribing_diarizing", progress: 30 },
      });
      const providerStartedAt = Date.now();
      const transcribeFn = this.provider ?? stt.transcribe;
      const options = checkpoints._options as TranscriptionOptions | undefined;
      const turns = validateDiarization(
        checkpoints.diarization ??
          (await transcribeFn(
            prepared.providerMedia,
            signal,
            beforeCall,
            options,
          )),
        prepared.duration,
      );
      if (!checkpoints.diarization) {
        await save("diarization", turns);
        this.logEvent("log", "job_stage_transcribed", {
          audio_id: audioId,
          job_id: jobId,
          provider: stt.id,
          model: stt.model,
          segments: turns.segments.length,
          duration_ms: Date.now() - providerStartedAt,
        });
      }
      if (prepared.providerMedia !== prepared.wav) {
        await rm(prepared.providerMedia, { force: true }).catch(
          () => undefined,
        );
      }
      await this.db.audioJob.update({
        where: { id: jobId },
        data: { stage: "building_transcript", progress: 90 },
      });
      const transcript = buildTranscript(
        audioId,
        metadata.duration_sec,
        metadata.audio_start_sec ?? 0,
        turns,
        stt.model,
      );
      signal.throwIfAborted();
      await this.db.$transaction(async (tx) => {
        const updated = await tx.audioAsset.updateMany({
          where: {
            id: audioId,
            status: { not: "deleted" },
            expiresAt: { gt: new Date() },
          },
          data: { status: "completed", transcript: json(transcript) },
        });
        if (!updated.count) throw new AudioServiceError("AUDIO_EXPIRED", 410);
        await tx.audioJob.update({
          where: { id: jobId },
          data: {
            status: "completed",
            stage: "completed",
            progress: 100,
            errorCode: null,
          },
        });
      });
      this.logEvent("log", "job_completed", {
        audio_id: audioId,
        job_id: jobId,
        provider: stt.id,
        model: stt.model,
        segments: transcript.segments.length,
        speakers: transcript.speakers.length,
      });
    } catch (error) {
      if (signal.aborted && this.stopping) return; // startup recovers running jobs
      if (preparedByThisRun)
        await rm(join(this.root, audioId, "processed"), {
          recursive: true,
          force: true,
        }).catch(() => undefined);
      const code =
        error instanceof AudioServiceError
          ? error.code
          : signal.aborted
            ? "JOB_CANCELLED"
            : "AUDIO_JOB_FAILED";
      this.logEvent("warn", "job_failed", {
        audio_id: audioId,
        job_id: jobId,
        error_code: code,
      });
      try {
        await this.db.audioJob.updateMany({
          where: { id: jobId },
          data: { status: "failed", stage: "failed", errorCode: code },
        });
        await this.db.audioAsset.updateMany({
          where: { id: audioId, status: { not: "deleted" } },
          data: { status: "failed" },
        });
      } catch {
        this.logger.error(
          "Could not persist job failure; restart recovery required",
        );
      }
    }
  }
}
