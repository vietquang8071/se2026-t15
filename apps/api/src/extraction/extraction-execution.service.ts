import { randomUUID } from "node:crypto";
import { Injectable } from "@nestjs/common";
import {
  lockAttachment,
  requireActiveSource,
} from "../audio/source-retention.js";
import {
  AppError,
  requireObject,
  unexpectedFields,
  validationError,
} from "../http/app-error.js";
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
import {
  type StoredMinutes,
  applyMinutesEdit,
  parseMinutesEditInput,
} from "./minutes-edit-input.js";

const maxAttempts = 3;
const recoveryWindowMs = 15 * 60_000;
const leaseMarginMs = 30_000;

type Execution = Awaited<
  ReturnType<
    PrismaService["client"]["extractionExecution"]["findUniqueOrThrow"]
  >
>;
type ValidatedResponse = ReturnType<typeof validateExtractionResponse>;
export interface MinutesView extends StoredMinutes {
  minutes_id: string;
  edit_version: number;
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
      extractionExecutions: { none: {} },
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

  async reextract(ownerId: string, meetingId: string, body?: unknown) {
    let revisionId: string | undefined;
    if (body !== undefined && body !== null) {
      const data = requireObject(body);
      const extra = unexpectedFields(data, ["revision_id"]);
      if (extra.length) throw validationError(extra);
      if (data.revision_id !== undefined) {
        if (
          typeof data.revision_id !== "string" ||
          !data.revision_id.trim() ||
          data.revision_id.length > 128
        ) {
          throw validationError([
            {
              field: "revision_id",
              message: "Phiên bản bản chép lời không hợp lệ.",
            },
          ]);
        }
        revisionId = data.revision_id;
      }
    }

    await this.meetings.detail(ownerId, meetingId);
    if (!this.config.origin) {
      throw new AppError(
        503,
        "SERVICE_UNAVAILABLE",
        "Dịch vụ tạo biên bản chưa được cấu hình.",
      );
    }

    const modules = [
      ...(this.config.requestedModules ??
        fourModuleExtraction.requested_modules),
    ];
    const configKey = JSON.stringify(["1.0", "vi", [...modules].sort()]);

    return this.prisma.client.$transaction(async (tx) => {
      const attachment = await lockAttachment(tx, meetingId);
      const { audioId: activeAudioId } = requireActiveSource(attachment);

      const job = await tx.processingJob.findUnique({ where: { meetingId } });
      if (!job || !job.audioCompleted) {
        throw new AppError(
          409,
          "TRANSCRIPT_NOT_READY",
          "Bản chép lời chưa sẵn sàng.",
        );
      }
      await tx.$queryRaw`SELECT id FROM "ProcessingJob" WHERE id = ${job.id} FOR UPDATE`;

      const latest = await tx.transcriptRevision.findFirst({
        where: { meetingId, sourceAudioId: activeAudioId },
        orderBy: { revisionNumber: "desc" },
      });
      if (!latest) {
        throw new AppError(
          409,
          "TRANSCRIPT_NOT_READY",
          "Bản chép lời chưa sẵn sàng.",
        );
      }
      if (revisionId && revisionId !== latest.id) {
        const exists = await tx.transcriptRevision.findFirst({
          where: { id: revisionId, meetingId, sourceAudioId: activeAudioId },
          select: { id: true },
        });
        if (!exists) {
          throw new AppError(
            404,
            "TRANSCRIPT_REVISION_NOT_FOUND",
            "Không tìm thấy phiên bản bản chép lời.",
          );
        }
        throw new AppError(
          409,
          "REVISION_CONFLICT",
          "Chỉ có thể tạo lại biên bản từ phiên bản bản chép lời mới nhất.",
        );
      }
      const revision = latest;
      if (!Array.isArray(revision.segments) || revision.segments.length === 0) {
        throw new AppError(
          422,
          "EMPTY_TRANSCRIPT",
          "Bản chép lời không có nội dung lời nói để tạo biên bản.",
        );
      }

      const active = await tx.extractionExecution.findFirst({
        where: {
          meetingId,
          status: { in: ["ready", "waiting", "running"] },
        },
      });
      if (active) {
        if (
          active.transcriptRevisionId === revision.id &&
          active.configKey === configKey
        ) {
          return {
            job_id: job.id,
            status: "running" as const,
            stage: "extraction" as const,
            progress: 60,
            error:
              active.status === "waiting"
                ? { code: "EXTRACTION_RETRY_SCHEDULED", retryable: false }
                : null,
          };
        }
        throw new AppError(
          409,
          "EXTRACTION_IN_PROGRESS",
          "Đang tạo biên bản cho một phiên bản khác. Vui lòng chờ hoàn tất.",
        );
      }

      const existing = await tx.extractionExecution.findUnique({
        where: {
          meetingId_transcriptRevisionId_configKey: {
            meetingId,
            transcriptRevisionId: revision.id,
            configKey,
          },
        },
      });
      if (existing?.status === "completed") {
        await tx.processingJob.update({
          where: { id: job.id },
          data: {
            transcriptRevisionId: revision.id,
            status: "completed",
            progress: 100,
            errorCode: null,
            version: { increment: 1 },
          },
        });
        return {
          job_id: job.id,
          status: "completed" as const,
          stage: "extraction" as const,
          progress: 100,
          error: null,
        };
      }

      const requestId = randomUUID();
      if (existing) {
        await tx.extractionExecution.update({
          where: { id: existing.id },
          data: {
            status: "ready",
            attempts: 0,
            eligibleAt: new Date(),
            leaseUntil: null,
            firstClaimedAt: null,
            errorCode: null,
            requestId,
          },
        });
      } else {
        await tx.extractionExecution.create({
          data: {
            processingJobId: job.id,
            meetingId,
            transcriptRevisionId: revision.id,
            requestId,
            contractVersion: "1.0",
            outputLanguage: "vi",
            requestedModules: modules,
            configKey,
          },
        });
      }

      await tx.processingJob.update({
        where: { id: job.id },
        data: {
          transcriptRevisionId: revision.id,
          status: "running",
          progress: 60,
          errorCode: null,
          version: { increment: 1 },
        },
      });

      return {
        job_id: job.id,
        status: "running" as const,
        stage: "extraction" as const,
        progress: 60,
        error: null,
      };
    });
  }

  async updateMinutes(
    ownerId: string,
    meetingId: string,
    body: unknown,
  ): Promise<MinutesView> {
    const edit = parseMinutesEditInput(body);
    await this.meetings.detail(ownerId, meetingId);
    return this.prisma.client.$transaction(async (tx) => {
      await tx.$queryRaw`SELECT id FROM "Meeting" WHERE id = ${meetingId} FOR UPDATE`;
      const current = await tx.extractionExecution.findFirst({
        where: { meetingId, status: "completed", meeting: { ownerId } },
        orderBy: [{ completedAt: "desc" }, { id: "desc" }],
        select: {
          id: true,
          response: true,
          completedAt: true,
          editVersion: true,
        },
      });
      if (!current?.response) {
        throw new AppError(409, "MINUTES_NOT_READY", "Biên bản chưa sẵn sàng.");
      }
      await tx.$queryRaw`SELECT id FROM "ExtractionExecution" WHERE id = ${current.id} FOR UPDATE`;
      const locked = await tx.extractionExecution.findUniqueOrThrow({
        where: { id: current.id },
        select: {
          id: true,
          response: true,
          completedAt: true,
          editVersion: true,
        },
      });
      if (!locked.response) {
        throw new AppError(409, "MINUTES_NOT_READY", "Biên bản chưa sẵn sàng.");
      }
      if (
        locked.id !== edit.base_minutes_id ||
        locked.editVersion !== edit.base_version
      ) {
        throw new AppError(
          409,
          "MINUTES_CONFLICT",
          "Biên bản đã được cập nhật mới hơn. Vui lòng tải bản mới nhất trước khi lưu.",
        );
      }
      const updated = applyMinutesEdit(
        locked.response as unknown as StoredMinutes,
        edit,
      );
      const saved = await tx.extractionExecution.update({
        where: { id: locked.id },
        data: {
          response: JSON.parse(JSON.stringify(updated)),
          editVersion: { increment: 1 },
        },
        select: { id: true, completedAt: true, editVersion: true },
      });
      return {
        ...updated,
        minutes_id: saved.id,
        edit_version: saved.editVersion,
        persisted_at: saved.completedAt,
      };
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
      select: {
        id: true,
        response: true,
        completedAt: true,
        editVersion: true,
      },
    });
    if (!result?.response)
      throw new AppError(409, "MINUTES_NOT_READY", "Biên bản chưa sẵn sàng.");
    const minutes: MinutesView = {
      ...(result.response as unknown as StoredMinutes),
      minutes_id: result.id,
      edit_version: result.editVersion,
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
