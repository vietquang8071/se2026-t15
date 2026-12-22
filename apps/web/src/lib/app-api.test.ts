import assert from "node:assert/strict";
import test from "node:test";
import { AppApiError, requestApp } from "./app-api.ts";
import { authErrors } from "./auth-errors.ts";

test("App requests use same-origin cookies and avoid cached data or redirects", async (context) => {
  const fetchMock = context.mock.method(globalThis, "fetch", async () =>
    Response.json({ id: "account" }),
  );
  assert.deepEqual(await requestApp("/api/auth/session"), { id: "account" });
  const [path, request] = fetchMock.mock.calls[0].arguments as unknown as [
    string,
    RequestInit,
  ];
  assert.equal(path, "/api/auth/session");
  assert.equal(request.credentials, "same-origin");
  assert.equal(request.cache, "no-store");
  assert.equal(request.redirect, "error");
});

test("error envelope maps supported fields without rendering server messages", async (context) => {
  context.mock.method(globalThis, "fetch", async () =>
    Response.json(
      {
        code: "VALIDATION_ERROR",
        message: "Ignored server text",
        errors: [
          { field: "pilot_code", message: "Ignored server text" },
          { field: "unrecognized" },
          null,
        ],
      },
      { status: 400 },
    ),
  );
  await assert.rejects(
    requestApp("/api/auth/register", { method: "POST", body: {} }),
    (error: unknown) => {
      assert.ok(error instanceof AppApiError);
      assert.equal(error.status, 400);
      assert.deepEqual(authErrors(error), {
        fields: { pilotCode: "Kiểm tra lại mã pilot." },
        message: "Kiểm tra thông tin và thử lại.",
      });
      return true;
    },
  );
});

test("proxy failures and rejected network requests have different messages", () => {
  const proxyFailure = authErrors(new AppApiError(502, ""));
  const networkFailure = authErrors(new TypeError("Failed to fetch"));
  assert.match(proxyFailure.message, /Dịch vụ/);
  assert.match(networkFailure.message, /kết nối/);
});
