import { Injectable } from "@nestjs/common";
import { AppError } from "../http/app-error.js";
import { MeetingsService } from "../meetings/meetings.service.js";
import { PrismaService } from "../prisma.service.js";
import {
  type ExtractionConfiguration,
  temporalExtraction,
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

export function retryTime(
  execution: { attempts: number; createdAt: Date },
  failure: LlmFailure,
  now: Date,
  random = Math.random,
) {
  if (!failure.retryable || execution.attempts >= maxAttempts) return null;
  const backoff = Math.min(30_000, 1000 * 2 ** (execution.attempts - 1));
  const delay = Math.max(
    failure.retryAfterMs,
    Math.ceil(backoff * (0.5 + random() / 2)),
  );
  const next = now.getTime() + delay;
  return next < execution.createdAt.getTime() + recoveryWindowMs
    ? new Date(next)
    : null;
}

function ownership(execution: Execution, now: Date) {
  return {
    id: execution.id,
    status: "running",
    attempts: execution.attempts,
    leaseUntil: { gt: now },
  };
}

@Injectable()
export class ExtractionExecutionService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly meetings: MeetingsService,
    private readonly config: LlmConfig,
  ) {}

  async enqueue(configuration: ExtractionConfiguration = temporalExtraction) {
    const now = new Date();
    const jobs = await this.prisma.client.processingJob.findMany({
      where: {
        status: "running",
        audioCompleted: true,
        transcriptRevisionId: { not: null },
        extractionExecution: { is: null },
        meeting: {
          ownerId: { not: null },
          audio: { expiresAt: { gt: now }, audioId: { not: null } },
        },
      },
      select: { id: true, transcriptRevisionId: true, meetingId: true },
      orderBy: [{ updatedAt: "asc" }, { id: "asc" }],
      take: 20,
    });
    if (!jobs.length) return;
    const modules = [...configuration.requested_modules];
    const configKey = JSON.stringify([
      "1.0",
      configuration.output_language,
      [...modules].sort(),
    ]);
    await this.prisma.client.extractionExecution.createMany({
      data: jobs.map((job) => ({
        processingJobId: job.id,
        meetingId: job.meetingId,
        transcriptRevisionId: job.transcriptRevisionId!,
        contractVersion: "1.0",
        outputLanguage: configuration.output_language,
        requestedModules: modules,
        configKey,
      })),
      skipDuplicates: true,
    });
  }

  async claim(now = new Date()) {
    const eligible = {
      OR: [
        { status: { in: ["ready", "waiting"] }, eligibleAt: { lte: now } },
        { status: "running", leaseUntil: { lte: now } },
      ],
    };
    const executions = this.prisma.client.extractionExecution;
    const candidates = await executions.findMany({
      where: eligible,
      orderBy: [{ eligibleAt: "asc" }, { id: "asc" }],
      take: 20,
    });
    for (const candidate of candidates) {
      const guard = {
        ...eligible,
        id: candidate.id,
        attempts: candidate.attempts,
      };
      if (
        candidate.attempts >= maxAttempts ||
        +now >= +candidate.createdAt + recoveryWindowMs
      ) {
        await this.prisma.client.$transaction(async (tx) => {
          const { count } = await tx.extractionExecution.updateMany({
            where: guard,
            data: {
              status: "failed",
              leaseUntil: null,
              errorCode: "LLM_RETRY_EXHAUSTED",
            },
          });
          if (count)
            await tx.processingJob.update({
              where: { id: candidate.processingJobId },
              data: { status: "failed", errorCode: "LLM_RETRY_EXHAUSTED" },
            });
        });
        continue;
      }
      const claimed = await this.prisma.client.$transaction(async (tx) => {
        const [job] = await tx.extractionExecution.updateManyAndReturn({
          where: guard,
          data: {
            status: "running",
            attempts: { increment: 1 },
            errorCode: null,
            leaseUntil: new Date(+now + this.config.timeoutMs + leaseMarginMs),
          },
        });
        if (job)
          await tx.processingJob.update({
            where: { id: job.processingJobId },
            data: { errorCode: null },
          });
        return job;
      });
      if (claimed) return claimed;
    }
    return null;
  }

  async fail(execution: Execution, failure: LlmFailure) {
    return this.prisma.client.$transaction(async (tx) => {
      // Sample the lease and retry deadline after any wait for the row lock.
      await tx.$queryRaw`SELECT id FROM "ExtractionExecution" WHERE id = ${execution.id} FOR UPDATE`;
      const now = new Date();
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
      await tx.$queryRaw`SELECT id FROM "ExtractionExecution" WHERE id = ${execution.id} FOR UPDATE`;
      // Serialize against attachment expiry updates. No external calls in this transaction.
      const [audio] = await tx.$queryRaw<
        { audioId: string | null; expiresAt: Date | null }[]
      >`
        SELECT a."audioId", a."expiresAt" FROM "MeetingAudio" a
        JOIN "TranscriptRevision" r ON r."meetingId" = a."meetingId" AND r."sourceAudioId" = a."audioId"
        WHERE a."meetingId" = ${execution.meetingId} AND r.id = ${execution.transcriptRevisionId}
        FOR UPDATE OF a`;
      const now = new Date();
      const eligible = Boolean(
        audio?.audioId && audio.expiresAt && audio.expiresAt > now,
      );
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
    await this.meetings.detail(ownerId, meetingId);
    const result = await this.prisma.client.extractionExecution.findFirst({
      where: { meetingId, status: "completed", meeting: { ownerId } },
      orderBy: [{ completedAt: "desc" }, { id: "desc" }],
      select: { id: true, response: true, completedAt: true },
    });
    if (!result?.response)
      throw new AppError(409, "MINUTES_NOT_READY", "Biên bản chưa sẵn sàng.");
    return {
      ...(result.response as unknown as ValidatedResponse),
      minutes_id: result.id,
      persisted_at: result.completedAt,
    };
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
