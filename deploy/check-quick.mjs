import http from "node:http";
import assert from "node:assert/strict";
const [host, previous] = process.argv.slice(2);
function request(path, headers = {}, body) {
  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        hostname: "caddy",
        path,
        method: body ? "POST" : "GET",
        headers: {
          host,
          "X-Forwarded-Proto": "https",
          "CF-Connecting-IP": "192.0.2.11",
          "X-Forwarded-For": "203.0.113.7",
          "Content-Type": "application/json",
          ...headers,
        },
      },
      (res) => {
        res.resume();
        resolve(res);
      },
    );
    req.on("error", reject);
    req.end(body);
  });
}
if (!previous) {
  // A sibling container must fail even with the correct Host and forged edge headers.
  assert.equal((await request("/")).statusCode, 403);
  process.exit(0);
}
assert.equal((await request("/")).statusCode, 200);
assert.equal((await request("/", { host: previous })).statusCode, 403);
assert.equal(
  (await request("/", { "X-Forwarded-Proto": "http" })).statusCode,
  403,
);
assert.equal((await request("/api/meetings")).statusCode, 401);
const stale = await request(
  "/api/meetings",
  { origin: "https://" + previous },
  "{}",
);
assert.equal(stale.statusCode, 403);
assert.equal(stale.headers["access-control-allow-origin"], undefined);
const registered = await request(
  "/api/auth/register",
  { origin: "https://" + host },
  JSON.stringify({
    name: "Smoke",
    email: "test@" + host,
    password: "fixture-only",
    pilot_code: "fixture",
  }),
);
assert.equal(registered.statusCode, 201);
const cookie = registered.headers["set-cookie"][0];
assert.match(cookie, /^mm_session=.*; HttpOnly; SameSite=Lax; Secure/);
assert.equal(
  (await request("/api/auth/session", { cookie: cookie.split(";")[0] }))
    .statusCode,
  200,
);
