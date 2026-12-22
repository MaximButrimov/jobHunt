/**
 * End-to-end tests against the real frontend and backend.
 *
 * The run needs a **disposable** PostgreSQL database in `JSA_E2E_DATABASE_URL`
 * (an async `postgresql+asyncpg://` URL). Before starting, the backend server
 * command resets that database's schema, so it must never be a database with
 * data you want to keep. The run refuses to start without the variable, or
 * when it names the development database from `JSA_DATABASE_URL` or `.env`.
 *
 * Servers are always started fresh on the usual ports: a dev server already
 * running there makes the run fail instead of being reused, so the test never
 * writes to whatever database that server uses.
 */

import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { defineConfig, devices } from "@playwright/test";

const REPOSITORY_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const BACKEND_ORIGIN = "http://127.0.0.1:8000";
const FRONTEND_ORIGIN = "http://127.0.0.1:5173";
const ASYNC_POSTGRES_SCHEME = "postgresql+asyncpg://";

/** The development database URL from the environment or the repository `.env`, if any. */
function developmentDatabaseUrls(): string[] {
  const urls = [process.env.JSA_DATABASE_URL];
  const envFile = resolve(REPOSITORY_ROOT, ".env");
  if (existsSync(envFile)) {
    const line = readFileSync(envFile, "utf8")
      .split(/\r?\n/)
      .find((entry) => entry.startsWith("JSA_DATABASE_URL="));
    urls.push(line?.slice("JSA_DATABASE_URL=".length).trim());
  }
  return urls.filter((url): url is string => url !== undefined && url !== "");
}

function disposableDatabaseUrl(): string {
  const url = process.env.JSA_E2E_DATABASE_URL;
  if (url === undefined || !url.startsWith(ASYNC_POSTGRES_SCHEME)) {
    throw new Error(
      `Set JSA_E2E_DATABASE_URL to a disposable ${ASYNC_POSTGRES_SCHEME} database. ` +
        "Its schema is reset before the tests run.",
    );
  }
  if (developmentDatabaseUrls().includes(url)) {
    throw new Error("JSA_E2E_DATABASE_URL names the development database; use a disposable one.");
  }
  return url;
}

const databaseUrl = disposableDatabaseUrl();

// Reset the disposable schema, then start the API. Override with
// JSA_E2E_BACKEND_COMMAND where the backend must run differently, such as in a
// container; the override must reset the same database itself.
const backendCommand =
  process.env.JSA_E2E_BACKEND_COMMAND ??
  "uv run --locked alembic downgrade base && uv run --locked alembic upgrade head && uv run --locked python -m app";

export default defineConfig({
  testDir: "./tests",
  // Generous: the first page load also compiles the frontend on a cold dev server.
  timeout: 60_000,
  // One shared database: run tests one at a time.
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: "list",
  use: {
    baseURL: FRONTEND_ORIGIN,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      name: "backend",
      command: backendCommand,
      cwd: resolve(REPOSITORY_ROOT, "backend"),
      url: `${BACKEND_ORIGIN}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        // Set explicitly so nothing falls back to the developer's `.env`.
        JSA_DATABASE_URL: databaseUrl,
        JSA_API_HOST: "127.0.0.1",
        JSA_API_PORT: "8000",
        JSA_LOG_LEVEL: "WARNING",
      },
    },
    {
      name: "frontend",
      command: "npm run dev",
      cwd: resolve(REPOSITORY_ROOT, "frontend"),
      url: FRONTEND_ORIGIN,
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
