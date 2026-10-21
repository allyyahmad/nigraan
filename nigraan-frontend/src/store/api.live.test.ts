// @vitest-environment node
//
// Node, not jsdom: these make real HTTP calls and assert nothing about the
// DOM. jsdom enforces CORS against its own page origin, so every request to
// the API failed the reachability probe and the whole file skipped — quietly,
// which is precisely the failure mode this file exists to end.
import { describe, expect, it } from "vitest";

import type { Camera, Incident, PaginatedIncidents, TokenPair, User } from "@/types";
import { toCameraViews, toViews } from "@/legacy/operator/view";

/**
 * The operator client against a **running API** — plan task 2.5.7.
 *
 * The eight tests this replaces asserted that the mock layer agreed with
 * itself. They passed for months while the base URL was missing `/api/v1`
 * (D34), the login response shape did not match the API's, and the `User` type
 * carried a `badge` field the backend has never returned. A green suite meant
 * the fixtures were consistent, which is not a property anybody needed.
 *
 * These hit `make demo`. They skip — loudly — when nothing is listening, rather
 * than falling back to a fixture, because a test that quietly stops testing is
 * the thing being fixed here.
 */

const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";
const PASSWORD = "nigraan-dev-1234";

/**
 * Probed at **module scope**, with top-level await.
 *
 * Not in `beforeAll`: `describe` bodies run at collection time, so `live()`
 * would read `reachable` before the hook had ever executed and skip the whole
 * file every run — which it did, silently, on the first version of this file.
 */
async function probe(): Promise<boolean> {
  try {
    const health = await fetch(API.replace("/api/v1", "/health"), {
      signal: AbortSignal.timeout(2000),
    });
    return health.ok;
  } catch {
    return false;
  }
}

const reachable = await probe();

let token = "";
if (reachable) {
  const res = await fetch(`${API}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: "operator@nigraan.example", password: PASSWORD }),
  });
  token = ((await res.json()) as TokenPair).access_token;
}

if (!reachable) {
  // Loud, so "10 skipped" is never mistaken for "10 passed".
  console.warn(`
  [api.live] no API at ${API} — every live test is skipped. Run \`make demo\`.
`);
}

const live = () => (reachable ? it : it.skip);
const auth = () => ({ Authorization: `Bearer ${token}` });

// ── The contract, as it actually answers ──────────────────────────────────

describe("auth", () => {
  live()("login returns tokens and no user", async () => {
    const res = await fetch(`${API}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: "operator@nigraan.example", password: PASSWORD }),
    });
    expect(res.status).toBe(200);

    const body = await res.json();
    expect(body).toHaveProperty("access_token");
    expect(body).toHaveProperty("refresh_token");
    // The old mock returned a `user` here and the client read it. The API does
    // not: a bearer client (the mobile app) follows up with `/auth/me`, and the
    // web signs in through `/auth/session`, which returns the user.
    expect(body).not.toHaveProperty("user");
  });

  live()("me returns the role the router gates on", async () => {
    const res = await fetch(`${API}/auth/me`, { headers: auth() });
    expect(res.status).toBe(200);

    const me = (await res.json()) as User;
    expect(me.role).toBe("OPERATOR");
    // Not `badge`. The mock invented that name and the type mirrored it.
    expect(me).toHaveProperty("badge_number");
  });

  live()("a request without a token is refused", async () => {
    const res = await fetch(`${API}/auth/me`);
    expect(res.status).toBe(401);
  });
});

describe("incidents", () => {
  live()("the queue comes back paginated with the seeded incidents", async () => {
    const res = await fetch(`${API}/incidents?page_size=100`, { headers: auth() });
    expect(res.status).toBe(200);

    const page = (await res.json()) as PaginatedIncidents;
    expect(page.total).toBeGreaterThanOrEqual(12);
    expect(page.items.length).toBeGreaterThan(0);
  });

  live()("every field the operator surface renders is actually present", async () => {
    // The six from task 2.5.5. Each backs a MUST requirement, and each was
    // absent from the fixture the UI was built against — so the UI could not
    // have shown them even if it had tried.
    const page = (await fetch(`${API}/incidents?page_size=1`, { headers: auth() }).then((r) =>
      r.json(),
    )) as PaginatedIncidents;
    const incident = page.items[0] as Incident;

    for (const field of [
      "source",
      "auto_verified",
      "is_stale",
      "weapon_signal",
      "contributing_sources",
      "unassignable",
      "event_onset_time",
      "created_at",
      "updated_at",
    ]) {
      expect(incident, `missing ${field}`).toHaveProperty(field);
    }
  });

  live()("all eight statuses are filterable, not three", async () => {
    /**
     * Asserted by **filtering**, not by counting what happens to be on page one.
     *
     * The first version required six distinct statuses among the first hundred
     * rows. That held against a fresh seed and stopped holding the moment
     * anything created incidents in bulk — the spread got pushed off the page
     * and the test failed for a reason that had nothing to do with the property
     * it was defending. Filtering each status asks the real question: does the
     * API accept all eight as legitimate values, where the fixture's union had
     * three?
     */
    const statuses = [
      "DETECTED",
      "PENDING_VERIFICATION",
      "VERIFIED",
      "DISPATCHED",
      "ACKNOWLEDGED",
      "ON_SCENE",
      "RESOLVED",
      "DISMISSED",
    ];

    for (const status of statuses) {
      const res = await fetch(`${API}/incidents?status=${status}&page_size=1`, {
        headers: auth(),
      });
      expect(res.status, `status=${status} was refused`).toBe(200);
    }

    // And a value outside the union is refused rather than ignored.
    const bogus = await fetch(`${API}/incidents?status=ARCHIVED`, { headers: auth() });
    expect(bogus.status).toBe(422);
  });

  live()("a malformed filter is refused rather than 500ing", async () => {
    const res = await fetch(`${API}/incidents?priority=URGENT`, { headers: auth() });
    expect(res.status).toBe(422);
  });
});

describe("cameras", () => {
  live()("statuses use the backend's vocabulary", async () => {
    const cameras = (await fetch(`${API}/cameras`, { headers: auth() }).then((r) => r.json())) as Camera[];
    expect(cameras.length).toBeGreaterThan(0);

    for (const camera of cameras) {
      // Not "online" / "offline" / "degraded", which is what the fixture used
      // and what `StatusDot` keyed its colours on.
      expect(["HEALTHY", "DEGRADED", "OFFLINE"]).toContain(camera.status);
    }
  });
});

// ── The view layer, against real rows ─────────────────────────────────────

describe("the view layer", () => {
  live()("resolves camera names from the cameras query", async () => {
    const [page, cameras] = await Promise.all([
      fetch(`${API}/incidents?page_size=20`, { headers: auth() }).then(
        (r) => r.json() as Promise<PaginatedIncidents>,
      ),
      fetch(`${API}/cameras`, { headers: auth() }).then((r) => r.json() as Promise<Camera[]>),
    ]);

    const views = toViews(page.items, cameras);
    expect(views.length).toBeGreaterThan(0);

    const named = views.filter((v) => cameras.some((c) => c.camera_id === v.camera_id));
    expect(named.length).toBeGreaterThan(0);
    for (const view of named) {
      // A real name, not the id fallback.
      expect(view.cameraName).not.toBe(view.camera_id.slice(0, 8));
    }
  });

  live()("projects cameras onto the site map from real coordinates", async () => {
    const cameras = (await fetch(`${API}/cameras`, { headers: auth() }).then((r) => r.json())) as Camera[];

    const views = toCameraViews(cameras, []);
    expect(views.length).toBe(cameras.length);
    for (const view of views) {
      expect(Number.isFinite(view.mapX)).toBe(true);
      expect(Number.isFinite(view.mapY)).toBe(true);
      expect(view.mapX).toBeGreaterThanOrEqual(0);
      expect(view.mapY).toBeGreaterThanOrEqual(0);
    }
    // Distinct coordinates must not collapse to one point.
    expect(new Set(views.map((v) => `${Math.round(v.mapX)},${Math.round(v.mapY)}`)).size).toBeGreaterThan(1);
  });
});
