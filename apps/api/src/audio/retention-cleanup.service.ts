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
    let currentMeetingId: string | undefined;
    return this.prisma.client
      .$transaction(async (tx) => {
        const batch = await tx.$queryRaw<
          { meetingId: string; audioId: string }[]
        >`
        SELECT "meetingId", "audioId" FROM "MeetingAudio"
        WHERE "audioId" IS NOT NULL AND "retentionPurgedAt" IS NULL
          AND ("sourceUnavailableAt" IS NOT NULL OR "expiresAt" <= (${now}::timestamptz AT TIME ZONE 'UTC'))
        ORDER BY "expiresAt", "meetingId"
        LIMIT ${batchSize} FOR UPDATE SKIP LOCKED`;
        let revisions = 0;
        for (const { meetingId, audioId } of batch) {
          currentMeetingId = meetingId;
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
            const active = ["queued", "running"].includes(job.status);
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
          revisions += (
            await tx.transcriptRevision.deleteMany({ where: source })
          ).count;
          await tx.meetingAudio.update({
            where: { meetingId },
            data: { retentionPurgedAt: now },
          });
        }
        return { attachments: batch.length, revisions };
      })
      .catch((error: unknown) => {
        this.logger.error(
          currentMeetingId
            ? `Retention batch failed at meeting ${currentMeetingId}; will retry.`
            : "Retention batch selection failed; will retry.",
        );
        throw error;
      });
  }
}
