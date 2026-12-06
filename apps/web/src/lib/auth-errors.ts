import { AppApiError, connectionMessage } from "./app-api.ts";
import type { AuthErrors } from "./auth-validation.ts";

export function authErrors(error: unknown): {
  fields: AuthErrors;
  message: string;
} {
  const fields: AuthErrors = {};
  if (error instanceof AppApiError) {
    switch (error.code) {
      case "INVALID_PILOT_CODE":
        return { fields: { pilotCode: "Mã pilot không đúng." }, message: "" };
      case "EMAIL_ALREADY_EXISTS":
        return {
          fields: { email: "Địa chỉ email đã được đăng ký." },
          message: "",
        };
      case "INVALID_CREDENTIALS":
        return { fields, message: "Email hoặc mật khẩu không đúng." };
      case "RATE_LIMITED":
        return {
          fields,
          message: "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau.",
        };
      case "VALIDATION_ERROR":
        for (const field of error.fields) {
          switch (field) {
            case "name":
              fields.name = "Kiểm tra lại họ và tên.";
              break;
            case "email":
              fields.email = "Kiểm tra lại địa chỉ email.";
              break;
            case "password":
              fields.password = "Mật khẩu không đáp ứng giới hạn cho phép.";
              break;
            case "pilot_code":
              fields.pilotCode = "Kiểm tra lại mã pilot.";
              break;
          }
        }
        return { fields, message: "Kiểm tra thông tin và thử lại." };
    }
  }
  return {
    fields,
    message: connectionMessage(error, "Không thể xác thực. Vui lòng thử lại."),
  };
}
