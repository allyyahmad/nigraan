# Nigraan Frontend

Canonical web frontend for Nigraan — hosts the **Operator Surveillance Dashboard (M07)**, **Security Command Dashboard (M08)**, **Admin Panel (M13)**, and **Crime Analytics + Chatbot (M09 + M12)** behind role-gated routes.

## Stack (locked per `docs/SCOPE_v2.md` §14.2)

- **React 19** + **Vite 7** + **TypeScript 5.9**
- **Redux Toolkit + RTK Query** — single store covering client state + server-state cache + async thunks (replaces React Query + axios)
- **Tailwind CSS 3** + shadcn/Radix primitives — dark surveillance theme
- **socket.io-client 4** — real-time alert push (Phase 0: stub; Phase 2 of milestone-2: wired)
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
| operator@nigraan.local | OPERATOR | `/operator` |
| command@nigraan.local | SECURITY_COMMAND | `/command` |
| admin@nigraan.local | ADMIN | `/admin` |
| manager@nigraan.local | SOCIETY_MANAGER | `/analytics` |
| guard@nigraan.local | FIELD_GUARD | redirected (guards use the mobile app) |

The `VITE_USE_MOCKS=true` env var (default) routes API calls through `src/mocks/`. Set `VITE_USE_MOCKS=false` and `VITE_API_URL=http://localhost:8000` after milestone 2 to talk to the real FastAPI backend.

## Project layout

```
src/
├── App.tsx                      Route map (role-gated)
├── main.tsx                     Provider + StrictMode
├── components/
│   └── RequireAuth.tsx          Role-checking route guard
├── pages/
│   ├── LoginPage.tsx            M01 login
│   ├── OperatorPage.tsx         M07 shell (Phase 1 fills it)
│   └── PlaceholderPage.tsx      M08/M13/M09 stubs
├── store/                       Redux Toolkit
│   ├── index.ts                 store + typed hooks
│   ├── baseApi.ts               RTK Query base API + cache tags
│   ├── authSlice.ts             session state (persisted to localStorage)
│   ├── uiSlice.ts               grid layout, popups, sound, banners
│   └── api/
│       └── authApi.ts           M01 login + me endpoints (mock today, FastAPI later)
├── types/index.ts               Canonical domain types — mirrors SRS_v2 §7.1
├── mocks/auth.ts                Phase-0 mock auth provider
├── lib/
│   ├── utils.ts                 cn() + role→home-route map
│   └── socket.ts                Socket.IO client singleton (lazy)
└── test/setup.ts                Vitest setup
```

## Source-of-truth contract

The TypeScript unions in `src/types/index.ts` are **load-bearing**: they encode the 5 roles (locked per IDEA §5) and the 8-state incident machine (locked per FR-M06-02). `src/types/index.test.ts` will fail at build time if anyone removes a value. **Update the v2 docs first** if you genuinely need to change either.
