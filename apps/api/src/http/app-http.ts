import { Catch, HttpException, Logger } from "@nestjs/common";
import type { ArgumentsHost, ExceptionFilter } from "@nestjs/common";
import type { NestExpressApplication } from "@nestjs/platform-express";
import type { NextFunction, Request, Response } from "express";
import type { AppConfig } from "../app.config.js";
import { AppError } from "./app-error.js";

const logger = new Logger("AppHttp");

function sendError(response: Response, error: AppError) {
  response.status(error.getStatus()).json(error.getResponse());
}

@Catch()
class AppExceptionFilter implements ExceptionFilter {
  catch(error: unknown, host: ArgumentsHost) {
    const response = host.switchToHttp().getResponse<Response>();
    if (response.destroyed || response.headersSent) return;
    if (error instanceof AppError) {
      if (error.retryAfter !== undefined) {
        response.setHeader("Retry-After", String(error.retryAfter));
      }
      sendError(response, error);
      return;
    }

    if (error instanceof HttpException && error.getStatus() === 404) {
      sendError(
        response,
        new AppError(404, "NOT_FOUND", "Không tìm thấy endpoint."),
      );
      return;
    }

    logger.error("Unhandled request error");
    sendError(
      response,
      new AppError(500, "INTERNAL_ERROR", "Đã xảy ra lỗi nội bộ."),
    );
  }
}

const readMethods = new Set(["GET", "HEAD", "OPTIONS"]);

export function configureAppHttp(
  app: NestExpressApplication,
  config: AppConfig,
) {
  if (config.trustedProxies.length) {
    app.set("trust proxy", config.trustedProxies);
  }
  app.use(
    "/api",
    (request: Request, response: Response, next: NextFunction) => {
      response.setHeader("Cache-Control", "private, no-store");
      if (
        !readMethods.has(request.method) &&
        (request.headersDistinct.origin?.length !== 1 ||
          request.get("Origin") !== config.webOrigin)
      ) {
        sendError(
          response,
          new AppError(
            403,
            "CSRF_ORIGIN_MISMATCH",
            "Origin của yêu cầu không hợp lệ.",
          ),
        );
        return;
      }
      next();
    },
  );

  app.useBodyParser("json", { strict: false, limit: "128kb", inflate: false });
  app.use(
    (
      error: unknown,
      _request: Request,
      response: Response,
      next: NextFunction,
    ) => {
      const type =
        error && typeof error === "object" && "type" in error
          ? error.type
          : undefined;
      switch (type) {
        case "entity.parse.failed":
        case "request.size.invalid":
          sendError(
            response,
            new AppError(400, "INVALID_JSON", "Nội dung JSON không hợp lệ."),
          );
          return;
        case "encoding.unsupported":
        case "charset.unsupported":
          sendError(
            response,
            new AppError(
              415,
              "UNSUPPORTED_MEDIA_TYPE",
              "Định dạng nội dung không được hỗ trợ.",
            ),
          );
          return;
        case "entity.too.large":
          sendError(
            response,
            new AppError(413, "PAYLOAD_TOO_LARGE", "Nội dung yêu cầu quá lớn."),
          );
          return;
        default:
          next(error);
      }
    },
  );
  app.useGlobalFilters(new AppExceptionFilter());
}

export function requireJson(request: Request) {
  if (
    request.get("Content-Type")?.split(";")[0].trim().toLowerCase() !==
    "application/json"
  ) {
    throw new AppError(
      415,
      "UNSUPPORTED_MEDIA_TYPE",
      "Yêu cầu phải dùng application/json.",
    );
  }
}
