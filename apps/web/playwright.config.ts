import { join } from "node:path";
import { tmpdir } from "node:os";
import { defineConfig } from "@playwright/test";

const database = process.env.APP_E2E_DATABASE_URL;
if (!database || !new URL(database).pathname.endsWith("_test")) {
  throw new Error(
    "APP_E2E_DATABASE_URL must point to a dedicated *_test database.",
  );
}

function port(value: string | undefined, fallback: number) {
  const result = Number(value ?? fallback);
  if (!Number.isInteger(result) || result < 1024 || result > 65_535) {
    throw new Error("Set local E2E ports to integers from 1024 to 65535.");
  }
  return result;
}

const apiPort = port(process.env.APP_E2E_API_PORT, 3101);
const webPort = port(process.env.APP_E2E_WEB_PORT, 3100);
const apiOrigin = `http://127.0.0.1:${apiPort}`;
process.env.APP_E2E_FIXTURES ??= join(
  tmpdir(),
  `meeting-browser-${process.pid}.json`,
);
const webOrigin = `http://127.0.0.1:${webPort}`;

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  use: { baseURL: webOrigin, browserName: "chromium" },
  webServer: [
    {
      command:
        "node ../api/test/browser-fixtures.mjs reset && node ../api/test/browser-upstreams.mjs",
      url: `${apiOrigin}/health`,
      env: {
        NODE_ENV: "test",
        DATABASE_URL: database,
        API_PORT: String(apiPort),
        WEB_ORIGIN: webOrigin,
        PILOT_REGISTRATION_CODE: "synthetic-browser-pilot-code",
        TRUSTED_PROXY_CIDRS: "",
        SESSION_TTL_SECONDS: "604800",
      },
      gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
    },
    {
      command: `pnpm build && pnpm exec next start --hostname 127.0.0.1 --port ${webPort}`,
      url: `${webOrigin}/sign-in`,
      env: { NODE_ENV: "production", API_ORIGIN: apiOrigin },
      timeout: 120_000,
      gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
    },
  ],
});
