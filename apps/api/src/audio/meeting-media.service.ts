import { Injectable } from "@nestjs/common";
import type { Request, Response } from "express";
import { Readable } from "node:stream";
import { pipeline } from "node:stream/promises";
import {
  AudioClient,
  audioAccessError,
  audioJson,
  unavailable,
} from "./audio-client.js";
import { MeetingAudioService } from "./meeting-audio.service.js";

const mediaTypes = new Set([
  "audio/wav",
  "audio/mpeg",
  "audio/mp4",
  "audio/webm",
  "video/mp4",
]);

async function* mediaChunks(
  body: NonNullable<globalThis.Response["body"]>,
  controller: AbortController,
  idleMs: number,
) {
  const reader = body.getReader();
  try {
    while (true) {
      // Arm only while waiting for upstream bytes. The writable side supplies backpressure.
      const timer = setTimeout(() => controller.abort(), idleMs);
      const { done, value } = await reader
        .read()
        .finally(() => clearTimeout(timer));
      if (done) return;
      yield value;
    }
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

@Injectable()
export class MeetingMediaService {
  constructor(
    private readonly attachments: MeetingAudioService,
    private readonly audio: AudioClient,
  ) {}

  async stream(
    ownerId: string,
    meetingId: string,
    request: Request,
    response: Response,
  ) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const controller = new AbortController();
    const disconnect = () => controller.abort();
    response.once("close", disconnect);
    if (response.destroyed) disconnect();

    try {
      const idleMs = Number(
        process.env.APP_AUDIO_MEDIA_IDLE_TIMEOUT_MS ?? 30000,
      );
      if (!Number.isInteger(idleMs) || idleMs < 1 || idleMs > 600000)
        throw unavailable();
      const upstream = await this.audio.media(
        audioId,
        request.get("Range"),
        controller.signal,
      );
      const { status, headers, body } = upstream;
      const range = headers.get("Content-Range") ?? "";
      if (status === 416 && /^bytes \*\/\d+$/.test(range)) {
        await body?.cancel().catch(() => undefined);
        response.set("Content-Range", range).status(416).end();
        return;
      }
      if (status === 404 || status === 410) {
        const timer = setTimeout(() => controller.abort(), idleMs);
        try {
          throw audioAccessError(upstream, await audioJson(upstream));
        } finally {
          clearTimeout(timer);
        }
      }
      const type = headers.get("Content-Type") ?? "";
      const length = headers.get("Content-Length") ?? "";
      const partial = /^bytes (\d+)-(\d+)\/(\d+)$/.exec(range);
      if (
        !body ||
        headers.has("Content-Encoding") ||
        !mediaTypes.has(type) ||
        !/^\d{1,9}$/.test(length) ||
        (status !== 200 && status !== 206) ||
        (status === 206 &&
          (!partial ||
            Number(partial[2]) >= Number(partial[3]) ||
            Number(partial[2]) - Number(partial[1]) + 1 !== Number(length)))
      ) {
        await body?.cancel().catch(() => undefined);
        throw unavailable(upstream);
      }

      response.status(status).set({
        "Content-Type": type,
        "Content-Length": length,
        "X-Content-Type-Options": "nosniff",
      });
      if (headers.get("Accept-Ranges") === "bytes")
        response.set("Accept-Ranges", "bytes");
      if (status === 206) response.set("Content-Range", range);
      response.flushHeaders();
      await pipeline(
        Readable.from(mediaChunks(body, controller, idleMs), {
          objectMode: false,
        }),
        response,
        { signal: controller.signal },
      );
    } catch (error) {
      if (!response.headersSent && !response.destroyed) throw error;
      response.destroy();
    } finally {
      response.off("close", disconnect);
      controller.abort();
    }
  }
}
