import { Injectable } from "@nestjs/common";
import { lockAttachment } from "../audio/source-retention.js";
import { AppError } from "../http/app-error.js";
import { MeetingsService } from "../meetings/meetings.service.js";
import { PrismaService } from "../prisma.service.js";
import {
  type ExtractionConfiguration,
  fourModuleExtraction,
} from "./extraction-request.js";
import { LlmConfig, LlmFailure } from "./llm-client.js";
import {
  InvalidLlmResponse,
  validateExtractionResponse,
} from "./llm-response.js";

const maxAttempts = 3;
const recoveryWindowMs = 15 * 60_000;
const leaseMarginMs = 30_000;

type Execution = Awaited<
  ReturnType<
    PrismaService["client"]["extractionExecution"]["findUniqueOrThrow"]
  >
>;
type ValidatedResponse = ReturnType<typeof validateExtractionResponse>;
export interface MinutesView extends ValidatedResponse {
  minutes_id: string;
  persisted_at: Date | null;
}

export function recoveryWindowClosed(firstClaimedAt: Date | null, at: number) {
  return firstClaimedAt !== null && at >= +firstClaimedAt + recoveryWindowMs;
}

export function retryTime(
  execution: { attempts: number; firstClaimedAt: Date | null },
  failure: LlmFailure,
  now: Date,
  random = Math.random,
) {
  if (
    !failure.retryable ||
    execution.attempts >= maxAttempts ||
    !execution.firstClaimedAt
  )
    return null;
  const backoff = Math.min(30_000, 1000 * 2 ** (execution.attempts - 1));
  const delay = Math.max(
    failure.retryAfterMs,
    Math.ceil(backoff * (0.5 + random() / 2)),
  );
  const next = now.getTime() + delay;
  return recoveryWindowClosed(execution.firstClaimedAt, next)
    ? null
    : new Date(next);
}

function ownership(execution: Execution, now: Date) {
  return {
    id: execution.id,
    status: "running",
    attempts: execution.attempts,
    leaseUntil: { gt: now },
  };
}

async function sourceExpiry(
  tx: Pick<PrismaService["client"], "$queryRaw">,
  meetingId: string,
  revisionId: string,
) {
  const [audio] = await tx.$queryRaw<{ expiresAt: Date | null }[]>`
    SELECT a."expiresAt" FROM "MeetingAudio" a
    JOIN "TranscriptRevision" r ON r."meetingId" = a."meetingId" AND r."sourceAudioId" = a."audioId"
    WHERE a."meetingId" = ${meetingId} AND r.id = ${revisionId}
      AND a."sourceUnavailableAt" IS NULL AND a."retentionPurgedAt" IS NULL`;
  return audio?.expiresAt;
}

@Injectable()
export class ExtractionExecutionService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly meetings: MeetingsService,
    private readonly config: LlmConfig,
  ) {}

  async enqueue(configuration?: ExtractionConfiguration) {
    const resolved: ExtractionConfiguration = configuration ?? {
      output_language: "vi",
      requested_modules:
        this.config.requestedModules ?? fourModuleExtraction.requested_modules,
    };
    const pending = {
      status: "running",
      audioCompleted: true,
      transcriptRevisionId: { not: null },
      extractionExecution: { is: null },
    };
    const jobs = await this.prisma.client.processingJob.findMany({
      where: pending,
      select: { id: true, meetingId: true },
      orderBy: [{ updatedAt: "asc" }, { id: "asc" }],
      take: 20,
    });
    const modules = [...resolved.requested_modules];
    const configKey = JSON.stringify([
      "1.0",
      resolved.output_language,
      [...modules].sort(),
    ]);
    for (const candidate of jobs) {
      await this.prisma.client.$transaction(async (tx) => {
        await lockAttachment(tx, candidate.meetingId);
        // Both enqueuing and rejecting an unqueued pin use this lock.
        await tx.$queryRaw`SELECT id FROM "ProcessingJob" WHERE id = ${candidate.id} FOR UPDATE`;
        const job = await tx.processingJob.findFirst({
          where: { id: candidate.id, ...pending },
          select: {
            id: true,
            transcriptRevisionId: true,
            meetingId: true,
            meeting: { select: { ownerId: true } },
          },
        });
        if (!job?.transcriptRevisionId) return;
        const sourceExpiresAt = await sourceExpiry(
          tx,
          job.meetingId,
          job.transcriptRevisionId,
        );
        const sourceExpired = !sourceExpiresAt || sourceExpiresAt <= new Date();
        if (sourceExpired || !job.meeting.ownerId) {
          await tx.processingJob.update({
            where: { id: job.id },
            data: {
              status: "failed",
              errorCode: sourceExpired
                ? "EXTRACTION_SOURCE_EXPIRED"
                : "EXTRACTION_INPUT_INVALID",
            },
          });
          return;
        }
        await tx.extractionExecution.createMany({
          data: {
            processingJobId: job.id,
            meetingId: job.meetingId,
            transcriptRevisionId: job.transcriptRevisionId,
            contractVersion: "1.0",
            outputLanguage: resolved.output_language,
            requestedModules: modules,
            configKey,
          },
          skipDuplicates: true,
        });
      });
    }
  }

  async claim() {
    const eligible = (now: Date) => ({
      OR: [
        { status: { in: ["ready", "waiting"] }, eligibleAt: { lte: now } },
        { status: "running", leaseUntil: { lte: now } },
      ],
    });
    const candidates = await this.prisma.client.extractionExecution.findMany({
      where: eligible(new Date()),
      select: { id: true, meetingId: true, attempts: true },
      orderBy: [{ eligibleAt: "asc" }, { id: "asc" }],
      take: 20,
    });
    for (const candidate of candidates) {
      const claimed = await this.prisma.client.$transaction(async (tx) => {
        await lockAttachment(tx, candidate.meetingId);
        await tx.$queryRaw`SELECT id FROM "ExtractionExecution" WHERE id = ${candidate.id} FOR UPDATE`;
        const now = new Date();
        const job = await tx.extractionExecution.findFirst({
          where: { ...candidate, ...eligible(now) },
        });
        if (!job) return null;
        const expiresAt = await sourceExpiry(
          tx,
          job.meetingId,
          job.transcriptRevisionId,
        );
        const sourceExpired = !expiresAt || expiresAt <= new Date();
        const attemptsExhausted = job.attempts >= maxAttempts;
        const windowExpired = recoveryWindowClosed(job.firstClaimedAt, +now);
        if (sourceExpired || attemptsExhausted || windowExpired) {
          const errorCode = sourceExpired
            ? "EXTRACTION_SOURCE_EXPIRED"
            : job.status === "running"
              ? "EXTRACTION_ABANDONED"
              : attemptsExhausted
                ? "LLM_RETRY_EXHAUSTED"
                : "LLM_RETRY_WINDOW_EXCEEDED";
          await tx.extractionExecution.update({
            where: { id: job.id },
            data: { status: "failed", leaseUntil: null, errorCode },
          });
          await tx.processingJob.update({
            where: { id: job.processingJobId },
            data: { status: "failed", errorCode },
          });
          return null;
        }
        const claimed = await tx.extractionExecution.update({
          where: { id: job.id },
          data: {
            status: "running",
            attempts: { increment: 1 },
            errorCode: null,
            firstClaimedAt: job.firstClaimedAt ?? now,
            leaseUntil: new Date(+now + this.config.timeoutMs + leaseMarginMs),
          },
        });
        await tx.processingJob.update({
          where: { id: job.processingJobId },
          data: { errorCode: null },
        });
        return claimed;
      });
      if (claimed) return claimed;
    }
    return null;
  }

  async hasActiveSource(execution: Execution) {
    // The caller dispatches without a transaction. Completion checks again under lock.
    const expiresAt = await sourceExpiry(
      this.prisma.client,
      execution.meetingId,
      execution.transcriptRevisionId,
    );
    return (
      expiresAt !== null && expiresAt !== undefined && expiresAt > new Date()
    );
  }

  async fail(execution: Execution, failure: LlmFailure) {
    return this.prisma.client.$transaction(async (tx) => {
      await lockAttachment(tx, execution.meetingId);
      // Sample the lease and retry deadline after any wait for the row lock.
      await tx.$queryRaw`SELECT id FROM "ExtractionExecution" WHERE id = ${execution.id} FOR UPDATE`;
      const now = new Date();
      const expiresAt = await sourceExpiry(
        tx,
        execution.meetingId,
        execution.transcriptRevisionId,
      );
      if (!expiresAt || expiresAt <= now)
        failure = new LlmFailure("EXTRACTION_SOURCE_EXPIRED");
      const next = retryTime(execution, failure, now);
      const code =
        next || !failure.retryable
          ? failure.code
          : execution.attempts >= maxAttempts
            ? "LLM_RETRY_EXHAUSTED"
            : "LLM_RETRY_WINDOW_EXCEEDED";
      const { count } = await tx.extractionExecution.updateMany({
        where: ownership(execution, now),
        data: {
          status: next ? "waiting" : "failed",
          leaseUntil: null,
          eligibleAt: next ?? now,
          errorCode: code,
        },
      });
      if (!count) return false;
      await tx.processingJob.update({
        where: { id: execution.processingJobId },
        data: {
          status: next ? "running" : "failed",
          errorCode: next ? "EXTRACTION_RETRY_SCHEDULED" : code,
        },
      });
      return true;
    });
  }

  async complete(execution: Execution, response: ValidatedResponse) {
    const payload = JSON.parse(JSON.stringify(response));
    return this.prisma.client.$transaction(async (tx) => {
      await lockAttachment(tx, execution.meetingId);
      await tx.$queryRaw`SELECT id FROM "ExtractionExecution" WHERE id = ${execution.id} FOR UPDATE`;
      const sourceExpiresAt = await sourceExpiry(
        tx,
        execution.meetingId,
        execution.transcriptRevisionId,
      );
      const now = new Date();
      const eligible = Boolean(sourceExpiresAt && sourceExpiresAt > now);
      const { count } = await tx.extractionExecution.updateMany({
        where: ownership(execution, now),
        data: eligible
          ? {
              status: "completed",
              leaseUntil: null,
              completedAt: now,
              errorCode: null,
              response: payload,
            }
          : {
              status: "failed",
              leaseUntil: null,
              errorCode: "EXTRACTION_SOURCE_EXPIRED",
            },
      });
      if (!count) return false;
      await tx.processingJob.update({
        where: { id: execution.processingJobId },
        data: eligible
          ? { status: "completed", progress: 100, errorCode: null }
          : { status: "failed", errorCode: "EXTRACTION_SOURCE_EXPIRED" },
      });
      return eligible;
    });
  }

  async getMinutes(ownerId: string, meetingId: string): Promise<MinutesView> {
    const { minutes } = await this.getMinutesWithMeeting(ownerId, meetingId);
    return minutes;
  }

  async getMinutesWithMeeting(ownerId: string, meetingId: string) {
    const meeting = await this.meetings.detail(ownerId, meetingId);
    const result = await this.prisma.client.extractionExecution.findFirst({
      where: { meetingId, status: "completed", meeting: { ownerId } },
      orderBy: [{ completedAt: "desc" }, { id: "desc" }],
      select: { id: true, response: true, completedAt: true },
    });
    if (!result?.response)
      throw new AppError(409, "MINUTES_NOT_READY", "Biên bản chưa sẵn sàng.");
    const minutes: MinutesView = {
      ...(result.response as unknown as ValidatedResponse),
      minutes_id: result.id,
      persisted_at: result.completedAt,
    };
    return { meeting, minutes };
  }
}

export function executionFailure(error: unknown) {
  if (error instanceof LlmFailure) return error;
  if (error instanceof InvalidLlmResponse)
    return new LlmFailure("LLM_INVALID_RESPONSE");
  if (error instanceof AppError) {
    if (error.getStatus() === 410 || error.getStatus() === 404) {
      return new LlmFailure("EXTRACTION_SOURCE_EXPIRED");
    }
    return new LlmFailure("EXTRACTION_INPUT_INVALID");
  }
  return null;
}
