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
├── db/                       base.py (declarative Base) · session.py (async engine)
├── models/                   SQLAlchemy — user (+AuditLog), camera, incident (+IncidentEvent)
├── schemas/                  Pydantic request/response
├── auth/                     M01 — router · service · deps (require_role)
├── incidents/                M06 — router · service · state_machine
├── cameras/                  M02 — router
├── tasks/celery_app.py       Celery app — the worker container's entrypoint
├── utils/                    audit.py · redis_client.py
└── api/v1/endpoints/         (reserved)
alembic/versions/001_initial.py
tests/test_health.py
Dockerfile                    One image, two roles (api · worker)
.dockerignore
```

## Status

| Module | State |
|---|---|
| M01 Auth | 🟡 Login/refresh/logout, bcrypt, lockout, role dependency. **Signing algorithm needs correcting — see below** |
| M06 Incidents | 🟡 CRUD + state machine + events. Missing idempotency and several ERD columns |
| M02 Cameras | 🟡 Router only; no RTSP ingestion |
| M03 Pipeline · M04 Re-ID · M05 Evidence | ⬜ Not started — plan Phases 2–5 |
| M09 · M12 · M13 | ⬜ Not started — plan Phase 6 |
| Socket.IO real-time | ⬜ Plan Phase 2 |
| Docker Compose | ⬜ Plan Phase 1 |

## ⚠ Known drift from the locked documents

The models predate the v2.1 document corrections and disagree with them in 23 places, catalogued as **D1–D23 in `docs/IMPLEMENTATION_PLAN.md` §1.2**. Migration `002_realign_v21` closes the schema ones in plan Phase 1, and **no new feature work should be written against the current shapes**.

**D13 is closed** — `docker-compose.yml` and the `Makefile` now exist at the repository root. Closing it immediately exposed a defect in `001_initial`, which had never actually run against a Postgres: it pre-created each enum type and then re-declared the same values inline inside `op.create_table`, emitting a second `CREATE TYPE` and aborting the migration. Fixed by referencing the pre-created objects with `create_type=False`.

The remaining ones most likely to bite:

| | Current | Required |
|---|---|---|
| `Incident.weapon_present` | — | `weapon_signal` |
| `Incident.source` | absent | `MODEL \| ZONE_RULE \| PANIC` — the only way to distinguish a rule-raised Intrusion from a model detection (BDR-003) |
| `IncidentEvent.client_action_id` | absent | Required, with a unique index (FR-M06-06) |
| `Incident.dismiss_reason` | free `Text` | Bounded enum (FR-M07-06) |
| `Zone` / `ZoneSchedule` | absent | The whole zone feature has no persistence layer |
| `Camera.is_ptz_capable` | present | Removed (BDR-006) |
| `User.language` | absent | `EN \| UR` (BO-7) |
| `JWT_ALGORITHM` | `HS256` | `RS256`, private key in a Docker secret (NFR-SEC-1) |

> **`client_action_id` is the urgent one.** `nigraan-mobile` already queues failed guard transitions for retry and already sends this field. The server currently ignores it, so a request that reached the server but whose response was lost gets **applied twice** on flush. The client half of the contract is done; the server half is not.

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
