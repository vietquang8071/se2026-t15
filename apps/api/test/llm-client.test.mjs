import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import { test } from "node:test";
import {
  LlmClient,
  LlmConfig,
  parseRetryAfter,
} from "../dist/extraction/llm-client.js";

test("bounds LLM HTTP exchange and sanitizes upstream failures", async (t) => {
  let respond;
  let hits = 0;
  const server = createServer(async (req, res) => {
    hits++;
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    respond(req, res, Buffer.concat(chunks).toString());
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => {
    server.closeAllConnections();
    server.close();
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  const token = "test-secret-never-echo";
  const request = { request_id: "fixed" };
  const call = (timeoutMs = 2000) =>
    new LlmClient({ origin, token, timeoutMs }).extract(
      request,
      new AbortController().signal,
    );
  const json = (res, status, value, headers) => {
    res.writeHead(status, { "Content-Type": "application/json", ...headers });
    res.end(JSON.stringify(value));
  };

  respond = (req, res, body) =>
    json(res, 200, {
      url: req.url,
      method: req.method,
      authorization: req.headers.authorization,
      accept: req.headers.accept,
      contentType: req.headers["content-type"],
      body: JSON.parse(body),
    });
  assert.deepEqual(await call(), {
    url: "/v1/extractions",
    method: "POST",
    authorization: `Bearer ${token}`,
    accept: "application/json",
    contentType: "application/json",
    body: request,
  });
  respond = (_req, res) => {
    res.writeHead(302, { Location: "/unexpected" });
    res.end();
  };
  const before = hits;
  await assert.rejects(call(), {
    code: "LLM_UNEXPECTED_REDIRECT",
    retryable: false,
  });
  assert.equal(hits, before + 1);

  respond = () => {};
  await assert.rejects(call(50), { code: "LLM_TIMEOUT", retryable: true });
  respond = (_req, res) => {
    res.writeHead(200);
    res.write("{");
  };
  await assert.rejects(call(50), { code: "LLM_TIMEOUT", retryable: true });
  respond = (_req, res) => {
    res.writeHead(200);
    res.write("{", () => res.destroy());
  };
  await assert.rejects(call(), {
    code: "LLM_INTERRUPTED_RESPONSE",
    retryable: true,
  });
  respond = (_req, res) => res.end("{unfinished");
  await assert.rejects(call(), {
    code: "LLM_INVALID_RESPONSE",
    retryable: false,
  });
  respond = (_req, res) => res.end(" ".repeat(4 * 1024 * 1024 + 1));
  await assert.rejects(call(), {
    code: "LLM_RESPONSE_TOO_LARGE",
    retryable: false,
  });

  const envelope = {
    statusCode: 503,
    request_id: request.request_id,
    code: "PROVIDER_RATE_LIMIT",
    message: token,
    retryable: true,
    retry_after_seconds: 30,
    errors: [],
  };
  respond = (_req, res) => json(res, 503, envelope, { "Retry-After": "50" });
  await assert.rejects(call(), {
    message: "LLM_PROVIDER_RATE_LIMIT",
    retryable: true,
    retryAfterMs: 50_000,
  });
  respond = (_req, res) =>
    json(
      res,
      503,
      { ...envelope, retry_after_seconds: null },
      { "Retry-After": "0" },
    );
  await assert.rejects(call(), {
    code: "LLM_PROVIDER_RATE_LIMIT",
    retryable: true,
    retryAfterMs: 0,
  });
  respond = (_req, res) =>
    json(res, 503, { ...envelope, retry_after_seconds: null });
  await assert.rejects(call(), {
    code: "LLM_PROVIDER_RATE_LIMIT",
    retryable: true,
    retryAfterMs: 0,
  });
  respond = (_req, res) => json(res, 503, { ...envelope, request_id: "wrong" });
  await assert.rejects(call(), { message: "LLM_HTTP_ERROR", retryable: false });
  respond = (_req, res) => json(res, 500, {});
  await assert.rejects(call(), { code: "LLM_HTTP_ERROR", retryable: false });
  respond = (_req, res) =>
    json(res, 401, {
      ...envelope,
      statusCode: 401,
      code: "AUTHENTICATION_REQUIRED",
      retryable: false,
      retry_after_seconds: null,
    });
  await assert.rejects(call(), {
    message: "LLM_AUTHENTICATION_REQUIRED",
    retryable: false,
  });

  assert.equal(
    parseRetryAfter(
      "Mon, 05 Oct 2026 09:00:30 GMT",
      Date.parse("2026-10-05T09:00:00Z"),
    ),
    30_000,
  );
  assert.equal(parseRetryAfter("2.5", 0), null);
  assert.equal(parseRetryAfter("0", 0), 0);
  await assert.rejects(
    new LlmClient({ timeoutMs: 1 }).extract(
      request,
      new AbortController().signal,
    ),
    {
      code: "LLM_NOT_CONFIGURED",
      retryable: false,
    },
  );
});

test("rejects partial, path-bearing and invalid timeout configuration without echoing secrets", (t) => {
  const original = Object.fromEntries(
    [
      "APP_LLM_ORIGIN",
      "APP_LLM_SERVICE_TOKEN",
      "APP_LLM_TIMEOUT_MS",
      "APP_LLM_REQUESTED_MODULES",
    ].map((key) => [key, process.env[key]]),
  );
  t.after(() => {
    for (const [key, value] of Object.entries(original)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  });
  delete process.env.APP_LLM_ORIGIN;
  delete process.env.APP_LLM_SERVICE_TOKEN;
  delete process.env.APP_LLM_TIMEOUT_MS;
  delete process.env.APP_LLM_REQUESTED_MODULES;
  assert.deepEqual(new LlmConfig().requestedModules, [
    "meeting_summary",
    "action_items",
    "decision_log",
    "open_issues",
  ]);
  process.env.APP_LLM_REQUESTED_MODULES = "meeting_summary, action_items";
  assert.deepEqual(new LlmConfig().requestedModules, [
    "meeting_summary",
    "action_items",
  ]);
  for (const invalid of [
    "follow_up_items",
    "meeting_summary,meeting_summary",
    "meeting_summary,",
  ]) {
    process.env.APP_LLM_REQUESTED_MODULES = invalid;
    assert.throws(() => new LlmConfig(), {
      message: "Invalid APP_LLM_REQUESTED_MODULES.",
    });
  }
  delete process.env.APP_LLM_REQUESTED_MODULES;
  process.env.APP_LLM_SERVICE_TOKEN = "test-secret";
  assert.throws(() => new LlmConfig(), {
    message: "Invalid App LLM configuration.",
  });
  process.env.APP_LLM_ORIGIN = "http://localhost/private";
  assert.throws(() => new LlmConfig(), {
    message: "Invalid App LLM configuration.",
  });
  process.env.APP_LLM_ORIGIN = "http://localhost";
  process.env.APP_LLM_TIMEOUT_MS = "0";
  assert.throws(() => new LlmConfig(), {
    message: "Invalid APP_LLM_TIMEOUT_MS.",
  });
});
