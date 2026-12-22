import {
  Body,
  Controller,
  Get,
  HttpCode,
  Post,
  Req,
  Res,
  UseGuards,
} from "@nestjs/common";
import type { Request, Response } from "express";
import { SocketAddress } from "node:net";
import { AppConfig } from "../app.config.js";
import { validationError } from "../http/app-error.js";
import { requireJson } from "../http/app-http.js";
import { parseLogin, parseRegistration } from "./auth-input.js";
import { AuthService } from "./auth.service.js";
import type { AuthUser } from "./auth.service.js";
import { CurrentUser, SessionGuard } from "./session.guard.js";
import { readSessionCookie, setSessionCookie } from "./session-cookie.js";

@Controller("api/auth")
export class AuthController {
  constructor(
    private readonly auth: AuthService,
    private readonly config: AppConfig,
  ) {}

  @Post("register")
  async register(
    @Body() body: unknown,
    @Req() request: Request,
    @Res({ passthrough: true }) response: Response,
  ) {
    requireJson(request);
    const { user, token } = await this.auth.register(
      parseRegistration(body),
      this.clientIp(request),
    );
    setSessionCookie(
      response,
      token,
      this.config.sessionTtlSeconds,
      this.config.secureCookie,
    );
    return user;
  }

  @Post("login")
  @HttpCode(200)
  async login(
    @Body() body: unknown,
    @Req() request: Request,
    @Res({ passthrough: true }) response: Response,
  ) {
    requireJson(request);
    const { user, token } = await this.auth.login(
      parseLogin(body),
      this.clientIp(request),
    );
    setSessionCookie(
      response,
      token,
      this.config.sessionTtlSeconds,
      this.config.secureCookie,
    );
    return user;
  }

  @Get("session")
  @UseGuards(SessionGuard)
  session(@CurrentUser() user: AuthUser) {
    return user;
  }

  @Post("logout")
  @HttpCode(204)
  async logout(
    @Req() request: Request,
    @Res({ passthrough: true }) response: Response,
  ) {
    if (
      (request.get("Content-Length") ?? "0") !== "0" ||
      request.get("Transfer-Encoding")
    ) {
      throw validationError([
        { field: "body", message: "Yêu cầu đăng xuất phải có nội dung rỗng." },
      ]);
    }
    await this.auth.logout(readSessionCookie(request));
    setSessionCookie(response, "", 0, this.config.secureCookie);
  }

  private clientIp(request: Request) {
    const ip = request.ip ?? request.socket.remoteAddress;
    if (!ip) return "unknown";
    return (
      SocketAddress.parse(ip)?.address ??
      request.socket.remoteAddress ??
      "unknown"
    );
  }
}
