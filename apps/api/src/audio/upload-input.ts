import Busboy from "busboy";
import type { Request } from "express";
import { createWriteStream } from "node:fs";
import { extname } from "node:path";
import { pipeline } from "node:stream/promises";
import { AppError } from "../http/app-error.js";

const fileLimit = 100_000_000;
const requestLimit = 101_000_000;
const formats = new Set([".wav", ".mp3", ".m4a", ".webm", ".mp4"]);
const tooLarge = () =>
  new AppError(413, "AUDIO_TOO_LARGE", "Tệp audio quá lớn.");
const invalid = () =>
  new AppError(400, "VALIDATION_ERROR", "Multipart không hợp lệ.");

export async function discardDuplicateUpload(request: Request) {
  if (
    request.complete ||
    Number(request.headers["content-length"]) > requestLimit
  )
    return;

  // Let the proxy finish forwarding a supported-size request before we send 409.
  // This path does not parse, stage or forward a second copy of the recording.
  let bytes = 0;
  for await (const chunk of request.iterator({ destroyOnReturn: false })) {
    bytes += (chunk as Buffer).byteLength;
    if (bytes > requestLimit) break;
  }
}

export async function receiveUpload(
  request: Request,
  path: string,
  signal: AbortSignal,
) {
  if (Number(request.headers["content-length"]) > requestLimit)
    throw tooLarge();
  const contentType = request.headers["content-type"] ?? "";
  if (!/^multipart\/form-data(?:;|$)/i.test(contentType)) throw invalid();

  let parser;
  try {
    parser = Busboy({
      headers: request.headers,
      limits: { fileSize: fileLimit + 1, files: 1, fields: 1, fieldSize: 16 },
    });
  } catch {
    throw invalid();
  }

  let bytes = 0;
  let fileBytes = 0;
  let file: { name: string; mime: string } | undefined;
  let retention: string | undefined;
  let failure: AppError | undefined;
  let write: Promise<void> | undefined;
  const count = (chunk: Buffer) => {
    bytes += chunk.length;
    if (bytes > requestLimit) parser.destroy(tooLarge());
  };
  const abort = () => parser.destroy(invalid());

  try {
    await new Promise<void>((resolve, reject) => {
      parser.on("error", reject);
      parser.on("close", resolve);
      parser.on("filesLimit", () => {
        failure = invalid();
      });
      parser.on("fieldsLimit", () => {
        failure = invalid();
      });
      parser.on("field", (name, value, info) => {
        if (name !== "retention_days" || info.valueTruncated)
          failure = invalid();
        retention = value;
      });
      parser.on("file", (name, stream, info) => {
        if (name !== "file") {
          failure = invalid();
          stream.resume();
          return;
        }
        file = { name: info.filename, mime: info.mimeType };
        stream.on("limit", () => {
          failure = tooLarge();
        });
        stream.on("data", (chunk: Buffer) => {
          fileBytes += chunk.length;
        });
        write = pipeline(
          stream,
          createWriteStream(path, { mode: 0o600 }),
        ).catch(() => {
          failure ??= invalid();
        });
      });
      signal.addEventListener("abort", abort, { once: true });
      if (signal.aborted) {
        abort();
        return;
      }
      request.on("aborted", abort);
      request.on("error", abort);
      request.on("data", count);
      request.pipe(parser);
    });
  } catch (error) {
    throw error instanceof AppError ? error : invalid();
  } finally {
    signal.removeEventListener("abort", abort);
    request.unpipe(parser);
    request.off("data", count);
    request.off("aborted", abort);
    request.off("error", abort);
    await write;
  }

  if (failure) throw failure;
  if (retention !== "30" && retention !== "60") {
    throw new AppError(
      400,
      "INVALID_RETENTION_DAYS",
      "Retention phải là 30 hoặc 60.",
    );
  }
  if (!file) throw new AppError(400, "FILE_REQUIRED", "Cần tệp audio.");
  if (!fileBytes) throw new AppError(400, "EMPTY_AUDIO", "Tệp audio rỗng.");
  if (!formats.has(extname(file.name).toLowerCase())) {
    throw new AppError(
      415,
      "UNSUPPORTED_AUDIO_FORMAT",
      "Định dạng không được hỗ trợ.",
    );
  }
  return { ...file, retentionDays: Number(retention) };
}
