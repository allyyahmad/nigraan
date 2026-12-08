import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useServerPresence } from "./useServerPresence";

/**
 * What the sign-in page says about the server before anyone signs in: which
 * system it is, and whether it answers. Anything that is not Nigraan's own
 * discovery document reads as unreachable, because a captive portal or a
 * router's page also answers on the network and is not this system.
 */

function answer(response: () => Promise<Response>) {
  vi.stubGlobal("fetch", vi.fn(response));
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("the server's presence", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("is reachable, with the site's name, when Nigraan's discovery document answers", async () => {
    answer(async () => json({ service: "nigraan", site: "Gulberg Greens edge server", role: "edge" }));
    const { result } = renderHook(() => useServerPresence());
    expect(result.current.state).toBe("checking");
    await waitFor(() =>
      expect(result.current).toEqual({
        state: "reachable",
        site: "Gulberg Greens edge server",
        emailReset: false,
      }),
    );
  });

  it("says when a forgotten password can be reset by email", async () => {
    answer(async () =>
      json({ service: "nigraan", site: "Gulberg Greens edge server", password_reset: "email" }),
    );
    const { result } = renderHook(() => useServerPresence());
    await waitFor(() => expect(result.current).toMatchObject({ state: "reachable", emailReset: true }));
  });

  it("is unreachable when something other than Nigraan answers", async () => {
    answer(async () => json({ hello: "router" }));
    const { result } = renderHook(() => useServerPresence());
    await waitFor(() => expect(result.current.state).toBe("unreachable"));
  });

  it("is unreachable when the server errors or nothing answers", async () => {
    answer(async () => json({ detail: "bad gateway" }, 502));
    const failing = renderHook(() => useServerPresence());
    await waitFor(() => expect(failing.result.current.state).toBe("unreachable"));

    answer(async () => {
      throw new TypeError("Failed to fetch");
    });
    const silent = renderHook(() => useServerPresence());
    await waitFor(() => expect(silent.result.current).toEqual({ state: "unreachable", site: null }));
  });
});
