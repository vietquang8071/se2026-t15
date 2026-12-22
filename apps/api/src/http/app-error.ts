import { HttpException } from "@nestjs/common";

export interface FieldError {
  field: string;
  message: string;
}

export class AppError extends HttpException {
  constructor(
    statusCode: number,
    code: string,
    message: string,
    errors: FieldError[] = [],
    readonly retryAfter?: number,
  ) {
    super({ statusCode, code, message, errors }, statusCode);
  }
}

export function validationError(errors: FieldError[]) {
  return new AppError(
    400,
    "VALIDATION_ERROR",
    "Dữ liệu yêu cầu không hợp lệ.",
    errors,
  );
}

export function requireObject(body: unknown): Record<string, unknown> {
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    throw validationError([
      { field: "body", message: "Nội dung phải là một đối tượng JSON." },
    ]);
  }
  return body as Record<string, unknown>;
}

export function unexpectedFields(
  body: Record<string, unknown>,
  allowedFields: readonly string[],
) {
  return Object.keys(body)
    .filter((field) => !allowedFields.includes(field))
    .map((field) => ({ field, message: "Trường này không được hỗ trợ." }));
}
