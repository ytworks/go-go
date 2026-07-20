import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: ".",
  timeout: 180_000,
  use: {
    baseURL: "http://localhost:3000",
    actionTimeout: 120_000,
  },
});
