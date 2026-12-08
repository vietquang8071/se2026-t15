import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import net from "node:net";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";
import { createPrismaClient } from "@meeting-minutes/database";

export const databaseUrl = process.env.API_TEST_DATABASE_URL;
assert.match(
  new URL(databaseUrl ?? "postgresql://localhost/missing").pathname,
  /_test$/,
  "API_TEST_DATABASE_URL must target an isolated database ending in _test",
);
export const db = createPrismaClient(databaseUrl);
export const origin = "http://localhost:3000";
export const pilotCode = "synthetic-test-pilot-code";

let server;
export let api;

export async function freePort() {
  const socket = net.createServer();
  socket.listen(0, "127.0.0.1");
  await once(socket, "listening");
  const { port } = socket.address();
  await new Promise((resolve) => socket.close(resolve));
  return port;
}

export async function startApi(environment = {}) {
  const port = await freePort();
  api = `http://127.0.0.1:${port}`;
  server = spawn(process.execPath, ["dist/main.js"], {
    cwd: fileURLToPath(new URL("../", import.meta.url)),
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
    stdio: ["ignore", "ignore", "inherit"],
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

export async function stopApi() {
  if (server?.exitCode === null && server.signalCode === null) {
    const exited = once(server, "exit");
    server.kill();
    await exited;
  }
}

export async function expectError(response, statusCode, code) {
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
