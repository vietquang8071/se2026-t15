import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createHash, scryptSync } from "node:crypto";
import net from "node:net";
import { after, before, beforeEach, test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { createPrismaClient } from "@meeting-minutes/database";

const databaseUrl = process.env.API_TEST_DATABASE_URL;
assert.match(
  new URL(databaseUrl ?? "postgresql://localhost/missing").pathname,
  /_test$/,
  "API_TEST_DATABASE_URL must target an isolated database ending in _test",
);
const db = createPrismaClient(databaseUrl);
const origin = "http://localhost:3000";
const pilotCode = "synthetic-test-pilot-code";
const credentials = {
  name: "  Thành viên A  ",
  email: "  MEMBER@example.test ",
  password: "  synthetic-password  ",
  pilot_code: pilotCode,
};

let server;
let api;

async function startApi(environment = {}) {
  const socket = net.createServer();
  socket.listen(0, "127.0.0.1");
  await once(socket, "listening");
  const { port } = socket.address();
  await new Promise((resolve) => socket.close(resolve));
  api = `http://127.0.0.1:${port}`;
  server = spawn(process.execPath, ["dist/main.js"], {
    env: {
      ...process.env,
      NODE_ENV: "test",
      DATABASE_URL: databaseUrl,
      API_PORT: String(port),
      WEB_ORIGIN: origin,
      PILOT_REGISTRATION_CODE: pilotCode,
      SESSION_TTL_SECONDS: "90",
      TRUSTED_PROXY_CIDRS: "",
      ...environment,
    },
    stdio: "ignore",
  });
  for (let attempt = 0; attempt < 100; attempt++) {
    assert.equal(server.exitCode, null, "API exited during startup");
    try {
      const response = await fetch(`${api}/health`);
      assert.deepEqual(await response.json(), { status: "ok", service: "api" });
      return;
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
      await delay(30);
    }
  }
  assert.fail("API did not become ready");
}

async function stopApi() {
  if (server?.exitCode === null && server.signalCode === null) {
    const exited = once(server, "exit");
    server.kill();
    await exited;
  }
}

function request(route, { method = "POST", data, raw, headers = {} } = {}) {
  return fetch(`${api}/api/auth/${route}`, {
    method,
    body: raw ?? (data === undefined ? undefined : JSON.stringify(data)),
    headers: {
      Origin: origin,
      ...(data === undefined ? {} : { "Content-Type": "application/json" }),
      ...headers,
    },
  });
}

async function expectError(response, statusCode, code) {
  assert.equal(response.status, statusCode);
  assert.equal(response.headers.get("Cache-Control"), "private, no-store");
  assert.equal(response.headers.get("Set-Cookie"), null);
  const value = await response.json();
  assert.equal(value.statusCode, statusCode);
  assert.equal(value.code, code);
  assert.equal(typeof value.message, "string");
  assert.ok(Array.isArray(value.errors));
  return value.errors;
}

function getSession(cookie) {
  return request("session", { method: "GET", headers: { Cookie: cookie } });
}

before(() => startApi());
beforeEach(async () => {
  await db.$transaction([
    db.authThrottle.deleteMany(),
    db.user.deleteMany({
      where: {
        email: {
          in: ["member@example.test", "race@example.test", "salt@example.test"],
        },
      },
    }),
  ]);
});
after(async () => {
  await stopApi();
  await db.$disconnect();
});

test("register normalizes identity and stores only password and session hashes", async () => {
  const response = await request("register", { data: credentials });
  assert.equal(response.status, 201);
  assert.equal(response.headers.get("Cache-Control"), "private, no-store");
  const user = await response.json();
  assert.deepEqual(user, {
    id: user.id,
    name: "Thành viên A",
    email: "member@example.test",
  });
  const setCookie = response.headers.get("Set-Cookie");
  assert.match(setCookie, /^mm_session=[0-9a-f]{64};/);
  for (const attribute of [
    "HttpOnly",
    "SameSite=Lax",
    "Path=/",
    "Max-Age=90",
  ]) {
    assert.ok(setCookie.includes(attribute));
  }
  assert.doesNotMatch(setCookie, /Domain=/i);
  const cookie = setCookie.split(";")[0];
  const token = cookie.split("=")[1];
  const tokenHash = createHash("sha256").update(token).digest("hex");
  const storedUser = await db.user.findUniqueOrThrow({
    where: { id: user.id },
  });
  assert.match(
    storedUser.passwordHash,
    /^scrypt-v1\$[0-9a-f]{32}\$[0-9a-f]{128}$/,
  );
  const [, salt, key] = storedUser.passwordHash.split("$");
  assert.equal(
    scryptSync(credentials.password, Buffer.from(salt, "hex"), 64, {
      N: 32768,
      r: 8,
      p: 3,
      maxmem: 64 * 1024 * 1024,
    }).toString("hex"),
    key,
  );
  const second = await request("register", {
    data: { ...credentials, email: "salt@example.test" },
  });
  assert.equal(second.status, 201);
  const other = await db.user.findUniqueOrThrow({
    where: { email: "salt@example.test" },
  });
  assert.notEqual(other.passwordHash.split("$")[1], salt);
  const session = await db.session.findUniqueOrThrow({ where: { tokenHash } });
  assert.equal(session.userId, user.id);
  assert.deepEqual(await (await getSession(cookie)).json(), user);
  const afterRead = await db.session.findUniqueOrThrow({
    where: { tokenHash },
  });
  assert.deepEqual(afterRead.expiresAt, session.expiresAt);
});

test("login, fixed expiration and idempotent logout enforce session state", async () => {
  const { email, password } = credentials;
  const registered = await request("register", { data: credentials });
  assert.equal(registered.status, 201);
  await expectError(
    await request("login", { data: { email, password: password.trim() } }),
    401,
    "INVALID_CREDENTIALS",
  );
  await expectError(
    await request("login", {
      data: { email: "missing@example.test", password },
    }),
    401,
    "INVALID_CREDENTIALS",
  );
  const response = await request("login", { data: { email, password } });
  assert.equal(response.status, 200);
  const cookie = response.headers.get("Set-Cookie").split(";")[0];
  assert.equal((await getSession(cookie)).status, 200);
  const logout = await request("logout", { headers: { Cookie: cookie } });
  assert.equal(logout.status, 204);
  assert.equal(
    logout.headers.get("Set-Cookie"),
    "mm_session=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax",
  );
  assert.equal(await logout.text(), "");
  await expectError(await getSession(cookie), 401, "AUTH_REQUIRED");
  assert.equal(
    (await request("logout", { headers: { Cookie: cookie } })).status,
    204,
  );
  assert.equal((await request("logout")).status, 204);

  const newLogin = await request("login", { data: { email, password } });
  const expired = newLogin.headers.get("Set-Cookie").split(";")[0];
  const tokenHash = createHash("sha256")
    .update(expired.split("=")[1])
    .digest("hex");
  await db.session.update({
    where: { tokenHash },
    data: { expiresAt: new Date(0) },
  });
  await expectError(await getSession(expired), 401, "AUTH_REQUIRED");
});

test("rejects invalid origin, media type, JSON and unexpected or oversized fields", async () => {
  for (const value of [
    "null",
    "https://wrong.example",
    `${origin}, ${origin}`,
  ]) {
    await expectError(
      await request("register", {
        data: credentials,
        headers: { Origin: value },
      }),
      403,
      "CSRF_ORIGIN_MISMATCH",
    );
  }
  await expectError(
    await fetch(`${api}/api/auth/logout`, { method: "POST" }),
    403,
    "CSRF_ORIGIN_MISMATCH",
  );
  await expectError(
    await request("register", { raw: "{}" }),
    415,
    "UNSUPPORTED_MEDIA_TYPE",
  );
  const jsonHeaders = { "Content-Type": "application/json" };
  await expectError(
    await request("register", { raw: "{", headers: jsonHeaders }),
    400,
    "INVALID_JSON",
  );
  await expectError(
    await request("register", { raw: "42", headers: jsonHeaders }),
    400,
    "VALIDATION_ERROR",
  );
  const response = await request("register", {
    data: { ...credentials, password: "😀".repeat(65), extra: true },
  });
  const errors = await expectError(response, 400, "VALIDATION_ERROR");
  assert.deepEqual(errors.map(({ field }) => field).sort(), [
    "extra",
    "password",
  ]);
});

test("invalid pilot code does not reveal existing email and concurrent registrations create one account", async () => {
  await expectError(
    await request("register", {
      data: { ...credentials, pilot_code: "wrong" },
    }),
    403,
    "INVALID_PILOT_CODE",
  );
  const data = { ...credentials, email: "race@example.test" };
  assert.equal((await request("register", { data: credentials })).status, 201);
  await expectError(
    await request("register", {
      data: { ...credentials, pilot_code: "wrong" },
    }),
    403,
    "INVALID_PILOT_CODE",
  );
  const responses = await Promise.all(
    Array.from({ length: 4 }, () => request("register", { data })),
  );
  assert.deepEqual(
    responses.map(({ status }) => status).sort(),
    [201, 409, 409, 409],
  );
  for (const response of responses.filter(({ status }) => status === 409)) {
    await expectError(response, 409, "EMAIL_ALREADY_EXISTS");
  }
  const account = await db.user.findUniqueOrThrow({
    where: { email: data.email },
  });
  assert.equal(await db.session.count({ where: { userId: account.id } }), 1);
});

test("throttle atomically shares email counts between routes and persists across restart", async () => {
  const data = {
    ...credentials,
    email: "throttle@example.test",
    pilot_code: "incorrect",
  };
  const responses = await Promise.all(
    Array.from({ length: 13 }, (_, index) =>
      index % 2 === 0
        ? request("register", { data })
        : request("login", {
            data: { email: data.email.toUpperCase(), password: data.password },
          }),
    ),
  );
  assert.equal(responses.filter(({ status }) => status === 429).length, 3);
  await stopApi();
  await startApi();
  const rejected = await request("register", { data });
  await expectError(rejected, 429, "RATE_LIMITED");
  assert.match(rejected.headers.get("Retry-After"), /^[1-9]\d*$/);
});

test("untrusted forwarded IPs cannot evade IP limits or allocate new email buckets", async () => {
  const responses = await Promise.all(
    Array.from({ length: 35 }, (_, index) =>
      request("register", {
        data: {
          ...credentials,
          email: `ip${index}@example.test`,
          pilot_code: "incorrect",
        },
        headers: { "X-Forwarded-For": `192.0.2.${index + 1}` },
      }),
    ),
  );
  assert.equal(responses.filter(({ status }) => status === 403).length, 30);
  assert.equal(responses.filter(({ status }) => status === 429).length, 5);
  assert.equal(await db.authThrottle.count(), 31);
  for (const response of responses.filter(({ status }) => status === 429)) {
    await expectError(response, 429, "RATE_LIMITED");
  }
});

test("trusted proxy walks the chain from the right and HTTPS issues Secure cookies", async () => {
  await stopApi();
  const secureOrigin = "https://pilot.example.test";
  await startApi({
    NODE_ENV: "production",
    WEB_ORIGIN: secureOrigin,
    TRUSTED_PROXY_CIDRS: "127.0.0.1, 198.51.100.0/24",
  });
  const stale = await db.authThrottle.create({
    data: { key: "a".repeat(64), windowAt: new Date(0), attempts: 30 },
  });
  const responses = await Promise.all(
    Array.from({ length: 31 }, (_, index) =>
      request("register", {
        data: {
          ...credentials,
          email: `proxy${index}@example.test`,
          pilot_code: "incorrect",
        },
        headers: {
          Origin: secureOrigin,
          "X-Forwarded-For": `192.0.2.${index + 1}, 203.0.113.12, 198.51.100.14`,
        },
      }),
    ),
  );
  assert.equal(responses.filter(({ status }) => status === 403).length, 30);
  assert.equal(responses.filter(({ status }) => status === 429).length, 1);
  assert.equal(
    await db.authThrottle.findUnique({ where: { key: stale.key } }),
    null,
  );

  const headers = {
    Origin: secureOrigin,
    "X-Forwarded-For": "203.0.113.20, 198.51.100.14",
  };
  const response = await request("register", { data: credentials, headers });
  assert.equal(response.status, 201);
  const cookie = response.headers.get("Set-Cookie");
  assert.match(cookie, /; Secure$/);
  const logout = await request("logout", {
    headers: { ...headers, Cookie: cookie.split(";")[0] },
  });
  assert.equal(logout.status, 204);
  assert.equal(
    logout.headers.get("Set-Cookie"),
    "mm_session=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax; Secure",
  );
  await stopApi();
  await startApi();
});

test("misconfigured auth prevents startup", async () => {
  for (const [environment, configName] of [
    [{ PILOT_REGISTRATION_CODE: "" }, "PILOT_REGISTRATION_CODE"],
    [{ NODE_ENV: "production", WEB_ORIGIN: origin }, "WEB_ORIGIN"],
    [
      { NODE_ENV: "staging", WEB_ORIGIN: "https://pilot.example.test" },
      "TRUSTED_PROXY_CIDRS",
    ],
    [{ SESSION_TTL_SECONDS: "0" }, "SESSION_TTL_SECONDS"],
  ]) {
    const child = spawn(process.execPath, ["dist/main.js"], {
      env: {
        ...process.env,
        NODE_ENV: "test",
        DATABASE_URL: databaseUrl,
        API_PORT: "0",
        WEB_ORIGIN: origin,
        PILOT_REGISTRATION_CODE: pilotCode,
        TRUSTED_PROXY_CIDRS: "",
        ...environment,
      },
      stdio: ["ignore", "ignore", "pipe"],
      signal: AbortSignal.timeout(5000),
    });
    let errorOutput = "";
    child.stderr.setEncoding("utf8").on("data", (chunk) => {
      errorOutput += chunk;
    });
    const [exitCode] = await once(child, "close");
    assert.equal(exitCode, 1);
    assert.match(errorOutput, new RegExp(configName));
    assert.ok(!errorOutput.includes(pilotCode));
  }
});
