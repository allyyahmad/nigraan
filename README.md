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
| `SDS_UPDATE_PLAN.md` | Change list for the Word SDS deliverable |

**If you need to change a contract, change the document first.** The decision records in `SRS_v2.md` Appendix B exist so that "why is it built this way?" has an answer that outlives the conversation.

## Getting started

Prerequisites: **Docker** (running), **GNU Make**, **Node 20+** (CI builds on 24), **pnpm 10**, and **Python 3.11** if you want to run the backend outside a container.

On Windows: `winget install ezwinports.make`, then open a new terminal. Docker Desktop needs WSL2 — `wsl --install --no-distribution` from an elevated prompt, then reboot.

### The backend stack — one command

```bash
git clone <repo> && cd nigraan
make demo
```

That builds the image, starts Postgres 15, Redis 7 (AOF on), MinIO, the API and
the Celery worker, waits until all six report healthy, runs the migrations and
prints the URLs. No `.env` needed — every value is already defaulted. Copy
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

**Five errors remain**, all predating this tooling. `pnpm run verify` does **not** run lint — it runs typecheck and tests, matching the `pre-push` hook. Use `pnpm run verify:full` to include lint.

**CI does not run lint at all.** A check that can never pass trains everyone to ignore red, so rather than ship a permanently-failing job the debt is tracked here instead. Once the list below is empty, add `pnpm lint` as a step in the frontend CI job.

| Rule | Where | Why it's still open |
|---|---|---|
| `react-hooks/set-state-in-effect` ×3 | `use-mobile`, `useHls`, `DismissReasonSheet` | React 19 rules flagging real cascading-render patterns. Each needs a behavioural fix (`useSyncExternalStore`, derive-during-render, or a `key` reset) — not a mechanical one |
| `react-refresh/only-export-components` ×2 | `PreferencesContext`, `IncidentTimeline` | Each exports a hook or constant beside a component. Fixing means splitting the file and updating imports |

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

Documentation is complete and internally consistent. Implementation is mid-flight: the web and mobile surfaces are substantial, the backend has auth/incidents/cameras, and the AI package has the first two gatekeeper stages.

**`IMPLEMENTATION_PLAN.md` §1.2 holds a 23-item drift register (D1–D23)** — places where code disagrees with the documents. Those are Phase 1, and no new feature work should be written against the current shapes.

**Phase 1: schema and infrastructure done, incident lifecycle outstanding.**
One-command startup, CI green on four packages, the schema matching the v2.1 ERD,
seed data, and RS256 signing. `git clone && make demo` gives a migrated, seeded,
healthy five-service stack in about forty seconds. Drift items **D1–D11 and
D13–D19** are closed.

A line-by-line review of the incident module and a live end-to-end exercise of the
API then found **eight behavioural defects (D25–D32)** — a single-endpoint contract
implemented as seven, idempotency keys accepted and discarded, a state machine that
refuses the operator dispatch its own spec grants, and no audit row on any state
change despite that being listed as non-negotiable. Most were scheduled for Phase 4;
they are now Phase 1 tasks **1.11–1.17**, because Phase 2's triage consumer drives
that state machine and would otherwise be written twice.

**The web client has no data layer beyond auth.** A full audit (plan §1.1a) found
one RTK Query hook in the entire application, and 3,205 lines of operator UI
importing fixtures directly — typed against an `Alert` shape carrying 10 fields
where the ERD has 24, covering 3 of 8 statuses, with camera states that disagree
with the backend in spelling and meaning. The fields it never modelled are the ones
with MUST requirements: `source`, `auto_verified`, `is_stale`. **Phase 2.5** now
budgets the rebuild; the component tree, layout and theming survive it.

**The guard app is healthier than assumed** — it types against the ERD, its offline
queue and idempotency handling are already correct, and it already calls the
single-transitions route the backend has yet to implement. It needs rewiring, not
rewriting.

**Five bugs surfaced during Phase 1, all of one species — code that had never been
executed against a real dependency, database or request.** `001_initial` had never
run; every incident insert failed on enum casing; every password hash raised;
every seeded account was unable to log in; and every incident transition went
unaudited. None were catchable by review. All are fixed or scheduled, and each
fixed one is guarded by tests.

## Licence

Academic project. Not licensed for redistribution.
