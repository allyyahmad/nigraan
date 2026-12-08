# Nigraan

Edge-AI CCTV surveillance for Pakistani gated housing societies. Turns an existing camera install into an active decision-support system that detects incidents, triages them, and gets a guard to the right place — **running on a commodity mini-PC with no GPU on site and no cloud dependency for any core function**.

Final Year Project · BS Data Science · COMSATS University Islamabad.

---

## Repository layout

```
nigraan/
├── docs/                 The document chain — the source of truth (start here)
├── archive/              Superseded v1 documents + the source SDS. Frozen.
│
├── nigraan-backend/      FastAPI · PostgreSQL · Redis · MinIO · Celery
├── nigraan-ai/           Research, training, model export → .onnx
├── nigraan-frontend/     React + Vite — operator, command, analytics, admin
└── nigraan-mobile/       React Native + Expo — the guard app
```

Each package has its own README covering setup, layout and status. Read that one before working in it.

| Package | What it is | Language |
|---|---|---|
| [`nigraan-backend/`](nigraan-backend/README.md) | API, incident lifecycle, and (from plan Phase 2) the detection pipeline | Python 3.11 |
| [`nigraan-ai/`](nigraan-ai/README.md) | Notebooks and training scripts. **Produces `.onnx`; runs nothing in production** | Python 3.11 |
| [`nigraan-frontend/`](nigraan-frontend/README.md) | Web surfaces behind role-gated routes | TypeScript · React 19 |
| [`nigraan-mobile/`](nigraan-mobile/README.md) | Field guard app | TypeScript · Expo |

## Documentation

`docs/` is the contract. Code that disagrees with it is a defect in the code.

| Document | What it answers |
|---|---|
| `IDEA.md` | What we are building and why · team split · datasets · risks |
| `SCOPE_v2.md` | Scope boundaries · business objectives · module index · success criteria |
| `SRS_v2.md` | Functional requirements · ERD · NFRs · **decision records (Appendices A–B)** |
| `MODULES_v2.md` | Per-module deep specs — APIs, schemas, internal classes, effort |
| `WORKFLOW_v2.md` | Behavioural workflows — sequence, activity, state |
| `TECH_STACK_REVIEW.md` | Every technology choice, and the alternatives rejected |
| `IMPLEMENTATION_PLAN.md` | **Current state, drift register, phased plan** — read before writing code |
| `DEMO_SCRIPT.md` | The rehearsed walkthrough. **Only steps that have been run go in** |
| `SDS_UPDATE_PLAN.md` | Change list for the Word SDS deliverable |
| `../deploy/README.md` | **Reaching the system from outside** (Cloudflare Tunnel), **email** (Mailpit, Brevo) and **push** to the guard app (Expo, Firebase): every setting, and the steps once the domain is bought |

**If you need to change a contract, change the document first.** The decision records in `SRS_v2.md` Appendix B exist so that "why is it built this way?" has an answer that outlives the conversation.

## Getting started

Prerequisites: **Docker** (running), **GNU Make**, **Node 20+** (CI builds on 24), **pnpm 10**, and **Python 3.11** if you want to run the backend outside a container.

On Windows: `winget install ezwinports.make`, then open a new terminal. Docker Desktop needs WSL2 — `wsl --install --no-distribution` from an elevated prompt, then reboot.

### The backend stack — one command

```bash
git clone <repo> && cd nigraan
make demo
```

That builds the image, starts the whole stack — Postgres 15, Redis 7 (AOF on),
MinIO, the API, the Celery worker, the Triage consumer, the escalation clock and
the RTSP simulator — waits until **every service reports healthy**, runs the
migrations and prints the URLs.

*(The count is deliberately not written down here: it has changed twice in one
phase, and a stale number is worse than none.)* No `.env` needed — every value is already defaulted. Copy
`.env.example` to `.env` only to resolve a port collision.

```bash
make help        # every target, grouped
make ps          # service status and health
make logs        # follow all services
make migrate     # alembic upgrade head
make reseed      # wipe demo data and reload it
make test        # pytest inside the container
make down        # stop, keep the data
make nuke        # stop and DESTROY the volumes
```

Every email the system sends (invitations, password resets, alert emails)
lands in **Mailpit**, a web inbox at <http://localhost:8025>, and nothing
reaches a real mailbox.

To try the console from a phone on mobile data, or anywhere off the LAN:

```bash
python scripts/public_access.py quick    # prints a https://….trycloudflare.com address
python scripts/public_access.py stop
```

The permanent address, real email and push to the guard app are set up in
`.env`; [`deploy/README.md`](deploy/README.md) has every step.

It also loads demo data — 5 accounts (one per role), 8 cameras, 3 zones and 12 incidents
covering every status. Sign in as `operator@nigraan.example` with password
`nigraan-dev-1234`. Seeding is idempotent, so `make demo` is safe to re-run;
`make reseed` wipes and reloads.

### The JavaScript packages

Not containerised; they run on the host against the API on `:8000`.

```bash
pnpm install                      # root tooling — installs the git hooks
pnpm -C nigraan-frontend install && pnpm -C nigraan-frontend dev
pnpm -C nigraan-mobile install && pnpm -C nigraan-mobile start
```

### The backend without Docker

Occasionally useful for a debugger. Needs Postgres and Redis reachable at the
defaults in `app/core/config.py` — `make up` provides both, since their ports
are published.

```bash
cd nigraan-backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head && uvicorn app.main:app --reload
```

## Working in this repo

```bash
pnpm run verify      # typecheck + lint + test across the JS packages
pnpm run typecheck
pnpm run test
pnpm run format      # prettier
```

**Commits** follow [Conventional Commits](https://www.conventionalcommits.org/) — `feat(m03): add zone rule engine`. Types are enforced by a commit-msg hook; scopes are free-form (module ids like `m03`, or package names, are the useful convention).

**Hooks**, installed by `pnpm install` at the root:

| Hook | Runs |
|---|---|
| `pre-commit` | prettier + eslint on **staged files only** |
| `commit-msg` | commitlint |
| `pre-push` | typecheck + tests |

Linting staged files only is deliberate: new and changed code must be clean, while pre-existing debt in files you did not open cannot block you.

### Known lint debt

**Three errors remain**, all predating this tooling. `pnpm run verify` does **not** run lint — it runs typecheck and tests, matching the `pre-push` hook. Use `pnpm run verify:full` to include lint.

**CI does not run lint at all.** A check that can never pass trains everyone to ignore red, so rather than ship a permanently-failing job the debt is tracked here instead. Once the list below is empty, add `pnpm lint` as a step in the frontend CI job.

| Rule | Where | Why it's still open |
|---|---|---|
| `react-hooks/set-state-in-effect` ×2 | `use-mobile`, `useHls` | React 19 rules flagging real cascading-render patterns. Each needs a behavioural fix, not a mechanical one — `useSyncExternalStore` for both, which is how `useLiveIncidents` was fixed |
| `react-refresh/only-export-components` ×1 | `PreferencesContext` | Exports a hook beside a component. Fixing means splitting the file and updating imports |

**Two were cleared during the Phase 2.5 rebuild**, because the pre-commit hook
lints staged files and both were in the changeset — which is the policy working
as intended. `DismissReasonSheet` reset its form with `setState` in an effect
and now remounts on a `key`; `IncidentTimeline`'s helper moved to `timeline.ts`
so the component file exports only components.

These are worth doing properly rather than quickly. Fix them when you next touch those files, then add lint to CI as a blocking step.

`src/components/ui/` is excluded from linting — those are shadcn primitives, regenerated rather than maintained.

## Design decisions worth knowing before you write code

These are the ones most often violated by accident. Each has a decision record in `SRS_v2.md` Appendix B.

1. **Tier-1 is a binary screener.** It returns a probability — *"is this worth spending compute on?"* — never a crime class. (BDR-002)
2. **Intrusion is not a model output.** It comes from a deterministic zone-and-schedule rule. The learned classifier has **four** classes. Read `Incident.source` to tell them apart. (BDR-003)
3. **Detection events go over Redis Streams with a consumer group**, consumed by a dedicated process — not pub/sub inside a web worker. *(Config hot-reload is still correctly pub/sub.)* (BDR-004)
4. **The assistant never composes SQL.** It picks a pre-written parameterised template and fills slots. (BDR-005)
5. **A weapon signal never raises an alert alone** — it raises an existing alert's priority by one level. (BDR-007)
6. **Client-originated state changes carry a `client_action_id`.** One id per logical action, reused across offline retries, so a lost response cannot apply a transition twice. (FR-M06-06)

And one rule with no decision record, because it is a bug that already happened rather than a choice anyone made:

> **Every `sa.Enum` column passes `values_callable=enum_values`.** SQLAlchemy persists enum *member names* by default, so `CrimeClass.FIGHTING = "Fighting"` is written as `'FIGHTING'` — into a Postgres type whose labels are the values. This made **every incident insert fail** until it was fixed. `CrimeClass` is the only enum where name and value differ today, so the rest pass by coincidence; the flag goes on all of them so the next display-cased enum cannot reintroduce it. Guarded by `nigraan-backend/tests/test_enum_persistence.py`.

## Status

Documentation is complete and internally consistent — **audited end to end on 2026-09-05**, the last pass before Phase 2. `SRS_v2.md` and `MODULES_v2.md` define an identical 183-requirement set with zero duplicates and zero dangling references; the two lineage tables agree; every version is stated once per document.

Implementation is mid-flight: the backend has auth, incidents and cameras with the lifecycle enforced; the AI package has the first two gatekeeper stages; the mobile app is sound but wired to mocks, and the web client is rebuilt in Phase 2.5.

**`IMPLEMENTATION_PLAN.md` §1.2 holds the drift register (D1–D34)** — places where code disagrees with the documents.

**Phase 1 is complete.** `git clone && make demo` reaches a migrated, seeded,
healthy stack with a working RS256 login — about two minutes cold, forty
seconds warm. **470 tests pass in-container, none skipped.**

Closed: **D1–D11, D13–D19 and D25–D32** — every schema item, and every
behavioural item the codebase review found. Still open, each scheduled to a
phase: **D12** Socket.IO, **D20** session revocation, **D21–D23** assistant
locality / export privacy / evidence backup, **D24** six ERD tables, and
**D33** the duty roster that auto-dispatch needs. **D34** — the web client's
API base path omitted `/api/v1`, so no browser request could ever have reached
the backend — is **fixed**; it went unseen because `VITE_USE_MOCKS` defaults to
true, so the client had never once called the real API.

**Nine defects surfaced during Phase 1, all of one species — code that had never
been executed against a real dependency, database or request.** `001_initial`
had never run; every incident insert failed on enum casing; every password hash
raised; every seeded account was unable to log in; the "single" transitions
endpoint was seven; idempotency keys were accepted and discarded; the state
machine refused the operator dispatch its own spec grants; no transition was
audited, against a rule the backend README called non-negotiable; and account
lockout *was* the denial of service it was meant to prevent.

None were catchable by reading. Each was found within minutes of the relevant
thing becoming easy to run — which is the case for having ranked the
one-command startup the biggest risk in the repository.

**Phase 2 is complete.** The real-time spine is up: an authenticated
Socket.IO server with role-gated rooms (2.1), the `detection` Redis Stream with
a consumer group, and the Triage Agent running as its own process (2.2, 2.3).
Publishing a detection creates a routed incident and lights up the operator
socket, with no HTTP request in the path — and killing the consumer mid-flight
loses nothing. The escalation timers run on Celery Beat, session revocation closes tokens
and sockets inside five seconds, the GPU seam is in place behind two Protocols,
and an RTSP simulator serves the seeded cameras so nothing needs a physical
camera to develop against. **636 tests pass in-container.**

The one piece deferred is the guard app holding a LAN socket through Android
Doze (task 2.7b) — moved to 4.9, where it can be tested on a real handset.

**Phase 2.5 is complete: the operator dashboard reads the API.** The mock layer
is deleted rather than disabled, the domain types are **generated** from the live
OpenAPI document (`pnpm types:api`) instead of hand-mirrored, and the socket
keeps the incident queue live. Three client-side reimplementations of the
priority rule were found and removed — one of them invented CRITICAL at 0.95
confidence, which the server never does.

**The guard app is next, at task 4.9.** It types against the ERD already and
needs rewiring rather than rewriting.

## Licence

Academic project. Not licensed for redistribution.
