import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

// Runs the built app and the real backend with an empty temporary database.
// Playwright reloads this file in each worker, so only the first load creates the folder.
process.env.E2E_DATA_DIR ??= mkdtempSync(join(tmpdir(), "careerpilot-e2e-"));
const port = 18766;

export default defineConfig({
  testDir: "e2e",
  workers: 3,
  timeout: 20_000,
  fullyParallel: true,
  forbidOnly: true,
  projects: [
    { name: "shell", testMatch: "shell.spec.ts" },
    { name: "saved-settings", testMatch: "theme.spec.ts", dependencies: ["shell"] },
    { name: "jobs", testMatch: "jobs.spec.ts", dependencies: ["saved-settings"] },
    { name: "profile", testMatch: "profile.spec.ts", dependencies: ["saved-settings"] },
    { name: "matching", testMatch: "matching.spec.ts", dependencies: ["jobs", "profile"] },
    { name: "reports", testMatch: "reports.spec.ts", dependencies: ["matching", "ai"] },
    { name: "documents", testMatch: "documents.spec.ts", dependencies: ["reports"] },
    { name: "applications", testMatch: "applications.spec.ts", dependencies: ["documents"] },
    { name: "interviews", testMatch: "interviews.spec.ts", dependencies: ["applications"] },
    { name: "journey", testMatch: "journey.spec.ts", dependencies: ["interviews"] },
    { name: "ai", testMatch: "ai.spec.ts", dependencies: ["saved-settings"] },
  ],
  use: { baseURL: `http://127.0.0.1:${port}`, channel: "msedge" },
  webServer: {
    // The real launcher and background checks, with invented job sites instead of the internet.
    command: '"../backend/.venv/Scripts/python.exe" ../backend/tests/e2e_server.py --no-browser',
    url: `http://127.0.0.1:${port}/api/v1/health`,
    env: { CAREERPILOT_PORT: String(port), CAREERPILOT_DATA_DIR: process.env.E2E_DATA_DIR },
    reuseExistingServer: false,
    timeout: 20_000,
  },
});
