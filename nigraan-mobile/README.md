# Nigraan Mobile

Field guard app — **Module M11**. React Native + Expo Router.

## Run

```bash
pnpm install
pnpm exec expo start
```

Open the QR code in Expo Go. For a browser smoke test:

```bash
pnpm run web

# Type-check
pnpm exec tsc --noEmit
```

## Demo login

```text
guard@nigraan.io
guard123
```

## Smoke-test flow

1. Login as the guard.
2. On Home, confirm an active `Robbery` assignment appears.
3. Open the active assignment.
4. Tap `EN ROUTE - ACKNOWLEDGE`.
5. Tap `MARK ON SCENE`.
6. Tap `RESOLVE INCIDENT`.
7. Open the `PANIC` tab and send a panic alert.
8. Open Settings and confirm the offline queue count is visible.

## Layout

```
app/
├── _layout.tsx  index.tsx
├── (auth)/login.tsx
└── (guard)/
    ├── index.tsx              Home — duty toggle + active assignment
    ├── incident/[id].tsx      Detail + the three guard transitions
    ├── panic.tsx  history.tsx  settings.tsx
components/
├── DutyToggle · IncidentCard · PriorityBadge · StatusButton
└── IncidentMap.tsx            web fallback panel
    IncidentMap.native.tsx     react-native-maps
lib/
├── api.ts                     RTK Query + mock base query
├── mocks.ts                   Fixtures (ERD-shaped)
├── authSlice.ts  incidentSlice.ts  store.ts
├── offlineQueue.ts            AsyncStorage action queue
├── actionId.ts                Idempotency-key generator
└── secureStore.ts
types/index.ts                 Canonical domain types — mirrors SRS_v2 §7.1
```

## The idempotency contract

**Read this before touching any code that sends a guard action.**

Guard actions can be attempted live and, on failure, queued for retry. If a
request reaches the server but its response is lost, the queued retry would
apply the transition a *second* time. `client_action_id` prevents that: the
server treats a repeated id as a no-op and returns the current incident
(FR-M06-06, workflow C4).

The rule is **one id per logical user action**, generated with `newActionId()`
**before** the `try` block and reused by both the live call and the queued
retry:

```ts
const clientActionId = newActionId();   // ← before the try, not in the catch
try {
  await transitionIncident({ ...payload, client_action_id: clientActionId }).unwrap();
} catch {
  await enqueue('INCIDENT_TRANSITION', { ...payload, client_action_id: clientActionId });
}
```

Generating a fresh id inside the `catch` defeats the whole mechanism — the
server sees two distinct actions. `IncidentTransition.client_action_id` is
therefore **required**, not optional, so this cannot be forgotten silently.

`lib/api.ts`'s mock handler honours replay the same way the real M06 will, so
the offline path behaves correctly in development.

## Source-of-truth contract

`types/index.ts` mirrors `docs/SRS_v2.md` §7.1 and must not diverge from
`nigraan-frontend/src/types/index.ts`. In particular:

- The Tier-2 classifier assigns **4** classes. `Intrusion` is raised by a
  deterministic zone-and-schedule rule with **no model involvement** (BDR-003).
  Read `Incident.source` (`MODEL | ZONE_RULE | PANIC`) to tell them apart.
- `weapon_signal` raises an existing alert's priority by one level. It never
  raises an alert on its own (FR-M03-11).
- Guard transitions follow the canonical machine:
  `DISPATCHED → ACKNOWLEDGED → ON_SCENE → RESOLVED`.

**Update the v2 documents first** if any of this needs to change.

## Status

| Area | State |
|---|---|
| Screens, navigation, state machine | ✅ Built |
| Offline queue + idempotency keys | ✅ Client side complete |
| Real API | 🟡 Mocked — server swap in plan Phase 4 |
| Server-side idempotent replay | ⬜ Plan Phase 1 (backend `client_action_id`) |
| Urdu / RTL | ⬜ Plan Phase 6 |

Phase numbers refer to `docs/IMPLEMENTATION_PLAN.md` §5.
