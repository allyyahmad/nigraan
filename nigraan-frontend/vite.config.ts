import path from "node:path";
import { defineConfig, type ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";

/**
 * The page talks to its own origin; `/api`, `/socket.io` and `/.well-known`
 * are forwarded to the API (NFR-SEC-4, B1). The session's `HttpOnly`,
 * `SameSite=Strict` cookies are then first-party and travel by themselves, and
 * CORS drops out of the web path entirely. A deployment puts a reverse proxy in
 * this role, with the same three routes.
 *
 * `VITE_API_TARGET` points the proxy at an API somewhere other than this
 * machine's port 8000.
 *
 * **127.0.0.1, not localhost.** Windows tries `localhost` as IPv6 first, and
 * Docker Desktop's IPv6 forward can stall while IPv4 keeps answering: every
 * request then waited out a timeout and the console sat on "Restoring your
 * session" (seen 2026-12-09). Only the proxy's own hop changes; the browser
 * still talks to this server, so cookies are unaffected.
 */
const target = process.env.VITE_API_TARGET ?? "http://127.0.0.1:8000";
const proxy: Record<string, ProxyOptions> = {
  "/api": { target },
  "/socket.io": { target, ws: true },
  // The discovery document: the sign-in page reads the site's name from it, and
  // whether the server answers, before anyone has signed in.
  "/.well-known": { target },
};

// https://vite.dev/config/
export default defineConfig({
  // The browser tests run their own dev server beside the one you develop on.
  // Sharing one dependency cache, each re-optimised after a dependency change
  // and invalidated the other's, and the test page reloaded until it timed out.
  cacheDir: process.env.VITE_CACHE_DIR ?? "node_modules/.vite",
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  server: { proxy },
  preview: { proxy },
  // The manifest lets `scripts/check-bundle.mjs` find the entry chunk and what
  // it pulls in, for the load budget (NFR-PER-6).
  build: { manifest: true },
});
