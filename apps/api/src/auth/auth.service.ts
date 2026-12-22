import { Injectable } from "@nestjs/common";
import { AppConfig } from "../app.config.js";
import { AppError } from "../http/app-error.js";
import { PrismaService } from "../prisma.service.js";
import {
  createSessionToken,
  hashPassword,
  secretsMatch,
  sha256,
  verifyPassword,
} from "./auth-crypto.js";
import type { LoginInput, RegistrationInput } from "./auth-input.js";
import { AuthThrottleService } from "./auth-throttle.service.js";

const publicUser = { id: true, name: true, email: true } as const;

export interface AuthUser {
  id: string;
  name: string;
  email: string;
}

@Injectable()
export class AuthService {
  constructor(
    private readonly config: AppConfig,
    private readonly prisma: PrismaService,
    private readonly throttle: AuthThrottleService,
  ) {}

  async register(input: RegistrationInput, ip: string) {
    await this.throttle.countAttempt(ip, input.email);
    if (!secretsMatch(input.pilotCode, this.config.pilotRegistrationCode)) {
      throw new AppError(403, "INVALID_PILOT_CODE", "Mã pilot không hợp lệ.");
    }

    const passwordHash = await this.throttle.derivePassword(() =>
      hashPassword(input.password),
    );
    const token = createSessionToken();
    const user = await this.prisma.client.$transaction(async (transaction) => {
      const user = await transaction.user
        .create({
          data: { name: input.name, email: input.email, passwordHash },
          select: publicUser,
        })
        .catch((error: unknown) => {
          if (
            error &&
            typeof error === "object" &&
            "code" in error &&
            error.code === "P2002"
          ) {
            throw new AppError(
              409,
              "EMAIL_ALREADY_EXISTS",
              "Địa chỉ email đã được đăng ký.",
            );
          }
          throw error;
        });
      await transaction.session.create({
        data: { userId: user.id, ...this.sessionData(token) },
      });
      return user;
    });
    return { user, token };
  }

  async login(input: LoginInput, ip: string) {
    await this.throttle.countAttempt(ip, input.email);
    const account = await this.prisma.client.user.findUnique({
      where: { email: input.email },
      select: { ...publicUser, passwordHash: true },
    });
    const valid = await this.throttle.derivePassword(() =>
      verifyPassword(input.password, account?.passwordHash),
    );
    if (!account || !valid) {
      throw new AppError(
        401,
        "INVALID_CREDENTIALS",
        "Email hoặc mật khẩu không chính xác.",
      );
    }

    const { id, name, email } = account;
    const token = createSessionToken();
    await this.prisma.client.session.create({
      data: { userId: id, ...this.sessionData(token) },
    });
    return { user: { id, name, email }, token };
  }

  async session(token: string | undefined): Promise<AuthUser> {
    const session = token
      ? await this.prisma.client.session.findUnique({
          where: { tokenHash: sha256(token), revokedAt: null },
          select: { expiresAt: true, user: { select: publicUser } },
        })
      : null;
    if (!session || session.expiresAt.getTime() <= Date.now()) {
      throw new AppError(
        401,
        "AUTH_REQUIRED",
        "Bạn cần đăng nhập để tiếp tục.",
      );
    }
    return session.user;
  }

  async logout(token: string | undefined) {
    if (token) {
      await this.prisma.client.session.updateMany({
        where: { tokenHash: sha256(token), revokedAt: null },
        data: { revokedAt: new Date() },
      });
    }
  }

  private sessionData(token: string) {
    return {
      tokenHash: sha256(token),
      expiresAt: new Date(Date.now() + this.config.sessionTtlSeconds * 1000),
    };
  }
}
