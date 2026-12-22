import { Injectable, Logger } from "@nestjs/common";
import { AppError } from "../http/app-error.js";
import { PrismaService } from "../prisma.service.js";
import { sha256 } from "./auth-crypto.js";

const WINDOW_SECONDS = 15 * 60;
const IP_LIMIT = 30;
const EMAIL_LIMIT = 10;
const MAX_PASSWORD_OPERATIONS = 8;
const CLEANUP_INTERVAL_MS = 1000;
const CLEANUP_BATCH_SIZE = 250;

function rateLimited(retryAfter: number) {
  return new AppError(
    429,
    "RATE_LIMITED",
    "Quá nhiều yêu cầu xác thực. Vui lòng thử lại sau.",
    [],
    retryAfter,
  );
}

interface Attempt {
  windowAt: Date;
  blocked: boolean;
}

@Injectable()
export class AuthThrottleService {
  private readonly logger = new Logger(AuthThrottleService.name);
  private passwordOperations = 0;
  private lastCleanupAt = 0;

  constructor(private readonly prisma: PrismaService) {}

  async countAttempt(ip: string, email: string) {
    const ipKey = sha256(`ip:${ip}`);
    const emailKey = sha256(`email:${email}`);
    // Update the IP bucket first and allocate an email bucket only for admitted attempts.
    const [result] = await this.prisma.client.$queryRaw<Attempt[]>`
      WITH "activeWindow" AS (
        SELECT date_bin(
          make_interval(secs => ${WINDOW_SECONDS}::double precision),
          statement_timestamp() AT TIME ZONE 'UTC',
          TIMESTAMP '1970-01-01'
        ) AS "windowAt"
      ), "ipBucket" AS (
        INSERT INTO "AuthThrottle" ("key", "attempts", "windowAt")
        SELECT ${ipKey}, 1, "windowAt" FROM "activeWindow"
        ON CONFLICT ("key") DO UPDATE
        SET "attempts" = CASE
              WHEN "AuthThrottle"."windowAt" < EXCLUDED."windowAt" THEN 1
              ELSE LEAST("AuthThrottle"."attempts" + 1, ${IP_LIMIT + 1}::int)
            END,
            "windowAt" = GREATEST("AuthThrottle"."windowAt", EXCLUDED."windowAt")
        RETURNING "attempts", "windowAt"
      ), "emailBucket" AS (
        INSERT INTO "AuthThrottle" ("key", "attempts", "windowAt")
        SELECT ${emailKey}, 1, "windowAt" FROM "ipBucket"
        WHERE "attempts" <= ${IP_LIMIT}::int
        ON CONFLICT ("key") DO UPDATE
        SET "attempts" = CASE
              WHEN "AuthThrottle"."windowAt" < EXCLUDED."windowAt" THEN 1
              ELSE LEAST("AuthThrottle"."attempts" + 1, ${EMAIL_LIMIT + 1}::int)
            END,
            "windowAt" = GREATEST("AuthThrottle"."windowAt", EXCLUDED."windowAt")
        RETURNING "attempts", "windowAt"
      )
      SELECT
        GREATEST("ipBucket"."windowAt", "emailBucket"."windowAt") AS "windowAt",
        "ipBucket"."attempts" > ${IP_LIMIT}::int OR
          COALESCE("emailBucket"."attempts" > ${EMAIL_LIMIT}::int, false) AS "blocked"
      FROM "ipBucket" LEFT JOIN "emailBucket" ON true
    `;

    await this.cleanExpiredBuckets(result.windowAt);
    if (result.blocked) {
      const end = result.windowAt.getTime() + WINDOW_SECONDS * 1000;
      throw rateLimited(Math.max(1, Math.ceil((end - Date.now()) / 1000)));
    }
  }

  async derivePassword<T>(operation: () => Promise<T>): Promise<T> {
    if (this.passwordOperations === MAX_PASSWORD_OPERATIONS) {
      throw rateLimited(1);
    }
    this.passwordOperations++;
    try {
      return await operation();
    } finally {
      this.passwordOperations--;
    }
  }

  private async cleanExpiredBuckets(windowAt: Date) {
    const now = Date.now();
    if (now - this.lastCleanupAt < CLEANUP_INTERVAL_MS) return;
    this.lastCleanupAt = now;
    try {
      await this.prisma.client.$executeRaw`
        DELETE FROM "AuthThrottle"
        WHERE "key" IN (
          SELECT "key" FROM "AuthThrottle"
          WHERE "windowAt" < (${windowAt}::timestamptz AT TIME ZONE 'UTC')
          ORDER BY "windowAt"
          LIMIT ${CLEANUP_BATCH_SIZE}
          FOR UPDATE SKIP LOCKED
        )
      `;
    } catch {
      this.logger.warn(
        "Unable to clean up expired authentication throttle buckets",
      );
    }
  }
}
