// panel/vite.config.ts
import { defineConfig } from "vitest/config";

const target = "http://127.0.0.1:8690";

export default defineConfig({
  base: "./",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    target: "es2022",
    // Keep every script external so the strict CSP (no inline scripts) holds.
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
  },
  server: {
    proxy: {
      "/v1": target,
      "/login": target,
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
});
