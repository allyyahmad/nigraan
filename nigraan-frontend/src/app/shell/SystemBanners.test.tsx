import { configureStore } from "@reduxjs/toolkit";
import { act, render, screen } from "@testing-library/react";
import { Provider } from "react-redux";
import { afterEach, describe, expect, it, vi } from "vitest";

import "@/domains/auth/api";
import authReducer, { sessionStarted } from "@/domains/auth/authSlice";
import { baseApi } from "@/store/baseApi";
import type { Session } from "@/types";

/**
 * The partition banner follows the link live (FR-M07-11, NFR-PART-3): when B12's
 * probe changes state the server broadcasts `system:uplink`, and an open screen
 * shows the banner, then clears it, without a reload. The socket is faked here;
 * the server half, from the probe to a real socket, is tested in the backend's
 * `test_uplink.py`.
 */

const fake = vi.hoisted(() => {
  const handlers = new Map<string, Set<(...args: unknown[]) => void>>();
  return {
    handlers,
    connected: true,
    connect: () => undefined,
    disconnect: () => undefined,
    on(event: string, fn: (...args: unknown[]) => void) {
      if (!handlers.has(event)) handlers.set(event, new Set());
      handlers.get(event)!.add(fn);
    },
    off(event: string, fn: (...args: unknown[]) => void) {
      handlers.get(event)?.delete(fn);
    },
    fire(event: string, ...args: unknown[]) {
      for (const fn of handlers.get(event) ?? []) fn(...args);
    },
  };
});

vi.mock("@/realtime/socket", async (original) => ({
  ...(await original<typeof import("@/realtime/socket")>()),
  getSocket: () => fake,
  connectSocket: () => undefined,
  disconnectSocket: () => undefined,
}));

const { useRealtimeConnection } = await import("@/realtime/useRealtime");
const { SYSTEM_UPLINK } = await import("@/realtime/socket");
const { SystemBanners } = await import("./SystemBanners");

const session = {
  user: { user_id: "u1", role: "OPERATOR", full_name: "Ayesha Khan" },
  csrf_token: "csrf",
  access_expires_at: new Date(Date.now() + 15 * 60_000).toISOString(),
} as unknown as Session;

/** The API as the banners see it, with the link's state set by the test. */
let link: "up" | "down" = "up";
function serve() {
  const json = (body: unknown) =>
    new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const { pathname } = new URL(input instanceof Request ? input.url : String(input));
      if (pathname.endsWith("/system/status")) {
        return json({
          uplink: { state: link, since: "2026-10-15T22:02:00Z", checked_at: "2026-10-15T22:14:00Z" },
        });
      }
      if (pathname.endsWith("/incidents")) return json({ items: [], total: 0, page: 1, page_size: 3 });
      return json([]);
    }),
  );
}

function Screen() {
  useRealtimeConnection();
  return <SystemBanners />;
}

describe("the partition banner", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("appears and clears on system:uplink, without a reload", async () => {
    link = "up";
    serve();
    const store = configureStore({
      reducer: { auth: authReducer, [baseApi.reducerPath]: baseApi.reducer },
      middleware: (d) => d().concat(baseApi.middleware),
    });
    store.dispatch(sessionStarted(session));
    render(
      <Provider store={store}>
        <Screen />
      </Provider>,
    );
    await vi.waitFor(() =>
      expect(store.getState().api.queries["systemStatus(undefined)"]?.status).toBe("fulfilled"),
    );
    expect(screen.queryByText(/Internet link down/)).toBeNull();

    link = "down";
    act(() => fake.fire(SYSTEM_UPLINK, { state: "down" }));
    expect(await screen.findByText("Internet link down. Running on the local network.")).toBeVisible();

    link = "up";
    act(() => fake.fire(SYSTEM_UPLINK, { state: "up" }));
    await vi.waitFor(() => expect(screen.queryByText(/Internet link down/)).toBeNull());
  });
});
