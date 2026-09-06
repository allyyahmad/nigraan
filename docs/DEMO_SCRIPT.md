# Nigraan — Standing Demo Script

> **Version:** 1.0
> **Date:** 2026-09-05
> **Status:** CURRENT — sections 0 and 1 are runnable today. Everything below them is scheduled, not available.
> **Source-of-truth chain:** `IDEA.md` → `SCOPE_v2.md` → `SRS_v2.md` → `MODULES_v2.md` → `WORKFLOW_v2.md`
> **Governed by:** `IMPLEMENTATION_PLAN.md` §2.1 (demo-always) and §6 (this document's structure)

---

## The rule this document exists to enforce

**A step enters this script only after it has been run and seen to work.** Not
"should work", not "works once the branch merges" — run, observed, and then
written down. A demo script containing an aspirational step is worse than no
script at all, because it fails in front of the person you were trying to
convince.

The corollary: **when a step stops working, it comes out.** Fix it or delete it.
Never leave it in annotated with "usually works".

**Rehearsal rule.** Before any milestone review, one person runs the whole script
start to finish **from a clean clone** — and it must be someone who did not build
the feature being shown. This is a phase exit criterion, not a courtesy
(plan §11).

---

## Availability

| § | Section | Available from | Length | The point it makes |
|---|---|---|---|---|
| 0 | One-command startup | **Phase 1 ✅** | 1 min | It runs anywhere, from scratch |
| 1 | Login, roles and the audited lifecycle | **Phase 1 ✅** | 3 min | Five roles; a state machine that refuses illegal moves and records who tried |
| 2 | Live alert arriving | Phase 2 | 2 min | The real-time spine works |
| 3 | Consumer restart mid-flight | Phase 2 | 1 min | Durability, shown not claimed |
| 3.5 | Five roles, five surfaces | Phase 2.5 | 2 min | The operator client against the real contract |
| 4 | **Draw a zone, walk into it** | Phase 3 | 3 min | **Detection that works every time, no model** |
| 5 | Gatekeeper funnel | Phase 3 | 1 min | The CPU-viability argument |
| 6 | Verify → dispatch → guard → resolve | Phase 4 | 4 min | The complete operational loop |
| 7 | **Unplug the network cable** | Phase 4 | 3 min | Partition tolerance, physically |
| 8 | Evidence + blur + audited unmask | Phase 4 | 2 min | The privacy position |
| 9 | Three-set results + ablation | Phase 5 | 3 min | Methodological seriousness |
| 10 | Assistant in Urdu | Phase 6 | 2 min | Accessibility + the no-SQL security model |

Sections 2 onward are **deliberately absent below**. Each gets written when it
runs, one section per phase, by the person who built it.

---

# Section 0 — One-command startup

**Time:** 1 minute · **Available since:** Phase 1 · **Runs on:** any machine with Docker and GNU Make

**The claim:** there is no setup. No `.env` to fill in, no database to create by
hand, no "first run this notebook". A clean clone reaches a working system with
one command.

```bash
git clone <repo> && cd nigraan
make demo
```

That builds the image, starts Postgres 15, Redis 7 (AOF on), MinIO, the API and
the Celery worker, waits until **all five report healthy**, runs the migrations,
loads the seed data and prints the URLs.

**Expected:** about two minutes cold, forty seconds warm.

Then show the system is genuinely up rather than merely started:

```bash
make ps        # five services, each (healthy) — not just "Up"
```

**What to say while it runs.** *"The health checks are per-service and real —
Postgres answers `pg_isready`, Redis answers `PING`, and the Celery worker
answers an `inspect ping` addressed to its own hostname. `make demo` does not
return until every one of them passes. So if this command finishes, the stack
works."*

### The two details worth pointing at

```bash
docker compose exec api alembic current
```

**Expected: `004 (head)`.** Migrations are real and ordered — four of them,
applied in sequence on every boot. Nobody hand-edits a schema.

```bash
docker compose exec postgres psql -U nigraan -d nigraan \
  -c "select status, count(*) from incidents group by 1 order by 1;"
```

**Seed data covers every state**, not just the happy one — 12 incidents spread
across all eight lifecycle statuses, plus 8 cameras, 3 zones and 5 users, one per
role. Seeding is idempotent, so `make demo` is safe to re-run; `make reseed`
wipes and reloads.

> **If it fails:** the only realistic cause is a port collision on 5432, 6379,
> 8000 or 9000. Copy `.env.example` to `.env` and change the published port.
> That is the sole reason a `.env` exists.

---

# Section 1 — Login, roles and the audited lifecycle

**Time:** 3 minutes · **Available since:** Phase 1

**The claim:** authentication is asymmetric-signed and role-bearing, and the
incident lifecycle is a single enforced state machine that refuses illegal
transitions **and records the refusal**.

Run this against the API directly — Swagger at `http://localhost:8000/docs`, or
curl. The web surfaces are section 3.5 and land in Phase 2.5.

### 1a — Five roles, five accounts

Every seeded account uses the password `nigraan-dev-1234`.

| Email | Name | Role |
|---|---|---|
| `operator@nigraan.example` | Ayesha Khan | `OPERATOR` |
| `command@nigraan.example` | Bilal Ahmed | `SECURITY_COMMAND` |
| `guard@nigraan.example` | Imran Shah | `FIELD_GUARD` |
| `admin@nigraan.example` | Sana Malik | `ADMIN` |
| `manager@nigraan.example` | Tariq Javed | `SOCIETY_MANAGER` |

Sign in as the operator and read the identity back:

```
POST /api/v1/auth/login    {"email": "operator@nigraan.example", "password": "nigraan-dev-1234"}
GET  /api/v1/auth/me       Authorization: Bearer <access_token>
```

**Expected:** the role comes back as `OPERATOR`, with the user's language.

**What to say.** *"Paste that access token into jwt.io and look at the header:
the algorithm is **RS256**, not HS256. The API holds only the public key — it can
verify a token but cannot mint one. That matters because the alternative, a
shared secret, means anything able to check a token is also able to forge one."*

### 1b — The state machine refuses illegal moves

Every state change goes through **one** endpoint, so the machine is enforced in
exactly one place:

```
POST /api/v1/incidents/{incident_id}/transitions    {"to": "..."}
```

Take any `DETECTED` incident from the seed data and try to resolve it outright —
`{"to": "RESOLVED"}`.

**Expected: 409.** `DETECTED → RESOLVED` is not an edge in the specification.

**What to say.** *"That refusal is not an `if` statement somebody remembered to
write on this endpoint. There is one transition table, transcribed from the state
diagram in SRS §6, and a test that compares the code's table against a
hand-written copy of the spec's — so the machine cannot silently drift away from
the document."*

### 1c — The refusal is itself audited

The refusal you just triggered was recorded. Read it back:

```bash
docker compose exec postgres psql -U nigraan -d nigraan \
  -c "select action, user_id, details from audit_logs \
      where action like '%TRANSITION%' order by ts desc limit 3;"
```

**Expected:** an `INCIDENT_TRANSITION_DENIED` row naming the operator who
attempted it, with the rejected edge, the reason and the status code in
`details` — alongside the `INCIDENT_TRANSITION` rows for the moves that
succeeded.

> **Why psql and not an endpoint.** There is no API over `audit_logs` yet; the
> audit browser is plan task **6.6**. Show it from the database and say so —
> that is the honest version, and it makes the same point.

**What to say — the strongest thirty seconds in the section.** *"An audit log
that records only what succeeded tells you nothing about an insider. The attempts
that were refused are exactly the ones worth keeping. And note the detail: the
refusal is written **and the transaction that was rolled back stays rolled back**.
Getting that wrong is easy — the first version of this code read the user off an
expired ORM object after the rollback, so auditing a refusal destroyed the
refusal and returned a 500 instead of a 409."*

Then look at an incident timeline for the contrast:

```
GET /api/v1/incidents/{incident_id}/events
```

*"System-generated events carry **no** actor — routing on creation is not
something a person did, and attributing it to whoever posted the incident would
be a lie in an append-only record."*

### 1d — Brute force costs the attacker, not the operator

Fail the operator's login ten times in a row, then sign in correctly.

**Expected: the correct password still works.**

**What to say.** *"Ten wrong passwords and the operator is not locked out.
Locking an account after N failures is not a brute-force defence — it is a
denial-of-service tool you hand the attacker: fail five logins against each
operator and the night shift cannot sign in. Operators get a capped progressive
delay instead, up to sixty seconds. Every other role keeps the hard lockout, and
`make unlock EMAIL=...` clears one from the console. The per-IP limiter runs
**before** the account is looked up, so an attacker cannot use it to probe which
accounts exist."*

### 1e — The tests

```bash
make test
```

**Expected: 470 passed, none skipped** — inside the container, against the real
Postgres and Redis.

**What to say.** *"Nine defects surfaced during Phase 1 and every one was the same
species: code that had never been executed against a real dependency. The initial
migration had never successfully run. Every incident insert failed, because
SQLAlchemy writes enum member names while the Postgres type holds the values.
Every password hash raised. None of those were findable by reading. So the tests
run in the container against the real services, and the suite is part of the
definition of done rather than a separate activity."*

---

## Sections 2 onward

Not written, because they do not run yet. Each is added by whoever completes the
phase that unlocks it, using the same discipline: run it, watch it work, then
write it down.
