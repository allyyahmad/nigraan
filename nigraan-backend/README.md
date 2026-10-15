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
| Auth | **JWT RS256** (RSA-2048, key as a Docker secret) + **bcrypt** cost ≥ 12; 15-min access + 7-day opaque refresh |

## Running (today)

**From the repository root**, `make demo` brings up Postgres, Redis, MinIO, this
API and the Celery worker, waits for all of them to report healthy, and runs the
migrations. `make help` lists the rest. That is the normal way to work.

Run it directly on the host only when you want a debugger attached. `make up`
publishes the Postgres and Redis ports, so the two can be combined.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.lock && pip install --no-deps -e .

alembic upgrade head
uvicorn app.main:app --reload            # http://localhost:8000

pytest                                    # tests/
```

> **Install the lock, not the ranges.** `pyproject.toml` declares version
> *ranges*; `requirements.lock` pins the *exact* versions, and CI and the
> `Dockerfile` both install the pins (O-28). Before the lock, every install
> took whatever was newest that day: CI met SQLAlchemy 2.1 the week it
> shipped while the stack's images, built weeks apart, sat on three different
> 2.0 releases — same code, different libraries, different results.
>
> **Changing a dependency:** edit `pyproject.toml`, then run `make lock` from
> the repository root and commit both files together. `make lock` keeps every
> existing pin and only resolves what is new; upgrade on purpose with
> `make lock UPGRADE="--upgrade-package <name>"` (or `UPGRADE=--upgrade` for
> everything), then run the full suite against the result.
> `tests/test_dependency_lock.py` fails CI if the two files disagree.
>
> `requirements.txt` still exists and duplicates the ranges by hand, so it can
> drift from both; nothing installs from it. It should be deleted or reduced
> to a pointer, and is left alone only because it may be wired into someone's
> workflow.

### The container image

One `Dockerfile` serves both roles: `uvicorn` for the API, `celery worker` for
the worker.

**The inference stack is not installed by default.** `onnxruntime` and
`opencv-python-headless` live in a `pipeline` extra, because nothing imports
them yet — they are 189 MB of the 361 MB installed set, supporting seven empty
`__init__.py` files. Plan Phase 2 task 2.0 switches the install to
`-e ".[dev,pipeline]"`. The `libgomp1` and `libglib2.0-0` system packages they
need are already in the image.

**Dependencies are cached across builds** by a BuildKit mount
(`--mount=type=cache,target=/root/.cache/pip`), not by `PIP_NO_CACHE_DIR`. The
cache lives in the builder and never in a layer, so the image is no larger and
a rebuild after a `pyproject.toml` edit does not re-download anything. Measured
on a ~50 KB/s link: **1,304 s cold, 67 s warm.**

It deliberately declares **no `HEALTHCHECK`** — an image-level probe
is inherited by both services, so any check written there is wrong for one of
them, and an HTTP probe against `:8000` leaves the worker permanently
`unhealthy`. `docker-compose.yml` defines a probe per service instead, next to
the command that decides what healthy means.

`GET /health` → `{"status": "ok", "version": "..."}`.
Interactive docs at `/docs` while `DEBUG=true`.

Configuration is `pydantic-settings`, read from `.env` — see `app/core/config.py` for every key and its default. **The defaults are development-only**; the MinIO credentials must be overridden anywhere real. There is no JWT secret to override — tokens are RS256-signed with a key mounted as a Docker secret (see *JWT signing keys* below).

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
├── auth/                     M01 — router · service · deps (require_role) · keys (RS256)
├── incidents/                M06 — router · service · state_machine
├── cameras/                  M02 — router
├── tasks/celery_app.py       Celery app — the worker container's entrypoint
├── utils/                    audit.py · redis_client.py
└── api/v1/endpoints/         (reserved)
alembic/versions/            001_initial · 002_new_tables · 003_realign_existing
app/seed.py                   Demo data — idempotent, deterministic ids
app/unlock.py                 Console lockout recovery (FR-M01-05)
tests/                        health · zone_schemas · enum_persistence · seed_data
                              password_hashing · jwt_rs256
                              state_machine (exhaustive matrix) · transitions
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
| M01 Auth | 🟡 Login/refresh/logout, bcrypt, RS256, per-IP rate limiting with progressive delay for OPERATOR, console unlock. Session revocation (D20) and Socket.IO auth (D12) outstanding |
| M06 Incidents | 🟡 One transitions endpoint, idempotent replay, state machine matching the spec diagram, recall/reopen, and an audit row on every outcome. No real-time dispatch or escalation timers yet |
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

**Still open:** D12 (Socket.IO, Phase 2) · D20-D23 (session revocation, assistant locality, export privacy, evidence backup) · **D24** — six ERD entities still have no table: `notifications` (Phase 2), `panic_alerts` (Phase 4), `persons` + `person_sightings` + `incidents.person_id` (Phase 5), `model_evaluations` + `assistant_queries` (Phase 6). `evidence_records` was pulled forward into `002` because D17 adds columns to it.

> **`client_action_id` is done.** It carries a *partial* unique index on `(incident_id, client_action_id) WHERE client_action_id IS NOT NULL`. Partial is the point: server-originated transitions have no client id, and a plain unique index would permit only one of them per incident. A replay is now rejected by the database rather than by hope.

### Three bugs that running the system exposed

All three were unreachable while standing up a Postgres was a manual chore, and all three are the same species: code that had never been executed against a real dependency or a real database.

1. **`001_initial` had never successfully run.** It pre-created each enum type, then re-declared the same values inline inside `op.create_table`, emitting a second `CREATE TYPE` and aborting the migration. Postgres DDL is transactional, so the whole thing rolled back — an empty database and no explanation. Fixed by referencing the pre-created objects with `create_type=False`.
2. **Every `incidents` insert failed.** SQLAlchemy persists enum *member names* by default, so `CrimeClass.FIGHTING = "Fighting"` was written as `'FIGHTING'` into a type whose labels are `'Fighting'`, `'Assault'`, … — the values the ERD and both frontend type files specify. Fixed with `values_callable=enum_values` (`app/db/base.py`) on **all nine** enum columns, not just the broken one: `CrimeClass` is the only enum where name and value differ today, and the other eight passed by coincidence. `tests/test_enum_persistence.py` walks `Base.metadata` and fails on any column that regresses.

3. **`hash_password` raised for every password.** `passlib` 1.7.4 (its final release, 2020) probes its bcrypt backend at import with a deliberately over-long password, and reads `bcrypt.__about__`. `bcrypt` 5.x raises instead of truncating and dropped `__about__` in 4.1 — so login, user creation and the seed script were all non-functional. `passlib` is gone; `app/auth/service.py` uses the pyca `bcrypt` library directly. Cost is still 12 (NFR-SEC-1), and `tests/test_password_hashing.py` asserts it from the hash itself.

> **When writing any future migration:** `alembic revision --autogenerate` emits `sa.Enum(..., name="crimeclass")` with **no** `create_type=False` for types that already exist. A migration built from raw autogenerate output fails exactly the way `001` did. `002` and `003` add the flag by hand; do the same.

### Schema conventions worth knowing

| | Why |
|---|---|
| Every `sa.Enum` column passes `values_callable=enum_values` | SQLAlchemy persists member *names* by default; the ERD specifies *values* |
| Enum types already created by an earlier migration are declared `create_type=False` and never `.create()`d | A second `CREATE TYPE` aborts the migration, and DDL is transactional so the rollback hides the cause |
| Zone polygons are normalised 0.0-1.0, not pixels | `prefer_substream` changes the resolution; a pixel polygon would silently move |
| `incidents.source` has no server default | Every insert must state where the incident came from rather than inheriting a guess |
| New models must be imported in `app/models/__init__.py` | That import populates `Base.metadata`, which is what autogenerate reads |

## JWT signing keys

Tokens are **RS256**, signed with an RSA-2048 private key (D14, M01-R1). Under
HS256 the verifying secret is also the signing secret, so anything able to check
a token could mint one; asymmetric signing means the triage consumer, a socket
gateway or any future verifier gets the public key and cannot forge.

`app/core/config.py` points at `/run/secrets/`, which is Docker's own secret
mount point, so one set of paths serves both worlds:

| | Where the key comes from |
|---|---|
| Development | The `keys-init` compose service generates a pair into the `jwtkeys` volume on first boot. Idempotent — it never regenerates over an existing key |
| Production | A real private key mounted as a Docker secret at the same path. `keys-init` finds it present and does nothing |

`api` and `worker` mount the volume **read-only**: they sign and verify, and
must never rewrite the key. Only the public half is needed to verify, and it is
derived from the private key when not supplied — so a verify-only service can be
given the public key alone.

### Rotating the key

**Rotation is unusually cheap here, and it is worth knowing why.** Refresh
tokens in this system are opaque random strings in Redis, not JWTs. Replacing
the keypair therefore invalidates only *access* tokens — at most 15 minutes of
them. Every session survives: each client refreshes and receives a token signed
by the new key. **Nobody is logged out.**

```bash
# 1. Take a copy, in case a rollback is needed within the access-token window.
docker compose exec api cat /run/secrets/jwt_private_key.pem > jwt_private_key.bak

# 2. Remove the old pair and let keys-init generate a new one.
docker compose run --rm --entrypoint sh api -c 'rm -f /run/secrets/jwt_*.pem'
docker compose up -d --force-recreate keys-init api worker

# 3. Confirm a freshly issued token verifies.
curl -s -X POST localhost:8000/api/v1/auth/login   -H 'content-type: application/json'   -d '{"email":"operator@nigraan.example","password":"nigraan-dev-1234"}'
```

`api` and `worker` must be recreated, not just restarted, because the PEM is
read once and cached for the life of the process.

In production, step 2 is replaced by rotating the Docker secret — create the new
secret, update the service to reference it, and redeploy.

**Rotate when:** the key may have been exposed, someone with host access leaves
the team, or annually as routine. **Delete `jwt_private_key.bak` once the window
has passed** — it is a signing key sitting on disk.

## Design rules that are not negotiable

These come from decision records and are easy to violate by accident:

1. **Detection events go over Redis Streams with a consumer group**, consumed by a **dedicated process** — never fire-and-forget pub/sub inside a web worker, which would duplicate incidents across uvicorn workers and lose events on restart (BDR-004). *Config hot-reload is still correctly pub/sub — the distinction matters.*
2. **Tier-1 is a binary screener.** It returns a probability, never a class (BDR-002).
3. **Intrusion is never a model output.** It comes from the zone rule engine (BDR-003).
4. **A weapon signal never raises an alert alone** — it raises an existing alert's priority by one level (BDR-007).
5. **The assistant never composes SQL.** It selects a pre-written parameterised template and fills slots (BDR-005).
6. **Every state-changing route writes an audit log entry** — success, refusal and replay alike. Refusals matter most: a rejected transition is what a security review looks for. Anything read *after* a `rollback()` must already be a plain value, or the lazy reload raises `MissingGreenlet` and turns the refusal into a 500. The append-only grant and the 90-day retention sweep (NFR-SEC-11) are deployment concerns and land with M13.

## Source of truth

`docs/SRS_v2.md` — Chapter 5 (FRs), Chapter 7 (ERD), §3.4 (process topology), Appendices A–B (decision records). `docs/MODULES_v2.md` for per-module API surfaces. **Update the documents first** if a contract needs to change.
