# Nigraan — Standing Demo Script

> **Version:** 1.11
> **Date:** 2026-12-21
> **Status:** CURRENT. **For the presentation, use [The live demo](#the-live-demo-real-cameras-and-make-demo-run)**: the whole story with real cameras in about 12 minutes, run and checked by `make demo-run`. Sections 0 to 10 and 1.5 are the detailed reference for each capability, each written from a run of it.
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
| **Live** | **[The live demo: real cameras](#the-live-demo-real-cameras-and-make-demo-run)** | **Final demo ✅** | **12 min** | **The whole system, end to end, on phones as cameras and a guard's phone** |
| 0 | One-command startup | **Phase 1 ✅** | 1 min | It runs anywhere, from scratch |
| 1 | Login, roles and the audited lifecycle | **Phase 1 ✅** | 3 min | Five roles; a state machine that refuses illegal moves and records who tried |
| 1.5 | **Set up the estate from empty** | **Frontend F2 ✅** | 5 min | An administrator creates the accounts, adds the cameras and draws the zones on screen, and every later section runs on what they create |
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

# The live demo: real cameras and `make demo-run`

**Time:** about 12 minutes · **Runs on:** the demo laptop in demo mode, two
Android phones running IP Webcam as cameras, one phone with the guard app, all
on one Wi-Fi or hotspot

**The claim:** this is the real system, end to end. Real cameras, the real
models, a guard's real phone; nothing is pre-recorded except the footage of a
crime, because real fights do not happen on cue.

`make demo-run` is the conductor. For each chapter it prints what to show and
what to say, waits for Enter, then **watches the system and reports whether the
step worked**, with timings. Any chapter can be retried or skipped, and
`--chapters 2,3,5` runs only those. It never acts for you: every alert in the
chapters is caused by what happens in the room. The one exception is
chapter 4, where it switches the Recorded footage camera on and off.

## Before the audience arrives (30 minutes before)

| Step | Do | Expect |
|---|---|---|
| 1 | Laptop on mains power; close every other app | |
| 2 | `make demo-up` | "Demo mode is up", and the phones' address, e.g. `192.168.1.7:8080` |
| 3 | On each camera phone: IP Webcam, video 640x480, quality about 50%, **Start server**. Its RTSP address goes in `.env.demo` (`DEMO_CAMERA_1_URL`, `DEMO_CAMERA_2_URL`) | The phone shows its address |
| 4 | `make demo-reset-real` | The estate: the two cameras, 90 days of history on them, an empty queue, the Recorded footage camera switched off |
| 5 | Guard's phone: the Nigraan app, *Server* = the address from step 2, sign in as `guard@nigraan.example`, **Go on duty** | On duty |
| 6 | Laptop: <http://localhost:8080> as `operator@nigraan.example`; a second browser profile for `command@nigraan.example` | The camera wall live |
| 7 | **Wait two minutes** for the pipeline to settle, then `make demo-check` | Every line `[ OK ]` |

If a phone camera's address changed, update `.env.demo` and run
`make demo-cameras`; nothing else needs restarting.

## The chapters

| # | Who | Show | Say | `demo-run` checks |
|---|---|---|---|---|
| 1 | Admin | Sign in with the code. Accounts: add a person with a real email. Cameras: Add camera, paste a phone's RTSP address, Test connection, Save. Zones: a new zone on the floor in front of that camera, hours that include now, Restricted, HIGH | "The people who run the estate set it up themselves, from day one." | An account added; a zone drawn |
| 2 | Someone in the room | Walk into the zone; then around its edge | "Person, place and time: a fixed rule, more accurate and explainable than AI for trespass." | An Intrusion alert, and how long after Enter |
| 3 | Operator, then guard | Verify (two steps); Dispatch to the nearest guard. On the phone: the assignment (a push if the phone is locked), Accept, On scene, Resolve with an outcome | "From the alert to a guard on the way in seconds; every step is timed and recorded." | Each status, with seconds since the alert |
| 4 | Operator | The Recorded footage camera comes on; the alert, full size; the keyframes with blurred faces; a dismissal with a reason and the 10-second Undo | "Real fights are not on cue, so this camera replays staged footage as a camera stream; the same models decide, live." | A named detection (class, priority, confidence); the camera switched off again afterwards |
| 5 | Guard | Hold *Press to raise the alarm* on the guard's phone; the CRITICAL dialog on both consoles; the nearest other guard dispatched by the system; the alert email | "A guard in trouble reaches everyone at once, with no one deciding first." | A CRITICAL panic, and that the system sent a guard |
| 6 | Someone in the room | Stop IP Webcam on a camera phone; the Camera offline alert; start it again | "Losing sight of a place is a security event, not a maintenance ticket." | The alert, and the camera healthy again |
| 7 | Command or manager | Analytics (headline figures, Print summary); Assistant, Reports: a Day report and a Camera report, Print or save as PDF; one question under Ask; the Audit log in words; Status | "Every action is on the record, in plain words, and reports print in one click." | Today's report |

At the end, `demo-run` prints a summary line per chapter.

## What has been run, and how

| Chapter | Run on 21 December 2026 | Result |
|---|---|---|
| Pre-flight | On the demo laptop, real stack | Every check worked; a camera not streaming is reported with its fix |
| 4 | **Real models** on the Recorded footage camera | MEDIUM Fighting at 81% confidence, 18 s after switching on |
| 2, 3, 5, 6, 7 | Real stack, with the people's actions sent through the API | Intrusion 7 s after Enter; guard on scene 21 s after the alert, resolved at 24 s; panic raised in 3 s and a guard sent; Camera offline in 6 s; Day report produced |
| 1 | What `demo-run` reads was checked against the API | Not yet run with a person at the console |

**Still to do before the presentation, by the rehearsal rule above:** one full
run with the phones and people in the room, by someone who did not build it.

## If something goes wrong

| Symptom | Do |
|---|---|
| `demo-check` says a camera is not streaming | Restart IP Webcam's server on that phone; if its address changed, `.env.demo` then `make demo-cameras` |
| No Intrusion alert | The person's feet must be inside the zone, in its hours, in view; walk further in. `[r]etry` |
| The guard's phone gets nothing | It must be on duty and on the same Wi-Fi as the laptop; reopen the app. The operator can still show the dispatch on the command map |
| No detection on Recorded footage within a minute | The laptop is at its limit: wait, it reports up to 7 minutes. Otherwise `[s]kip` and show an earlier incident from the queue, saying so |
| Panic raised but no guard sent | No other guard on duty: say what the system would do, and show the CRITICAL dialog |
| Camera does not come back | Restart IP Webcam's server; `[s]kip` meanwhile |
| Anything else | Carry on with the next chapter. Every chapter stands alone |

---

# Section 0 — One-command startup

**Time:** 1 minute · **Available since:** Phase 1 · **Runs on:** any machine with Docker and GNU Make

**The claim:** there is no setup. No `.env` to fill in, no database to create by
hand, no "first run this notebook". A clean clone reaches a working system with
one command.

```bash
git clone https://github.com/allyyahmad/nigraan.git && cd nigraan
python scripts/setup.py          # or, with the models already in models/: make demo
```

`setup.py` first checks the tools and restores the AI models from the team's
zip, checking each one's checksum, then does what `make demo` does.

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

**Expected: `029 (head)`.** Migrations are real and ordered, twenty-nine of
them, applied in sequence. Nobody hand-edits a schema.

```bash
docker compose exec postgres psql -U nigraan -d nigraan \
  -c "select status, count(*) from incidents group by 1 order by 1;"
```

**Seed data covers every state**, not just the happy one — 12 incidents spread
across all eight lifecycle statuses, plus 8 cameras, 3 zones and 5 users, one per
role. Seeding is idempotent, so `make demo` is safe to re-run; `make reseed`
wipes and reloads.

> **If it fails:** `python scripts/setup.py --check` names what is missing. The
> usual cause is a port collision on 5432, 6379, 8000 or 9000: set a different
> published port in `.env`.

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

> **Or on screen, since F2.** *Admin → Audit log*, action
> `INCIDENT_TRANSITION_DENIED`, shows the same rows with the person's name, and
> *Download CSV* takes them away; the download is itself recorded. The psql
> query above still makes the point to an audience that wants to see the table.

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

# Section 1.5 — Set up the estate from empty

**Time:** 5 minutes · **Available since:** frontend F2 (2026-10-22)

**The claim:** a society installs Nigraan with nothing configured, and its
administrator sets the whole estate up in the browser: a second factor at the
first sign-in, the staff's accounts, the cameras, the zones. Each change
reaches the running pipeline in seconds, with no restart and no terminal.

Written from F2's exit journey (`nigraan-frontend/e2e/f2-exit.spec.ts`),
which runs exactly this against an empty estate.

**Before the demo:**

```bash
make empty-estate        # wipes everything but the administrator (B16)
```

It is destructive: every account, camera, zone and incident goes. `make
reseed` brings the full demo data back, and sections 2 to 4 still run on that
full seed, so run it after this section until they are rewritten on what this
section makes. Have a phone with Google Authenticator (or any TOTP app) ready,
and open `http://localhost:5173`.

### 1.5a — The first sign-in sets up the second factor

Sign in as `admin@nigraan.example`, password `nigraan-dev-1234`.

**Expected:** not the console but *Set up your authenticator*: a QR code drawn
in the page (no outside service sees the secret), the key written out to type,
and a box for the first code. Scan, type the code: ten recovery codes, shown
this once, with *Copy* and *Download*, and *Continue* only after *I have saved
these codes*.

**What to say:** *"The two roles that can change how the estate is watched,
and unmask faces, sign in with a code from a phone as well as a password. It
works with the internet down, because nothing leaves this server."*

### 1.5b — Accounts says what is missing

**Expected:** *Admin* opens on *Accounts*, which says there is no active
operator, security command, field guard or society manager account yet.
*Cameras* reads *No cameras yet*; *Zones* says a camera comes first. A tab
with something to fix carries a count (an account locked, a camera offline),
and the header's *Admin* tab their total.

### 1.5c — The staff's accounts

*New account*: Ayesha Khan, `operator@nigraan.example`,
Operator; then Bilal Ahmed, `command@nigraan.example`, Security command. With
email set up, the dialog offers *Send an invitation* first; for these two,
choose *Give a temporary password*.

**Expected:** each gets the next staff number (`NG-0002`, `NG-0003`) and a
generated temporary password shown once to hand over; the list shows
*Password change pending* until each chooses their own at their first sign-in.

**What to say:** *"The administrator never knows anyone's real password: the
first one is temporary and must be replaced before anything else opens."*

**The invitation, shown once.** A third account, any name and address, with
*Send an invitation*. **Expected:** *Invitation sent*, and the list shows
*Invited, not yet accepted*. Open the email (Mailpit at <http://localhost:8025>
while rehearsing, a real inbox once Brevo is set up), follow its link, choose a
password, sign in. **What to say:** *"Nobody hands over a password at all: the
link works once, for three days. A forgotten password is the same, from the
sign-in page, and that link lasts half an hour."*

### 1.5d — A camera, watched within a minute

*Cameras → Add camera*: Main gate entry, area Main gate, stream address
`rtsp://rtsp:8554/cam-01` (the simulator, as the server sees it), latitude
33.6844, longitude 73.0479. *Test connection*.

**Expected:** the camera's frame and its size (640 × 360) before saving. Add
it: within a minute its own frame replaces *No picture* in the list and it
reads *Healthy*. Editing it later never shows the address again; it carries
the camera's password.

**What to say:** *"Nobody restarted anything. The pipeline was told on its
configuration channel and started watching."*

### 1.5e — A zone the pipeline loads

*Zones*: the camera's current frame. *New zone*, four clicks over the gate
approach, name it, priority High, keep the default hours (every day, 22:00 to
06:00; the page says they run past midnight). *Save zone*.

```bash
docker compose logs pipeline --since 1m | grep "zones reloaded"
```

**Expected:** the zone drawn under the frame with its hours and priority, and
the pipeline's own line saying it reloaded its zones, seconds after the save.

### 1.5f — The estate's state, for everyone

*Status* in the top bar: *1 of 1 cameras are being watched*, detection running,
the internet link, the disk. Any role with a console sees this page. *Admin →
System* shows each service working; *Admin → Audit log* already holds every
step just taken, the sign-in and the authenticator among them.

> **If it fails:** a camera that never turns healthy means the simulator is not
> running (`docker compose ps rtsp`); a zone the pipeline does not load means
> the pipeline is not running (`docker compose ps pipeline`, and *Admin →
> System* says the same).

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

## Section 6 — an incident answered end to end (F3)

**Time:** 5 minutes · **Available since:** F3 (task 6.0d)

**The claim:** a detection reaches the operator in under a second, is decided
and dispatched without touching the mouse, and is on the assigned guard's
phone within FR-M06-12's ten seconds; the guard goes, says what they found,
and every screen shows it close.

Written from F3's exit journey (`nigraan-frontend/e2e/f3-exit.spec.ts`),
which runs exactly this; its dispatch reached the phone in 0.35 to 0.66 s.

**Before the demo:** the full seed (`make reseed` if §1.5 emptied it), the
guard account unlocked (`make unlock EMAIL=guard@nigraan.example`), and the
guard app open on a phone, or in a browser at a phone's size:

```bash
cd nigraan-mobile
EXPO_PUBLIC_API_URL=http://localhost:8000/api/v1 npx expo start --web --port 8081
```

### 6a — The guard goes on duty

On the phone: *English* | *اردو* at the top. Show Urdu (the screen reads
right to left), back to English, sign in as `guard@nigraan.example`. *Go on
duty*.

**Expected:** *Connected*, *On duty*, and on the command console (`command@`,
a second window) Imran Shah's badge at his position within 30 seconds.

### 6b — The alert, and the decision by keyboard

As `operator@` at `/operator`, hands off the mouse. Publish a HIGH on *Street
4 junction* with §2's command (`CrimeClass.ROBBERY`, confidence 0.93).

**Expected:** the row in *Needs a decision* within a second, the HIGH banner
and its chime. **J** to the row, **V**, **Enter**: *Verified*. Under *Dispatch
a guard* Imran Shah is already chosen as the nearest; **Tab** to *Dispatch*,
**Enter**.

**What to say:** *"Verify and dismiss cost the same two keys, on purpose, so
the easy path is not the one that sends a guard. The nearest guard on duty is
chosen for me from where his phone last said he was."*

### 6c — The phone

**Expected:** within a few seconds the phone buzzes and shows *New
assignment: Robbery, Street 4 junction*. *Open*, *Accept*, *I am on scene*,
*Resolve*, *A real incident*, *Resolve*. At each step the operator's *In
progress* list and the command map's pin follow.

**What to say:** *"The assignment came over the estate's own network, not the
internet, and the phone told the server it arrived, so a dispatch nobody
received never looks like one that was ignored. What the guard found is the
only ground truth this system ever gets, and it goes into the measurements."*

> **If it fails:** no *Connected* on the phone means it cannot reach the API
> (the address in *Settings*, or the API's `ALLOWED_ORIGINS` for the browser
> build); Imran Shah missing from *Dispatch a guard* means he is not on duty.

---

## Section 7 — when things go wrong (F4)

**Time:** 5 minutes · **Available since:** F4 (task 6.0e)

**The claim:** the system fails safely. The internet can go and the estate
keeps answering; a guard's phone can lose the network and nothing they did is
lost; a mistake can be taken back; and nothing waits on a human noticing.

Written from F4's journeys (`nigraan-frontend/e2e/f4-exit.spec.ts` and
`when-things-go-wrong.spec.ts`). Set up as for §6: the full seed, the guard
account unlocked, the guard app open and on duty.

### 7a — The internet goes

```bash
docker compose stop worker
docker compose run -d --name nigraan-cut-worker -e 'UPLINK_PROBE_TARGETS=["10.255.255.1:443"]' worker
```

The uplink probe now sees no internet, exactly as when the line is cut.

**Expected:** within about 30 seconds *Internet link down. Running on the
local network.* on the console and *The estate's internet is down* on the
phone. Publish a HIGH (§2), verify it and dispatch it to Imran Shah: the phone
shows the assignment in a few seconds (2.5 s measured).

**What to say:** *"The internet was never in the path. The cameras, the server
and the guards' phones are on the estate's own network; only messages that
leave the estate, push and SMS, wait for the link."*

```bash
docker rm -f nigraan-cut-worker && docker compose start worker
```

### 7b — The phone loses the network

On the phone, open the assignment, then turn its Wi-Fi off and *Accept*.

**Expected:** the screen moves on and says *Accept: Waiting for the
connection*. Wi-Fi back: *Accept: Sent* within seconds (3.9 to 11.4 s measured), and
the console shows the guard on the way, once.

### 7c — A mistake, and nobody answering

As the operator, dismiss an incident: *Undo* (or **U**) within ten seconds
puts it back, and nothing was written. Dismiss one for real, then reopen it
from *Dismissed in the last day* with a reason. Leave a new alert alone for a
minute: the siren and *Unattended for over a minute*.

**What to say:** *"A dismissal trains the model, so an undone one is never
recorded. And the system does not rely on someone noticing: a minute of
silence makes noise, and ninety seconds without a dispatch sends the nearest
guard and tells them."*

### 7d — A colleague in trouble, a camera gone, a miss

A guard presses panic (`guard-app.spec.ts` stages it with two temporary
guards): every other guard on duty sees *A guard needs help* with who and
where. *Status → Coverage* shows when cameras were not watching. *Report a
missed event* records what the AI did not see.

> **If it fails:** no banner after the cut means the worker did not start
> with the override (`docker logs nigraan-cut-worker`); an action that never
> leaves *Waiting* means the phone cannot reach the API's address.

---

## Section 8 — an incident investigated (F5)

**Time:** 4 minutes · **Available since:** F5 (task 6.0f)

**The claim:** after the response, the record is complete and findable: any
incident by a word or the start of its id, its evidence and timeline, faces
only for a stated reason, and a report on paper.

Written from `nigraan-frontend/e2e/investigate.spec.ts`, which runs it on the
robbery §6 resolved. As `command@nigraan.example`.

### 8a — Found, wherever it is

In the search box above the map, type the first eight characters of an
incident's id, or "robbery", or a camera's name.

**Expected:** the server's count of matches and the matches themselves,
however old: the journey finds one 150 pages down.

### 8b — The record

Open the robbery from §6. *Response log*: detected to verified, verified to
dispatched, dispatched to acknowledged, on scene to resolved, each with its
time (52 s end to end on the journey's run), and "A real incident". *Suspect
trail*: it says no one was recorded, because re-identification needs a model
not installed yet.

### 8c — Faces, for a reason

*See faces*: the button waits for a reason. Type one; the unblurred original
appears for a few minutes. *Admin → Audit log* holds the request, with the
reason, against the name.

**What to say:** *"Evidence is blurred by default. Seeing a face is an action
someone answers for, so it needs a reason and leaves a record."*

### 8d — On paper

*Print report*: the browser's preview shows the report alone on A4: the
summary, the blurred stills, the response with its phases, the system's
details. The unblurred original is never printed.

---

## Section 10 — the assistant (F5)

**Time:** 3 minutes · **Available since:** F5

*Assistant* in the top bar. Ask "show open incidents": a table, each incident
linked to its record. Ask "what is the weather": it lists what it can answer
rather than guessing. *The shift briefing* gives the night in numbers. Set an
account's language to Urdu and ask as it: the answer reads right to left.

**What to say:** *"It answers from the estate's own records through fixed,
read-only questions, on this server; it never makes up an answer, and it says
which engine wrote what."*

---

## Section 5 — the manager's review (F6)

**Time:** 3 minutes · **Available since:** F6 (task 6.0g)

**The claim:** the estate's weeks, read in a minute: where and when things
happen, where to walk and when, and a page to take to the committee.

Written from `nigraan-frontend/e2e/review.spec.ts`. As
`manager@nigraan.example` (or `command@`).

*Analytics*: *Start of shift* gives the night's briefing. *Where*: a circle
per camera, larger for more verified incidents; *Class → Robbery* redraws it.
*When*: the busiest hour and day named under the bars. *Patrol planning*: the
busiest three-hour windows and places, with counts and how recently.
*Print summary*: one A4 page.

**What to say:** *"Everything here counts incidents a person verified, not
raw alerts, so a camera that sees a lot of shadows does not draw the patrols.
And there is no risk score: counts and recency are what we can stand behind."*

---

## Section 9 — how the AI is doing (F6)

**Time:** 2 minutes · **Available since:** F6

*Analytics → The AI*. *Accuracy* says plainly that no evaluation run exists
yet, and the rule every figure will be held to (SRS §9.1). Below it, what the
running system records: the gatekeeper funnel live, shadow mode's false
alarms per camera per shift against the target of two, alerts per zone, the
dismissal rate by day with days above 30 % marked, and the missed events
operators reported.

**What to say:** *"No accuracy number is shown until a trained model has
been evaluated against that rule. What is shown is measured on this estate,
now."*

---

## Sections 5 onward

Sections 5 to 10 are above. Any others are not written, because they do not run yet. Each is added by whoever completes the
phase that unlocks it, using the same discipline: run it, watch it work, then
write it down.
