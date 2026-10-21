# Nigraan — Standing Demo Script

> **Version:** 1.4
> **Date:** 2026-10-21
> **Status:** CURRENT — sections 0 to 4 are runnable today. Everything below them is scheduled, not available.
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
| 1.5 | **Set up the estate from empty** | Frontend F2 | 4 min | An administrator creates the accounts, adds the cameras and draws the zones on screen, and every later section runs on what they create |
| 2 | Live alert arriving | **Phase 2 ✅** | 2 min | The real-time spine works, and priority decides the path |
| 3 | Consumer restart mid-flight | **Phase 2 ✅** | 1 min | Durability, shown not claimed |
| 3.5 | Five roles, five surfaces | Phase 2.5 | 2 min | The operator client against the real contract |
| 4 | **Draw a zone, walk into it** | Phase 3 | 3 min | **Detection that works every time, no model** |
| 5 | Gatekeeper funnel | Phase 3 | 1 min | The CPU-viability argument |
| 6 | Verify → dispatch → guard → resolve | Phase 4 | 4 min | The complete operational loop |
| 7 | **Unplug the network cable** | Phase 4 | 3 min | Partition tolerance, physically |
| 8 | Evidence + blur + audited unmask | Phase 4 | 2 min | The privacy position |
| 9 | Three-set results + ablation | Phase 5 | 3 min | Methodological seriousness |
| 10 | Assistant in Urdu | Phase 6 | 2 min | Accessibility + the no-SQL security model |

Sections 3.5 onward are **deliberately absent below**. Each gets written when
it runs, one section per phase, by the person who built it.

**Which frontend phase puts each section on screen.** The frontend restructure
was re-planned on 2026-10-21 to follow the people who use the system, in the
order they meet it (`FRONTEND_PLAN.md` §6), so its phases line up with this
script: §1.5 is F2 (set up and run the estate), §6 is F3 (respond to an
incident), §7 is F4 (when things go wrong), §8 and §10 are F5 (investigate and
report), and §5 and §9 are F6 (review and improve). The phase in the table above
unlocks the capability; the frontend phase shows it in the browser, and each
frontend phase exits only once its section here is written from a run of it.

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

That builds the image, starts the whole stack — Postgres 15, Redis 7 (AOF on),
MinIO, the API, the Celery worker, the Triage consumer, the escalation clock and
the RTSP simulator — waits until **every service reports healthy**, runs the
migrations, loads the seed data and prints the URLs.

**Expected:** about two minutes cold, forty seconds warm.

Then show the system is genuinely up rather than merely started:

```bash
make ps        # every service (healthy) — not just "Up"
```

**What to say while it runs.** *"The health checks are per-service and real —
Postgres answers `pg_isready`, Redis answers `PING`, the Celery worker answers
an `inspect ping` addressed to its own hostname, MediaMTX answers its own API,
and the Triage consumer is checked by asking **Redis** whether its consumer
group still has a live reader — a process that is up but no longer reading is
the failure that matters, and it is invisible to a `pgrep`. `make demo` does not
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

# Section 2 — A live alert arriving

**Time:** 2 minutes · **Available since:** Phase 2 (task 2.3)

**The claim:** a detection published to the stream becomes an incident, routed
by priority, on the right screens, in under a second — with no HTTP request
anywhere in the path.

Open a socket as the operator first, so the alert has somewhere to land. Then
publish a detection:

```bash
docker compose exec api python -c "
import asyncio, uuid, redis.asyncio as aioredis
from datetime import datetime, timezone
from app.core.config import settings
from app.models.incident import CrimeClass, IncidentSource
from app.pipeline.events import DetectionEvent, publish
async def go():
    r = aioredis.from_url(settings.REDIS_URL)
    print(await publish(r, DetectionEvent(
        camera_id=uuid.UUID('<any seeded camera id>'),
        source=IncidentSource.MODEL, crime_class=CrimeClass.ROBBERY,
        confidence=0.93, detection_time=datetime.now(timezone.utc))))
    await r.aclose()
asyncio.run(go())"
```

```bash
docker compose logs -f triage
```

**Expected**, within about a second:

```
detection 1788665452850-0 -> incident d52d9875-… (HIGH) announced to
['role:OPERATOR', 'role:SECURITY_COMMAND']
```

**What to say.** *"Nothing called an API. A detector published to a Redis stream
and a separate process turned it into an incident. Note who it went to: HIGH
lands in the operator queue **and** the Security Command queue at the same
moment, because priority decides routing, not just the sort order. That is
BDR-008, and it exists because the previous design sent a CRITICAL armed-robbery
alert and a MEDIUM ambiguous-scuffle alert through the same two people in the
same queue."*

### 2b — Priority actually changes the path

Publish three detections varying only `confidence` and `weapon_signal`:

| Published | Priority | Announced to |
|---|---|---|
| `confidence=0.93` | HIGH | operator **and** command |
| `confidence=0.75` | MEDIUM | operator only |
| `confidence=0.20` | LOW | **nobody** |
| `confidence=0.93, weapon_signal=True` | CRITICAL | both, and created already `VERIFIED` |

**What to say about the LOW one — this is the interesting one.** *"It is in the
database. Query it, it is there, and the analytics and the active-learning
export both read it. It simply never interrupted anybody. FR-M06-02a calls that
'silent log, no surface', and it is a deliberate answer to alert fatigue — the
thing SC-9 measures us on."*

**And the CRITICAL one.** *"It was created already verified. A weapon signal
corroborating a high-confidence detection is BDR-008's definition of
unambiguous, so human review moves to after dispatch instead of in front of it.
It is reversible in one action."*

---

# Section 3 — Consumer restart mid-flight

**Time:** 1 minute · **Available since:** Phase 2 (task 2.2)

**The claim:** killing the Triage consumer loses nothing. This is the Phase 2
exit criterion, and it is worth showing rather than asserting because durability
is invisible when it works.

```bash
docker compose stop triage                    # 1. kill the consumer
# 2. publish a detection, exactly as in section 2
docker compose exec postgres psql -U nigraan -d nigraan \
  -c "select count(*) from incidents where correlation_id='<yours>';"
```

**Expected: 0.** Nothing consumed it — there is no consumer.

```bash
docker compose start triage                   # 3. bring it back
```

**Expected: the incident appears, in about five seconds.** Verified on
2026-09-06: published while stopped, recovered on restart, `HIGH` /
`PENDING_VERIFICATION`.

**What to say.** *"That is why this is a Redis **stream** with a consumer group
and not pub/sub. Pub/sub drops anything published while nobody is listening — so
every detection during a restart or a deploy would be gone, silently, with
nothing anywhere recording that it happened. A stream keeps the entry until a
consumer acknowledges it. BDR-004 is the decision record; NFR-REL-7 is the
requirement."*

**If someone asks about duplicates** — the good question, because at-least-once
delivery is the price of that durability. *"The incident id is derived from the
stream message id, so a redelivered entry tries to insert a row that is already
there and the primary key refuses it. The database is the only thing that can be
authoritative about what was already written, so the guarantee lives there
rather than in a bookkeeping table that could drift out of step with it."*

---

## Section 4 — the pipeline is running (Phase 3)

Every step below was run on 2026-09-09 against the deployed stack and its output
is what is quoted. **The last step — an Intrusion firing — is deliberately not
here**, because it needs two artefacts a checkout does not contain; see
*What section 4 cannot yet show* at the end.

### 4.1 — eight cameras, one deliberately blind

```
docker compose exec redis redis-cli GET pipeline:health
```

```
connected 7 of 8
  c23517a6  HEALTHY   fps=10.0  nominal=10.0  warm=True
  45e88c84  HEALTHY   fps=9.9   nominal=10.0  warm=True
  ...
  e91acd6a  OFFLINE   fps=None  nominal=25.0  warm=False
```

> *"Seven cameras connected, one offline. The offline one is offline because
> nothing is serving its path — not because a flag in the database says so. An
> unfalsifiable status light is worth nothing, so `cam-08` has no stream and the
> system works that out for itself."*

**If someone asks why `fps` is `None` rather than 0** — the question worth
having. *"A connection has no frame rate until two frames have arrived. Calling
that zero would report DEGRADED for the opening frames of every connection and
after every reconnect, and camera state here is a security event rather than a
status light — so 'not measured' and 'measured as slow' have to be different
answers."*

**And why `nominal` differs per camera** — *"Because the stream declares its own
rate and we take it. A global 25 against 10 fps streams reported every healthy
camera as degraded, which is exactly the kind of number that is wrong while
everything still works."*

### 4.2 — the funnel, which is how the CPU claim gets checked

```
curl -s "$API/analytics/gatekeeper-funnel?hours=1" -H "Authorization: Bearer $TOKEN"
```

```
frames_in 18683 · reaching_tier1 0
  FRAME_SKIP  18683 in →  6229 passed  (33.3 %)
  MOTION       6229 in →  2339 passed  (37.6 %)
  PERSON       2339 in →     0 passed  ( 0.0 %)
```

> *"That is the whole viability argument in three rows. Frame skip passes one
> in three, which is the stride. The motion gate drops nearly two thirds of
> what reaches it — and on the quiet cameras it drops everything. Nothing
> survives the person stage, because there is no person model loaded, and the
> funnel says so rather than the system quietly appearing to work."*

**An earlier version of this section quoted 16.5 % at the motion gate, and it
was wrong** — not mistyped, measured wrongly. That window was almost entirely
MOG2's warm-up, during which a cold background model calls the whole frame
foreground and the gate passes everything by design. Once warm it passed
**0 of 171 frames** even on a busy camera: the fixture's subject was 0.72 % of
the frame against a 2 % floor, and it retraced the same path every 8.75 s while
MOG2 holds 500 frames and absorbs a periodic subject as background. The subject
is now 56x140 with a drift, and the numbers above are steady-state.

**If someone asks why the motion rate differs per camera** — the right
question. *"Three of the eight have something walking through them and five are
still. A still camera passes nothing at all once its model is warm, which is the
entire premise: the expensive stages only ever see frames where something
actually changed."*

**Note the `CHAOS` row is absent, not zero.** A stage showing 0 in and 0 out
reads exactly like a stage that is broken; absent reads as "no frames got this
far", which is the truth.

### 4.3 — a zone reaches a running pipeline without a restart

Create a zone through the API, then read the pipeline's log:

```
POST /zones  {"name": "...", "camera_id": "...", "polygon": [...]}
```

```
23:50:36,761 INFO config change on 'zones'
23:50:36,771 INFO zones reloaded: 4 armed
```

> *"Ten milliseconds, and nothing restarted. The requirement says five seconds.
> Note what crossed the channel: the word `zones`, not the polygon. The
> subscriber re-reads from Postgres, so a subscriber that missed a message still
> converges — where a subscriber sent the new polygon would hold a stale one
> forever."*

### 4.4 — a still frame for the zone editor

```
curl -o snap.jpg "$API/cameras/$CAM/snapshot" -H "Authorization: Bearer $TOKEN"
```

`200 · image/jpeg · 7624 bytes · cache-control: no-store`

> *"That frame came from the pipeline, which already had it decoded — the API
> never opens a camera connection. Doing so would double the stream load and put
> a blocking video decode inside a web request. And if there is no recent frame
> the answer is 404, not a grey placeholder: the editor has to be able to tell
> 'this camera is down' from 'this is what the camera sees', or somebody draws a
> zone aimed at nothing and nothing about it looks wrong."*

### What section 4 cannot yet show

**An Intrusion firing.** Two artefacts are missing, and neither is a code gap:

1. ~~**`models/yolov8n.onnx`**~~ — **present now.** `make weights` exports it
   from Ultralytics' own release inside a throwaway container; the deployed
   pipeline reports `IMPL=onnx`. The `PERSON 0.0 %` row in 4.2 is no longer
   about missing weights — it is the detector correctly refusing to call a flat
   grey rectangle a person, which is the second item below.
2. **A clip with a real person** at `rtsp/fixtures/<camera>.mp4`. The synthetic
   scene's subject is a flat `26x64` rectangle, which YOLOv8n will never call a
   person — no texture, no limbs, no person shape. A real clip in
   `rtsp/fixtures/` takes precedence with no config change.

Say this plainly if asked. *"The path from camera to alert is built, running and
measured end to end — a person in an armed zone reaches an operator in about half
a second. What is missing is a video clip with a real person in it. The detector
is loaded and it is right to reject a moving rectangle."*

---

## Sections 5 onward

Not written, because they do not run yet. Each is added by whoever completes the
phase that unlocks it, using the same discipline: run it, watch it work, then
write it down.
