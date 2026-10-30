import { configureStore } from "@reduxjs/toolkit";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { Provider } from "react-redux";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { baseApi } from "@/store/baseApi";
import type { Session } from "@/types";

import authReducer, { SESSION_END_DETAIL, sessionEnded, sessionStarted, signedOut } from "./authSlice";
import { SessionGuard } from "./SessionGuard";

/**
 * The session's limits on the page (FR-M01-16, FR-M01-17): the idle warning a
 * minute before a desk role is signed out, nothing of the kind for an
 * operator, and the twelve-hour notice five minutes before the end. The server
 * enforces both limits; these check that the page warns in time.
 */

function store(session: Partial<Session>) {
  const s = configureStore({
    reducer: { auth: authReducer, [baseApi.reducerPath]: baseApi.reducer },
    middleware: (d) => d().concat(baseApi.middleware),
  });
  s.dispatch(
    sessionStarted({
      user: { user_id: "u1", role: "SOCIETY_MANAGER", full_name: "Tariq Javed", must_change_password: false },
      csrf_token: "csrf",
      access_expires_at: new Date(Date.now() + 15 * 60_000).toISOString(),
      ...session,
    } as unknown as Session),
  );
  return s;
}

const inMs = (ms: number) => new Date(Date.now() + ms).toISOString();

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: false });
  vi.spyOn(globalThis, "fetch").mockImplementation(() =>
    Promise.resolve(new Response("{}", { status: 503 })),
  );
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("the idle warning (FR-M01-17)", () => {
  it("asks a minute before a desk role's session ends, and staying reports activity", async () => {
    const s = store({
      idle_expires_at: inMs(90_000),
      idle_minutes: 15,
      session_ends_at: inMs(11 * 3600_000),
    });
    render(
      <Provider store={s}>
        <SessionGuard />
      </Provider>,
    );
    expect(screen.queryByText("Still there?")).toBeNull();
    await act(() => vi.advanceTimersByTimeAsync(31_000));
    expect(screen.getByText("Still there?")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Stay signed in" }));
    await act(() => vi.advanceTimersByTimeAsync(0));
    expect(screen.queryByText("Still there?")).toBeNull();
    const calls = vi.mocked(fetch).mock.calls.map(([req]) => String((req as Request).url ?? req));
    expect(calls.some((u) => u.endsWith("/auth/session/activity"))).toBe(true);
  });

  it("reports held-back interaction instead of warning", async () => {
    const s = store({
      idle_expires_at: inMs(90_000),
      idle_minutes: 15,
      session_ends_at: inMs(11 * 3600_000),
    });
    render(
      <Provider store={s}>
        <SessionGuard />
      </Provider>,
    );
    // First interaction is reported at once; the next, inside the minute, is held back.
    fireEvent.keyDown(window, { key: "a" });
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    fireEvent.keyDown(window, { key: "b" });
    await act(() => vi.advanceTimersByTimeAsync(25_000));
    expect(screen.queryByText("Still there?")).toBeNull();
  });

  it("never runs for an operator, whose sessions do not end when idle", async () => {
    const s = store({ idle_expires_at: null, idle_minutes: null, session_ends_at: inMs(11 * 3600_000) });
    render(
      <Provider store={s}>
        <SessionGuard />
      </Provider>,
    );
    fireEvent.keyDown(window, { key: "a" });
    await act(() => vi.advanceTimersByTimeAsync(20 * 60_000));
    expect(screen.queryByText("Still there?")).toBeNull();
    expect(vi.mocked(fetch)).not.toHaveBeenCalled();
  });
});

describe("the twelve-hour notice (FR-M01-16)", () => {
  it("appears five minutes before the session ends", async () => {
    const s = store({ idle_expires_at: null, idle_minutes: null, session_ends_at: inMs(6 * 60_000) });
    render(
      <Provider store={s}>
        <SessionGuard />
      </Provider>,
    );
    expect(screen.queryByRole("status")).toBeNull();
    await act(() => vi.advanceTimersByTimeAsync(61_000));
    expect(screen.getByRole("status").textContent).toContain("twelve hours after you signed in");
  });
});

describe("why a session ended", () => {
  it("is kept through the sign-out for the sign-in page, and cleared by the next session", () => {
    const s = store({});
    s.dispatch(sessionEnded(SESSION_END_DETAIL["Session ended after inactivity"]));
    s.dispatch(signedOut());
    expect(s.getState().auth.ended).toBe("idle");
    s.dispatch(sessionStarted({ user: { role: "OPERATOR" }, csrf_token: "c" } as unknown as Session));
    expect(s.getState().auth.ended).toBeNull();
  });
});
