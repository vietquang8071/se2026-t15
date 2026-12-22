import { Injectable, Logger } from "@nestjs/common";
import { randomUUID } from "node:crypto";
import type { Request } from "express";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { AppError } from "../http/app-error.js";
import { MeetingsService } from "../meetings/meetings.service.js";
import { PrismaService } from "../prisma.service.js";
import {
  AmbiguousUploadError,
  AudioClient,
  AudioSourceGone,
  ConfirmedUploadRejection,
  unavailable,
} from "./audio-client.js";
import { requireActiveSource } from "./source-retention.js";
import { discardDuplicateUpload, receiveUpload } from "./upload-input.js";

@Injectable()
export class MeetingAudioService {
  private staging = 0;
  private readonly logger = new Logger(MeetingAudioService.name);

  constructor(
    private readonly meetings: MeetingsService,
    private readonly prisma: PrismaService,
    private readonly audio: AudioClient,
  ) {}

  async attachment(ownerId: string, meetingId: string) {
    await this.meetings.detail(ownerId, meetingId);
    const table = this.prisma.client.meetingAudio;
    let asset = await table.findUnique({ where: { meetingId } });
    if (asset?.uploadId && !asset.audioId) {
      const remote = await this.audio
        .findUploadedAsset(asset.uploadId, asset.retentionDays)
        .catch((error: unknown) => {
          if (!(error instanceof AppError)) throw error;
          return null;
        });
      if (remote) {
        await table.updateMany({
          where: { meetingId, uploadId: asset.uploadId, audioId: null },
          data: remote,
        });
        asset = await table.findUnique({ where: { meetingId } });
      }
    }
    if (!asset) return { status: "absent" as const };
    if (!asset.audioId || !asset.expiresAt)
      return { status: "reserved" as const };
    const expiresIn =
      asset.sourceUnavailableAt || asset.retentionPurgedAt
        ? 0
        : Math.max(0, asset.expiresAt.getTime() - Date.now());
    return {
      status: expiresIn === 0 ? ("expired" as const) : ("attached" as const),
      expires_at: asset.expiresAt.toISOString(),
      expires_in_ms: expiresIn,
      retention_days: asset.retentionDays,
    };
  }

  async activeAudio(ownerId: string, meetingId: string) {
    await this.meetings.detail(ownerId, meetingId);
    return (await this.activeSource(meetingId)).audioId;
  }

  async activeSource(meetingId: string, expectedId?: string) {
    return requireActiveSource(
      await this.prisma.client.meetingAudio.findUnique({
        where: { meetingId },
      }),
      expectedId,
    );
  }

  async recordSourceLoss(meetingId: string, audioId: string, error: unknown) {
    if (error instanceof AudioSourceGone) {
      await this.prisma.client.meetingAudio.updateMany({
        where: { meetingId, audioId, sourceUnavailableAt: null },
        data: { sourceUnavailableAt: new Date() },
      });
    }
  }

  async observeSource<T>(
    meetingId: string,
    audioId: string,
    operation: Promise<T>,
  ): Promise<T> {
    try {
      return await operation;
    } catch (error) {
      await this.recordSourceLoss(meetingId, audioId, error);
      throw error;
    }
  }

  async upload(
    ownerId: string,
    meetingId: string,
    request: Request,
    signal: AbortSignal,
  ) {
    await this.meetings.detail(ownerId, meetingId);
    const table = this.prisma.client.meetingAudio;
    const duplicate = () =>
      new AppError(409, "AUDIO_ALREADY_ATTACHED", "Meeting đã có tệp audio.");
    if (await table.findUnique({ where: { meetingId } })) {
      await discardDuplicateUpload(request);
      throw duplicate();
    }

    if (this.staging >= 2) throw new ConfirmedUploadRejection();
    this.staging++;
    let directory: string | undefined;
    try {
      signal.throwIfAborted();
      directory = await mkdtemp(join(tmpdir(), "meeting-upload-"));
      const path = join(directory, "upload");
      const file = await receiveUpload(request, path, signal);
      signal.throwIfAborted();
      const uploadId = randomUUID();
      const { count } = await table.createMany({
        data: { meetingId, uploadId, retentionDays: file.retentionDays },
        skipDuplicates: true,
      });
      if (!count) throw duplicate();

      let uploaded;
      try {
        uploaded = await this.audio.upload(
          path,
          file.name,
          file.mime,
          file.retentionDays,
          uploadId,
          signal,
        );
        await table.update({ where: { meetingId, uploadId }, data: uploaded });
      } catch (error) {
        if (uploaded) {
          // The write may have committed before the connection failed.
          const saved = await table
            .findUnique({ where: { meetingId } })
            .catch(() => undefined);
          if (saved === undefined || saved?.audioId === uploaded.audioId) {
            if (saved?.audioId === uploaded.audioId) {
              return {
                audio_id: uploaded.audioId,
                expires_at: uploaded.expiresAt.toISOString(),
                retention_days: file.retentionDays,
              };
            }
            this.logger.warn(
              "Could not establish whether audio attachment committed.",
            );
            throw unavailable();
          }
          if (saved) throw unavailable();
          try {
            await this.audio.delete(uploaded.audioId);
          } catch {
            this.logger.warn(
              "Could not compensate audio upload. Reservation retained.",
            );
            throw unavailable();
          }
        }
        if (error instanceof AmbiguousUploadError) {
          this.logger.warn(
            "Audio upload outcome unknown. Reservation retained.",
          );
          throw error;
        }
        await table.deleteMany({
          where: { meetingId, uploadId, audioId: null },
        });
        throw error;
      }
      return {
        audio_id: uploaded.audioId,
        expires_at: uploaded.expiresAt.toISOString(),
        retention_days: file.retentionDays,
      };
    } finally {
      try {
        if (directory) await rm(directory, { recursive: true, force: true });
      } finally {
        this.staging--;
      }
    }
  }
}
