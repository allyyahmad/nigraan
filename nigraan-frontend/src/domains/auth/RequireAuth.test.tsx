import { configureStore } from "@reduxjs/toolkit";
import { render, screen } from "@testing-library/react";
import { Provider } from "react-redux";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { baseApi } from "@/store/baseApi";
import type { Session } from "@/types";

import authReducer, { sessionStarted } from "./authSlice";
import { CHANGE_PASSWORD, RequireAuth } from "./RequireAuth";

/**
 * FR-M01-19 on the page: a person whose password an administrator set reaches
 * nothing but the change-password screen. The server refuses the rest anyway;
 * this keeps the page from trying.
 */

function signedIn(mustChange: boolean) {
  const store = configureStore({
    reducer: { auth: authReducer, [baseApi.reducerPath]: baseApi.reducer },
    middleware: (d) => d().concat(baseApi.middleware),
  });
  store.dispatch(
    sessionStarted({
      user: { user_id: "u1", role: "OPERATOR", full_name: "Rabia Test", must_change_password: mustChange },
      csrf_token: "csrf",
      access_expires_at: new Date(Date.now() + 15 * 60_000).toISOString(),
    } as unknown as Session),
  );
  return store;
}

function at(path: string, mustChange: boolean) {
  render(
    <Provider store={signedIn(mustChange)}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<RequireAuth />}>
            <Route path={CHANGE_PASSWORD} element={<p>change password screen</p>} />
            <Route path="/operator" element={<p>operator console</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </Provider>,
  );
}

describe("a password an administrator set", () => {
  it("sends the person to choose their own before anything else", () => {
    at("/operator", true);
    expect(screen.getByText("change password screen")).toBeInTheDocument();
    expect(screen.queryByText("operator console")).toBeNull();
  });

  it("lets everyone else through as before", () => {
    at("/operator", false);
    expect(screen.getByText("operator console")).toBeInTheDocument();
  });
});
