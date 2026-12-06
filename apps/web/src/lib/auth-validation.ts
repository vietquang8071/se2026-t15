export type AuthMode = "sign-in" | "sign-up";

export type AuthValues = {
  name: string;
  email: string;
  password: string;
  confirmPassword: string;
  pilotCode: string;
};

export type AuthErrors = Partial<Record<keyof AuthValues, string>>;

const localPart =
  /^[\p{L}\p{N}\p{M}!#$%&'*+/=?^_`{|}~-]+(?:\.[\p{L}\p{N}\p{M}!#$%&'*+/=?^_`{|}~-]+)*$/u;
const domainLabel = /^[\p{L}\p{N}](?:[\p{L}\p{N}\p{M}-]*[\p{L}\p{N}\p{M}])?$/u;
const utf8 = new TextEncoder();

export function validateAuthForm(
  mode: AuthMode,
  values: AuthValues,
): AuthErrors {
  const errors: AuthErrors = {};
  const email = values.email.trim().toLowerCase();
  const [local, domain, extra] = email.split("@");
  const labels = domain?.split(".");
  if (
    [...email].length > 254 ||
    extra !== undefined ||
    !localPart.test(local) ||
    !labels ||
    labels.length < 2 ||
    !labels.every((label) => domainLabel.test(label))
  ) {
    errors.email = "Nhập địa chỉ email hợp lệ.";
  }

  if (!values.password) {
    errors.password = "Nhập mật khẩu để tiếp tục.";
  } else if (
    utf8.encode(values.password).length > 256 ||
    /\p{Cs}/u.test(values.password)
  ) {
    errors.password = "Mật khẩu phải hợp lệ và dài tối đa 256 byte UTF-8.";
  } else if (mode === "sign-up" && [...values.password].length < 8) {
    errors.password = "Mật khẩu cần ít nhất 8 ký tự.";
  }

  if (mode === "sign-up") {
    const name = values.name.trim();
    if (!name || [...name].length > 100 || /[\0\p{Cs}]/u.test(name)) {
      errors.name = "Tên phải từ 1 đến 100 ký tự hợp lệ.";
    }
    if (values.confirmPassword !== values.password) {
      errors.confirmPassword = "Mật khẩu xác nhận chưa khớp.";
    }
    if (
      !values.pilotCode ||
      utf8.encode(values.pilotCode).length > 128 ||
      /\p{Cs}/u.test(values.pilotCode)
    ) {
      errors.pilotCode = "Mã pilot phải từ 1 đến 128 byte UTF-8.";
    }
  }
  return errors;
}
