import {
  Injectable,
  Logger,
  type OnApplicationBootstrap,
  type OnModuleDestroy,
} from "@nestjs/common";
import { PrismaService } from "../prisma.service.js";

const intervalMs = 60_000;
const batchSize = 20;

@Injectable()
export class RetentionCleanupService
  implements OnApplicationBootstrap, OnModuleDestroy
{
  private readonly logger = new Logger(RetentionCleanupService.name);
  private stopping = false;
  private timer?: NodeJS.Timeout;
  private active?: Promise<void>;

  constructor(private readonly prisma: PrismaService) {}

  onApplicationBootstrap() {
    this.schedule(0);
  }

  async onModuleDestroy() {
    this.stopping = true;
    clearTimeout(this.timer);
    await this.active;
  }

  private schedule(delay: number) {
    if (this.stopping) return;
    this.timer = setTimeout(() => {
      this.active = this.runOnce()
        .then(({ attachments, revisions }) => {
          if (attachments)
            this.logger.log(
              `Retention cleaned ${attachments} attachments and ${revisions} revisions.`,
            );
        })
        .catch(() => undefined)
        .finally(() => this.schedule(intervalMs));
    }, delay);
    this.timer.unref();
  }

  async runOnce() {
    const now = new Date();
    const db = this.prisma.client;
    const batch = await db.$queryRaw<{ meetingId: string; audioId: string }[]>`
      SELECT "meetingId", "audioId" FROM "MeetingAudio"
      WHERE "audioId" IS NOT NULL AND "retentionPurgedAt" IS NULL
        AND ("sourceUnavailableAt" IS NOT NULL OR "expiresAt" <= (${now}::timestamptz AT TIME ZONE 'UTC'))
      ORDER BY GREATEST(LEAST("expiresAt", "sourceUnavailableAt"), "retentionLastFailedAt"), "meetingId"
      LIMIT ${batchSize}`.catch((error: unknown) => {
      this.logger.error("Retention candidate selection failed; will retry.");
      throw error;
    });

    let attachments = 0;
    let revisions = 0;
    for (const { meetingId, audioId } of batch) {
      try {
        const result = await this.purgeAttachment(meetingId, audioId);
        if (result !== null) {
          attachments++;
          revisions += result;
        }
      } catch {
        this.logger.error(
          `Retention cleanup failed for meeting ${meetingId}; will retry.`,
        );
        // Record the failed attempt outside the rolled back purge transaction.
        try {
          await db.meetingAudio.updateMany({
            where: { meetingId, audioId, retentionPurgedAt: null },
            data: { retentionLastFailedAt: new Date() },
          });
        } catch {
          this.logger.error(
            `Could not record retention retry order for meeting ${meetingId}.`,
          );
        }
      }
    }
    return { attachments, revisions };
  }

  private purgeAttachment(meetingId: string, audioId: string) {
    return this.prisma.client.$transaction(async (tx) => {
      const now = new Date();
      const [eligible] = await tx.$queryRaw<{ meetingId: string }[]>`
        SELECT "meetingId" FROM "MeetingAudio"
        WHERE "meetingId" = ${meetingId} AND "audioId" = ${audioId}
          AND "retentionPurgedAt" IS NULL
          AND ("sourceUnavailableAt" IS NOT NULL OR "expiresAt" <= (${now}::timestamptz AT TIME ZONE 'UTC'))
        FOR UPDATE SKIP LOCKED`;
      if (!eligible) return null;
      const source = { meetingId, sourceAudioId: audioId };
      await tx.extractionExecution.updateMany({
        where: {
          meetingId,
          status: { in: ["ready", "waiting", "running"] },
        },
        data: {
          status: "failed",
          leaseUntil: null,
          errorCode: "EXTRACTION_SOURCE_EXPIRED",
        },
      });
      const job = await tx.processingJob.findUnique({
        where: { meetingId },
        include: {
          transcriptRevision: {
            select: { meetingId: true, sourceAudioId: true },
          },
        },
      });
      if (job) {
        const active = ["queued", "running", "awaiting_review"].includes(
          job.status,
        );
        const pinned =
          job.transcriptRevision?.meetingId === meetingId &&
          job.transcriptRevision.sourceAudioId === audioId;
        if (active || pinned) {
          await tx.processingJob.update({
            where: { id: job.id },
            data: {
              ...(pinned && { transcriptRevisionId: null }),
              ...(active && {
                status: "failed",
                pending: null,
                handoffRetryAt: null,
                errorCode: job.audioCompleted
                  ? "EXTRACTION_SOURCE_EXPIRED"
                  : "AUDIO_EXPIRED",
              }),
              version: { increment: 1 },
            },
          });
        }
      }
      const { count } = await tx.transcriptRevision.deleteMany({
        where: source,
      });
      await tx.meetingAudio.update({
        where: { meetingId },
        data: { retentionPurgedAt: now, retentionLastFailedAt: null },
      });
      return count;
    });
  }
}
