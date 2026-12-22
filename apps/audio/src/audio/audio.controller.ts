import {
  ArgumentsHost,
  Body,
  CanActivate,
  Catch,
  Controller,
  Delete,
  ExceptionFilter,
  ExecutionContext,
  Get,
  HttpCode,
  Headers,
  Injectable,
  Param,
  Patch,
  Post,
  Query,
  Req,
  Res,
  UnauthorizedException,
  UseFilters,
  UseGuards,
  ServiceUnavailableException,
} from "@nestjs/common";
import type { Request, Response } from "express";
import { timingSafeEqual, randomUUID } from "node:crypto";
import { createReadStream } from "node:fs";
import { rm, stat } from "node:fs/promises";
import { join } from "node:path";
import multer from "multer";
import { AudioService } from "./audio.service.js";
import { AudioInspectionError, MAX_AUDIO_BYTES } from "./audio-inspection.js";
import type { AudioMetadata } from "./audio-inspection.js";
import { AudioServiceError } from "./audio-types.js";
import { parseProcessOptions } from "./audio-provider.js";
import {
  exportTranscript,
  exportTypes,
  isExportFormat,
} from "./audio-export.js";

@Injectable()
export class AudioAuthGuard implements CanActivate {
  constructor(private readonly audio: AudioService) {}
  canActivate(context: ExecutionContext) {
    const request = context.switchToHttp().getRequest<Request>();
    const expected = Buffer.from(process.env.AUDIO_API_KEY ?? "");
    const actual = Buffer.from(request.header("x-api-key") ?? "");
    if (
      !expected.length ||
      actual.length !== expected.length ||
      !timingSafeEqual(actual, expected)
    )
      throw new UnauthorizedException("Invalid audio service API key");
    if (!this.audio.available)
      throw new ServiceUnavailableException("Audio service requires restart");
    return true;
  }
}

@Catch(AudioServiceError, AudioInspectionError, multer.MulterError)
export class AudioErrorFilter implements ExceptionFilter {
  catch(
    error: AudioServiceError | AudioInspectionError | multer.MulterError,
    host: ArgumentsHost,
  ) {
    let code = error.code;
    let status =
      error instanceof AudioServiceError
        ? error.status
        : error instanceof AudioInspectionError
          ? error.statusCode
          : 400;
    if (
      error instanceof multer.MulterError &&
      error.code === "LIMIT_FILE_SIZE"
    ) {
      code = "AUDIO_TOO_LARGE";
      status = 413;
    }
    const response = host.switchToHttp().getResponse<Response>();
    if (error instanceof AudioServiceError && error.retryAfter !== undefined)
      response.set("Retry-After", String(error.retryAfter));
    response.status(status).json({ error: { code } });
  }
}

@Controller("api/audio")
@UseGuards(AudioAuthGuard)
@UseFilters(AudioErrorFilter)
export class AudioController {
  constructor(private readonly audio: AudioService) {}

  @Post()
  async upload(@Req() request: Request, @Res() response: Response) {
    const uploadId = request.get("X-Audio-Upload-Id");
    if (
      uploadId !== undefined &&
      !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(
        uploadId,
      )
    )
      throw new AudioServiceError("INVALID_UPLOAD_ID", 400);
    if (this.audio.uploads >= 2)
      throw new AudioServiceError("UPLOAD_BUSY", 429, 2);
    this.audio.uploads++;
    const stagedPaths: string[] = [];
    const uploadAbort = new AbortController();
    const onAborted = () => {
      if (!response.writableEnded) uploadAbort.abort();
    };
    response.once("close", onAborted);
    try {
      const handler = multer({
        storage: multer.diskStorage({
          destination: this.audio.incoming,
          filename: (_request, _file, callback) => {
            const name = randomUUID();
            stagedPaths.push(join(this.audio.incoming, name));
            callback(null, name);
          },
        }),
        // Busboy marks a stream truncated when it reaches fileSize exactly.
        // Allow one sentinel byte here; inspectAudio enforces the inclusive cap.
        limits: {
          fileSize: MAX_AUDIO_BYTES + 1,
          files: 1,
          fields: 1,
          parts: 2,
          fieldSize: 100,
        },
      }).single("file");
      await new Promise<void>((resolve, reject) =>
        handler(request, response, (error) => {
          if (!error) {
            resolve();
            return;
          }
          if (
            error instanceof AudioServiceError ||
            error instanceof AudioInspectionError ||
            error instanceof multer.MulterError
          ) {
            reject(error);
            return;
          }
          reject(new AudioServiceError("INVALID_MULTIPART", 400));
        }),
      );
      if (!request.file) throw new AudioServiceError("FILE_REQUIRED", 400);
      const result = await this.audio.upload(
        request.file,
        request.body?.retention_days,
        uploadAbort.signal,
        uploadId,
      );
      response.status(201).json(result);
    } finally {
      response.off("close", onAborted);
      this.audio.uploads--;
      if (request.file) stagedPaths.push(request.file.path);
      for (const path of new Set(stagedPaths)) await rm(path, { force: true });
    }
  }

  @Get("jobs/:jobId")
  job(@Param("jobId") id: string) {
    return this.audio.job(id);
  }

  @Get(":id")
  metadata(@Param("id") id: string) {
    return this.audio.publicMetadata(id);
  }

  @Post(":id/process")
  @HttpCode(202)
  process(
    @Param("id") id: string,
    @Headers("x-audio-process-if") condition?: string,
    @Body() body?: unknown,
  ) {
    if (condition !== undefined && !/^(new|[12])$/.test(condition)) {
      throw new AudioServiceError("INVALID_PROCESS_CONDITION", 400);
    }
    const options = parseProcessOptions(body);
    return this.audio.process(id, condition, options);
  }

  @Get(":id/transcript")
  transcript(@Param("id") id: string) {
    return this.audio.transcript(id);
  }

  @Patch(":id/speakers/:speakerId")
  speaker(
    @Param("id") id: string,
    @Param("speakerId") speaker: string,
    @Body() body: { name?: unknown },
  ) {
    return this.audio.renameSpeaker(id, speaker, body?.name);
  }

  @Get(":id/export")
  async download(
    @Param("id") id: string,
    @Query() query: Record<string, unknown>,
    @Res() response: Response,
  ) {
    if (Object.keys(query).some((key) => key !== "format"))
      throw new AudioServiceError("INVALID_EXPORT_FORMAT", 400);
    const selected = query.format === undefined ? "json" : query.format;
    if (!isExportFormat(selected))
      throw new AudioServiceError("INVALID_EXPORT_FORMAT", 400);
    const transcript = await this.audio.transcript(id);
    const buffer = await exportTranscript(transcript, selected);
    await this.audio.get(id);
    response
      .set({
        "Content-Type": exportTypes[selected],
        "Content-Disposition": `attachment; filename="transcript-${id}.${selected}"`,
        "Cache-Control": "no-store",
      })
      .send(buffer);
  }

  @Get(":id/media")
  async media(
    @Param("id") id: string,
    @Query() query: Record<string, unknown>,
    @Req() request: Request,
    @Res() response: Response,
  ) {
    const asset = await this.audio.get(id);
    const variant = query.variant;
    if (
      Object.keys(query).some((key) => key !== "variant") ||
      (variant !== undefined &&
        variant !== "source" &&
        variant !== "normalized")
    )
      throw new AudioServiceError("INVALID_MEDIA_VARIANT", 400);
    const normalized = variant === "normalized";
    // Files being written by a job are never exposed as finished playback media.
    if (normalized && asset.status !== "completed")
      throw new AudioServiceError("MEDIA_NOT_READY", 409);
    const path = normalized
      ? join(this.audio.root, id, "processed", "normalized.wav")
      : join(this.audio.root, asset.sourceKey);
    let size: number;
    try {
      size = (await stat(path)).size;
    } catch {
      throw new AudioServiceError("MEDIA_NOT_FOUND", 404);
    }
    if (size <= 0) throw new AudioServiceError("MEDIA_NOT_FOUND", 404);
    const metadata = asset.metadata as unknown as AudioMetadata;
    response.set({
      "Accept-Ranges": "bytes",
      "Content-Type": normalized ? "audio/wav" : metadata.mime_type,
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    });
    let start = 0;
    let end = size - 1;
    if (request.headers.range) {
      const range = /^bytes=(\d*)-(\d*)$/.exec(request.headers.range);
      if (!range || (!range[1] && !range[2])) {
        response.set("Content-Range", `bytes */${size}`).status(416).end();
        return;
      }
      if (!range[1]) start = Math.max(0, size - Number(range[2]));
      else {
        start = Number(range[1]);
        end = range[2] ? Math.min(size - 1, Number(range[2])) : size - 1;
      }
      if (
        !Number.isSafeInteger(start) ||
        !Number.isSafeInteger(end) ||
        start > end ||
        start >= size
      ) {
        response.set("Content-Range", `bytes */${size}`).status(416).end();
        return;
      }
      response
        .status(206)
        .set("Content-Range", `bytes ${start}-${end}/${size}`);
    }
    response.set("Content-Length", String(end - start + 1));
    if (request.method === "HEAD") {
      response.end();
      return;
    }
    const stream = createReadStream(path, { start, end });
    stream.on("error", () => {
      if (!response.headersSent) response.status(404).end();
      else response.destroy();
    });
    response.on("close", () => stream.destroy());
    stream.pipe(response);
  }

  @Delete(":id")
  @HttpCode(204)
  async remove(@Param("id") id: string) {
    await this.audio.remove(id);
  }
}
