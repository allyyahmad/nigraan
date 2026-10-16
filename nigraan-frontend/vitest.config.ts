import path from "node:path";
import { configDefaults, defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  test: {
    environment: "jsdom",
    // `e2e/` is Playwright's: browser tests against a running dev server.
    exclude: [...configDefaults.exclude, "e2e/**"],
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: true,
    // 15 s, not the 5 s default. `api.live.test.ts` makes real HTTP calls to a
    // running API, and **login is deliberately slow**: `BCRYPT_ROUNDS = 12` is
    // an NFR (cost >= 12), so hashing is a few hundred milliseconds by design
    // and any load on the host compounds it. Two of those tests timed out at
    // 5 s while the API was answering correctly, with the RTSP simulator using
    // 2.7 cores at the time (drift item D41).
    //
    // A test that fails because a security control is doing its job is a test
    // that gets deleted rather than believed. This weakens nothing: a wrong
    // response still fails immediately, and the unit tests all run in
    // milliseconds.
    testTimeout: 15_000,
  },
});
