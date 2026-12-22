import { Injectable } from "@nestjs/common";
import { invalidAudioTranscript } from "../audio/audio-client.js";
import { MeetingAudioService } from "../audio/meeting-audio.service.js";
import {
  MeetingTranscriptService,
  serializeRevision,
} from "../audio/meeting-transcript.service.js";
import {
  lockAttachment,
  requireActiveSource,
} from "../audio/source-retention.js";
import { AppError } from "../http/app-error.js";
import { PrismaService } from "../prisma.service.js";
import {
  InvalidExtractionTranscript,
  type ExtractionConfiguration,
  mapExtractionRequest,
  temporalExtraction,
} from "./extraction-request.js";

function prepare(
  meeting: Parameters<typeof mapExtractionRequest>[0],
  revision: Parameters<typeof serializeRevision>[0],
  requestId: string,
  configuration: ExtractionConfiguration = temporalExtraction,
) {
  try {
    return mapExtractionRequest(
      meeting,
      serializeRevision(revision),
      requestId,
      configuration,
    );
  } catch (error) {
    if (error instanceof InvalidExtractionTranscript)
      throw invalidAudioTranscript();
    throw error;
  }
}

@Injectable()
export class ExtractionHandoffService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly attachments: MeetingAudioService,
    private readonly transcripts: MeetingTranscriptService,
  ) {}

  // Called by processing after it verifies the caller and observes Audio completion.
  async establish(meetingId: string, audioId: string) {
    await this.transcripts.ensureBaseRevision(meetingId, audioId);

    return this.prisma.client.$transaction(async (tx) => {
      const attachment = await lockAttachment(tx, meetingId);
      requireActiveSource(attachment, audioId);
      const job = await tx.processingJob.findUniqueOrThrow({
        where: { meetingId },
      });
      if (
        job.transcriptRevisionId ||
        !job.audioCompleted ||
        job.status !== "running"
      )
        return job;

      const meeting = await tx.meeting.findUniqueOrThrow({
        where: { id: meetingId },
      });
      const revision = await tx.transcriptRevision.findFirstOrThrow({
        where: { meetingId, sourceAudioId: audioId },
        orderBy: { revisionNumber: "desc" },
      });
      const request = prepare(meeting, revision, job.id);
      requireActiveSource(attachment, audioId);
      // A terminal failure can commit while this transaction is preparing the request.
      await tx.processingJob.updateMany({
        where: { id: job.id, status: "running", transcriptRevisionId: null },
        data: {
          transcriptRevisionId: revision.id,
          status: request
            ? job.pauseBeforeExtraction
              ? "awaiting_review"
              : "running"
            : "failed",
          progress: request ? 60 : 59,
          errorCode: request ? null : "NO_SPEECH",
          handoffRetryAt: null,
          version: { increment: 1 },
        },
      });
      return tx.processingJob.findUniqueOrThrow({ where: { id: job.id } });
    });
  }

  // APP-08 can call this after readiness, including after a restart or retry.
  async getPreparedRequest(
    ownerId: string,
    meetingId: string,
    configuration: ExtractionConfiguration = temporalExtraction,
    target?: { revisionId?: string; requestId?: string },
  ) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const job = await this.prisma.client.processingJob.findUnique({
      where: { meetingId },
      include: { meeting: true, transcriptRevision: true },
    });
    await this.attachments.activeSource(meetingId, audioId);
    const revision =
      target?.revisionId && target.revisionId !== job?.transcriptRevision?.id
        ? await this.prisma.client.transcriptRevision.findFirst({
            where: {
              id: target.revisionId,
              meetingId,
              sourceAudioId: audioId,
            },
          })
        : job?.transcriptRevision;
    if (
      !job ||
      !revision ||
      revision.meetingId !== meetingId ||
      revision.sourceAudioId !== audioId
    ) {
      throw new AppError(
        409,
        "EXTRACTION_HANDOFF_NOT_READY",
        "Dữ liệu trích xuất chưa sẵn sàng.",
      );
    }
    return prepare(
      job.meeting,
      revision,
      target?.requestId ?? job.id,
      configuration,
    );
  }
}
