import { configureStore } from "@reduxjs/toolkit";
import { act, render } from "@testing-library/react";
import { Provider } from "react-redux";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "@/domains/auth/api";
import authReducer, { sessionStarted } from "@/domains/auth/authSlice";
import { baseApi } from "@/store/baseApi";
import type { Session } from "@/types";

/**
 * The realtime service's recovery (FR-M01-14, FR-M01-13), with the socket and
 * the API faked: the five-minute sweep closes a socket whose token expired, and
 * the console must renew its session and reconnect, or sign out if there is no
 * session left. socket.io does not reconnect on its own after a server-side
 * close, which is why this exists.
 */

const fake = vi.hoisted(() => {
  const handlers = new Map<string, Set<(...args: unknown[]) => void>>();
  return {
    handlers,
    connected: false,
    connect: vi.fn(),
    disconnect: vi.fn(),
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

vi.mock("./socket", async (original) => ({
  ...(await original<typeof import("./socket")>()),
  getSocket: () => fake,
  connectSocket: () => fake.connect(),
  disconnectSocket: () => fake.disconnect(),
}));

const { useRealtimeConnection } = await import("./useRealtime");

const session = {
  user: { user_id: "u1", role: "OPERATOR", full_name: "Ayesha Khan" },
  csrf_token: "csrf",
  access_expires_at: new Date(Date.now() + 15 * 60_000).toISOString(),
} as unknown as Session;

function storeSignedIn() {
  const store = configureStore({
    reducer: { auth: authReducer, [baseApi.reducerPath]: baseApi.reducer },
    middleware: (d) => d().concat(baseApi.middleware),
  });
  store.dispatch(sessionStarted(session));
  return store;
}

function Mount() {
  useRealtimeConnection();
  return null;
}

/** The API, as far as recovery touches it: GET /auth/session and the refresh. */
const calls: string[] = [];
function serve(sessionAlive: boolean) {
  calls.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(input instanceof Request ? input.url : String(input), "http://localhost");
      calls.push(url.pathname);
      if (url.pathname.endsWith("/auth/session") && sessionAlive) {
        return new Response(JSON.stringify(session), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ detail: "Invalid or expired refresh token" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}

describe("the realtime service recovers what socket.io will not", () => {
  beforeEach(() => {
    fake.handlers.clear();
    fake.connect.mockClear();
    fake.disconnect.mockClear();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("renews the session and reconnects after the server closes the socket", async () => {
    serve(true);
    const store = storeSignedIn();
    render(
      <Provider store={store}>
        <Mount />
      </Provider>,
    );
    expect(fake.connect).toHaveBeenCalledTimes(1);

    await act(async () => {
      fake.fire("disconnect", "io server disconnect");
      await vi.waitFor(() => expect(fake.connect).toHaveBeenCalledTimes(2));
    });
    expect(store.getState().auth.status).toBe("signedIn");
  });

  it("signs out instead when the session is gone (revocation)", async () => {
    serve(false);
    const store = storeSignedIn();
    render(
      <Provider store={store}>
        <Mount />
      </Provider>,
    );

    await act(async () => {
      fake.fire("disconnect", "io server disconnect");
      await vi.waitFor(() => expect(store.getState().auth.status).toBe("signedOut"));
    });
    // Signed out because the server said so: the session check and the refresh were both refused.
    expect(calls).toEqual(["/api/v1/auth/session", "/api/v1/auth/session/refresh"]);
    expect(fake.connect).toHaveBeenCalledTimes(1);
  });

  it("still recovers a server-side close that follows a refused handshake", async () => {
    // An API restart refuses the handshake once; a revocation seconds later
    // closes the socket. One shared limit used to swallow the second, so the
    // console never noticed the revocation (FR-M01-13).
    serve(true);
    render(
      <Provider store={storeSignedIn()}>
        <Mount />
      </Provider>,
    );

    await act(async () => {
      fake.fire("connect_error", new Error("refused"));
      await vi.waitFor(() => expect(fake.connect).toHaveBeenCalledTimes(2));
    });
    await act(async () => {
      fake.fire("disconnect", "io server disconnect");
      await vi.waitFor(() => expect(fake.connect).toHaveBeenCalledTimes(3));
    });
    expect(calls.filter((c) => c === "/api/v1/auth/session")).toHaveLength(2);
  });

  it("checks once more when a close arrives while a renewal is under way", async () => {
    serve(true);
    render(
      <Provider store={storeSignedIn()}>
        <Mount />
      </Provider>,
    );

    await act(async () => {
      fake.fire("disconnect", "io server disconnect");
      fake.fire("disconnect", "io server disconnect");
      await vi.waitFor(() => expect(calls.filter((c) => c === "/api/v1/auth/session")).toHaveLength(2));
    });
  });

  it("retries a handshake that keeps being refused at most once in thirty seconds", async () => {
    serve(true);
    render(
      <Provider store={storeSignedIn()}>
        <Mount />
      </Provider>,
    );

    await act(async () => {
      fake.fire("connect_error", new Error("refused"));
      await vi.waitFor(() => expect(fake.connect).toHaveBeenCalledTimes(2));
    });
    act(() => fake.fire("connect_error", new Error("refused")));
    await new Promise((r) => setTimeout(r, 50));
    expect(fake.connect).toHaveBeenCalledTimes(2);
    expect(calls.filter((c) => c === "/api/v1/auth/session")).toHaveLength(1);
  });

  it("leaves an ordinary network drop to socket.io's own reconnection", async () => {
    serve(true);
    const fetchSpy = globalThis.fetch as unknown as ReturnType<typeof vi.fn>;
    render(
      <Provider store={storeSignedIn()}>
        <Mount />
      </Provider>,
    );
    act(() => fake.fire("disconnect", "transport close"));
    await new Promise((r) => setTimeout(r, 50));
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(calls).toEqual([]);
    expect(fake.connect).toHaveBeenCalledTimes(1);
  });
});
