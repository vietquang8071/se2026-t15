import { AppError } from "../http/app-error.js";
import type { PrismaService } from "../prisma.service.js";

export type SourceAttachment = {
  audioId: string | null;
  expiresAt: Date | null;
  sourceUnavailableAt: Date | null;
  retentionPurgedAt: Date | null;
};

export function requireActiveSource(
  attachment: SourceAttachment | null | undefined,
  expectedId?: string,
  now = new Date(),
) {
  if (
    !attachment?.audioId ||
    !attachment.expiresAt ||
    (expectedId !== undefined && attachment.audioId !== expectedId)
  )
    throw new AppError(404, "AUDIO_NOT_FOUND", "Meeting chưa có tệp audio.");
  if (
    attachment.sourceUnavailableAt ||
    attachment.retentionPurgedAt ||
    attachment.expiresAt <= now
  )
    throw new AppError(
      410,
      "AUDIO_EXPIRED",
      "Tệp audio đã hết hạn hoặc không còn khả dụng.",
    );
  return { audioId: attachment.audioId, expiresAt: attachment.expiresAt };
}

export async function lockAttachment(
  tx: Pick<PrismaService["client"], "$queryRaw">,
  meetingId: string,
) {
  const [attachment] = await tx.$queryRaw<SourceAttachment[]>`
    SELECT "audioId", "expiresAt", "sourceUnavailableAt", "retentionPurgedAt"
    FROM "MeetingAudio" WHERE "meetingId" = ${meetingId} FOR UPDATE`;
  return attachment;
}
