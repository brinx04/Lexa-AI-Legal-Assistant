import { defineConfig, devices } from "@playwright/test";

// Runs against the production build: `npm run build && npm run e2e`.
// The demo (no backend) is a different build with its own tests: `npm run e2e:demo`.
const PORT = 3200;
const demo = !!process.env.E2E_DEMO;
const backend = {
  NEXTAUTH_URL: `http://localhost:${PORT}`, NEXTAUTH_SECRET: "e2e-only",
  NEXT_PUBLIC_API_URL: "http://127.0.0.1:1", LEXA_SECRET_API_KEY: "e2e-only", // nothing listens there, on purpose
};

export default defineConfig({
  testDir: "./e2e",
  testMatch: demo ? "demo.spec.ts" : "sample.spec.ts",
  forbidOnly: !!process.env.CI,
  retries: 0,
  // On a busy CI machine the sample can take longer than the default 5 s to open.
  expect: { timeout: 15_000 },
  timeout: 60_000,
  reporter: process.env.CI ? [["list"], ["github"], ["html", { open: "never" }]] : "list",
  use: { baseURL: `http://localhost:${PORT}`, channel: "chrome", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
  webServer: {
    command: "node scripts/serve.mjs",
    url: `http://localhost:${PORT}/sample/offer`,
    env: {
      PORT: String(PORT), HOSTNAME: "localhost", ...(demo ? {} : backend),
    },
    reuseExistingServer: false,
  },
});
