import { Injectable } from "@nestjs/common";
import { invalidAudioTranscript } from "../audio/audio-client.js";
import { MeetingAudioService } from "../audio/meeting-audio.service.js";
import {
  MeetingTranscriptService,
  serializeRevision,
} from "../audio/meeting-transcript.service.js";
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
      // Share the edit lock so "latest" is defined at the point of pinning.
      await tx.$queryRaw`SELECT id FROM "Meeting" WHERE id = ${meetingId} FOR UPDATE`;
      const job = await tx.processingJob.findUniqueOrThrow({
        where: { meetingId },
      });
      if (
        job.transcriptRevisionId ||
        !job.audioCompleted ||
        job.status !== "running"
      )
        return job;

      const attachment = await tx.meetingAudio.findUnique({
        where: { meetingId },
      });
      if (attachment?.audioId !== audioId || !attachment.expiresAt) {
        throw new AppError(
          404,
          "AUDIO_NOT_FOUND",
          "Meeting chưa có tệp audio.",
        );
      }
      if (attachment.expiresAt <= new Date()) {
        throw new AppError(410, "AUDIO_EXPIRED", "Tệp audio đã hết hạn.");
      }
      const meeting = await tx.meeting.findUniqueOrThrow({
        where: { id: meetingId },
      });
      const revision = await tx.transcriptRevision.findFirstOrThrow({
        where: { meetingId, sourceAudioId: audioId },
        orderBy: { revisionNumber: "desc" },
      });
      const request = prepare(meeting, revision, job.id);
      // A terminal failure can commit while this transaction is preparing the request.
      await tx.processingJob.updateMany({
        where: { id: job.id, status: "running", transcriptRevisionId: null },
        data: {
          transcriptRevisionId: revision.id,
          status: request ? "running" : "failed",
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
  ) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const job = await this.prisma.client.processingJob.findUnique({
      where: { meetingId },
      include: { meeting: true, transcriptRevision: true },
    });
    const revision = job?.transcriptRevision;
    if (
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
    return prepare(job.meeting, revision, job.id, configuration);
  }
}
