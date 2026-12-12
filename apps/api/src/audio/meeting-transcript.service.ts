import { Injectable } from "@nestjs/common";
import { AppError } from "../http/app-error.js";
import { PrismaService } from "../prisma.service.js";
import {
  AudioClient,
  type UpstreamTranscriptSegment,
  type UpstreamTranscriptSpeaker,
} from "./audio-client.js";
import { MeetingAudioService } from "./meeting-audio.service.js";
import {
  applyTranscriptRevision,
  type TranscriptRevisionInput,
} from "./transcript-revision-input.js";

type RevisionRow = Awaited<
  ReturnType<PrismaService["client"]["transcriptRevision"]["findFirstOrThrow"]>
>;
type JsonInput = Parameters<
  PrismaService["client"]["transcriptRevision"]["create"]
>[0]["data"]["speakers"];

function json(value: unknown): JsonInput {
  return JSON.parse(JSON.stringify(value)) as JsonInput;
}

function asSpeakers(value: unknown): UpstreamTranscriptSpeaker[] {
  return value as UpstreamTranscriptSpeaker[];
}

function asSegments(value: unknown): UpstreamTranscriptSegment[] {
  return value as UpstreamTranscriptSegment[];
}

function serializeRevision(row: RevisionRow) {
  return {
    revision_id: row.id,
    revision_number: row.revisionNumber,
    parent_revision_id: row.parentRevisionId,
    language: row.language,
    timeline: row.timeline,
    source_audio_start_sec: row.sourceAudioStartSec,
    duration_sec: row.durationSec,
    speakers: asSpeakers(row.speakers),
    segments: asSegments(row.segments),
    warnings: row.warnings,
    created_at: row.createdAt.toISOString(),
  };
}

@Injectable()
export class MeetingTranscriptService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly attachments: MeetingAudioService,
    private readonly audio: AudioClient,
  ) {}

  private async ensureBaseRevision(meetingId: string, audioId: string) {
    const table = this.prisma.client.transcriptRevision;
    const existing = await table.findUnique({
      where: {
        meetingId_revisionNumber: { meetingId, revisionNumber: 1 },
      },
    });
    if (existing) return existing;

    const upstream = await this.audio.transcript(audioId);
    await table.createMany({
      data: {
        meetingId,
        revisionNumber: 1,
        parentRevisionId: null,
        sourceAudioId: audioId,
        language: upstream.language,
        timeline: upstream.timeline,
        sourceAudioStartSec: upstream.source_audio_start_sec,
        durationSec: upstream.duration_sec,
        speakers: json(upstream.speakers),
        segments: json(upstream.segments),
        warnings: upstream.warnings,
      },
      skipDuplicates: true,
    });
    return table.findUniqueOrThrow({
      where: {
        meetingId_revisionNumber: { meetingId, revisionNumber: 1 },
      },
    });
  }

  async get(ownerId: string, meetingId: string, revisionId?: string) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    if (revisionId !== undefined) {
      const revision = await this.prisma.client.transcriptRevision.findFirst({
        where: { id: revisionId, meetingId },
      });
      if (!revision) {
        throw new AppError(
          404,
          "TRANSCRIPT_NOT_FOUND",
          "Không tìm thấy phiên bản bản chép lời.",
        );
      }
      return serializeRevision(revision);
    }

    await this.ensureBaseRevision(meetingId, audioId);
    const latest = await this.prisma.client.transcriptRevision.findFirstOrThrow(
      {
        where: { meetingId },
        orderBy: { revisionNumber: "desc" },
      },
    );
    return serializeRevision(latest);
  }

  async listRevisions(ownerId: string, meetingId: string) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    await this.ensureBaseRevision(meetingId, audioId);
    const rows = await this.prisma.client.transcriptRevision.findMany({
      where: { meetingId },
      orderBy: { revisionNumber: "asc" },
    });
    return {
      items: rows.map((row) => ({
        revision_id: row.id,
        revision_number: row.revisionNumber,
        parent_revision_id: row.parentRevisionId,
        speaker_count: asSpeakers(row.speakers).length,
        segment_count: asSegments(row.segments).length,
        created_at: row.createdAt.toISOString(),
      })),
    };
  }

  async createRevision(
    ownerId: string,
    meetingId: string,
    input: TranscriptRevisionInput,
  ) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    await this.ensureBaseRevision(meetingId, audioId);

    const created = await this.prisma.client.$transaction(async (tx) => {
      // Serialize revision creation per meeting so revision numbers stay strictly linear.
      await tx.$queryRaw`SELECT id FROM "Meeting" WHERE id = ${meetingId} FOR UPDATE`;
      const latest = await tx.transcriptRevision.findFirst({
        where: { meetingId },
        orderBy: { revisionNumber: "desc" },
      });
      if (!latest) {
        throw new AppError(
          409,
          "TRANSCRIPT_NOT_READY",
          "Bản chép lời chưa sẵn sàng.",
        );
      }

      if (input.baseRevisionId !== undefined) {
        const target = await tx.transcriptRevision.findFirst({
          where: { id: input.baseRevisionId, meetingId },
          select: { id: true },
        });
        if (!target) {
          throw new AppError(
            404,
            "TRANSCRIPT_NOT_FOUND",
            "Không tìm thấy phiên bản bản chép lời gốc.",
          );
        }
        if (input.baseRevisionId !== latest.id) {
          throw new AppError(
            409,
            "REVISION_CONFLICT",
            "Bản chép lời đã có phiên bản mới hơn; vui lòng tải lại trước khi lưu.",
          );
        }
      }

      const next = applyTranscriptRevision(
        {
          speakers: asSpeakers(latest.speakers),
          segments: asSegments(latest.segments),
        },
        input,
      );

      return tx.transcriptRevision.create({
        data: {
          meetingId,
          revisionNumber: latest.revisionNumber + 1,
          parentRevisionId: latest.id,
          sourceAudioId: latest.sourceAudioId,
          language: latest.language,
          timeline: latest.timeline,
          sourceAudioStartSec: latest.sourceAudioStartSec,
          durationSec: latest.durationSec,
          speakers: json(next.speakers),
          segments: json(next.segments),
          warnings: latest.warnings,
        },
      });
    });

    return serializeRevision(created);
  }
}
