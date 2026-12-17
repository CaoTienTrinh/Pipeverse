import { defineConfig } from "@playwright/test";
const url = process.env.VASHA_URL;
export default defineConfig({
  testDir: "tests",
  workers: 2,
  timeout: 45000,
  reporter: "line",
  use: {
    channel: "chrome",
    baseURL: url || "http://127.0.0.1:4173",
    launchOptions: {
      args: ["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
    },
    actionTimeout: 7000,
  },
  webServer: url
    ? undefined
    : {
        command: "npm run preview -- --port 4173 --strictPort",
        url: "http://127.0.0.1:4173",
        reuseExistingServer: false,
      },
});
