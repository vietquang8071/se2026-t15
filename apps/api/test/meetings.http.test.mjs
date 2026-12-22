import assert from "node:assert/strict";
import { after, before, beforeEach, test } from "node:test";
import {
  api,
  db,
  expectError,
  origin,
  pilotCode,
  startApi,
  stopApi,
} from "./http-fixture.mjs";

const accountEmails = ["meetings-a@example.test", "meetings-b@example.test"];
const legacyId = "app03-test-legacy";
const draft = { title: "  Họp  nhóm  ", anchor_date: "2028-02-29" };
const jsonHeaders = { "Content-Type": "application/json" };
let first;
let second;

function request(
  path = "",
  { method = "GET", cookie, data, raw, headers } = {},
) {
  return fetch(`${api}/api/meetings${path}`, {
    method,
    body: raw ?? (data === undefined ? undefined : JSON.stringify(data)),
    headers: {
      Origin: origin,
      ...(cookie ? { Cookie: cookie } : {}),
      ...(data === undefined ? {} : jsonHeaders),
      ...headers,
    },
  });
}

async function register(email) {
  const response = await fetch(`${api}/api/auth/register`, {
    method: "POST",
    headers: { ...jsonHeaders, Origin: origin },
    body: JSON.stringify({
      name: email,
      email,
      password: "synthetic-meetings-password",
      pilot_code: pilotCode,
    }),
  });
  assert.equal(response.status, 201);
  const { id } = await response.json();
  return { id, cookie: response.headers.get("Set-Cookie").split(";")[0] };
}

async function deleteMeetingFixtures() {
  // Select only fixtures owned by the test accounts or explicitly fixture IDs.
  const users = await db.user.findMany({
    where: { email: { in: accountEmails } },
    select: { id: true },
  });
  await db.meeting.deleteMany({
    where: {
      OR: [{ id: legacyId }, { ownerId: { in: users.map(({ id }) => id) } }],
    },
  });
}

before(async () => {
  await deleteMeetingFixtures();
  await db.user.deleteMany({ where: { email: { in: accountEmails } } });
  await db.authThrottle.deleteMany();
  await startApi({ TZ: process.env.TZ ?? "Asia/Ho_Chi_Minh" });
  first = await register(accountEmails[0]);
  second = await register(accountEmails[1]);
});

beforeEach(deleteMeetingFixtures);

after(async () => {
  await stopApi();
  try {
    await deleteMeetingFixtures();
    await db.user.deleteMany({ where: { email: { in: accountEmails } } });
    await db.authThrottle.deleteMany();
  } finally {
    await db.$disconnect();
  }
});

async function create(data = draft, cookie = first.cookie) {
  const response = await request("", { method: "POST", data, cookie });
  assert.equal(response.status, 201);
  assert.equal(response.headers.get("Cache-Control"), "private, no-store");
  const meeting = await response.json();
  assert.equal(response.headers.get("Location"), `/api/meetings/${meeting.id}`);
  return meeting;
}

test("create returns normalized metadata and persisted detail", async () => {
  const meeting = await create();
  assert.deepEqual(meeting, {
    id: meeting.id,
    title: "Họp  nhóm",
    anchor_date: "2028-02-29",
    participants: [],
    created_at: meeting.created_at,
    updated_at: meeting.created_at,
  });
  assert.match(meeting.created_at, /^\d{4}-\d{2}-\d{2}T.*Z$/);
  const response = await request(`/${meeting.id}`, { cookie: first.cookie });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), meeting);

  const duplicate = await create();
  assert.notEqual(duplicate.id, meeting.id);
});

test("accepts Unicode limits, ordered duplicates and calendar boundaries", async () => {
  const title = "😀".repeat(200);
  const name = "🥝".repeat(100);
  const participants = [name, "Tên  khác", ...Array(48).fill(name)];
  for (const anchor_date of ["0001-01-01", "2000-02-29", "9999-12-31"]) {
    const meeting = await create({
      title: ` ${title} `,
      anchor_date,
      participants: participants.map((person) => ` ${person} `),
    });
    assert.equal(meeting.title, title);
    assert.equal(meeting.anchor_date, anchor_date);
    assert.deepEqual(meeting.participants, participants);
  }
  assert.deepEqual(
    (await create({ ...draft, participants: [] })).participants,
    [],
  );
});

test("accepts maximum Unicode metadata encoded as JSON surrogate escapes", async () => {
  const title = "😀".repeat(200);
  const participants = Array(50).fill("😀".repeat(100));
  const raw = JSON.stringify({ ...draft, title, participants }).replaceAll(
    "😀",
    "\\ud83d\\ude00",
  );
  assert.ok(Buffer.byteLength(raw) > 32 * 1024);
  const response = await request("", {
    method: "POST",
    cookie: first.cookie,
    raw,
    headers: jsonHeaders,
  });
  assert.equal(response.status, 201);
  const meeting = await response.json();
  assert.equal(meeting.title, title);
  assert.deepEqual(meeting.participants, participants);
  await expectError(
    await request("", {
      method: "POST",
      cookie: first.cookie,
      raw: JSON.stringify({ ...draft, title: "a".repeat(128 * 1024) }),
      headers: jsonHeaders,
    }),
    413,
    "PAYLOAD_TOO_LARGE",
  );
});

test("rejects invalid metadata, malformed JSON and invalid media types before writing", async () => {
  const countBefore = await db.meeting.count({ where: { ownerId: first.id } });
  for (const [data, fields] of [
    [[], ["body"]],
    [null, ["body"]],
    [{}, ["title", "anchor_date"]],
    [{ ...draft, title: " \t " }, ["title"]],
    [{ ...draft, title: 42 }, ["title"]],
    [{ ...draft, title: "😀".repeat(201) }, ["title"]],
    [{ ...draft, title: "bad\u0000value" }, ["title"]],
    [{ ...draft, title: "\ud800" }, ["title"]],
    [
      { ...draft, owner_id: second.id, anchorDate: draft.anchor_date },
      ["anchorDate", "owner_id"],
    ],
    [{ ...draft, participants: null }, ["participants"]],
    [{ ...draft, participants: "a,b" }, ["participants"]],
    [{ ...draft, participants: Array(51).fill("A") }, ["participants"]],
    [
      { ...draft, participants: [" ", "😀".repeat(101), 3] },
      ["participants[0]", "participants[1]", "participants[2]"],
    ],
    ...[
      "0000-01-01",
      "10000-01-01",
      "1900-02-29",
      "2026-02-30",
      "2026-2-03",
      "25/10/2026",
      "2026-10-25T00:00:00Z",
      "2026-10-25\n",
      null,
    ].map((anchor_date) => [{ ...draft, anchor_date }, ["anchor_date"]]),
  ]) {
    const response = await request("", {
      method: "POST",
      cookie: first.cookie,
      data,
    });
    const errors = await expectError(response, 400, "VALIDATION_ERROR");
    assert.deepEqual(errors.map(({ field }) => field).sort(), fields.sort());
  }
  await expectError(
    await request("", {
      method: "POST",
      cookie: first.cookie,
      raw: "{",
      headers: jsonHeaders,
    }),
    400,
    "INVALID_JSON",
  );
  await expectError(
    await request("", { method: "POST", cookie: first.cookie, raw: "{}" }),
    415,
    "UNSUPPORTED_MEDIA_TYPE",
  );
  assert.equal(
    await db.meeting.count({ where: { ownerId: first.id } }),
    countBefore,
  );
});

test("requires a session and protects create against cross-origin requests", async () => {
  await expectError(await request(), 401, "AUTH_REQUIRED");
  await expectError(await request("/unknown"), 401, "AUTH_REQUIRED");
  await expectError(
    await request("", { method: "POST", data: draft }),
    401,
    "AUTH_REQUIRED",
  );
  await expectError(
    await request("", {
      method: "POST",
      data: draft,
      cookie: first.cookie,
      headers: { Origin: "https://outside.example.test" },
    }),
    403,
    "CSRF_ORIGIN_MISMATCH",
  );
});

test("users can see only meetings they own, including when using another user's cursor", async () => {
  const own = await create();
  await create();
  const legacy = await db.meeting.create({
    data: { id: legacyId, title: "Legacy", anchorDate: new Date("2026-01-01") },
  });
  assert.equal(legacy.ownerId, null);
  assert.deepEqual(legacy.participants, []);
  const empty = await request("", { cookie: second.cookie });
  assert.equal(empty.status, 200);
  assert.deepEqual(await empty.json(), { items: [], next_cursor: null });
  for (const id of [own.id, legacy.id, "missing"]) {
    const response = await request(`/${encodeURIComponent(id)}`, {
      cookie: second.cookie,
    });
    await expectError(response, 404, "MEETING_NOT_FOUND");
  }
  for (const id of [legacy.id, ` ${own.id}`, `${own.id}\u0000`]) {
    await expectError(
      await request(`/${encodeURIComponent(id)}`, { cookie: first.cookie }),
      404,
      "MEETING_NOT_FOUND",
    );
  }

  const other = await create(
    { ...draft, anchor_date: "2025-01-01" },
    second.cookie,
  );
  const page = await (
    await request("?limit=1", { cookie: first.cookie })
  ).json();
  assert.ok(page.next_cursor);
  const response = await request(`?cursor=${page.next_cursor}`, {
    cookie: second.cookie,
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), {
    items: [other],
    next_cursor: null,
  });
});

test("paginates in descending date and ID order with a bounded default page", async () => {
  const created = [];
  for (let index = 0; index < 22; index++) {
    created.push(
      await create(
        {
          ...draft,
          anchor_date: index % 2 ? "2026-01-01" : "2026-02-01",
        },
        second.cookie,
      ),
    );
  }
  const prior = created.toSorted((left, right) => {
    const a = `${left.anchor_date} ${left.id}`;
    const b = `${right.anchor_date} ${right.id}`;
    return a < b ? 1 : -1;
  });
  const page = await (await request("", { cookie: second.cookie })).json();
  assert.equal(page.items.length, 20);
  assert.ok(page.next_cursor);
  const last = page.items.at(-1);
  assert.deepEqual(
    JSON.parse(Buffer.from(page.next_cursor, "base64url").toString("utf8")),
    {
      anchor_date: last.anchor_date,
      id: last.id,
    },
  );
  const next = await (
    await request(`?cursor=${page.next_cursor}`, { cookie: second.cookie })
  ).json();
  assert.equal(next.next_cursor, null);
  assert.deepEqual([...page.items, ...next.items], prior);
});

test("rejects duplicate, unknown and invalid list parameters", async () => {
  const cursor = (value) =>
    Buffer.from(JSON.stringify(value)).toString("base64url");
  for (const [query, field] of [
    ["limit=0", "limit"],
    ["limit=21", "limit"],
    ["limit=1.0", "limit"],
    ["limit=1e1", "limit"],
    ["limit=%201", "limit"],
    ["limit=1%0A", "limit"],
    ["limit=1&limit=1", "limit"],
    ["q=title&q=title", "q"],
    ["?limit=1", "?limit"],
    ["__proto__=1", "__proto__"],
    ["limit%5B%5D=1", "limit[]"],
    ["cursor=", "cursor"],
    ["cursor=!bad", "cursor"],
    [`cursor=${"a".repeat(513)}`, "cursor"],
    [
      `cursor=${cursor({ anchor_date: "0000-01-01", id: "c".repeat(25) })}`,
      "cursor",
    ],
    [`cursor=${cursor({ anchor_date: draft.anchor_date, id: " " })}`, "cursor"],
    [
      `cursor=${cursor({ anchor_date: draft.anchor_date, id: "c".repeat(25), extra: true })}`,
      "cursor",
    ],
    [
      `cursor=${cursor({ anchor_date: draft.anchor_date, id: "c".repeat(25) })}&cursor=two`,
      "cursor",
    ],
  ]) {
    const response = await request(`?${query}`, { cookie: first.cookie });
    const errors = await expectError(response, 400, "VALIDATION_ERROR");
    assert.deepEqual(
      errors.map((error) => error.field),
      [field],
    );
  }
});
