import {
  requireObject,
  unexpectedFields,
  validationError,
} from "../http/app-error.js";

export interface LoginInput {
  email: string;
  password: string;
}

export interface RegistrationInput extends LoginInput {
  name: string;
  pilotCode: string;
}

const loginFields = ["email", "password"];
const registerFields = [...loginFields, "name", "pilot_code"];
const localPart =
  /^[\p{L}\p{N}\p{M}!#$%&'*+/=?^_`{|}~-]+(?:\.[\p{L}\p{N}\p{M}!#$%&'*+/=?^_`{|}~-]+)*$/u;
const domainLabel = /^[\p{L}\p{N}](?:[\p{L}\p{N}\p{M}-]*[\p{L}\p{N}\p{M}])?$/u;

function validEmail(email: string) {
  const [local, domain, extra] = email.split("@");
  const labels = domain?.split(".");
  return (
    extra === undefined &&
    [...email].length <= 254 &&
    localPart.test(local) &&
    labels &&
    labels.length >= 2 &&
    labels.every((label) => domainLabel.test(label))
  );
}

function parseAuthInput(body: unknown, registration: true): RegistrationInput;
function parseAuthInput(body: unknown, registration: false): LoginInput;
function parseAuthInput(
  body: unknown,
  registration: boolean,
): RegistrationInput | LoginInput {
  const input = requireObject(body);
  const errors = unexpectedFields(
    input,
    registration ? registerFields : loginFields,
  );
  const email =
    typeof input.email === "string" ? input.email.trim().toLowerCase() : "";
  const password = typeof input.password === "string" ? input.password : "";
  if (!validEmail(email)) {
    errors.push({ field: "email", message: "Địa chỉ email không hợp lệ." });
  }
  if (
    !password ||
    Buffer.byteLength(password) > 256 ||
    /\p{Cs}/u.test(password) ||
    (registration && [...password].length < 8)
  ) {
    errors.push({
      field: "password",
      message: "Mật khẩu không đáp ứng giới hạn cho phép.",
    });
  }
  if (!registration) {
    if (errors.length) throw validationError(errors);
    return { email, password };
  }
  const name = typeof input.name === "string" ? input.name.trim() : "";
  const pilotCode =
    typeof input.pilot_code === "string" ? input.pilot_code : "";
  if (
    !name ||
    [...name].length > 100 ||
    name.includes("\0") ||
    /\p{Cs}/u.test(name)
  ) {
    errors.push({
      field: "name",
      message: "Tên phải từ 1 đến 100 ký tự hợp lệ.",
    });
  }
  if (
    !pilotCode ||
    Buffer.byteLength(pilotCode) > 128 ||
    /\p{Cs}/u.test(pilotCode)
  ) {
    errors.push({
      field: "pilot_code",
      message: "Mã pilot phải từ 1 đến 128 byte UTF-8.",
    });
  }
  if (errors.length) throw validationError(errors);
  return { email, password, name, pilotCode };
}

export function parseLogin(body: unknown) {
  return parseAuthInput(body, false);
}

export function parseRegistration(body: unknown) {
  return parseAuthInput(body, true);
}
