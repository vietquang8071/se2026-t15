import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createPrismaClient } from "@meeting-minutes/database";

const databaseUrl = process.env.APP_E2E_DATABASE_URL;
assert.match(
  new URL(databaseUrl ?? "postgresql://localhost/missing").pathname,
  /_test$/,
  "APP_E2E_DATABASE_URL must target an isolated *_test database.",
);

const browserEmail =
  /^browser-[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}@example\.test$/;
const [operation, email] = process.argv.slice(2);
const db = createPrismaClient(databaseUrl);
try {
  if (operation === "expire") {
    assert.match(email, browserEmail);
    const updated = await db.session.updateMany({
      where: { user: { email }, revokedAt: null },
      data: { expiresAt: new Date(0) },
    });
    assert.ok(updated.count > 0);
  } else if (operation === "reset") {
    await db.$transaction(async (tx) => {
      const candidates = await tx.user.findMany({
        where: { email: { startsWith: "browser-", endsWith: "@example.test" } },
        select: { id: true, email: true },
      });
      const accounts = candidates.filter((account) =>
        browserEmail.test(account.email),
      );
      const ids = accounts.map((account) => account.id);
      await tx.meeting.deleteMany({ where: { ownerId: { in: ids } } });
      await tx.user.deleteMany({ where: { id: { in: ids } } });

      // The isolated browser fixture runs the rewrite over IPv4 loopback.
      const identifiers = [
        "ip:127.0.0.1",
        "ip:::ffff:127.0.0.1",
        ...accounts.map((account) => `email:${account.email}`),
      ];
      const keys = identifiers.map((value) =>
        createHash("sha256").update(value).digest("hex"),
      );
      await tx.authThrottle.deleteMany({ where: { key: { in: keys } } });
    });
  } else {
    throw new Error("Specify the browser fixture operation.");
  }
} finally {
  await db.$disconnect();
}
