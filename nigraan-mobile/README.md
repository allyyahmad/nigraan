# Nigraan Mobile

Field guard app — **Module M11**. React Native, Expo SDK 51, Expo Router.
English and Urdu (right to left), on the real API.

## Run

```bash
pnpm install
pnpm start          # then open it in Expo Go (SDK 51) on an Android phone
pnpm run web        # a browser build, for a quick look
pnpm typecheck
```

**Expo Go must be the SDK 51 version** (<https://expo.dev/go>, choose SDK 51).
The Play Store's Expo Go follows the newest SDK and will not open this app.

**Where the server is.** Set it on the phone under **Settings > Server**:

| Where the phone is | Address |
|---|---|
| On the same WiFi as the server | `http://<the server's LAN IP>:8000/api/v1` |
| Anywhere, through the tunnel | `https://<public address>/api/v1` (`deploy/README.md`) |
| The Android emulator | `http://10.0.2.2:8000/api/v1` (the default) |

A build can carry it instead, with `EXPO_PUBLIC_API_URL`.

## Sign in

```text
guard@nigraan.example
nigraan-dev-1234
```

Any seeded field guard works; `make seed` prints them all. A guard whose
password was set by an administrator chooses a new one on the web console
first, or uses the invitation or reset link emailed to them.

## Try it end to end

1. Sign in as the guard and go **on duty**.
2. From the command console (`command@nigraan.example`), dispatch an incident to
   that guard. It arrives on the phone with a sound, live over the socket.
3. Open it: **Accept** (or **Cannot go**), **I am on scene**, **Resolve**.
4. **Panic**: press, and every other guard on duty is told.
5. With the app closed or the phone locked, dispatch again: the assignment
   arrives as a **push notification** (below), and tapping it opens it.
6. Turn the WiFi off and act on an assignment: it waits in the outbox shown on
   the home screen and goes when the connection is back.

## Push notifications

The server sends through Expo's push service, which hands Android messages to
FCM. The app registers its push address after sign-in and clears it on
sign-out; **Settings > Notifications** says whether push is on, and why not.

Push needs the app's **Expo project id** (`extra.eas.projectId` in `app.json`):

```bash
npx eas-cli login
npx eas-cli init    # creates the project and writes the id into app.json
```

That is enough for Expo Go. The installable app also needs the team's Firebase
project: `google-services.json` in this folder (git ignores it; `app.config.js`
uses it when present), the Firebase service-account key uploaded to Expo, then

```bash
npx eas-cli build --platform android --profile preview    # an APK to install
```

Every step, with where to click: `deploy/README.md`, "Push to the guard app".

## Layout

```text
app/
├── _layout.tsx                The store, the session, the socket, push, the lock
├── (auth)/login.tsx           Sign-in, with the language chosen first
└── (guard)/
    ├── index.tsx              Duty, the current assignment, the outbox
    ├── incident/[id].tsx      An assignment: map, place, the guard's three steps
    ├── panic.tsx  history.tsx  settings.tsx
components/                    ui.tsx (the shared pieces), the map, the lock screen,
                               the arrival alert, the outbox card
lib/
├── api.ts                     RTK Query against the real API (bearer tokens)
├── session.ts  authSlice.ts  secureStore.ts  biometric.ts  idleLock.ts
├── realtime.ts                The LAN socket: assignments, panics, acknowledgements
├── push.ts                    Push registration and opening a tapped notification
├── outbox.ts  actionId.ts     Actions kept on the phone until the server has them
├── location.ts                The position every 30 s while on duty
├── serverUrl.ts               Where the server is
└── i18n.tsx                   Every string, in English and Urdu
types/index.ts                 Domain types, mirroring docs/SRS_v2.md §7.1
```

## The idempotency contract

**Read this before touching any code that sends a guard action.**

A guard's action is written to the outbox (`lib/outbox.ts`) with its own
`client_action_id`, shown at once, and sent; if the connection drops it waits
and is sent again. If a request reaches the server but its answer is lost, the
retry would apply the transition a *second* time. `client_action_id` prevents
that: the server treats a repeated id as the same action and returns the
incident as it is (FR-M06-06, workflow C4).

The rule is **one id per logical user action**, made once with `newActionId()`
when the action is submitted and reused by every retry. Making a fresh id on a
retry defeats the whole mechanism: the server sees two distinct actions.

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
