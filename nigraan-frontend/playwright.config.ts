import { defineConfig, devices } from "@playwright/test";

const CONSOLE_URL = process.env.NIGRAAN_CONSOLE_URL;

/**
 * Browser tests (FRONTEND_PLAN.md §5). Every screen is audited with axe-core
 * against WCAG 2.2 AA, and each phase adds its user journeys here.
 *
 * At 1280×720, the smallest screen the console supports (NFR-POR-2). Chromium
 * only for now; Firefox and Edge join in F9. The tests start their own dev
 * server on 5198, clear of the usual 5173, because the design specimen exists
 * only in development builds.
 */
export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/warm-up.ts",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  // An axe audit of a full page on an unbundled dev server took 20 s alone on a
  // machine also running the stack, so four in parallel overran the default
  // 30 s. Two workers locally; CI's two-core runners default to one.
  workers: process.env.CI ? undefined : 2,
  timeout: 90_000,
  // These journeys prove behaviour, not speed; FR-M07-02's one second has its
  // own measurement. With the demo stack's pipeline and camera simulator
  // holding the host near 100% CPU, a plain session check was measured at
  // 11.5 s, so 10 s waits failed on load alone.
  expect: { timeout: 20_000 },
  use: {
    // `NIGRAAN_CONSOLE_URL=http://localhost:8080` runs the journeys against the
    // built console that demo mode serves (`make demo-up`), not a dev server.
    baseURL: CONSOLE_URL ?? "http://localhost:5198",
    trace: "retain-on-failure",
    // Audits read colours at rest. Mid-fade, a page measures lower contrast than
    // it has: the sign-in form's entrance fade first failed axe at 24% opacity.
    // With reduced motion, tokens.css collapses every transition to nothing.
    reducedMotion: "reduce",
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1280, height: 720 },
        // In CI, the Google Chrome the GitHub runner already has: Playwright's
        // own download comes from its CDN, which has failed whole runs on a bad
        // certificate. Locally, Playwright's Chromium as before.
        ...(process.env.CI ? { channel: "chrome" } : {}),
      },
    },
    // F9: the cross-browser pass, only on request (CI installs Chromium alone):
    // `CROSS_BROWSER=1 npx playwright test e2e/browsers.spec.ts`.
    ...(process.env.CROSS_BROWSER
      ? [
          {
            name: "firefox",
            testMatch: /browsers\.spec\.ts/,
            use: { ...devices["Desktop Firefox"], viewport: { width: 1280, height: 720 } },
          },
          {
            name: "edge",
            testMatch: /browsers\.spec\.ts/,
            use: { ...devices["Desktop Edge"], channel: "msedge", viewport: { width: 1280, height: 720 } },
          },
        ]
      : []),
  ],
  webServer: CONSOLE_URL
    ? undefined
    : {
        // Vite directly rather than through `pnpm exec`: on Windows the extra
        // process layer can outlive the run and hold the port.
        command: "node node_modules/vite/bin/vite.js --port 5198 --strictPort",
        // Its own dependency cache, apart from the dev server's (vite.config.ts).
        env: { VITE_CACHE_DIR: "node_modules/.vite-e2e" },
        url: "http://localhost:5198",
        reuseExistingServer: !process.env.CI,
        timeout: 120_000,
      },
});
