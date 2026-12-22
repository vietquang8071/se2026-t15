import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { after, before, test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { requireActiveSource } from "../dist/audio/source-retention.js";
import { RetentionCleanupService } from "../dist/audio/retention-cleanup.service.js";
import { searchMeetingRows } from "../dist/meetings/meeting-search.js";
import {
  api,
  db,
  expectError,
  origin,
  pilotCode,
  startApi,
  stopApi,
} from "./http-fixture.mjs";

const past = new Date(0);
const future = new Date("2099-01-01T00:00:00Z");
const fixture = JSON.parse(
  readFileSync(
    new URL(
      "../../audio/test/fixtures/contract-v2/transcript-v2-standard.json",
      import.meta.url,
    ),
  ),
);
const responses = new Map();
const accounts = [];
const upstream = createServer(async (req, res) => {
  const parts = req.url.split("/");
  const respond = responses.get(parts[3] === "jobs" ? parts[4] : parts[3]);
  if (respond) await respond(req, res);
  else res.writeHead(503).end();
});
const cleanup = new RetentionCleanupService({ client: db });
let owner, other, env;

async function register() {
  const response = await fetch(`${api}/api/auth/register`, {
    method: "POST",
    headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({
      email: `retention-${randomUUID()}@example.test`,
      name: "Retention fixture",
      password: "synthetic-retention-password",
      pilot_code: pilotCode,
    }),
  });
  assert.equal(response.status, 201, await response.clone().text());
  const { id } = await response.json();
  accounts.push(id);
  return { id, cookie: response.headers.get("set-cookie").split(";")[0] };
}

before(async () => {
  upstream.listen(0, "127.0.0.1");
  await once(upstream, "listening");
  env = {
    APP_AUDIO_ORIGIN: `http://127.0.0.1:${upstream.address().port}`,
    APP_AUDIO_API_KEY: "synthetic-retention-key",
    SESSION_TTL_SECONDS: "600",
  };
  await db.authThrottle.deleteMany();
  await startApi(env);
  owner = await register();
  other = await register();
});

after(async () => {
  await stopApi();
  upstream.closeAllConnections();
  await new Promise((resolve) => upstream.close(resolve));
  await db.meeting.deleteMany({ where: { ownerId: { in: accounts } } });
  await db.user.deleteMany({ where: { id: { in: accounts } } });
  await db.authThrottle.deleteMany();
  await db.$disconnect();
});

function request(id, route, { account = owner, data, range } = {}) {
  return fetch(`${api}/api/meetings/${id}${route}`, {
    method: data === undefined ? "GET" : "POST",
    headers: {
      Cookie: account.cookie,
      Origin: origin,
      ...(range && { Range: range }),
      ...(data !== undefined && { "Content-Type": "application/json" }),
    },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
}

async function seed({
  account = owner,
  retentionDays = 30,
  attachments = "active",
  revisionCount = 2,
} = {}) {
  const audioId = randomUUID();
  const active = attachments === "active";
  const meeting = await db.meeting.create({
    data: {
      ownerId: account.id,
      title: `Meeting ${audioId}`,
      anchorDate: new Date("2028-01-01"),
      ...(attachments !== "missing" && {
        audio: {
          create: {
            audioId: active ? audioId : null,
            retentionDays,
            expiresAt: active ? future : null,
          },
        },
      }),
    },
  });
  const revisions = [];
  for (let i = 1; i <= revisionCount; i++) {
    revisions.push(
      await db.transcriptRevision.create({
        data: {
          meetingId: meeting.id,
          sourceAudioId: audioId,
          revisionNumber: i,
          parentRevisionId: revisions.at(-1)?.id,
          language: "vi",
          timeline: "source",
          durationSec: 10,
          speakers: [{ id: "speaker", name: "Minh" }],
          segments: [
            {
              id: "seg-1",
              speaker: "speaker",
              start: 0,
              end: 1,
              text: `Bản ghi ${audioId}`,
            },
          ],
        },
      }),
    );
  }
  return { meetingId: meeting.id, audioId, revisions };
}

const attachment = (meetingId) =>
  db.meetingAudio.findUniqueOrThrow({ where: { meetingId } });
const expire = (meetingId) =>
  db.meetingAudio.update({ where: { meetingId }, data: { expiresAt: past } });
const revisions = (meetingId) =>
  db.transcriptRevision.count({ where: { meetingId } });
const search = async (q) => {
  const response = await fetch(
    `${api}/api/meetings?${new URLSearchParams({ q })}`,
    { headers: { Cookie: owner.cookie } },
  );
  assert.equal(response.status, 200);
  return (await response.json()).items;
};
const send = (res, status, data) =>
  res
    .writeHead(status, { "Content-Type": "application/json" })
    .end(JSON.stringify(data));

test("expiry removes both revisions and FK while retaining minutes, metadata and provenance", async () => {
  const expired = await seed();
  const { meetingId, audioId } = expired;
  const live = await seed({ retentionDays: 60, account: other });
  const reserved = await seed({ attachments: "reserved" });
  const missing = await seed({ attachments: "missing" });
  const pinned = expired.revisions[0].id;
  const job = await db.processingJob.create({
    data: {
      meetingId,
      status: "completed",
      pending: null,
      audioCompleted: true,
      progress: 100,
      transcriptRevisionId: pinned,
    },
  });
  const retained = await db.extractionExecution.create({
    data: {
      meetingId,
      processingJobId: job.id,
      transcriptRevisionId: pinned,
      configKey: "retention-test",
      contractVersion: "1.0",
      requestedModules: ["action_items"],
      outputLanguage: "vi",
      status: "completed",
      completedAt: new Date(),
      response: {
        transcript_revision_id: pinned,
        modules: {
          action_items: [
            {
              id: "ACT-001",
              task: `Biên bản ${audioId}`,
              source_segment_ids: ["seg-1"],
              source_timestamp: "00:00:00.000",
            },
          ],
        },
      },
    },
  });
  const before = await (await request(meetingId, "/minutes")).json();
  const sourceQuery = { q: `ban ghi ${audioId}`, limit: 20 };
  const source = await attachment(meetingId);
  assert.equal(
    requireActiveSource(source, audioId, new Date(+future - 1)).audioId,
    audioId,
  );
  assert.throws(() => requireActiveSource(source, audioId, future), {
    status: 410,
  });
  assert.equal(
    (await searchMeetingRows(db, owner.id, sourceQuery, new Date(+future - 1)))
      .length,
    1,
  );
  assert.deepEqual(
    await searchMeetingRows(db, owner.id, sourceQuery, future),
    [],
  );
  await expire(meetingId);
  for (const route of [
    "/media",
    "/transcript",
    `/transcript?revision_id=${pinned}`,
    "/transcript/revisions",
    "/processing",
  ]) {
    await expectError(
      await request(meetingId, route, { range: "bytes=0-1" }),
      410,
      "AUDIO_EXPIRED",
    );
  }
  await expectError(
    await request(meetingId, "/transcript/revisions", {
      data: {
        base_revision_id: pinned,
        segment_edits: [{ segment_id: "seg-1", text: "Edit" }],
      },
    }),
    410,
    "AUDIO_EXPIRED",
  );
  await expectError(
    await request(meetingId, "/processing/retry", { data: {} }),
    410,
    "AUDIO_EXPIRED",
  );
  await expectError(
    await request(meetingId, "/transcript", { account: other }),
    404,
    "MEETING_NOT_FOUND",
  );
  assert.equal(await revisions(meetingId), 2);
  assert.deepEqual(await search(sourceQuery.q), []);

  const batches = await Promise.all([cleanup.runOnce(), cleanup.runOnce()]);
  assert.equal(
    batches.reduce((sum, result) => sum + result.revisions, 0),
    2,
  );
  assert.deepEqual(await cleanup.runOnce(), { attachments: 0, revisions: 0 });
  assert.equal(await revisions(meetingId), 0);
  assert.equal(await revisions(live.meetingId), 2);
  for (const { meetingId: id } of [reserved, missing]) {
    assert.equal(await revisions(id), 2);
    await expectError(await request(id, "/transcript"), 404, "AUDIO_NOT_FOUND");
  }

  const history = await db.processingJob.findUniqueOrThrow({
    where: { id: job.id },
  });
  assert.equal(history.transcriptRevisionId, null);
  assert.equal(history.status, "completed");
  assert.equal(history.progress, 100);
  assert.deepEqual(
    await db.extractionExecution.findUnique({ where: { id: retained.id } }),
    retained,
  );
  assert.deepEqual(await (await request(meetingId, "/minutes")).json(), before);
  assert.equal((await request(meetingId, "")).status, 200);
  assert.equal(
    (await (await request(meetingId, "/audio")).json()).status,
    "expired",
  );
  assert.equal((await attachment(meetingId)).expiresAt.getTime(), 0);
  assert.deepEqual(await search(sourceQuery.q), []);
  assert.equal((await search(`Meeting ${audioId}`))[0].match.source, "title");
  const evidence = (await search(`bien ban ${audioId}`))[0].match;
  assert.equal(evidence.transcript_revision_id, pinned);
  assert.equal(evidence.segment_id, null);
  assert.equal(evidence.start_seconds, null);
  assert.equal(evidence.source_available, false);

  // A clock correction or manual deadline update cannot make a purged source runnable.
  await db.meetingAudio.update({
    where: { meetingId },
    data: { expiresAt: future },
  });
  await expectError(
    await request(meetingId, "/transcript"),
    410,
    "AUDIO_EXPIRED",
  );
  assert.equal(
    (await (await request(meetingId, "/audio")).json()).status,
    "expired",
  );
  assert.deepEqual(await search(sourceQuery.q), []);
  assert.equal(
    (await search(`bien ban ${audioId}`))[0].match.source_available,
    false,
  );
  assert.equal(await revisions(meetingId), 0);
});

test("cleanup can win against a base import still waiting for Audio", async () => {
  const { meetingId, audioId } = await seed({ revisionCount: 0 });
  const entered = Promise.withResolvers();
  const release = Promise.withResolvers();
  responses.set(audioId, async (_req, res) => {
    entered.resolve();
    await release.promise;
    send(res, 200, { ...fixture, audio_id: audioId });
  });
  const pending = request(meetingId, "/transcript");
  try {
    await entered.promise;
    await expire(meetingId);
    await cleanup.runOnce();
    assert.ok((await attachment(meetingId)).retentionPurgedAt);
  } finally {
    release.resolve();
  }
  await expectError(await pending, 410, "AUDIO_EXPIRED");
  assert.equal(await revisions(meetingId), 0);
});

test("revision edit waiting on the attachment lock cannot write after expiry", async () => {
  const { meetingId, revisions: rows } = await seed();
  const locked = Promise.withResolvers();
  const release = Promise.withResolvers();
  const mutation = db.$transaction(
    async (tx) => {
      await tx.$queryRaw`SELECT "meetingId" FROM "MeetingAudio" WHERE "meetingId" = ${meetingId} FOR UPDATE`;
      locked.resolve();
      await release.promise;
      await tx.meetingAudio.update({
        where: { meetingId },
        data: { expiresAt: past },
      });
    },
    { timeout: 10000 },
  );
  await locked.promise;
  const edit = request(meetingId, "/transcript/revisions", {
    data: {
      base_revision_id: rows.at(-1).id,
      segment_edits: [{ segment_id: "seg-1", text: "Late edit" }],
    },
  });
  try {
    let waiting = false;
    for (let i = 0; i < 100; i++) {
      const [status] = await db.$queryRaw`
        SELECT EXISTS (SELECT 1 FROM pg_stat_activity
        WHERE pid <> pg_backend_pid() AND datname = current_database()
          AND wait_event_type = 'Lock' AND query LIKE '%MeetingAudio%FOR UPDATE%') AS waiting`;
      if (status.waiting) {
        waiting = true;
        break;
      }
      await delay(15);
    }
    assert.ok(waiting, "edit waits on the held attachment lock");
  } finally {
    release.resolve();
    await mutation;
  }
  await Promise.all([
    expectError(await edit, 410, "AUDIO_EXPIRED"),
    cleanup.runOnce(),
  ]);
  assert.equal(await revisions(meetingId), 0);
});

test("asset-scoped loss is durable, but a missing file or outage does not purge", async () => {
  const { meetingId, audioId } = await seed();
  responses.set(audioId, (_req, res) =>
    send(res, 404, { error: { code: "MEDIA_NOT_FOUND" } }),
  );
  await expectError(await request(meetingId, "/media"), 404, "AUDIO_NOT_FOUND");
  responses.set(audioId, (_req, res) => send(res, 503, {}));
  await expectError(
    await request(meetingId, "/media"),
    503,
    "SERVICE_UNAVAILABLE",
  );
  responses.set(audioId, (req) => req.socket.destroy());
  await expectError(
    await request(meetingId, "/media"),
    503,
    "SERVICE_UNAVAILABLE",
  );
  responses.set(audioId, (_req, res) => send(res, 401, {}));
  await expectError(
    await request(meetingId, "/media"),
    503,
    "SERVICE_UNAVAILABLE",
  );
  await cleanup.runOnce();
  assert.equal((await attachment(meetingId)).sourceUnavailableAt, null);
  assert.equal(await revisions(meetingId), 2);
  assert.equal((await search(`ban ghi ${audioId}`)).length, 1);
  responses.set(audioId, (_req, res) =>
    send(res, 404, { error: { code: "AUDIO_NOT_FOUND" } }),
  );
  await expectError(await request(meetingId, "/media"), 404, "AUDIO_NOT_FOUND");
  await expectError(
    await request(meetingId, "/transcript"),
    410,
    "AUDIO_EXPIRED",
  );
  assert.equal(
    (await (await request(meetingId, "/audio")).json()).expires_in_ms,
    0,
  );
  assert.deepEqual(await search(`ban ghi ${audioId}`), []);
  await cleanup.runOnce();
  assert.equal(await revisions(meetingId), 0);
  assert.deepEqual((await attachment(meetingId)).expiresAt, future);

  // An affirmative 410 from the transcript handoff also makes the source terminal.
  const lost = await seed({ revisionCount: 0 });
  await db.processingJob.create({
    data: {
      meetingId: lost.meetingId,
      status: "running",
      pending: null,
      audioCompleted: true,
    },
  });
  responses.set(lost.audioId, (_req, res) =>
    send(res, 410, { error: { code: "AUDIO_EXPIRED" } }),
  );
  await expectError(
    await request(lost.meetingId, "/processing"),
    410,
    "AUDIO_EXPIRED",
  );
  assert.ok((await attachment(lost.meetingId)).sourceUnavailableAt);
  await cleanup.runOnce();
  const job = await db.processingJob.findUniqueOrThrow({
    where: { meetingId: lost.meetingId },
  });
  assert.equal(job.status, "failed");
  assert.equal(job.errorCode, "EXTRACTION_SOURCE_EXPIRED");

  // Early Audio deletion cascades AudioJob, so /jobs/:jobId returns 404 JOB_NOT_FOUND
  // (mapped to 502 AUDIO_JOB_NOT_FOUND) and metadata confirms 404 AUDIO_NOT_FOUND.
  const cascaded = await seed();
  const upstreamJobId = randomUUID();
  await db.processingJob.create({
    data: {
      meetingId: cascaded.meetingId,
      upstreamId: upstreamJobId,
      status: "running",
      pending: null,
    },
  });
  responses.set(upstreamJobId, (_req, res) =>
    send(res, 404, { error: { code: "JOB_NOT_FOUND" } }),
  );
  responses.set(cascaded.audioId, (_req, res) =>
    send(res, 404, { error: { code: "AUDIO_NOT_FOUND" } }),
  );
  await expectError(
    await request(cascaded.meetingId, "/processing"),
    502,
    "AUDIO_JOB_NOT_FOUND",
  );
  assert.ok((await attachment(cascaded.meetingId)).sourceUnavailableAt);
  await expectError(
    await request(cascaded.meetingId, "/transcript"),
    410,
    "AUDIO_EXPIRED",
  );
  await cleanup.runOnce();
  assert.equal(await revisions(cascaded.meetingId), 0);
});

test("failed cleanup rolls back, then startup recovers without a browser request", async () => {
  const { meetingId, revisions: rows } = await seed();
  await db.processingJob.create({
    data: { meetingId, transcriptRevisionId: rows[0].id },
  });
  // Fail the actual PostgreSQL delete to verify rollback, including FK changes.
  await db.$executeRaw`CREATE FUNCTION reject_test_retention_delete() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic retention failure'; END $$`;
  try {
    await db.$executeRaw`CREATE TRIGGER reject_test_retention_delete BEFORE DELETE ON "TranscriptRevision" FOR EACH ROW EXECUTE FUNCTION reject_test_retention_delete()`;
    await expire(meetingId);
    assert.deepEqual(await cleanup.runOnce(), { attachments: 0, revisions: 0 });
    assert.ok((await attachment(meetingId)).retentionLastFailedAt);
    assert.equal(await revisions(meetingId), 2);
    assert.equal((await attachment(meetingId)).retentionPurgedAt, null);
    assert.equal(
      (await db.processingJob.findUniqueOrThrow({ where: { meetingId } }))
        .transcriptRevisionId,
      rows[0].id,
    );
  } finally {
    await db.$executeRaw`DROP FUNCTION reject_test_retention_delete() CASCADE`;
  }
  await stopApi();
  await startApi(env);
  for (
    let i = 0;
    i < 100 && !(await attachment(meetingId)).retentionPurgedAt;
    i++
  )
    await delay(20);
  assert.ok((await attachment(meetingId)).retentionPurgedAt);
  assert.equal(await revisions(meetingId), 0);
});

test("one persistent delete failure cannot block a backlog, and retry preserves provenance", async () => {
  const poison = await seed();
  const job = await db.processingJob.create({
    data: {
      meetingId: poison.meetingId,
      status: "completed",
      pending: null,
      transcriptRevisionId: poison.revisions[0].id,
    },
  });
  const execution = await db.extractionExecution.create({
    data: {
      meetingId: poison.meetingId,
      processingJobId: job.id,
      transcriptRevisionId: poison.revisions[0].id,
      configKey: "isolation-test",
      contractVersion: "1.0",
      requestedModules: [],
      outputLanguage: "vi",
      status: "completed",
      completedAt: new Date(),
      response: { transcript_revision_id: poison.revisions[0].id },
    },
  });
  const before = await (await request(poison.meetingId, "/minutes")).json();
  await db.meeting.update({
    where: { id: poison.meetingId },
    data: { title: "Isolation fault target" },
  });
  const backlog = await Promise.all(
    Array.from({ length: 41 }, (_, i) =>
      seed({ account: i % 2 ? owner : other, revisionCount: 1 }),
    ),
  );
  await expire(poison.meetingId);
  await db.meetingAudio.updateMany({
    where: { meetingId: { in: backlog.map(({ meetingId }) => meetingId) } },
    data: { expiresAt: new Date(1000) },
  });
  await db.$executeRaw`CREATE FUNCTION reject_isolation_delete() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
    IF EXISTS (SELECT 1 FROM "Meeting" WHERE id = OLD."meetingId" AND title = 'Isolation fault target') THEN RAISE EXCEPTION 'isolated fixture failure'; END IF;
    RETURN OLD;
  END $$`;
  try {
    await db.$executeRaw`CREATE TRIGGER reject_isolation_delete BEFORE DELETE ON "TranscriptRevision" FOR EACH ROW EXECUTE FUNCTION reject_isolation_delete()`;

    assert.deepEqual(await cleanup.runOnce(), {
      attachments: 19,
      revisions: 19,
    });
    assert.equal((await attachment(poison.meetingId)).retentionPurgedAt, null);
    assert.ok((await attachment(poison.meetingId)).retentionLastFailedAt);
    assert.equal(await revisions(poison.meetingId), 2);
    assert.deepEqual(
      await db.processingJob.findUnique({ where: { id: job.id } }),
      job,
    );
    await expectError(
      await request(poison.meetingId, "/transcript"),
      410,
      "AUDIO_EXPIRED",
    );
    assert.deepEqual(await search(`ban ghi ${poison.audioId}`), []);

    const failureTime = (await attachment(poison.meetingId))
      .retentionLastFailedAt;
    assert.deepEqual(await cleanup.runOnce(), {
      attachments: 20,
      revisions: 20,
    });
    assert.deepEqual(
      (await attachment(poison.meetingId)).retentionLastFailedAt,
      failureTime,
    );

    const concurrent = await Promise.all([
      cleanup.runOnce(),
      cleanup.runOnce(),
    ]);
    assert.equal(
      concurrent.reduce((sum, result) => sum + result.attachments, 0),
      2,
    );
    assert.equal(
      concurrent.reduce((sum, result) => sum + result.revisions, 0),
      2,
    );
    for (const item of backlog) {
      assert.ok((await attachment(item.meetingId)).retentionPurgedAt);
      assert.equal(await revisions(item.meetingId), 0);
    }
    assert.equal(await revisions(poison.meetingId), 2);
    assert.deepEqual(
      await (await request(poison.meetingId, "/minutes")).json(),
      before,
    );
  } finally {
    await db.$executeRaw`DROP FUNCTION reject_isolation_delete() CASCADE`;
  }
  assert.deepEqual(await cleanup.runOnce(), { attachments: 1, revisions: 2 });
  assert.equal(await revisions(poison.meetingId), 0);
  assert.equal(
    (await attachment(poison.meetingId)).retentionLastFailedAt,
    null,
  );
  assert.equal(
    (await db.processingJob.findUniqueOrThrow({ where: { id: job.id } }))
      .transcriptRevisionId,
    null,
  );
  assert.deepEqual(
    await db.extractionExecution.findUnique({ where: { id: execution.id } }),
    execution,
  );
  assert.deepEqual(
    await (await request(poison.meetingId, "/minutes")).json(),
    before,
  );
});

test("cleanup revalidates a discovered candidate before deleting under the lock", async () => {
  const { meetingId } = await seed();
  await expire(meetingId);
  const selected = Promise.withResolvers();
  const release = Promise.withResolvers();
  const stale = new RetentionCleanupService({
    client: {
      async $queryRaw(...args) {
        const batch = await db.$queryRaw(...args);
        selected.resolve(batch);
        await release.promise;
        return batch;
      },
      $transaction: db.$transaction.bind(db),
    },
  });
  const running = stale.runOnce();
  try {
    assert.ok(
      (await selected.promise).some((row) => row.meetingId === meetingId),
    );
    await db.meetingAudio.update({
      where: { meetingId },
      data: { expiresAt: future },
    });
  } finally {
    release.resolve();
  }
  assert.deepEqual(await running, { attachments: 0, revisions: 0 });
  assert.equal(await revisions(meetingId), 2);
  assert.equal((await attachment(meetingId)).retentionPurgedAt, null);
});

test("expiry terminates a job awaiting review and releases its pinned revision", async () => {
  const { meetingId, revisions: rows } = await seed();
  const job = await db.processingJob.create({
    data: {
      meetingId,
      status: "awaiting_review",
      audioCompleted: true,
      pauseBeforeExtraction: true,
      progress: 60,
      pending: null,
      transcriptRevisionId: rows[0].id,
    },
  });
  await expire(meetingId);
  await cleanup.runOnce();
  const expired = await db.processingJob.findUniqueOrThrow({
    where: { id: job.id },
  });
  assert.equal(expired.status, "failed");
  assert.equal(expired.errorCode, "EXTRACTION_SOURCE_EXPIRED");
  assert.equal(expired.transcriptRevisionId, null);
  assert.equal(expired.version, job.version + 1);
  assert.equal(await revisions(meetingId), 0);
});
