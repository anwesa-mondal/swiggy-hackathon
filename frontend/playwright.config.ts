import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  timeout: 120000,
  use: {
    baseURL: process.env.PW_FRONTEND_ORIGIN || "http://127.0.0.1:3000",
    channel: process.env.PW_BROWSER_CHANNEL || "msedge",
    viewport: { width: 1360, height: 900 },
  },
});
