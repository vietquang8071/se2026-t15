import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { after, before, test } from "node:test";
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

const fixture = JSON.parse(
  readFileSync(
    new URL(
      "../../llm-service/tests/fixtures/responses/full_valid_response.json",
      import.meta.url,
    ),
    "utf8",
  ),
);
const emails = ["owner", "outsider"].map(
  (role) => `search-${role}-${randomUUID()}@example.test`,
);
const date = (value) => new Date(`${value}T00:00:00.000Z`);
let owner, outsider;
const accountIds = [];
const empty = { items: [], next_cursor: null };

async function signup(email) {
  const response = await fetch(`${api}/api/auth/register`, {
    method: "POST",
    headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({
      email,
      name: "Search fixture",
      password: "synthetic-search-password",
      pilot_code: pilotCode,
    }),
  });
  assert.equal(response.status, 201, await response.clone().text());
  const { id } = await response.json();
  accountIds.push(id);
  return { id, cookie: response.headers.get("set-cookie").split(";")[0] };
}

before(async () => {
  await db.authThrottle.deleteMany();
  await startApi();
  owner = await signup(emails[0]);
  outsider = await signup(emails[1]);
});

after(async () => {
  await stopApi();
  await db.meeting.deleteMany({ where: { ownerId: { in: accountIds } } });
  await db.user.deleteMany({ where: { id: { in: accountIds } } });
  await db.authThrottle.deleteMany();
  await db.$disconnect();
});

function request(params, user = owner) {
  return fetch(`${api}/api/meetings?${new URLSearchParams(params)}`, {
    headers: user ? { Cookie: user.cookie } : {},
  });
}

async function list(params, user) {
  const response = await request(params, user);
  assert.equal(response.status, 200, await response.clone().text());
  assert.equal(response.headers.get("Cache-Control"), "private, no-store");
  return response.json();
}

function meeting(title, anchorDate = "2028-02-29", user = owner) {
  return db.meeting.create({
    data: { title, anchorDate: date(anchorDate), ownerId: user.id },
  });
}

function revision(
  meetingId,
  audioId,
  revisionNumber,
  segments,
  parentRevisionId,
) {
  return db.transcriptRevision.create({
    data: {
      meetingId,
      revisionNumber,
      parentRevisionId,
      sourceAudioId: audioId,
      language: "vi",
      timeline: "source",
      durationSec: 60,
      speakers: [{ id: "speaker", name: "Minh" }],
      segments: segments.map(([id, text], i) => ({
        id,
        text,
        speaker: "speaker",
        start: i + 0.25,
        end: i + 1,
      })),
    },
  });
}

async function minutes(meetingId, revisionId, modules) {
  const job = await db.processingJob.create({
    data: {
      meetingId,
      status: "completed",
      transcriptRevisionId: revisionId,
    },
  });
  const requested = Object.keys(modules);
  return db.extractionExecution.create({
    data: {
      meetingId,
      processingJobId: job.id,
      transcriptRevisionId: revisionId,
      status: "completed",
      configKey: "search-fixture",
      contractVersion: "1.0",
      requestedModules: requested,
      outputLanguage: "vi",
      completedAt: new Date(),
      response: {
        ...fixture,
        meeting_id: meetingId,
        transcript_revision_id: revisionId,
        requested_modules: requested,
        modules,
      },
    },
  });
}

test("Vietnamese title search is case-insensitive, NFC-consistent and literal", async () => {
  const m = await meeting("ĐẤT   NƯỚC 💚 100%_\\ <b>".normalize("NFD"));
  await meeting(
    "Đất nước nội dung riêng của tài khoản khác",
    "2035-01-01",
    outsider,
  );
  await meeting(
    "Đất nước nội dung của tài khoản không có chủ sở hữu",
    "2034-01-01",
    { id: null },
  );
  for (const q of [
    "  dat \t nuoc  ",
    "đất nước",
    "ĐẤT NƯỚC",
    "Đất Nước".normalize("NFD"),
    "%_\\",
    "<b>",
  ]) {
    const { items, next_cursor } = await list({ q });
    assert.deepEqual(
      items.map((item) => item.id),
      [m.id],
    );
    assert.equal(items[0].match.source, "title");
    assert.equal(items[0].match.snippet, "ĐẤT NƯỚC 💚 100%_\\ <b>");
    assert.equal(items[0].match.source_available, null);
    assert.equal(next_cursor, null);
  }
  assert.deepEqual(await list({ q: "noi dung rieng" }), empty);
  assert.deepEqual(await list({ q: "%' OR 1=1 --" }), empty);
  assert.deepEqual(
    await list({ q: "dat" }, outsider).then(({ items }) =>
      items.map(({ match }) => match.snippet),
    ),
    ["Đất nước nội dung riêng của tài khoản khác"],
  );
  assert.deepEqual(await list({ q: "  " }), await list({}));
  assert.equal(Object.hasOwn((await list({})).items[0], "match"), false);
});

test("search matches the effective transcript and retained minutes while enforcing source expiry", async () => {
  const m = await meeting("Họp Ngân sách");
  const audioId = randomUUID();
  const expiry = new Date("2099-01-01T00:00:00Z");
  await db.meetingAudio.create({
    data: { meetingId: m.id, audioId, expiresAt: expiry, retentionDays: 30 },
  });
  const v1 = await revision(m.id, audioId, 1, [["pinned", "Từ đã thay thế"]]);
  const long = `${"đ".repeat(310)} Đường sắt ${"ơ".repeat(310)}`;
  const v2 = await revision(
    m.id,
    audioId,
    2,
    [
      ["current-first", long],
      ["current-second", "Đường sắt"],
      ["title-duplicate", "Ngân sách"],
    ],
    v1.id,
  );
  const mods = structuredClone(fixture.modules);
  Object.assign(mods.meeting_summary, {
    title: m.title,
    overview: "Tổng quan đại dương",
    source_segment_ids: ["pinned"],
    key_topics: [
      {
        ...mods.meeting_summary.key_topics[0],
        topic: "Chủ điểm",
        brief_discussion: "Mô tả đề tài hiếm",
        source_segment_ids: ["pinned"],
      },
    ],
  });
  Object.assign(mods.action_items[0], {
    task: "Kiểm toán quý",
    source_segment_ids: ["pinned"],
  });
  Object.assign(mods.decision_log[0], {
    decision: "Phê duyệt ngân sách",
    source_segment_ids: ["pinned"],
  });
  Object.assign(mods.open_issues[0], {
    issue_or_question: "Thiếu chữ ký",
    source_segment_ids: ["pinned"],
  });
  mods.follow_up_items = null;
  mods.timeline_events = null;
  const saved = await minutes(m.id, v1.id, mods);
  const transcript = await list({ q: "duong sat" });
  assert.equal(transcript.items.length, 1);
  const match = transcript.items[0].match;
  assert.equal(match.source, "transcript");
  assert.equal(match.transcript_revision_id, v2.id);
  assert.equal(match.segment_id, "current-first");
  assert.equal(match.start_seconds, 0.25);
  assert.equal(match.source_available, true);
  assert.match(match.snippet, /^….*Đường sắt.*…$/u);
  assert.ok([...match.snippet].length <= 240);
  assert.equal((await list({ q: "ngan sach" })).items[0].match.source, "title");
  assert.deepEqual(await list({ q: "tu da thay the" }), empty);
  assert.deepEqual(await list({ q: "duong sat" }, outsider), empty);
  for (const [q, source, item] of [
    ["tong quan dai duong", "summary", null],
    ["mo ta de tai hiem", "summary", null],
    ["kiem toan quy", "action_items", mods.action_items[0].id],
    ["phe duyet", "decision_log", mods.decision_log[0].id],
    ["thieu chu ky", "open_issues", mods.open_issues[0].id],
  ]) {
    const page = await list({ q });
    assert.equal(page.items.length, 1);
    assert.deepEqual(
      { ...page.items[0].match, snippet: undefined },
      {
        source,
        snippet: undefined,
        item_id: item,
        minutes_id: saved.id,
        transcript_revision_id: v1.id,
        segment_id: "pinned",
        start_seconds: 0.25,
        source_available: true,
      },
    );
  }

  // Validate the exact boundary on the same PostgreSQL query used by HTTP.
  const input = { q: "duong sat", limit: 20 };
  assert.equal(
    (await searchMeetingRows(db, owner.id, input, new Date(+expiry - 1)))
      .length,
    1,
  );
  assert.deepEqual(await searchMeetingRows(db, owner.id, input, expiry), []);
  await db.meetingAudio.update({
    where: { meetingId: m.id },
    data: { expiresAt: new Date(0) },
  });
  assert.deepEqual(await list({ q: "duong sat" }), empty);
  assert.equal((await list({ q: "ngan sach" })).items[0].match.source, "title");
  const retained = (await list({ q: "kiem toan quy" })).items[0].match;
  assert.match(retained.snippet, /Kiểm toán quý/);
  assert.doesNotMatch(retained.snippet, /Đường sắt|Từ đã thay thế/);
  assert.equal(retained.transcript_revision_id, v1.id);
  assert.equal(retained.segment_id, null);
  assert.equal(retained.start_seconds, null);
  assert.equal(retained.source_available, false);

  for (const data of [
    { audioId: null, expiresAt: null },
    { audioId: randomUUID(), expiresAt: expiry },
  ]) {
    await db.meetingAudio.update({ where: { meetingId: m.id }, data });
    assert.deepEqual(await list({ q: "duong sat" }), empty);
    assert.equal(
      (await list({ q: "kiem toan quy" })).items[0].match.source_available,
      false,
    );
  }
  await db.meetingAudio.delete({ where: { meetingId: m.id } });
  assert.deepEqual(await list({ q: "duong sat" }), empty);
  assert.equal(
    (await list({ q: "kiem toan quy" })).items[0].match.source_available,
    false,
  );
});

test("empty and null modules do not match, and invalid filters use App errors", async () => {
  const m = await meeting("Biên bản rỗng");
  const rev = await revision(m.id, randomUUID(), 1, [
    ["s1", "Văn bản riêng biệt"],
  ]);
  await minutes(m.id, rev.id, {
    meeting_summary: null,
    action_items: [],
    decision_log: null,
    open_issues: [],
  });
  assert.deepEqual(await list({ q: "van ban rieng biet" }), empty);
  assert.deepEqual(await list({ q: "null" }), empty);
  await expectError(
    await request({ q: "bien ban" }, null),
    401,
    "AUTH_REQUIRED",
  );
  for (const [params, field] of [
    [{ from: "2027-02-29" }, "from"],
    [{ to: "tomorrow" }, "to"],
    [{ from: "2028-03-01", to: "2028-02-29" }, "to"],
    [{ q: "x".repeat(201) }, "q"],
    [{ q: "x\u0000" }, "q"],
    [{ cursor: "bad!", q: "bien ban" }, "cursor"],
  ]) {
    const errors = await expectError(
      await request(params),
      400,
      "VALIDATION_ERROR",
    );
    assert.deepEqual(
      errors.map((error) => error.field),
      [field],
    );
  }
});

test("inclusive date filters and scoped keyset cursors page tied dates without duplicates", async () => {
  const sameDay = "2030-06-15";
  const earlier = "2030-06-14";
  await db.meeting.createMany({
    data: [
      ...Array.from({ length: 23 }, () => ({
        title: "Hồ sơ lịch",
        anchorDate: date(sameDay),
        ownerId: owner.id,
      })),
      { title: "Hồ sơ lịch", anchorDate: date(earlier), ownerId: owner.id },
      {
        title: "Hồ sơ lịch",
        anchorDate: date("2030-06-16"),
        ownerId: owner.id,
      },
      {
        title: "Hồ sơ lịch bí mật",
        anchorDate: date(sameDay),
        ownerId: outsider.id,
      },
      {
        title: "Không liên quan",
        anchorDate: date(sameDay),
        ownerId: owner.id,
      },
    ],
  });
  await db.meeting.createMany({
    data: Array.from({ length: 20 }, () => ({
      title: "Trang đầy đúng mức",
      anchorDate: date(sameDay),
      ownerId: owner.id,
    })),
  });
  const exactPage = await list({
    q: "trang day dung muc",
    from: sameDay,
    to: sameDay,
  });
  assert.equal(exactPage.items.length, 20);
  assert.equal(exactPage.next_cursor, null);
  const filters = { q: "ho so lich", from: earlier, to: sameDay };
  const expected = await db.meeting.findMany({
    where: {
      ownerId: owner.id,
      title: "Hồ sơ lịch",
      anchorDate: { gte: date(earlier), lte: date(sameDay) },
    },
    orderBy: [{ anchorDate: "desc" }, { id: "desc" }],
    select: { id: true },
  });
  const first = await list(filters);
  assert.equal(first.items.length, 20);
  assert.ok(first.next_cursor);
  const next = await list({ ...filters, cursor: first.next_cursor });
  const ids = [...first.items, ...next.items].map(({ id }) => id);
  assert.deepEqual(
    ids,
    expected.map(({ id }) => id),
  );
  assert.equal(new Set(ids).size, 24);
  assert.equal(next.next_cursor, null);
  assert.equal((await list({ q: filters.q, to: earlier })).items.length, 1);
  assert.equal(
    (await list({ q: filters.q, from: "2030-06-16" })).items.length,
    1,
  );
  assert.ok(
    (await list({ from: sameDay, to: sameDay })).items.every(
      ({ anchor_date }) => anchor_date === sameDay,
    ),
  );
  for (const params of [
    { ...filters, q: "khac" },
    { ...filters, to: "2030-06-16" },
    {},
  ]) {
    await expectError(
      await request({ ...params, cursor: first.next_cursor }),
      400,
      "VALIDATION_ERROR",
    );
  }
  const foreign = await list(
    { ...filters, cursor: first.next_cursor },
    outsider,
  );
  assert.ok(
    foreign.items.every(({ match }) => match.snippet === "Hồ sơ lịch bí mật"),
  );
  assert.deepEqual(
    (await list(filters, outsider)).items.map(({ match }) => match.snippet),
    ["Hồ sơ lịch bí mật"],
  );
});

test("manual artifacts persist, appear in search and export, and disappear on delete", async () => {
  const m = await meeting("CRUD");
  const rev = await revision(m.id, randomUUID(), 1, [["SEG-0001", "source"]]);
  const record = await minutes(m.id, rev.id, {
    meeting_summary: { ...fixture.modules.meeting_summary, key_topics: [] },
    action_items: [],
    decision_log: [],
    open_issues: [],
  });
  const endpoint = `${api}/api/meetings/${m.id}/minutes`;
  const headers = {
    Origin: origin,
    Cookie: owner.cookie,
    "Content-Type": "application/json",
  };
  const patch = (version, body) =>
    fetch(endpoint, {
      method: "PATCH",
      headers,
      body: JSON.stringify({
        base_minutes_id: record.id,
        base_version: version,
        ...body,
      }),
    });
  const ids = Array.from({ length: 4 }, () => `M-${randomUUID()}`);
  const words = ["topicneedle", "taskneedle", "decisionneedle", "issueneedle"];
  const additions = {
    meeting_summary: {
      key_topics: [
        {
          op: "create",
          id: ids[0],
          topic: words[0],
          brief_discussion: "details",
        },
      ],
    },
    action_items: [
      { op: "create", id: ids[1], task: words[1], due_date: "2028-02-29" },
    ],
    decision_log: [{ op: "create", id: ids[2], decision: words[2] }],
    open_issues: [{ op: "create", id: ids[3], issue_or_question: words[3] }],
  };
  const created = await patch(0, additions);
  assert.equal(created.status, 200, await created.clone().text());
  assert.equal((await patch(0, additions)).status, 409);
  const { modules } = await (await fetch(endpoint, { headers })).json();
  assert.equal(modules.action_items[0].due_date_source, "manual");
  const rows = [
    modules.meeting_summary.key_topics,
    modules.action_items,
    modules.decision_log,
    modules.open_issues,
  ];
  const markdown = () =>
    fetch(endpoint + "/export", { headers }).then((r) => r.text());
  const exported = await markdown();
  assert.match(exported, /Người dùng thêm/);
  for (const [i, [row]] of rows.entries()) {
    assert.equal(row.id, ids[i]);
    assert.equal(row.origin, "manual");
    assert.deepEqual(row.source_segment_ids, []);
    assert.equal(row.source_timestamp, undefined);
    assert.ok(exported.includes(words[i]));
    const { items } = await list({ q: words[i] });
    assert.equal(items[0].id, m.id);
    assert.equal(items[0].match.segment_id, null);
    assert.equal(items[0].match.item_id, i ? ids[i] : null);
  }
  const removed = await patch(1, {
    meeting_summary: { key_topics: [{ op: "delete", index: 0 }] },
    action_items: [{ op: "delete", id: ids[1] }],
    decision_log: [{ op: "delete", id: ids[2] }],
    open_issues: [{ op: "delete", id: ids[3] }],
  });
  assert.equal(removed.status, 200);
  const after = await markdown();
  for (const q of words) {
    assert.deepEqual(await list({ q }), empty);
    assert.ok(!after.includes(q));
  }
});
