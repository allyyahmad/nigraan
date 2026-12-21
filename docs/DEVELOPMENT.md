# Developing Nigraan

For engineers changing the code. To install and run the system, start with the
[README](../README.md); this page assumes that worked.

- [Toolchain](#toolchain)
- [Development and demo mode](#development-and-demo-mode)
- [Everyday commands](#everyday-commands)
- [Tests and checks](#tests-and-checks)
- [Commits and hooks](#commits-and-hooks)
- [Design decisions worth knowing before you write code](#design-decisions-worth-knowing-before-you-write-code)
- [Where the history lives](#where-the-history-lives)

---

## Toolchain

| Tool | Version | Used for |
|---|---|---|
| Docker Desktop (or Docker Engine) | Compose 2.24 or later | The whole backend stack |
| Python | 3.11 (3.10 runs `scripts/`) | The backend outside a container, the helper scripts |
| Node | 20 or later (CI builds on 24) | The console and the guard app |
| pnpm | 10 | JavaScript packages; `pnpm install` at the root also installs the git hooks |
| GNU Make | any | The shortcuts below. Optional: `python scripts/setup.py` needs none |

**Windows.** Docker Desktop needs WSL2 (`wsl --install --no-distribution` from
an elevated prompt, then reboot). Make: `winget install ezwinports.make`, then a
new terminal. Give the Docker VM at least 4 GB: create
`%USERPROFILE%\.wslconfig` with `[wsl2]` and `memory=5GB` on two lines, then
`wsl --shutdown`. Use `127.0.0.1`, not `localhost`, for the API from the host:
`localhost` tries IPv6 first and can stall.

**Models.** The AI models are not in git. `python scripts/setup.py` restores
them from the team's `nigraan-unpushed-files.zip` and checks each against its
SHA-256; [`models/README.md`](../models/README.md) says what each is and how it
was made.

## Development and demo mode

The same `docker-compose.yml` runs both. Demo mode lays
`docker-compose.demo.yml` over it.

| | Development (`make up`, `make dev-up`) | Demo (`make demo-up`) |
|---|---|---|
| Console | Vite dev server, `pnpm -C nigraan-frontend dev`, <http://127.0.0.1:5173> | The built bundle, served by `web` (Caddy) at <http://localhost:8080> |
| API | `--reload`, DEBUG on, `/docs` open | No reload, DEBUG off, no `/docs` |
| Email | Mailpit, <http://localhost:8025> | The real relay in `.env.demo` |
| Network | API (8000), MinIO (9000/9001) and the video gateway open to the LAN; Postgres and Redis on this machine only | Only 8080 open to the LAN; everything else on this machine only |

Switch with `make demo-up` and `make dev-up`. Both keep the data.

## Everyday commands

`make help` lists every target, grouped. The ones used most:

| Command | What it does |
|---|---|
| `make up` | Build and start everything, wait until healthy |
| `make demo` | `up`, then migrate, seed and print the addresses |
| `make ps` / `make logs` | Service health / follow every log |
| `make restart` | Restart every service that runs the bind-mounted backend source |
| `make migrate` | `alembic upgrade head` |
| `make revision M=describe_it` | Autogenerate a migration |
| `make reseed` | Wipe the seeded data and load it again |
| `make demo-reset` | A clean estate with 90 days of history |
| `make unlock EMAIL=…` / `make reset-password EMAIL=…` / `make reset-totp EMAIL=…` | Account recovery without signing in |
| `make psql` / `make redis` / `make shell` | Prompts inside the containers |
| `make down` | Stop, keep the data |
| `make nuke` | Stop and **destroy** the database, evidence and Redis log |

The backend source is bind-mounted into every backend container, so an edit is
live after `make restart` (the API reloads by itself in development).

### The JavaScript packages

Not containerised; they run on the host against the API.

```bash
pnpm -C nigraan-frontend dev        # the console, http://127.0.0.1:5173
pnpm -C nigraan-mobile start        # the guard app, Expo
```

### The backend without Docker

Occasionally useful for a debugger. Postgres and Redis must be reachable at the
defaults in `nigraan-backend/app/core/config.py`; `make up` provides both, since
their ports are published to this machine.

```bash
cd nigraan-backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.lock && pip install --no-deps -e .
alembic upgrade head && uvicorn app.main:app --reload
```

## Tests and checks

| What | Command | Notes |
|---|---|---|
| Backend, everything | `make test` | Runs in the `api` container, against real Postgres and Redis |
| Backend, what a change touches | `make test-changed` (`BASE=main` for a branch) | The quick loop while working |
| Backend lint | `make lint` | ruff, with `nigraan-backend/pyproject.toml` |
| API contract | `make openapi` | Refreshes the schema snapshot and the console's generated types. Run it on the host after any route or docstring change: the snapshot tests skip in the container |
| JavaScript | `pnpm run verify` | Typecheck both apps and run the console's tests |
| JavaScript, with lint | `pnpm run verify:full` | What CI runs, plus formatting of staged files on commit |

**CI** (`.github/workflows/ci.yml`) runs on every push and pull request:

| Job | Checks |
|---|---|
| frontend | typecheck, eslint, Vitest, production build, load budget, browser tests with axe-core (WCAG 2.2 AA) |
| mobile | typecheck |
| backend | ruff check and format, `scripts/` lint, pytest |
| ai | ruff check and format, pytest |

## Commits and hooks

**Commits** follow [Conventional Commits](https://www.conventionalcommits.org/):
`feat(m03): add zone rule engine`. Types are enforced by a commit-msg hook;
scopes are free-form (module ids like `m03`, or package names).

**Hooks**, installed by `pnpm install` at the root:

| Hook | Runs |
|---|---|
| `pre-commit` | prettier and eslint on **staged files only** |
| `commit-msg` | commitlint |
| `pre-push` | typecheck and tests, on the working tree |

Linting staged files only is deliberate: new and changed code must be clean,
while debt in files you did not open cannot block you. Markdown is excluded
from prettier on purpose (`.prettierignore` says why); shadcn primitives in
`nigraan-frontend/src/components/ui/` are regenerated, not maintained, and are
not linted.

**Contracts change in the documents first.** `docs/` is the specification:
code that disagrees with it is a defect in the code, and the decision records
in `SRS_v2.md` Appendix B are why things are built the way they are.

## Design decisions worth knowing before you write code

These are the ones most often broken by accident. Each has a decision record in
`SRS_v2.md` Appendix B.

1. **Tier-1 is a binary screener.** It returns a probability, *"is this worth
   spending compute on?"*, never a crime class. (BDR-002)
2. **Intrusion is not a model output.** It comes from a deterministic
   zone-and-schedule rule. The learned classifier has **four** classes. Read
   `Incident.source` to tell them apart. (BDR-003)
3. **Detection events go over Redis Streams with a consumer group**, consumed by
   a dedicated process, not pub/sub inside a web worker. *(Config hot-reload is
   still correctly pub/sub.)* (BDR-004)
4. **The assistant never composes SQL.** It picks a pre-written parameterised
   template and fills slots. (BDR-005)
5. **A weapon signal never raises an alert alone.** It raises an existing
   alert's priority by one level. (BDR-007)
6. **Client-originated state changes carry a `client_action_id`.** One id per
   logical action, reused across offline retries, so a lost response cannot
   apply a transition twice. (FR-M06-06)

And one rule with no decision record, because it is a bug that already happened
rather than a choice anyone made:

> **Every `sa.Enum` column passes `values_callable=enum_values`.** SQLAlchemy
> persists enum *member names* by default, so `CrimeClass.FIGHTING = "Fighting"`
> is written as `'FIGHTING'`, into a Postgres type whose labels are the values.
> This made **every incident insert fail** until it was fixed. The flag goes on
> every enum so the next display-cased one cannot reintroduce it. Guarded by
> `nigraan-backend/tests/test_enum_persistence.py`.

**Internal passwords.** The database and MinIO passwords come from `.env`
(defaults in `docker-compose.yml`). Migration 017 sets the two database roles'
passwords from `NIGRAAN_APP_PASSWORD` and `NIGRAAN_READONLY_PASSWORD` every time
it runs, including on the test suite's own databases, so any container that
runs migrations must be given both. Never change them once data exists.

## Where the history lives

- [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md): the phased plan, what
  each phase delivered, and the **drift register** (places where the code and
  the documents disagreed, and how each was closed).
- [`FRONTEND_PLAN.md`](FRONTEND_PLAN.md): the console and guard-app rebuild,
  phase by phase, with each phase's test guide.
- [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md): every demonstrable capability, written
  from a run of it.
- `git log`: everything else.
