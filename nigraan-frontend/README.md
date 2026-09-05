# Nigraan Frontend

Canonical web frontend for Nigraan. Hosts the **Operator Surveillance Dashboard + Zone Editor (M07)**, **Security Command Dashboard (M08)**, **Crime Analytics (M09)**, **Security Intelligence Assistant (M12)** and **Admin Panel (M13)** behind role-gated routes.

Today M07 is built; M08 / M09 / M13 are placeholder routes (see [Status](#status)).

## Stack (locked per `docs/SCOPE_v2.md` §14.2)

- **React 19** + **Vite 7** + **TypeScript 5.9**
- **Redux Toolkit + RTK Query** — single store covering client state + server-state cache + async thunks (replaces React Query + axios)
- **Tailwind CSS 3** + shadcn/Radix primitives — dark surveillance theme
- **socket.io-client 4** — real-time alert push (currently a stub; wired in plan Phase 2)
- **react-router-dom 7** — role-aware routing
- **Recharts** + **HLS.js** — analytics + evidence playback
- **Vitest** + **@testing-library/react** — tests
- **pnpm 10.33+** — package manager (do not switch to npm/bun without team consensus)

## Running

```bash
# Install (first time, or after pulling)
pnpm install

# Dev server — http://localhost:5173
pnpm dev

# Type-check
pnpm exec tsc -b --noEmit

# Production build → dist/
pnpm build

# Tests (Vitest)
pnpm test
pnpm test:watch
```

## Demo accounts (mock auth, password `demo`)

| Email | Role | Lands on |
|---|---|---|
| operator@nigraan.example | OPERATOR | `/operator` |
| command@nigraan.example | SECURITY_COMMAND | `/command` |
| admin@nigraan.example | ADMIN | `/admin` |
| manager@nigraan.example | SOCIETY_MANAGER | `/analytics` |
| guard@nigraan.example | FIELD_GUARD | redirected (guards use the mobile app) |

The guard account defaults to `language: 'UR'` so the Urdu/RTL path stays exercised in development rather than rotting until someone remembers it.

`VITE_USE_MOCKS=true` (default) routes API calls through `src/mocks/`. Set `VITE_USE_MOCKS=false` and `VITE_API_URL=http://localhost:8000/api/v1` to talk to the real FastAPI backend.

## Project layout

```
src/
├── App.tsx                       Route map (role-gated)
├── main.tsx                      Providers + StrictMode
├── index.css                     Theme tokens
├── components/
│   ├── RequireAuth.tsx           Role-checking route guard
│   ├── NavLink.tsx  ThemeToggle.tsx
│   └── ui/                       shadcn/Radix primitives
├── contexts/
│   ├── AuthContext.tsx           Session context
│   └── PreferencesContext.tsx    Sound, density, theme prefs
├── modules/operator/             M07 — the built surface
│   ├── CameraGrid · CameraTile · FocusedCameraDialog
│   ├── AlertQueue · AlertPopup · AlertsOverview · PriorityBadge
│   ├── EvidencePanel · UnmaskRequestDialog
│   ├── PersonTrailView · TrailPolylineMap · IncidentTimeline
│   ├── DismissReasonSheet · DismissalRateBanner
│   ├── GatekeeperFunnel · SystemStatus · StatusBar · StatusDot
│   ├── Header · Sidebar · UserMenu · NotificationsMenu · Settings
│   ├── CommandPalette · OfflineBanner
│   └── utils.ts
├── pages/
│   ├── LandingPage.tsx  LoginPage.tsx  OperatorPage.tsx
│   ├── PlaceholderPage.tsx       M08 / M09 / M13 routes
│   └── NotFound.tsx
├── store/                        Redux Toolkit
│   ├── index.ts                  store + typed hooks
│   ├── baseApi.ts                RTK Query base API + cache tags
│   ├── authSlice.ts              session state (persisted to localStorage)
│   ├── uiSlice.ts                grid layout, popups, sound, banners
│   └── api/authApi.ts            M01 login + me (mock today, FastAPI later)
├── hooks/
│   ├── useLiveAlerts.ts          Socket.IO subscription + simulate() helper
│   ├── useAlertSound.ts  useHls.ts  useTheme.ts  use-mobile  use-toast
├── lib/
│   ├── socket.ts                 Socket.IO client singleton (lazy)
│   ├── utils.ts                  cn() + role→home-route map
│   └── theme.ts
├── data/mock.ts                  UI-shaped camera/alert fixtures
├── mocks/                        API-shaped fixtures
│   ├── auth.ts                   Mock auth provider
│   └── notifications.ts
├── types/
│   ├── index.ts                  Canonical domain types — mirrors SRS_v2 §7.1
│   └── index.test.ts             Contract tests (see below)
└── test/setup.ts
```

> **Two mock layers, deliberately.** `data/mock.ts` holds **UI-shaped** fixtures (its `Camera` has `thumbnail`, `mapX`, `fps`) that exist to render the grid. `mocks/` holds **API-shaped** fixtures matching the ERD. Only the latter must satisfy the source-of-truth contract below; the former is presentation scaffolding and will be replaced by real streams.

## Source-of-truth contract

`src/types/index.ts` mirrors **`docs/SRS_v2.md` §7.1** and must not diverge. `src/types/index.test.ts` fails the build if anyone breaks one of these:

| Pinned | Locked by |
|---|---|
| `Role` has exactly 5 members | IDEA §5 |
| `IncidentStatus` has the 8 canonical states | FR-M06-02 |
| **`ModelCrimeClass` has exactly 4 members — `Intrusion` is not one of them** | BDR-003 |
| `CrimeClass` = the 4 model classes + rule-raised `Intrusion` | BDR-003 |
| `IncidentSource` = `MODEL` \| `ZONE_RULE` \| `PANIC` | ERD §7.1 |

The third row is the one to understand before touching this file. The Tier-2 classifier assigns **four** classes; Intrusion is raised by a deterministic zone-and-schedule rule with no model involvement. Read `Incident.source` to tell them apart — never infer origin from the class.

**If you genuinely need to change any of the above, update the v2 documents first.** The test failing is the system working.

## Status

| Module | State |
|---|---|
| M01 Auth | ✅ Login, role routing, session persistence (mock backend) |
| M07 Operator Dashboard | ✅ Built — camera grid, alert queue, evidence, trails, dismissal flow, funnel |
| M07 Zone Editor | ⬜ Plan Phase 3 |
| M08 Command Dashboard | ⬜ Placeholder route — plan Phase 4 |
| M09 Analytics · M12 Assistant | ⬜ Placeholder route — plan Phase 6 |
| M13 Admin Panel | ⬜ Placeholder route — plan Phase 6 |
| Real-time (Socket.IO) | 🟡 Client stub; server + handshake auth in plan Phase 2 |
| Urdu / RTL | ⬜ Plan Phase 6 |

Phase numbers refer to `docs/IMPLEMENTATION_PLAN.md` §5.
