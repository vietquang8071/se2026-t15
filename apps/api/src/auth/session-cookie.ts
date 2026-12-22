import type { Request, Response } from "express";

const COOKIE_NAME = "mm_session";

export function readSessionCookie(request: Request) {
  const tokens = (request.get("Cookie") ?? "")
    .split(";")
    .map((part) => part.trim())
    .filter((part) => part.startsWith(`${COOKIE_NAME}=`));
  if (tokens.length !== 1) return undefined;
  const token = tokens[0].slice(COOKIE_NAME.length + 1);
  return /^[0-9a-f]{64}$/.test(token) ? token : undefined;
}

export function setSessionCookie(
  response: Response,
  token: string,
  maxAge: number,
  secure: boolean,
) {
  const cookie = `${COOKIE_NAME}=${token}; Max-Age=${maxAge}; Path=/; HttpOnly; SameSite=Lax`;
  response.append("Set-Cookie", secure ? `${cookie}; Secure` : cookie);
}
