import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  testMatch: "**/*.spec.ts",
  workers: 1,
  projects: [
    {
      name: "deterministic",
      testMatch: /(?:release|bulk|engines)\.spec\.ts$/,
      use: { channel: "msedge", baseURL: "http://127.0.0.1:8011" },
    },
    { name: "live", testIgnore: /(?:release|bulk|engines)\.spec\.ts$/ },
  ],
  webServer: {
    command: '".venv\\Scripts\\python.exe" scripts/qa_server.py',
    url: "http://127.0.0.1:8011/api/v1/health",
    reuseExistingServer: false,
    timeout: 60000,
  },
});
