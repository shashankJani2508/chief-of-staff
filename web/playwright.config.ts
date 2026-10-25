import { defineConfig, devices } from "@playwright/test";

// UI tests start only the Next dev server and mock every /api/* call (tests/mocks.ts).
// With E2E_REAL=1 the already-running real servers (web :3000 + API :8000) are used instead,
// and only tests/e2e-real.spec.ts runs.
const REAL = process.env.E2E_REAL === "1";

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  // serviceWorkers: "block" so page.route() mocks are never bypassed by the production service worker.
  use: { baseURL: REAL ? "http://localhost:3000" : "http://localhost:3100", trace: "off", serviceWorkers: "block" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  ...(REAL ? { testMatch: /e2e-real\.spec\.ts/ } : {}),
  webServer: REAL
    ? undefined
    : {
        command: "npx next dev -p 3100",
        url: "http://localhost:3100/login",
        reuseExistingServer: true,
        timeout: 120_000,
      },
});
