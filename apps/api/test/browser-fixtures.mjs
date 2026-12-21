import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { validateExtractionResponse } from "../dist/extraction/llm-response.js";
import { createPrismaClient } from "@meeting-minutes/database";

const databaseUrl = process.env.APP_E2E_DATABASE_URL;
assert.match(
  new URL(databaseUrl ?? "postgresql://localhost/missing").pathname,
  /_test$/,
  "APP_E2E_DATABASE_URL must target an isolated *_test database.",
);

const browserEmail =
  /^browser-[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}@example\.test$/;
const loopbackIdentifiers = ["ip:127.0.0.1", "ip:::ffff:127.0.0.1"];

function throttleKeys(identifiers) {
  return identifiers.map((value) =>
    createHash("sha256").update(value).digest("hex"),
  );
}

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
  } else if (
    [
      "expire-source",
      "delete-meeting",
      "purge-source",
      "confirmed-source-loss",
      "four-module",
      "search-modules",
      "remove-search-item",
    ].includes(operation)
  ) {
    const meeting = await db.meeting.findFirstOrThrow({
      where: { id: email, owner: { email: { startsWith: "browser-" } } },
    });
    if (operation === "delete-meeting") {
      await db.meeting.delete({ where: { id: meeting.id } });
    } else if (operation === "expire-source") {
      await db.meetingAudio.update({
        where: { meetingId: meeting.id },
        data: { expiresAt: new Date(0) },
      });
    } else if (operation === "confirmed-source-loss") {
      const { audioId } = await db.meetingAudio.findUniqueOrThrow({
        where: { meetingId: meeting.id },
      });
      const { origin } = JSON.parse(
        readFileSync(process.env.APP_E2E_FIXTURES, "utf8"),
      );
      const params = new URLSearchParams({ asset: audioId, status: "deleted" });
      const response = await fetch(`${origin}/control?${params}`, {
        method: "POST",
      });
      assert.equal(response.status, 200);
    } else if (operation === "purge-source") {
      await db.$transaction(async (tx) => {
        await tx.meetingAudio.update({
          where: { meetingId: meeting.id },
          data: { expiresAt: new Date(0), retentionPurgedAt: new Date() },
        });
        await tx.processingJob.updateMany({
          where: { meetingId: meeting.id },
          data: { transcriptRevisionId: null },
        });
        await tx.transcriptRevision.deleteMany({
          where: { meetingId: meeting.id },
        });
      });
    } else {
      const execution = await db.extractionExecution.findFirstOrThrow({
        where: { meetingId: meeting.id, status: "completed" },
      });
      const result = execution.response;
      const request = JSON.parse(
        readFileSync(
          new URL(
            "../../llm-service/tests/fixtures/requests/summary_actions_request.json",
            import.meta.url,
          ),
        ),
      );
      const summary = result.modules.meeting_summary;
      Object.assign(request.meeting, {
        id: meeting.id,
        title: summary.title,
        anchor_date: summary.date,
        participants: summary.participants.map((display_name) => ({
          display_name,
        })),
      });
      request.request_id = result.request_id;
      request.transcript.revision_id = execution.transcriptRevisionId;
      if (operation !== "remove-search-item") {
        result.requested_modules.push("decision_log", "open_issues");
      }
      request.extraction.requested_modules = result.requested_modules;
      result.modules.decision_log = [
        {
          id: "DEC-001",
          decision: "Tiếp tục rà soát tiến độ",
          rationale: null,
          alternatives_considered: null,
          source_timestamp: "00:00:18.300",
          source_segment_ids: ["seg-a2"],
          needs_review: false,
          review_reasons: [],
        },
      ];
      result.modules.open_issues =
        operation === "search-modules"
          ? [
              {
                id: "ISS-001",
                issue_or_question: "Ai kiểm chứng ngân sách?",
                raised_by: null,
                status: "Unresolved",
                blocker_severity: null,
                source_timestamp: "00:00:18.300",
                source_segment_ids: ["seg-a2"],
                needs_review: false,
                review_reasons: [],
              },
            ]
          : [];
      validateExtractionResponse(request, result);
      await db.extractionExecution.update({
        where: { id: execution.id },
        data: { response: result, requestedModules: result.requested_modules },
      });
    }
  } else if (operation === "reset-loopback-throttle") {
    // Keep independent browser spec files within the fixture's shared IP quota.
    await db.authThrottle.deleteMany({
      where: { key: { in: throttleKeys(loopbackIdentifiers) } },
    });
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
        ...loopbackIdentifiers,
        ...accounts.map((account) => `email:${account.email}`),
      ];
      await tx.authThrottle.deleteMany({
        where: { key: { in: throttleKeys(identifiers) } },
      });
    });
  } else {
    throw new Error("Specify the browser fixture operation.");
  }
} finally {
  await db.$disconnect();
}
