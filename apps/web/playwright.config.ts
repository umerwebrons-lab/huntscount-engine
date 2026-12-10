import { defineConfig, devices } from "@playwright/test";

const python =
  process.env.HS_PYTHON ??
  (process.platform === "win32" ? ".venv\\Scripts\\python.exe" : ".venv/bin/python");

// Windows uses the installed Edge; CI downloads Chromium.
const channel = process.env.CI ? undefined : "msedge";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  use: { ...devices["Desktop Chrome"], channel, baseURL: "http://127.0.0.1:3100" },
  webServer: [
    {
      command: `${python} -m uvicorn huntscout.main:create_app --factory --port 8000`,
      cwd: "../api",
      url: "http://127.0.0.1:8000/health/ready",
      reuseExistingServer: false,
    },
    { command: "npm run start", url: "http://127.0.0.1:3100/sign-in", reuseExistingServer: false },
  ],
});
