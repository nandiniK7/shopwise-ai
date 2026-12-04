import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end smoke tests against a RUNNING stack (they need the real backend and
 * PostgreSQL, so no webServer is started here). Start the backend and frontend
 * first (see README), then: npm run e2e
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false, // one IP shares the auth rate limit; keep runs sequential
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    // Opt-in, ONLY for a local HTTPS trial against Caddy's internal CA
    // (docs/testing-guide.md). Never set it against a real deployment.
    ignoreHTTPSErrors: process.env.E2E_IGNORE_HTTPS_ERRORS === "1",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      // PW_CHANNEL=msedge runs the installed (signed) Microsoft Edge instead of
      // Playwright's bundled Chromium, e.g. where Windows Smart App Control blocks it.
      use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL || undefined },
    },
  ],
});
