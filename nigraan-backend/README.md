# nigraan-backend

FastAPI backend for Nigraan — the "FastAPI Combo" stack chosen in `docs/SRS_v2.md` Appendix A (BDR-001). Single Python process family covering the API, the incident lifecycle, and (from plan Phase 2) the detection pipeline and triage consumer.

## Stack

| Concern | Choice |
|---|---|
| API | **FastAPI** + uvicorn, mounted under `/api/v1` |
| ORM / migrations | **SQLAlchemy 2.x async** (asyncpg) + **Alembic** |
| Database | **PostgreSQL 15** |
| Cache / event bus | **Redis 7** — Streams for detection events, pub/sub for config hot-reload. **AOF persistence is required**, not optional |
| Object storage | **MinIO** (evidence clips, keyframes) |
| Async tasks | **Celery** + Redis broker; Beat for scheduled jobs |
| Inference | **ONNX Runtime** (CPU execution provider) |
| Auth | JWT + bcrypt (cost ≥ 12), 15-min access + 7-day refresh |

## Running (today)

**From the repository root**, `make demo` brings up Postgres, Redis, MinIO, this
API and the Celery worker, waits for all of them to report healthy, and runs the
migrations. `make help` lists the rest. That is the normal way to work.

Run it directly on the host only when you want a debugger attached. `make up`
publishes the Postgres and Redis ports, so the two can be combined.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

alembic upgrade head
uvicorn app.main:app --reload            # http://localhost:8000

pytest                                    # tests/
```

> **`pip install -e ".[dev]"`, not `pip install -r requirements.txt`.**
> `pyproject.toml` is the single source of dependency truth — it is what CI
> installs, what the `Dockerfile` installs, and the only one of the two that
> separates dev tooling from runtime dependencies. `requirements.txt` still
> exists and duplicates the same list by hand, which means it can drift into
> disagreeing with the versions everything else resolves. It should either be
> reduced to a one-line `-e .[dev]` pointer or deleted; it is left alone for now
> because it may be wired into someone's workflow.

### The container image

One `Dockerfile` serves both roles: `uvicorn` for the API, `celery worker` for
the worker. It deliberately declares **no `HEALTHCHECK`** — an image-level probe
is inherited by both services, so any check written there is wrong for one of
them, and an HTTP probe against `:8000` leaves the worker permanently
`unhealthy`. `docker-compose.yml` defines a probe per service instead, next to
the command that decides what healthy means.

`GET /health` → `{"status": "ok", "version": "..."}`.
Interactive docs at `/docs` while `DEBUG=true`.

Configuration is `pydantic-settings`, read from `.env` — see `app/core/config.py` for every key and its default. **The defaults are development-only**; `SECRET_KEY` and the MinIO credentials must be overridden anywhere real.

## Layout

```
app/
├── main.py                   App factory, CORS, router mounting, lifespan
├── core/config.py            pydantic-settings
├── db/                       base.py (Base + enum_values) · session.py (async engine)
├── models/                   user (+AuditLog) · camera · incident (+IncidentEvent)
│                             zone · coverage (CoverageGap) · evidence
│                             metrics (GatekeeperMetric + MissedDetection)
├── schemas/                  Pydantic request/response — incl. zone (ZoneSchedule)
├── auth/                     M01 — router · service · deps (require_role)
├── incidents/                M06 — router · service · state_machine
├── cameras/                  M02 — router
├── tasks/celery_app.py       Celery app — the worker container's entrypoint
├── utils/                    audit.py · redis_client.py
└── api/v1/endpoints/         (reserved)
alembic/versions/            001_initial · 002_new_tables · 003_realign_existing
tests/                        test_health · test_zone_schemas · test_enum_persistence
Dockerfile                    One image, two roles (api · worker)
.dockerignore
```

Every model must be imported in `app/models/__init__.py`. That import is what
populates `Base.metadata`, which is what alembic autogenerate reads — a model
missing from it is invisible to migrations, and autogenerate will propose
dropping its table if one already exists.

## Status

| Module | State |
|---|---|
| M01 Auth | 🟡 Login/refresh/logout, bcrypt, lockout, role dependency. **Signing algorithm needs correcting — see below** |
| M06 Incidents | 🟡 CRUD + state machine + events; schema matches the ERD and `client_action_id` is enforced. No real-time dispatch yet |
| M02 Cameras | 🟡 Router only; no RTSP ingestion |
| M03 Pipeline · M04 Re-ID · M05 Evidence | ⬜ Not started — plan Phases 2–5 |
| M09 · M12 · M13 | ⬜ Not started — plan Phase 6 |
| Socket.IO real-time | ⬜ Plan Phase 2 |
| Docker Compose | ✅ `make demo` — Postgres · Redis (AOF) · MinIO · api · worker |
| Schema | ✅ At `003`. Matches the v2.1 ERD; autogenerate proposes no changes |
| Zones · coverage gaps · metrics · evidence | 🟡 Tables and models exist. No code writes to them yet — Phases 2-5 |

## ⚠ Known drift from the locked documents

**D1-D11 and D15-D19 are closed.** Migrations `002_new_tables` (additive) and `003_realign_existing` (alterations) brought the schema to the v2.1 ERD. `alembic revision --autogenerate` on the result proposes nothing, which is the check that the models and the database actually agree.

Splitting the work in two was deliberate: `002` only creates types and tables and so cannot lose data, while `003` renames columns, converts `incidents.camera_id` from text to a real FK and replaces free-text `dismiss_reason` with a bounded enum. Combined, a mistake in the risky half would roll back the safe half with it.

**Still open:** D12 (Socket.IO, Phase 2) · D14 (RS256, task 1.9) · D20-D23 (session revocation, assistant locality, export privacy, evidence backup) · **D24** — six ERD entities still have no table: `notifications` (Phase 2), `panic_alerts` (Phase 4), `persons` + `person_sightings` + `incidents.person_id` (Phase 5), `model_evaluations` + `assistant_queries` (Phase 6). `evidence_records` was pulled forward into `002` because D17 adds columns to it.

> **`client_action_id` is done.** It carries a *partial* unique index on `(incident_id, client_action_id) WHERE client_action_id IS NOT NULL`. Partial is the point: server-originated transitions have no client id, and a plain unique index would permit only one of them per incident. A replay is now rejected by the database rather than by hope.

### Two bugs that closing D13 exposed

Both were unreachable while standing up a Postgres was a manual chore.

1. **`001_initial` had never successfully run.** It pre-created each enum type, then re-declared the same values inline inside `op.create_table`, emitting a second `CREATE TYPE` and aborting the migration. Postgres DDL is transactional, so the whole thing rolled back — an empty database and no explanation. Fixed by referencing the pre-created objects with `create_type=False`.
2. **Every `incidents` insert failed.** SQLAlchemy persists enum *member names* by default, so `CrimeClass.FIGHTING = "Fighting"` was written as `'FIGHTING'` into a type whose labels are `'Fighting'`, `'Assault'`, … — the values the ERD and both frontend type files specify. Fixed with `values_callable=enum_values` (`app/db/base.py`) on **all nine** enum columns, not just the broken one: `CrimeClass` is the only enum where name and value differ today, and the other eight passed by coincidence. `tests/test_enum_persistence.py` walks `Base.metadata` and fails on any column that regresses.

> **When writing any future migration:** `alembic revision --autogenerate` emits `sa.Enum(..., name="crimeclass")` with **no** `create_type=False` for types that already exist. A migration built from raw autogenerate output fails exactly the way `001` did. `002` and `003` add the flag by hand; do the same.

### Schema conventions worth knowing

| | Why |
|---|---|
| Every `sa.Enum` column passes `values_callable=enum_values` | SQLAlchemy persists member *names* by default; the ERD specifies *values* |
| Enum types already created by an earlier migration are declared `create_type=False` and never `.create()`d | A second `CREATE TYPE` aborts the migration, and DDL is transactional so the rollback hides the cause |
| Zone polygons are normalised 0.0-1.0, not pixels | `prefer_substream` changes the resolution; a pixel polygon would silently move |
| `incidents.source` has no server default | Every insert must state where the incident came from rather than inheriting a guess |
| New models must be imported in `app/models/__init__.py` | That import populates `Base.metadata`, which is what autogenerate reads |

## Design rules that are not negotiable

These come from decision records and are easy to violate by accident:

1. **Detection events go over Redis Streams with a consumer group**, consumed by a **dedicated process** — never fire-and-forget pub/sub inside a web worker, which would duplicate incidents across uvicorn workers and lose events on restart (BDR-004). *Config hot-reload is still correctly pub/sub — the distinction matters.*
2. **Tier-1 is a binary screener.** It returns a probability, never a class (BDR-002).
3. **Intrusion is never a model output.** It comes from the zone rule engine (BDR-003).
4. **A weapon signal never raises an alert alone** — it raises an existing alert's priority by one level (BDR-007).
5. **The assistant never composes SQL.** It selects a pre-written parameterised template and fills slots (BDR-005).
6. **Every state-changing route writes an audit log entry**, and the audit log is append-only.

## Source of truth

`docs/SRS_v2.md` — Chapter 5 (FRs), Chapter 7 (ERD), §3.4 (process topology), Appendices A–B (decision records). `docs/MODULES_v2.md` for per-module API surfaces. **Update the documents first** if a contract needs to change.
