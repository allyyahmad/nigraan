# Nigraan — Implementation Plan

> **Version:** 3.92
> **Date:** 2026-11-27
> **Source-of-truth chain:** `IDEA.md` v1.3 → `SCOPE_v2.md` v2.3 → `SRS_v2.md` v2.12 → `MODULES_v2.md` v2.21 → `WORKFLOW_v2.md` v2.6 → `TECH_STACK_REVIEW.md` v1.3
> **Supersedes:** v1.0 (2026-05-05), which planned the 30% milestone against the v2.0 document chain
> **Status:** CURRENT — **Phases 1, 2, 2.5, 3 and 4 complete** (4 verified end to end at 3.30). **Phase 6's backend complete**: 6.1, 6.2, 6.3, 6.6a, 6.7, 6.8, 6.10, 6.11 — its **UI is not built** and waits on 6.0's restructure (**O-7**). **Stage 2 complete** (3.52): 5.0a, 5.0b, 5.5, 5.7, 5.8, 5.10, 5.11 — with two asterisks, **5.10 inert everywhere until an OSNet export exists** (**O-25**) and 5.5 since wired (below). **Now: Stage 3 — 6.0's frontend restructure, planned in `docs/FRONTEND_PLAN.md` (3.59); F0, the design language, done 3.61; F1, the foundation, done 3.65 on the user's review; the phases after it re-planned by user journey at 3.65; F2, setting up and running the estate, built to its exit 3.75, F3, an incident answered end to end, 3.76, F4, failing safely, 3.77, F5, investigating, 3.78, F6, the review, 3.79, and F8 and F9, the project page and the hardening, 3.80, all while the project lead was away (their review pending)**; 6.0 gates 6.4/6.5/6.6 and unblocks **O-7**. **Final-demo work (3.92), on `feat/remote-access-notifications`: reached from outside through a Cloudflare Tunnel, email (invitations, password resets, alert emails, the briefing) and push to the guard app through Expo; SMS still has no provider (D74).** **Phase 5 on CPU, merged at 3.85:** **5.5 wired at 3.82**: the five-stage cascade now runs end to end — Bouncers 1–3, motion stack, Tier-1, the K-of-N window, Tier-2 — and since **3.83 it runs on the trained models** — Tier-1 v3 and Tier-2 v4 from Kaggle, **5.2, 5.3 and 5.4 done**, each fed exactly as its training notebook's reference script feeds it (`tests/test_model_parity.py`, `MODULES_v2.md` §M03 7a). Three disagreements with the SRS came with them: **D61** (Tier-2 has three classes), **D62** (Tier-2 takes 2–3 s against a 1.5 s budget), **D63** (Tier-1's stack recipe). **3.84 closed the rest of M03**: low-light enhancement (**5.12**, which had no task at all), the CPU weapon branch (**5.9a**), and FR-M03-18's fold (**D60**); the GPU halves **5.9b** and **5.12b** and SC-4's measurement remain. Remaining after that: 5.1, 5.6, 5.9b and 5.12b (GPU), 6.9, Phase 7. **A cross-phase audit ran 2026-09-16** — see `AUDIT_2026-09.md`: 35 drift items were closed but recorded as open, **D24** was reopened as closed prematurely, and four unrecorded MUST gaps surfaced (**O-19**, **O-23**, **O-24**, and FR-M01-09 behind O-19). **20 drift items genuinely open**: D40–D44, D46, D59, D61–D63, D65–D74 — **D35 closed 3.76**, **D38 closed 3.72**, **D36 closed 3.55**, with the FR-M02-04a bug underneath it. **Security hardening 3.53–3.54**: the application no longer runs as a Postgres superuser, so grants and RLS can bite — **O-5**, **O-20(a)**, **O-20(b)** and **O-24** closed, and **O-23**'s RLS unblocked though still unbuilt. **O-26** closed: all three Python locations are linted in CI — the two packages and `scripts/`. **O-23 closed 3.57**: FR-M01-02's RLS is built and enforced, with write-side policies left as a deliberate follow-up. **16 open items** carry the rest: **O-6** to **O-12**, **O-15** to **O-17**, **O-20(c)**, **O-22**, **O-25**, **O-27**, **O-30** and **O-31** (write-side RLS, deliberately deferred) — **O-13 and O-28 closed 3.60, O-19 closed 3.62, O-29 opened 3.63 and closed 3.64** — counted against the register, not from memory, which had listed a closed item and missed seven open ones.

---

## 0. What this plan is, and what changed

Plan v1.0 described the 30% milestone. **That milestone is done** — the frontend is consolidated, Supabase is gone, the mobile app exists, and the backend is well past "scaffolded". v1.0 also referenced the v2.0 document chain, which has since been corrected in six places (BDR-002 … BDR-007). Both facts make it unusable as a forward plan.

This version replaces it entirely. It is built around three constraints the team actually has:

1. **We must be able to demo at any time.** Not "after the next phase lands" — *at any moment someone asks*. This is the organising principle of the phase structure, not a nice-to-have. Every phase below ends in a system that runs end-to-end and has a rehearsed script.
2. **GPU-backed training capacity arrives later in the schedule.** Tier-1 and Tier-2 are the only components that need it. Everything else — the gatekeeper, the zone rule engine, Re-ID, the weapon detector, the whole backend and both frontends — is CPU-only or needs no training at all. The plan is sequenced so that *nothing blocks on GPU availability*, and the two models that do need it slot in behind a stable interface (§3).
3. **The documents are the contract.** Where code and docs disagree, the docs win, because the docs are what the panel reads. §1.2 lists every current disagreement.

---

## 1. Current state — verified on disk, 2026-08-05

> **§1.1's package survey is from 2026-08-05 and has not been re-run.** It
> describes the backend as "substantial, drifted" and `nigraan-ai/` as two
> of five stages, both of which were true then. For the state as of
> **2026-09-16**, verified against the running system rather than the disk,
> read `AUDIT_2026-09.md` — it settles every drift item from the Postgres
> catalogue, the live OpenAPI schema and the estate's own data. This section
> is kept as the record of where the plan started, not as a claim about
> today.

### 1.1 What exists

| Package | State | Detail |
|---|---|---|
| `docs/` | ✅ **Aligned** | Seven documents, all realigned to v2.1. This file was the last one outstanding |
| `nigraan-backend/` | 🟡 **Substantial, drifted** | FastAPI app with `/api/v1` prefix; `auth` (router/service/deps), `incidents` (router/service/state_machine), `cameras` router; SQLAlchemy models for User/AuditLog/Camera/Incident/IncidentEvent; alembic `001_initial`; Redis client; audit helper. **No Zone model. No docker-compose. Drifted per §1.2** |
| `nigraan-ai/` | 🟡 **Two of five stages** | `run_two_stage_gatekeeper.py` (Bouncer 1 MOG2 + Bouncer 2 YOLOv8n), one notebook, PyTest on decision logic. No Bouncer 3, motion stack, Tier-1, Tier-2, zone engine, weapon detector or Re-ID |
| `nigraan-frontend/` | 🟠 **Substantial but mock-backed** | ~10,000 lines: 25-component operator module, RTK Query store, auth flow, command palette, theme toggle. **Talks to a mock layer, not the API** — `VITE_USE_MOCKS` defaults on, and the 8 passing tests exercise the mocks. `tsc` clean. Needs restructuring before it can consume the real contract (see Phase 2.5) |
| `nigraan-mobile/` | 🟠 **Demo scaffolding** | ~3,300 lines, 6 screens, offline queue, mock API. `tsc` clean, but it **calls three endpoints that do not exist** (`/incidents/my`, `/incidents/transition`, `/guards/panic`). Built in a single pass for a milestone demo and slated for rebuild, not repair (Phase 4.9) |
| **Domain types** | ✅ **Aligned 2026-08-05** | Both `types/index.ts` files match SRS_v2 §7.1. **They are not a source of truth** — see the note below |

> **The frontend is not a contract.** Task 1.4 originally said to verify the
> Pydantic schemas "field-for-field against `nigraan-frontend/src/types/index.ts`".
> That is backwards: the frontend is stale demo code awaiting rebuild, and using
> it as the reference would let its staleness propagate into the API. **The ERD
> (SRS_v2 §7.1) is the contract**; the type files are downstream of it and are
> corrected to match, never consulted to decide.
>
> Where an earlier decision cited those files as corroboration — the D10
> `ZoneSchedule` question — the conclusion still holds, because the ERD and §7.4's
> index plan said the same thing independently. The method was wrong even where
> the answer was right.

### 1.1a Client audit — 2026-08-16

Both clients were read in full. The summary matters because the plan had their
difficulty **backwards**.

**`nigraan-frontend` — 6,970 authored lines** (plus 3,016 of regenerated shadcn
primitives, which are not maintained code).

| Finding | Detail |
|---|---|
| **One of four role surfaces exists** | `/operator` is built. `/command`, `/admin` and `/analytics` are all `PlaceholderPage` |
| **No data layer beyond auth** | `store/api/` contains exactly one file, `authApi.ts`. `baseApi` declares tag types for Incident, Camera, User, Notification, Evidence and Trail — **and defines endpoints for none of them** |
| **The operator module does not use the API at all** | All 3,205 lines import fixtures from `data/mock.ts` directly. One RTK Query hook exists in the whole application, in `LoginPage`. There is no `fetch` or `axios` call anywhere |
| **A parallel type vocabulary** | The UI is typed against `Alert` and `Camera` from `data/mock.ts`, not the ERD-aligned `types/index.ts`. `Alert` carries **10 fields against the ERD's 24** |
| **The missing fields are the ones with MUST requirements** | `source` (BDR-003 — the only way to distinguish a rule-raised Intrusion), `auto_verified` (FR-M06-02b requires a Recall action whenever true), `is_stale` (FR-M06-14 forbids showing it as live), `weapon_signal`, `guard_outcome`, `contributing_sources` |
| **`AlertStatus` covers 3 of 8 statuses** | The operator UI cannot represent `DETECTED`, `DISPATCHED`, `ACKNOWLEDGED`, `ON_SCENE` or `RESOLVED` |
| **`CameraStatus` conflicts outright** | `"online" \| "offline" \| "degraded"` against the backend's `HEALTHY \| DEGRADED \| OFFLINE` |
| Denormalised fixtures | `Alert` embeds `cameraName`, `zone` and `thumbnail`; the API returns ids |
| `LandingPage.tsx` is 1,114 lines | The largest file in the repository is marketing copy |

**`nigraan-mobile` — 3,331 lines. Materially healthier**, and the plan
mischaracterised it.

| Finding | Detail |
|---|---|
| **Types against the ERD** | `incident_id`, `crime_class`, `source`, snake_case throughout. All eight statuses. `CameraStatus` casing correct |
| **Sound architecture** | RTK Query with a swappable `baseQuery`, AsyncStorage-backed offline queue with retry counts, `expo-secure-store`, `client_action_id` generation |
| **Closer to spec than the backend is** | It calls `POST /incidents/transition` — which is what FR-M06-05 mandates and the backend does not implement |
| Blocked by three things | A mock `baseQuery` intercepting every call; three endpoints that never existed (`/incidents/my`, `/incidents/transition`, `/guards/panic`); a client-side copy of the state machine in `GUARD_TRANSITIONS` |

> **The consequence for the plan.** Task 4.9 called the guard app a rebuild and
> Phase 2.5 called the web client a de-mocking. It is the other way round: the
> **mobile app needs rewiring** — swap the baseQuery, align three routes, delete
> the duplicated state machine — while the **operator module needs its data model
> rebuilt**, because its types, its status vocabulary and its camera states all
> disagree with the contract, and the fields it never modelled are the ones
> carrying MUST requirements. Both estimates are corrected below.
>
> What survives in the web client is real and worth keeping: the component tree,
> the layout, the command palette, the theming, the shadcn primitives. What has to
> go is the fixture layer and the type vocabulary built on it.

---

### 1.2 Drift register — code that disagrees with the locked documents

Every row is a defect against the locked chain. **These are Phase 1; nothing else starts until they are closed**, because every later phase writes against these shapes.

> **Status verified 2026-09-16 — see `AUDIT_2026-09.md`.** Counting this table
> mechanically used to report **45 items open**; **35 of those were already
> fixed** and never struck through, because each fix was recorded in the
> decision log and nobody came back to the row. **Ten are genuinely open.**
> Every closure below was established against the running system — the
> Postgres catalogue, the live OpenAPI schema, or the estate's own data —
> not from the log. `D25` is the clearest case of the old problem: it read
> *"seven verb endpoints"* as the present state while the API had exposed a
> single `POST /incidents/{id}/transitions` for phases.
>
> **This closes O-14**, which was raised because the register could not be
> counted.

| # | Where | Current | Required | Authority |
|---|---|---|---|---|
| ~~**D1**~~ **CLOSED 3.46** | `models/incident.py` | `weapon_present` | `weapon_signal` | ERD §7.1 |
| ~~**D2**~~ **CLOSED 3.46** | `models/incident.py` | *(absent)* | `source: MODEL \| ZONE_RULE \| PANIC` | BDR-003 — without it nothing can tell a rule-raised Intrusion from a model detection |
| ~~**D3**~~ **CLOSED 3.46** | `models/incident.py` | *(absent)* | `zone_id` FK, `guard_outcome`, `correlation_id` | ERD §7.1, NFR-OBS |
| ~~**D4**~~ **CLOSED 3.46** | `models/incident.py` | `dismiss_reason: Text` (free text) | `dismissal_reason` bounded enum | FR-M07-06 — free text cannot drive the active-learning export |
| ~~**D5**~~ **CLOSED 3.46** | `models/incident.py` | `camera_id: String` | FK → `cameras.camera_id` | ERD §7.1 |
| ~~**D6**~~ **CLOSED 3.46** | `models/incident.py` | `IncidentEvent` has no idempotency key | `client_action_id` + unique index, `correlation_id` | FR-M06-06 — the mobile offline queue is already live and will double-apply without it |
| ~~**D7**~~ **CLOSED 3.46** | `models/camera.py` | `is_ptz_capable` | *remove*; add `prefer_substream` | BDR-006 |
| ~~**D8**~~ **CLOSED 3.46** | `models/camera.py` | `zone_id: String(128)` | FK → `zones.zone_id` | ERD §7.1 |
| ~~**D9**~~ **CLOSED 3.46** | `models/user.py` | *(absent)* | `language: EN \| UR` | BO-7 |
| ~~**D10**~~ **CLOSED 3.46** | *(nothing)* | — | `Zone`, `ZoneSchedule` models | BO-2 — the entire zone feature has no persistence layer |
| ~~**D11**~~ **CLOSED 3.46** | *(nothing)* | — | `MissedDetection`, `GatekeeperMetric` models | FR-M07-08, FR-M10-03 |
| ~~**D12**~~ **CLOSED 3.46** | `main.py` | Routers mounted, no Socket.IO | Socket.IO with handshake auth + role-gated rooms | FR-M01-08 |
| ~~**D13**~~ **CLOSED 3.46** | *(nothing)* | — | `docker-compose.yml` | The system cannot currently be started by anyone who has not hand-configured Postgres and Redis. **This is the single biggest demo risk in the repo** |
| ~~**D14**~~ **CLOSED 3.46** | `core/config.py` | `JWT_ALGORITHM = "HS256"` | `RS256`, private key in a Docker secret | NFR-SEC-1, SRS §3.4, MODULES M01-R1 — the docs specify asymmetric signing in six places; a symmetric shared secret is a different security model |
| ~~**D15**~~ **CLOSED 3.46** | `models/incident.py` | *(absent)* | `auto_verified`, `is_stale`, `unassignable`, `contributing_sources`, `reopened_at`, `event_onset_time` | BDR-008, FR-M03-05a/18, FR-M06-13/14 |
| ~~**D16**~~ **CLOSED 3.46** | *(nothing)* | — | `COVERAGE_GAP` model | FR-M02-04a/04b — the system cannot currently answer "were we blind here?" |
| ~~**D17**~~ **CLOSED 3.46** | *(nothing)* | — | `evidence_records.original_clip_url`, `original_expires_at`, `event_onset_time` | FR-M05-04a — without these the audited unmask has nothing to return |
| ~~**D18**~~ **CLOSED 3.46** | `CrimeClass` enum | 5 values | 7 — adds `UNCLASSIFIED`, `CAMERA_OFFLINE` | FR-M03-17, FR-M02-04a. **Both `types/index.ts` files are already updated; the SQLAlchemy enum is not** |
| ~~**D19**~~ **CLOSED 3.46** | `IncidentSource` | *(absent)* | 4 values incl. `SYSTEM` | System-raised incidents have no source value to carry |
| ~~**D20**~~ **CLOSED 3.46** | `auth/service.py` | Deactivation flips `is_active` only | Blacklist tokens **and force-close sockets** within 5 s; `SESSION_REVOKED` audit | FR-M01-13/14/15 — today "revoked" means ~15 min of API access and an open live feed |
| ~~**D21**~~ **CLOSED 3.39** | *(nothing)* | — | Assistant defaults to the **local** model; cloud off-by-default and redacted | FR-M12-12/13 — incident specifics must not leave the premises by default |
| ~~**D22**~~ **CLOSED 3.50** | *(nothing)* | — | Export reads **blurred** copies; 180-day retention on the export directory | FR-M10-09a/09b — otherwise the nightly job builds an unexpiring unblurred archive |
| ~~**D23**~~ **CLOSED 3.42** | *(nothing)* | — | Backup covers **MinIO evidence**, or documents its exclusion | FR-M13-08a — a database-only restore yields records whose every clip is a broken link. **Mirrored, and the choice was forced rather than preferred**: FR-M13-08a permits exclusion, but its drill clause — *"verify that a restored incident can still play its clip"* — cannot be satisfied by a database-only backup |
| **D24** **REOPENED 3.47** | *(nothing)* | **4 of the 7 exist. Closed prematurely at 3.37** - that entry called `assistant_queries` *"the seventh and last"*, and `persons`, `person_sightings` and `model_evaluations` have **no model file, no migration and no table**; `incidents.person_id` does not exist either. Verified against `information_schema` at head 014 | `evidence_records`, `notifications`, `panic_alerts`, `persons`, `person_sightings`, `model_evaluations`, `assistant_queries`; and `incidents.person_id` | ERD §7.1 — **added 2026-08-16**. See the note below |
| ~~**D25**~~ **CLOSED 3.46** | `incidents/router.py` | **Seven verb endpoints** (`/verify`, `/dismiss`, `/dispatch`, `/ack`, `/enroute`, `/onscene`, `/resolve`) | **One** `POST /incidents/{id}/transitions` | FR-M06-05, which gives the reason: "so the state machine is enforced at exactly one point in the code". It is currently enforced in seven. `/ack` and `/enroute` map to the *same* transition, so calling both returns 409 |
| ~~**D26**~~ **CLOSED 3.46** | `incidents/service.py` | `client_action_id` is never written — **0 of 39 event rows carry one** | Endpoint accepts it, stores it, and a replay returns the **original result** | FR-M06-06. The column and unique index exist; nothing populates them, so the guard never fires and the mobile double-apply is still live |
| ~~**D27**~~ **CLOSED 3.46** | `state_machine.py` | `DISMISSED` only from `PENDING_VERIFICATION`; every incident enters at `PENDING_VERIFICATION`; `VERIFIED → DISPATCHED` is SECURITY_COMMAND only | `DISMISSED` from `PENDING_VERIFICATION`, `VERIFIED` and `DISPATCHED`; **CRITICAL enters at `VERIFIED`**; dispatch permitted to **OPERATOR and SECURITY_COMMAND** | FR-M06-03 and **FR-M06-03a**. The last is the operator-latency correction made to the documents and never to the code |
| ~~**D28**~~ **CLOSED 3.46** | `incidents/router.py` | No recall, no reopen | Recall a CRITICAL auto-dispatch; reopen a dismissal within 24 h | FR-M06-02b, FR-M06-13. `/reopen` returns 404 today |
| ~~**D29**~~ **CLOSED 3.46** | `incidents/*` | **No transition writes an audit row** — `audit_logs` holds only `LOGIN`/`LOGIN_FAILED` | Every state-changing route audits | NFR-SEC-11, and the backend README's own "not negotiable" rule 6. The system silently violates a rule it states |
| ~~**D30**~~ **CLOSED 3.46** | `incidents/router.py` | `guard_outcome` is never captured; resolve returns `None` | `/resolve` records it | ERD §7.1. It is the only field ground truth the system ever receives, and M10's precision measurement depends on it |
| ~~**D31**~~ **CLOSED 3.46** | `auth/router.py` | Hard lockout after 5 failures, **no per-IP limiter** | Per-IP rate limit evaluated **before** lockout; progressive delay for OPERATOR | FR-M01-04/05, **M01-R3** — which names this exact hazard: lockout as a denial-of-service against the control room |
| ~~**D32**~~ **CLOSED 3.46** | `models/incident.py`, `cameras/router.py`, `schemas/auth.py` | `IncidentEvent.actor_id` is a bare UUID and takes a magic `UUID(int=0)` for system actions; two unhandled `500`s (malformed `camera_id` filter, dispatch to a non-existent guard); `UserOut` omits `language`; `UserCreate` exists with no endpoint | FK on `actor_id`; `4xx` for bad input; `language` exposed; user management or the dead schema removed | ERD §7.1; a 500 on user input is a defect in any case |
| ~~**D33**~~ **CLOSED 3.46** | `models/user.py`, ERD §7.1 | **No on-duty field on `USER`** | Duty state, and a position or zone assignment | FR-M06-02a dispatches CRITICAL "to the nearest **on-duty** guard"; FR-M06-04a auto-assigns "the nearest **on-duty** guard"; FR-M06-04b flags `UNASSIGNABLE` when none is found. **Three requirements depend on a roster the ERD never modelled** — and the guard app already has a duty toggle posting to `/guards/duty-status`, an endpoint that does not exist. Blocks auto-dispatch, which is why the CRITICAL fast path currently stops at `VERIFIED` |
| ~~**D34**~~ **CLOSED 3.46** | `nigraan-frontend/src/store/baseApi.ts`, `.env.example` | `baseUrl` is `http://localhost:8000` — the API serves every route under `/api/v1`, so **every** web request 404s | `http://localhost:8000/api/v1` | Backend `app/main.py`. Undetected because `VITE_USE_MOCKS` defaults to **true**, so no request had ever left the browser. **Fixed** while writing `DEMO_SCRIPT.md` §1; flipping the mocks default is Phase 2.5 |
| ~~**D35**~~ **CLOSED 3.76** | `schemas/camera.py`, `cameras/router.py` | `CameraOut` exposes no way to address a camera's video stream | A safe `stream_key` (or playback URL) the HLS gateway understands | M07-R1 puts HLS on the focused camera view and `TECH_STACK_REVIEW` §6.9 agrees; the simulator now serves HLS and `useHls` is wired. `rtsp_url_encrypted` carries credentials and must never reach a browser, and deriving a path from a naming convention would work against the simulator and break against real cameras. **Found at 2.5** **Closed 3.76**: no key on `CameraOut` after all; each camera is registered with the gateway as a path named by its id through MediaMTX's control API, and the API relays HLS at `GET /cameras/{id}/live/{file}` behind its own authorisation, so no address or password reaches a browser (B14) |
| ~~**D36**~~ **CLOSED 3.55** | `models/camera.py`, `models/zone.py` | **Two foreign keys between the same two tables, in opposite directions** — `cameras.zone_id` (an estate-area label) and `zones.camera_id` (whose frame the polygon is drawn in). Migration **018** keeps the direction that is true and turns the other into `cameras.area`, free text with no foreign key: the cycle is gone, `use_alter` is gone, and the seed's two-phase insert is gone | Done — **and it was not cosmetic.** `pipeline/health.py` used the singular, wrong-direction column to answer **FR-M02-04a** (*a camera going dark is MEDIUM, or HIGH if it covers a currently-armed zone*). On the seeded estate the gate's **exit** camera therefore consulted the *guard post's* schedule rather than the zone actually in its frame, and a camera covering two zones could only ever consult one. Covering zones are now resolved from `zones.camera_id` and **any** armed one escalates. `test_camera_zone_binding.py` — 7 tests, mutation-checked; the existing camera-health tests passed `zone_active` in by hand, which is why nothing caught it |
| ~~**D37**~~ **CLOSED 3.46** | `pipeline/stream_reader.py` | `StreamReader` measures HEALTHY / DEGRADED / OFFLINE per camera and publishes it on the pipeline heartbeat; **nothing acts on it** | On OFFLINE: raise a `CAMERA_OFFLINE` incident and open a `coverage_gaps` row; persist `cameras.status`; evaluate every 30 s | FR-M02-04/04a/04b. The models exist (D11, D16 closed) and the measurement exists; the wiring between them had no task. **"Camera loss is a security event, not a maintenance ticket"** is unimplemented until it does — today an estate can go blind on one camera and the only trace is a Redis key with a 35-second TTL. **Found at 3.4a** |
| ~~**D38**~~ **CLOSED 3.72** | `nigraan-frontend/src/modules/operator/zones/` | The zone editor is typechecked, linted, unit-tested and its validators cross-checked against the live API; **its UI has never been opened in a browser** | One pass through the real surface: draw, save, watch the pipeline reload, confirm the polygon lands where it was drawn | The coordinate conversion is covered by a measured-click test with a stubbed 640x360 frame, and seven mutations of it are caught — but jsdom is not a browser. Pointer capture during a drag, the `<img>` and SVG overlay staying aligned at real viewport widths, and `preserveAspectRatio` behaviour are exactly the things a render test cannot see. **This is the same shape as every defect this project has found by running**, so it is recorded rather than assumed away. Closed by the `make nuke && make demo` rehearsal, which is a phase exit criterion anyway. **Found at 3.6** **Closed 3.72**: F2's rebuilt editor, in a real browser, drew a zone by four clicks, its stored polygon within 1% of the clicks, and the pipeline's log showed the reload (`e2e/zones.spec.ts`) |
| ~~**D39**~~ **CLOSED 3.35** | `pipeline/gatekeeper/cascade.py` | Gatekeeper thresholds are read from `settings` when a `Gatekeeper` is constructed, so changing one needs a process restart | A config store the pipeline re-reads on `config:pipeline`, as zones already do | **FR-M13-05 has no task row in this plan at all** — it appears only in `MODULES_v2.md`, and 6.6 schedules the admin *UI* for "AI config" without the mechanism under it. FR-M13-04's zone reload (task 3.7) proves the channel works and is measured at **10 ms**; thresholds differ only in having nowhere to be stored — they are process environment, not rows. Same species as M02 and the five `IDEA.md` §19 deliverables, found the same way. **Found at 3.10** |
| **D40** | `rtsp/publish.sh` (fixed at 3.10) · SC-2 | The gatekeeper's cost was never measured, because until 3.10 nothing passed Bouncer 1 in steady state | A published figure from target hardware, per FR-M02-07 and SC-2 | Measured on this host once frames actually reached the later stages: the pipeline container uses **2.54 cores for 8 cameras** at 640x360/10 fps with frame-skip 3 and **no person model** — about 0.32 cores per camera. SC-2's target is **12 sub-streams on 4 vCPU**, which is a budget of 0.33 cores per camera for *everything* including Bouncer 2, Tier-1 and Tier-2. This host is WSL2 on Windows and the 2.7 cores of `rtsp` are the simulator rather than the product, so the number is indicative and not the published one — but it points the wrong way and the measurement now exists. **Found at 3.10** |
| **D41** | `rtsp/publish.sh` | Each of the eight paths runs a live `lavfi` filter graph — per-pixel noise plus an overlay — and an x264 encode, in real time, for as long as a reader is attached | Generate each scene to an MP4 **once**, then serve it with `-stream_loop -1 -c copy` | Measured: **2.69 cores for 8 streams** — 0.34 cores per camera to *fake* a camera, more than the 2.54 the pipeline spends consuming them. On this 8-core host that saturation starves Docker Desktop's port forwarder: host to `/health` **timed out at 10 s and then 48 s** under load, and answered in **53–126 ms** with the simulator idle. The frontend's live API tests skipped for the same reason. `-preset ultrafast -tune zerolatency` is already the cheapest x264 setting, so the cost is the generation, not the encode — and task 2.6 already built the fixture-precedence path this would use. **Not a product defect**, but it is the difference between a demo that works on a laptop and a dashboard that times out (plan §2.1). **It has now disrupted work four separate times**, which is why this is no longer filed as merely indicative: host-to-API `/health` timing out at 10 s and 48 s; the frontend's live tests skipping and then timing out at vitest's 5 s default; a full backend suite **hanging at 25 %** with the pipeline unhealthy at 354 % CPU; and **10 fixture errors in `test_analytics_funnel.py`** on a run started 20 s after that pipeline was stopped, all of which vanished on a quiet box (846 + 10 errors → 856 passed). With the real detector loaded the pipeline alone is ~4.25 cores, so the margin is gone. **Found at 3.10, compounded at 3.16** |
| **D42** | `tests/test_escalation.py`, `tests/_probe_phase3.py` | The integration suite shares mutable state with live background processes — the `worker` sweeping incidents every 15 s, and `gatekeeper_metrics` which any probe run can write to | Either state the suite owns, or assertions that tolerate a concurrent actor | Two instances, both found by running rather than reading. `test_an_undispatched_incident_is_flagged_unassignable` **flaked once in a 17-minute run**: the deployed worker escalated the planted incident first, so the test's own sweep correctly did nothing (they are idempotent, guarded by the event log) and its emitter was empty while `unassignable` and the event were both true. And a probe with a scripted detector wrote synthetic detections into the funnel the operator reads, making the deployed pipeline appear to pass 11 frames at Bouncer 2 — impossible for it, since it has no person model. Caught by the narrowing invariant: *"PERSON took in 9607 but MOTION only passed 9618"*. Both fixed at the test end; the underlying overlap remains. A third, **unreproduced**: `test_the_advertiser_builds_a_record_for_a_real_address` failed once in a full-suite run and then passed in isolation, in its module, and in four consecutive full runs. `build_service_info` does no I/O — `inet_aton` is parsing and `ServiceInfo` construction is local — so there is no obvious transient, and it is recorded rather than "fixed", because hardening code that cannot be shown broken adds noise and hides the next real one. **Found at 3.14** A fourth, **2026-10-11**: `test_a_freshly_connected_camera_is_not_reported_degraded` failed once in a full CI-equivalent run that coincided with an image rebuild saturating the CPU, then passed **60 of 60** in isolation across two environments. The mechanism is visible rather than guessed: its `FakeCapture` holds one frame and reports failure once exhausted — *"what a dead stream looks like"* — so the decode thread's second read races the main thread's `stats()`, and under contention the reader can flip to OFFLINE first. Recorded and not changed, per this item's own rule |
| **D43** | `models/yolov8n.onnx`, SC-2 | Bouncer 2's real cost was unmeasurable until the weights existed. With them the pipeline uses **~4.25 cores for 8 cameras** at 640x360/10 fps, frame-skip 3 — about **0.53 cores per camera** | A published figure from target hardware (FR-M02-07), and a decision on how to close the gap | SC-2 claims **12 sub-streams on 4 vCPU** — a budget of 0.33 cores per camera for *everything*, including the Tier-1 and Tier-2 models that do not exist yet. So the gatekeeper alone is over by ~1.6x before the learned path is added. YOLOv8n dominates: **443 ms per inference** single-threaded at 640x640, and the pipeline's cost jumped from 2.54 to 4.25 cores the moment it loaded. `PERSON_INTRA_OP_THREADS = 1` is already a **measured** choice — one thread is 5-8x more CPU-efficient per inference than ONNX Runtime's default of one thread per core, and 4 or 8 threads are worse than 2 in *both* latency and efficiency (`tests/_bench_person.py` reproduces the table). Three options remain, all measurable and none chosen: a **320px export** (~4x cheaper), a larger frame-skip stride, or running the detector on the **motion region** rather than the whole frame. This host is WSL2 on Windows, so the figure is indicative rather than published. **Found at 3.15** |
| **D44** | `rtsp/publish.sh`, `PERSON_CONF_THRESHOLD` | With real weights loaded, YOLOv8n calls the simulator's grey rectangle a person on **108 of 51 681** frames reaching Bouncer 2 (0.2 %) | A fixture with a real person in it, and a decision on whether 0.25 is the right confidence floor for a stage feeding a deterministic rule | Not a product defect — a pale vertical rectangle on a dark ground is not unlike a distant silhouette, and this is what a crude stand-in costs. But it means **the demo can raise a spurious Intrusion**, and Intrusion is deterministic (BDR-003) so there is no confidence score to filter it afterwards: risk M03-R6. No false alert was observed in a two-hour window — the only two `ZONE_RULE` incidents were the probes' own — so this is a measured possibility rather than an observed failure. `PERSON_CONF_THRESHOLD = 0.25` matches ultralytics' predict default; whether that is right for a stage with no downstream filter is a real tension with FR-M03-13's recall bias and is **not** something to retune on fixture noise. Closed by real footage. **Found at 3.15** **Sharpened 3.51: it is worse than 0.2%.** Lowering `person_conf_threshold` to **0.05** through the hot-reload API and watching a full bucket gave `PERSON: in=422 passed=0` — the synthetic subject scores near zero, not merely under the cutoff. **Any end-to-end test that needs a person detection is blocked on the simulator**, which is a sharper consequence than "the threshold may need tuning": task 5.8 could only be proven by pointing a temporary zone at the one camera serving real footage |
| ~~**D45**~~ **CLOSED 3.46** | *(fixed at 3.16)* | A pipeline restart raised a `CAMERA_OFFLINE` security event for **every camera** and wrote a coverage gap for each | — | A reader reports OFFLINE before its first connection, which is correct for the *stream* and wrong for the *estate*: starting is not the same as lost. Measured before the fix: **7 of 9 stored gaps were under 30 seconds**, all of them restarts. `StreamReader` now exposes `ever_connected` and `uptime`, and the recorder waits out a 30-second grace — FR-M02-01's backoff cap, so a camera that can be reached has been by then. Recorded because it is the exact alarm fatigue FR-M02-04a exists to prevent, arriving from the code meant to implement it. **Found and fixed at 3.16** |

| **D46** | `SRS_v2.md` FR-M02-02a vs FR-M05-01/01a/01b | **The buffer floor the SRS specifies does not satisfy the clip window the SRS specifies.** FR-M02-02a guarantees 30 s of pre-roll | A floor derived from the window rather than stated independently of it | At the moment of the cut the buffer is asked to reach back `pre` seconds before onset — and the cut happens `delay` seconds after an incident that FR-M05-01a says lags onset by **5–7 s**. With the specified 20 s pre-roll and 20 s deferral that is **45–47 s of history**, half again the floor. A conforming 30 s buffer returns clips that begin *after the event did*, which is precisely the failure FR-M02-02a was written to prevent. The implementation sizes to **75 s** and `evidence_buffer.required_retention()` computes the requirement, so the pipeline warns at start-up rather than a later tuning change breaking it silently. **The document is still wrong and is the authority**, which is why this is a register row and not a comment. **Found at 3.17** |
| **D59** | `SRS_v2.md` FR-M03-05 vs `models/ai_config.py` | **FR-M03-05's stated defaults K=8, N=10 cannot be reached on a typical camera inside its own 15-second window.** Measured from `gatekeeper_metrics` on the simulator: the **median** camera passes 114 frames per 5-minute bucket to Tier-1's input, which is 0.38/s and **~6 samples per 15 s window** - so N=10 never fills and K=8 is unreachable. The busiest cameras manage ~64/min, about 16 per window, where 8/10 is comfortable. The shipped defaults are **K=3, N=5**, which fit the measured rate and carried no recorded reason | Either derive the defaults from the sample rate rather than stating them independently of it, or state a floor on the sample rate that makes 8/10 reachable. **Same shape as D46** - two clauses of the SRS that cannot both hold. K=3/N=5 kept and now explained; the measurement is on synthetic footage and should be repeated on pilot cameras |
| ~~**D60**~~ **CLOSED 3.84** | `pipeline/model_publisher.py`, `incidents/triage_consumer.py` · FR-M03-18 | **A classifier detection arriving *after* a zone event on the same camera raises a second incident.** The reverse order is handled — a zone event inside the window marks itself corroborated (3.3) — and so is a repeat of either source alone. This order is published with `contributing_sources = [MODEL, ZONE_RULE]` so the operator sees both rows marked corroborated, but they are still two rows | **One** incident: M06 folds the later event into the open zone incident, keeping the higher priority and adding `MODEL` to its sources | The fold is an M06 write into an existing row — RLS, audit, the transition log — not something the producer can do from the far side of a stream, and approximating it by *dropping* the model event would lose a Shooting that should outrank the Intrusion. **Found at 3.82** while wiring the learned path |
| **D61** | `SRS_v2.md` FR-M03-06, BDR-002 · `models/tier2/tier2_config.json` | **Tier-2 v4 has three outputs, not four**: `Fight/Assault`, `Robbery`, `Shooting`. The model merges Fighting and Assault — its 5-fold confusion matrix shows why: the two were the pair it confused most | Four classes, or the SRS amended to three | The pipeline maps `Fight/Assault` to `Fighting`, so the incident table and every downstream consumer keep working, and stamps the model's own label into the event's `modality` (`label=Fight/Assault`) so the merge is visible on every incident it produces. **Nothing will ever be stored as `Assault`** while this model runs. Either retrain with the classes separated or amend FR-M03-06 and FR-M03-14's class set — a documents decision, not a code one. **Found at 3.83** |
| **D62** | `SRS_v2.md` FR-M03-17, `MODULES_v2.md` §M03 NFR "Tier-2 ≤ 1500 ms" · `TIER2_TIMEOUT_SECONDS`, `TIER2_INTRA_OP_THREADS`, `TIER2_MODEL_PATH` | **Tier-2 cannot meet 1.5 s on a CPU.** v5 int8 takes ~1.6 s a window alone on the export machine and 3.6-6 s alone on the dev laptop (i5-8265U, 4 cores); beside live cameras it took 5-17 s | A model inside the budget on target hardware, or a budget the model can meet | **Revised 3.91**: int8 by default (fp32 did not fit the pipeline's memory), **15 s** on **3 threads**. Measured with five cameras: at 4 s and 4 threads 39 of 39 checks timed out in 8 minutes; at 15 s, 3 threads and frame skip 6, none did and 65 were answered. One evaluation window where validation averaged five (`TIER2_EVAL_WINDOWS`). The SRS now states the budget as configurable (v2.11). Faster hardware or a lighter Tier-2 is the real fix. **Found at 3.83** |
| **D63** | `SRS_v2.md` FR-M03-03 · `models/tier1/preprocessing.json` | FR-M03-03's composite is `[frame_t, ¦frame_t − frame_(t−5)¦, ¦frame_t − frame_(t−10)¦]`. **Tier-1 v3 was trained on `[¦g_t − g_(t−2)¦, ¦g_t − g_(t−5)¦, ¦g_t − g_(t−10)¦] × 4` at 10 fps by timestamp** — no raw-frame channel, and offsets in time rather than frames | The SRS's composite, or the SRS updated to the trained one | The SRS gives its composite as an example ("e.g.") and its hard rule — Tier-1 never sees a raw single RGB frame — holds. Dropping the raw channel is M03-R1's mitigation (learning the action rather than the room). The pipeline builds the trained recipe (`tier1/stack.py`); `MotionStackBuilder` remains for the heuristic stub. Worth folding into FR-M03-03 at the next SRS revision. **Found at 3.83** |
| ~~**D64**~~ **CLOSED 3.84** | `ai_config.weapon_detector_fps` · FR-M03-09 | The weapon rate was stored as **frames per second** | FR-M03-09's **1 in 3 Bouncer-2 passes** | A duty cycle over frames that contain people cannot be expressed as a rate per second, and the two diverge exactly when it matters: a busy scene makes more Bouncer-2 passes, and a fixed rate would sample a fight *less* densely than a quiet corridor. Migration **025** replaces the column with `weapon_detector_stride` (default 3); nothing had ever read the old one. **Found and closed at 3.84** |
| **D65** | `SRS_v2.md` FR-M07-03 · `domains/operator/useArrivals.ts`, `OperatorConsole.tsx` | **A HIGH alert puts its camera full size and chimes repeatedly** | FR-M07-03 (v2.10): a chime and a banner | The project lead's decision (2026-11-03) that a single chime went unheard. At 3.90 HIGH used CRITICAL's siren; **revised 3.91**: HIGH's own chime, repeated for at most ten seconds until Open or Later, so the siren means CRITICAL alone. **SRS amended (v2.11)** |
| **D66** | `SRS_v2.md` FR-M06-02, FR-M03-17 · `app/incidents/priority.py`, `PRIORITY_*_CONFIDENCE`, `TIER2_CAMERA_COOLDOWN_SECONDS` | **Alert priority on the model's own confidence scale**: MEDIUM from 0.65, HIGH from 0.85 | FR-M06-02 (v2.10): HIGH >= 0.90, MEDIUM >= 0.60 | The project lead's decision (2026-11-04), on a measurement: Tier-2's right answers have median confidence 0.88, its wrong ones and those on normal footage 0.55-0.57. **Revised 3.91**: an UNCLASSIFIED that Tier-2 *could not* classify (timeout, busy, broken clip, error, no model) is MEDIUM and shown again, as FR-M03-17 says, because on a loaded CPU every check timed out and nothing reached the screen; one it looked at and was unsure of stays LOW; a `Normal` answer writes no incident (1,836 LOW rows nobody was shown). A confident Normal rests the camera 15 s. **SRS amended (v2.11)**; the thresholds remain to be confirmed on SC-1 |
| **D67** | `SRS_v2.md` FR-M06-02 · `app/pipeline/model_publisher.py`, `app/incidents/fold.py`, `PRIORITY_SUSTAINED_*` | **A MEDIUM alert is raised to HIGH when the crime peaks or keeps going**: a HIGH answer on the same camera upgrades the open MEDIUM row (camera claims carry a level, `1` MEDIUM, `2` HIGH, and only a HIGH claim blocks), and two crime answers at MEDIUM or above within 30 s count as sustained and are HIGH | FR-M06-02 fixes priority from the one detection's confidence | The project lead's report that a fight at its peak stayed MEDIUM: the first answer of an event came early, at 0.65-0.84, and its claim swallowed the later 0.9s. Tested in `tests/test_learned_path.py` |
| **D68** | `SRS_v2.md` FR-M04-04 · `app/pipeline/reid/trail.py`, `REID_CROSS_CAMERA_*`, `REID_STOP_GAP_SECONDS` | **A trail's move to another camera needs a strong, repeated match** (0.85, seen at least twice, not overlapping the subject's own run); weaker links are counted and shown as hidden rather than drawn; sightings are grouped into stops | FR-M04-04 draws every match above the similarity threshold | Replayed the same clips on different cameras: at 0.76 the trail drew 21 false moves for 3 true; at 0.85, none false. The cost is that few true moves are drawn: weak cross-camera Re-ID on this footage, said plainly in the UI |
| **D69** | O-25 · `REID_MODEL_PATH`, `REID_SIMILARITY_THRESHOLD` | **Re-ID weights: OSNet x0_25 trained on MSMT17** (`osnet_x0_25_msmt17.onnx`, the OSNet authors' weights, exported by `scripts/export_reid_trained.py`), threshold **0.76** | `osnet_x0_25.onnx` (ImageNet only), threshold 0.80 | `nigraan-ai/evaluation/integration/compare_reid.py` (`results/reid_models.json`): with strangers matching 1 %, same-person pairs matched 5.7 % ImageNet, 16.4 % x0_25-MSMT17, 40 % AIN x1_0. 0.76 is where x0_25-MSMT17 holds strangers to 1 % (`tests/test_reid_threshold_guard.py`) |
| **D70** | FR-M04-04a · `app/pipeline/reid/verify.py`, `REID_POSSIBLE_*`, `REID_VERIFY_*` | **"Possibly seen on other cameras"**: up to 6 sightings above 0.70 on other cameras, each re-checked by the stronger `osnet_ain_x1_0_msmt17.onnx` and shown only at 0.75 or above, apart from the trail and marked for the operator to judge | Not in the SRS | The trail (D68) is strict and so shows little across cameras; the operator asked to see candidates. Live replay: the check kept 1 of 93 false pairs and 6 of 67 true ones. Too slow to run on every sighting on a 4-core CPU, so it runs only on the few candidates of the trail being viewed |
| **D71** | FR-M03-17, FR-M07-03 · `learned_path.py`, `TIER2_UNSURE_NORMAL_BELOW`, `useArrivals.ts`, `queue.ts` | **Tier-2 looks again sooner, and HIGH alerts queue**: an unsure `Normal` (below 0.70) keeps the camera on the 2 s cooldown instead of 8 s; Tier-2 warms up at load; the sustained rule (D67) counts any crime class; HIGH alerts arriving together wait in a queue ("N more HIGH waiting"); LOW is left out of the pending count and the queue | FR-M03-17's single cooldown | test6's shooting read `Normal` in a third of its windows and the 8 s rest let it pass; the console's pending count read 1,836 from LOW rows nobody is shown |
| **D72** | `SRS_v2.md` FR-M05-04b, FR-M05-08, FR-M04-04a · `learned_path.py` (`_PriorityGate`), `pipeline/background.py`, `evidence/preserve.py` | **The team's commit `93c538b`**: Tier-2 goes to the most urgent camera first; evidence and Re-ID run on low-priority threads; a Windows-only working-set reservation (`PIPELINE_RESERVE_MB`, a no-op in Docker); verified incidents' evidence copied to a case folder; the trail followed a suggested person automatically | FR-M04-04a: the operator chooses whom to trail; FR-M05-04b: originals 30 days | Kept: the priority gate (with a fix at 3.91 so a camera stopped while waiting cannot keep the gate) and the background threads. **Revised 3.91**: the case folder now keeps blurred copies a year, not for ever, originals keep 30 days, and an audited legal hold replaces the year-long originals (SRS v2.11); the trail suggests and the operator chooses, with route previews. Not recorded in the plan when it landed |
| **D73** | `SRS_v2.md` NFR-PER-1, NFR-PER-3, NFR-PER-5 · `stream_reader.py`, `PIPELINE_MAX_FPS`, `models/yolov8n.onnx`, `stage_clock.py` | **The pipeline's CPU budget, measured and cut (3.91)** | NFR-PER-3/5: the per-stage budget measured and published; NFR-PER-1: < 3 s end to end on 8 streams | Per-stage timing is published every minute (log and `pipeline:health`). It showed frames enlarged to 640x360 (a 320x240 stream became three times the pixels, and 4:3 was stretched), the 640 px person detector at 530-710 ms a call, and the camera simulator re-encoding every clip. Fixed: frames are only ever shrunk, keeping their shape; the 320 px YOLOv8n (the one Tier-2 was trained with) is the default, 640 px kept; at most 15 frames a camera a second are processed; the simulator passes H.264 through. Back to back on five cameras: 4.47 cores to 2.52, Tier-2 answers 25 to 51, time to an answer 9.1 s to 5.4 s. 7 cameras now work on the dev laptop. NFR-PER-1's 3 s is not reachable on a CPU with this Tier-2 |
| **D74** | `SRS_v2.md` FR-M06-09, FR-M13-07, SW-5 · `notifications/channels.py` | **SMS is not live.** FR-M06-09 ships FCM and SMS live. Push is now live (through Expo's push service to FCM) and so is email, but no SMS provider is contracted, so the SMS channel reports itself unconfigured, never "sent", and FR-M13-07's SMS to administrators (B22) waits on the same | An SMS provider and its credentials (Twilio, or a local gateway with a Pakistani sender ID) | **Open, found at 3.92.** A cost and sender-registration decision for the team, not code: the channel interface, retries and durable queue are built. For the demo, the live socket, push and email carry every notification |
| ~~**D47**~~ **CLOSED 3.46** | `pipeline/events.py` *(fixed at 3.17)* | `DetectionEvent.bbox` is named by **FR-M03-07** as a field every detection carries. It was declared, annotated `tuple[int, int, int, int]` — and set by **no producer anywhere in the codebase** | — | Two faults in one field. It was never populated, so FR-M05-02's "keyframe JPEGs with bounding-box overlay" would have produced three stills with nothing marked on them. And the *pixel* annotation contradicts every other box in the system: boxes are normalised at the detector because FR-M02-01 lets a camera switch to a sub-stream at a different resolution mid-run, so a pixel box describes a rectangle that has moved. Now `tuple[float, float, float, float]`, normalised, set by the zone publisher from the detection that fired, and scaled at draw time against whatever frame the overlay lands on. **Found and fixed at 3.17** |
| ~~**D48**~~ **CLOSED 3.46** | `evidence/clip.py` *(fixed at 3.17)* | `cv2.VideoWriter` — the obvious way to write FR-M05-01's "H.264 MP4" — **cannot encode H.264 in this image at all** | — | `opencv-python-headless` ships FFmpeg built without libx264, so the only H.264 encoder it exposes is `h264_v4l2m2m`, a hardware encoder wanting a `/dev/video*` that no container has. Measured: every H.264 fourcc (`avc1`, `H264`, `x264`) fails to open; only `mp4v` succeeds. **And `mp4v` is the dangerous outcome, not the failure** — an MPEG-4 Part 2 clip uploads cleanly, presigns cleanly, is the right size, and renders as a black box in Chrome, Firefox and Safari, because MPEG-4 Part 2 is in no browser's codec set. Nothing short of decoding the bytes back and reading the codec name catches it, and the first person to find out would have been an operator opening evidence. PyAV (113 MB, bundled libx264) is used instead, imported lazily so the API — which shares this image — never pays for it. `test_the_clip_is_really_h264` decodes the output and asserts the codec. **Found and fixed at 3.17** |

| ~~**D49**~~ **CLOSED 3.46** | `core/config.py`, `docker-compose.yml` *(fixed at 3.17)* | **NFR-PER-8's total buffer allocation was not bounded.** FR-M02-02 gives 150 MB *per camera*; NFR-PER-8 separately requires the total across all cameras to be bounded and reported at start-up. Only the first was implemented | — | The start-up line task 4.4 added printed its own contradiction: **"ceiling 1200 MB total"** for eight cameras, against the pipeline container's `mem_limit: 1g` — and before the ~690 MB OpenCV, ONNX Runtime and eight readers already hold. A per-camera cap reachable only by being OOM-killed first is not a cap, and nothing would have noticed until an estate ran cameras whose frames were large enough for it to bind. The effective budget is now `min(EVIDENCE_BUFFER_MAX_MB, EVIDENCE_BUFFER_TOTAL_MB / cameras)` — **16 MB each at eight cameras**, still 8× measured use — re-divided whenever the camera set changes, so activating a ninth camera splits the same total rather than raising it. **Found by reading the instrument against the compose file, which is the only reason it was found at all. Fixed at 3.17** |

> **On D24 and D25-D32 — the register had a blind spot, twice.** It was built by
> diffing the *existing models* against the documents. That method cannot see two
> whole categories: entities with no model to diff (D24), and **behaviour**, which
> has no model at all (D25-D32).
>
> The consequence was concrete. Phase 1 closed twenty-four schema items and left
> the incident lifecycle — the one module in the system with real business logic —
> violating its specification in eight ways, while the plan said "no new feature
> work should be written against the current shapes", implying a clean base.
> D25-D32 were found by reading `incidents/` line by line and driving the live API,
> not by diffing anything.
>
> **Most were scheduled**, in Phase 4 tasks 4.1-4.3 — so this is a sequencing and
> registration failure rather than an omission. They are now Phase 1, because
> Phase 2's triage consumer creates incidents and drives this state machine:
> building it against the current one means rewriting both.
>
> **On D24 specifically.** The register was written by diffing the *existing*
> models against the documents, so it never caught the entities that have no model
> to diff.
> Seven of the ERD's sixteen are absent, and `incidents.person_id` — the
> operator-selected trail subject — is absent from both the model and this
> register.
>
> This matters immediately for one of them: **D17 says to add three columns to
> `evidence_records`, a table that has never existed.** That item cannot be
> closed as written, so `evidence_records` is created in migration `002` with
> the D17 columns present from the start.
>
> The remaining six are **not** Phase 1 work. A table with no writer is
> speculative, and each belongs with the feature that fills it: `notifications`
> with dispatch (Phase 2), `panic_alerts` with M11 (Phase 4), `persons` +
> `person_sightings` + `incidents.person_id` with Re-ID (Phase 5), and
> `model_evaluations` + `assistant_queries` with M10/M12 (Phase 6). They are
> recorded here so their absence is a scheduled fact rather than a discovery.

> **On D6 specifically.** `nigraan-mobile` already enqueues a failed transition for retry and now sends a `client_action_id` with it. The server currently ignores that field. Until D6 lands, a transition that reached the server but whose response was lost gets applied twice on flush. The client half of this contract is done; the server half is not.

---

## 2. Operating principles

### 2.1 Demo-always

**Rule: `main` is demonstrable at every commit.** Concretely:

- A single command (`make demo`) brings up the whole stack with seed data and a simulated camera feed. No manual Postgres setup, no "first run this notebook".
- `docs/DEMO_SCRIPT.md` holds a rehearsed walkthrough that grows one section per phase. It is never aspirational — a step only enters it once it works.
- Any feature that cannot be finished within a phase ships **behind a stub that satisfies the same interface** (§3), never as a half-wired branch.
- Before a phase is called done, one team member who did *not* build it runs the demo script from a clean clone. If it fails, the phase is not done.

Rationale: the panel asks without warning, and "it works on my machine after some setup" reads to an evaluator as "it does not work".

### 2.2 Contract-first

The seams between modules are defined before the implementations. In practice: the Python `Protocol`, the Pydantic schema, and the TypeScript type land *first*; consumers code against them while producers are still being built. This is what lets the three workstreams run in parallel without waiting on each other, and it is what makes the GPU deferral in §3 possible at all.

### 2.3 Vertical before horizontal

Finish one path end-to-end (camera → detection → incident → operator → guard → resolution) before broadening. A thin complete system demos; a wide incomplete one does not.

---

## 3. The GPU boundary

Only two components require GPU-backed training. Everything else in the system is CPU-only inference, classical CV, or plain application code.

| Component | Needs GPU? | Why / why not |
|---|---|---|
| Bouncer 1 — MOG2 motion | ❌ | Classical CV, no model |
| Bouncer 2 — YOLOv8n person | ❌ | **Pretrained COCO weights**, person is class 0. No fine-tune needed |
| Bouncer 3 — optical-flow chaos | ❌ | Farneback, classical CV |
| Motion-stack builder | ❌ | Frame arithmetic (numpy) |
| **Zone-and-schedule rule engine** | ❌ | **No model at all.** Point-in-polygon (Shapely) + schedule predicate |
| Person Re-ID (OSNet) | ❌ | **Pretrained weights are usable as-is.** A fine-tune is optional polish, not a prerequisite |
| Weapon sub-detector | 🟡 | Pretrained YOLO gives a working demo; a fine-tune on Sohas improves precision. **Deferrable** |
| **Tier-1 binary screener** | ✅ | Requires training on motion-stacked data |
| **Tier-2 temporal classifier** | ✅ | VideoMAE fine-tune |
| Everything else (backend, frontends, mobile, ops) | ❌ | Application code |

### 3.1 The stub strategy — how the pipeline stays complete without the models

Tier-1 and Tier-2 sit behind two Python `Protocol`s defined in Phase 2. Each has **two implementations**:

```python
# app/pipeline/tier1/base.py
class BinaryScreener(Protocol):
    def score(self, motion_stack: np.ndarray) -> float:
        """P(anomalous) in [0, 1]. Never returns a class."""

class Tier2Classifier(Protocol):
    def classify(self, clip: np.ndarray) -> tuple[ModelCrimeClass, float]:
        """One of FOUR classes plus confidence. Intrusion is NOT among them."""
```

| Implementation | Backed by | Used when |
|---|---|---|
| `HeuristicScreener` | Optical-flow magnitude + person-count + motion-ratio, thresholded | Now, and as the permanent fallback if a weights file is absent |
| `OnnxScreener` | The trained EfficientNet-B0 | Once weights land in Phase 5 |
| `ScriptedClassifier` | Deterministic mapping from a fixture manifest — used for demos and tests | Now |
| `VideoMAEClassifier` | The fine-tuned ONNX export | Phase 5 |

Selection is by config (`TIER1_IMPL=heuristic|onnx`), resolved at worker start, logged at INFO on boot. **Swapping in the real model is a config change plus a file drop — no call-site edits anywhere.**

> **What we tell the panel, and what we do not.** The stub is a legitimate engineering seam and we describe it as one: *"the cascade is complete and instrumented; Tier-1 currently runs a heuristic screener while the trained model is in preparation, behind the interface the trained model will use."* We do **not** present heuristic output as model accuracy, and no number produced by a stub ever appears in an evaluation table. §9 makes that a hard rule.

### 3.2 What this buys

Because the zone rule engine needs no model, **the system can raise genuine, correct, explainable alerts from Phase 3 onward** — end-to-end, on a live feed, with no trained weights anywhere. Intrusion detection is not a degraded demo; per BDR-003 it is the *intended* design for that class. The GPU-dependent work adds the four learned classes on top of a system that is already alerting.

---

## 4. Workstreams and owners

Per IDEA §12. `H` Hashir · `S` Sarwat · `A` Ali.

| Stream | Owner | Modules |
|---|---|---|
| **A — Platform & Data** | S | M01 auth, M02 ingestion, M13 admin/ops, schema, Docker, CI |
| **B — Detection** | H | M03 pipeline + zone rules, M04 Re-ID, M10 evaluation |
| **C — Web surfaces** | A | M07 operator + zone editor, M08 command, M09 analytics, M05 evidence |
| **D — Mobile & Assistant** | A | M11 mobile, M12 assistant |
| **E — Incident core** | S | M06 lifecycle, triage consumer, notifications |

M06 (stream E) is the hub every other stream integrates against, so it is deliberately early and owned by the same person as the platform.

---

## 5. Phased plan

Effort is in person-hours. Phases are ordered by dependency; where two phases are independent they are marked parallel.

---

### Phase 1 — Schema realignment and one-command startup

**Owner:** S · **~18–24 h** · **Blocks everything**

| # | Task | Output |
|---|---|---|
| 1.1 | Alembic **`002_new_tables`** (additive) and **`003_realign_existing`** (alterations), together closing D1–D11 | Both apply cleanly on a fresh DB and on top of `001`, and both round-trip |
| 1.2 | `Zone` + `ZoneSchedule` models, `MissedDetection`, `GatekeeperMetric` | D10, D11 closed |
| 1.3 | `client_action_id` on `incident_events` with a **unique index** | Column and index only. The endpoint half moved to **1.12**, which is where it always belonged — this task's original wording also promised the endpoint, duplicating Phase 4.2, and that ambiguity caused 1.3 to be recorded as complete when only the schema half was done |
| 1.4 | Pydantic schemas regenerated to match; verify field-for-field against **the ERD (SRS_v2 §7.1)**, then correct the two `types/index.ts` files to match the result | API and clients agree, with the ERD as the single reference |
| 1.5 | **`docker-compose.yml`** — Postgres 15, Redis 7 **with AOF**, MinIO, API, worker. Restart policies + health checks | D13 closed |
| 1.6 | **`Makefile`** — `make up`, `make seed`, `make demo`, `make test`, `make migrate` | One-command startup |
| 1.7 | **Seed script** — 5 users (one per role, guard set to `language=UR`), 8 cameras, 3 zones, 12 incidents spanning every status | Demo has content on first boot |
| 1.8 | GitHub Actions CI — pytest + tsc + vitest on push | Regressions caught |
| 1.9 | JWT signing moved to **RS256** with a generated keypair; private key mounted as a Docker secret, public key used for verification (D14) | NFR-SEC-1 |
| 1.10 | Migrations cover **D15–D19 and D24's Phase-1 part**: incident routing/state columns, `COVERAGE_GAP`, `evidence_records` with its original-clip fields, expanded `CrimeClass` and new `IncidentSource` | BDR-008/009 |
| **1.11** | **Single `POST /incidents/{id}/transitions`** with `{to, reason?, client_action_id?}`, role-guarded per target, replacing all seven verb endpoints | **D25** · FR-M06-05 |
| **1.12** | **Idempotent replay** — a repeated `(incident_id, to, client_action_id)` returns the **original result**, not 409. Completes the endpoint half of 1.3 | **D26** · FR-M06-06 |
| **1.13** | State machine corrected: `DISMISSED` from `PENDING_VERIFICATION`/`VERIFIED`/`DISPATCHED`; **CRITICAL enters at `VERIFIED`**; `VERIFIED → DISPATCHED` permitted to **OPERATOR and SECURITY_COMMAND** | **D27** · FR-M06-03/03a |
| **1.14** | Recall a CRITICAL auto-dispatch; reopen a dismissal within 24 h; bounded rejection reason | **D28** · FR-M06-02b, FR-M06-13, FR-M06-17 |
| **1.15** | **Audit row on every state change**, and `guard_outcome` captured on resolve | **D29, D30** · NFR-SEC-11 |
| **1.16** | Per-IP rate limit **before** account lockout; progressive delay for OPERATOR | **D31** · FR-M01-04/05, M01-R3 |
| **1.17** | `actor_id` FK; the two unhandled `500`s return `4xx`; `language` on `UserOut`; the dead `UserCreate` schema either gets an endpoint or goes | **D32** |

> **Why 1.1 is two migrations, not one.** The plan originally specified a single
> `002_realign_v21`. Splitting it is the better shape, because the two halves
> have different risk profiles and different failure modes:
>
> - **`002_new_tables` is additive only** — `CREATE TYPE` and `CREATE TABLE`.
>   It cannot lose data, its downgrade is a clean drop, and it can be reviewed
>   by reading the ERD.
> - **`003_realign_existing` alters live tables** — renaming
>   `weapon_present`, converting `incidents.camera_id` from `String` to a real
>   FK, replacing free-text `dismiss_reason` with a bounded enum. Each of those
>   can destroy data if it is wrong, and `ALTER TYPE … ADD VALUE` has
>   transaction rules the additive half never touches.
>
> Combined, a mistake in the risky half rolls back the safe half with it, and a
> reviewer has to hold both in mind at once. Split, `003` can be reverted on its
> own, and the new tables — which nothing yet writes to — stay put.

> **Why 1.11-1.17 are here and not in Phase 4.** Most of this was already
> scheduled — 4.1, 4.2 and 4.3 covered the state machine, the single endpoint and
> the timers. It moves forward for one reason: **Phase 2 builds the triage
> consumer, and that consumer creates incidents and drives this state machine.**
> Writing it against a machine that enters at the wrong state, refuses operator
> dispatch and silently discards idempotency keys means rewriting both later.
>
> The rest — audit rows, `guard_outcome`, the two 500s, rate limiting — was in no
> phase at all, because a register built by diffing models cannot see behaviour.
>
> **Escalation timers stay in Phase 4** (4.3). They need Celery Beat sweeps and a
> notification path that does not exist until then, so pulling them forward would
> buy nothing.

#### Progress — 2026-08-16

**Done: all ten tasks, 1.1-1.10.** Infrastructure was taken first, ahead of 1.1,
because a migration cannot be tested without a database to run it against, and
hand-rolled local Postgres is exactly the fragility D13 exists to remove.

- `docker-compose.yml` — Postgres 15, Redis 7 with AOF, MinIO, a one-shot bucket
  initialiser, api, worker. Health-gated `depends_on` throughout; `up --wait`
  returns only when all six are healthy. **D13 closed.**
- `Makefile` — `demo up down ps logs restart migrate downgrade revision psql test
  lint ping shell redis clean nuke`.
- `nigraan-backend/Dockerfile` + `.dockerignore` — one image, two roles.
- `app/tasks/celery_app.py` — there was no Celery app at all, so a `worker`
  service would have crash-looped on first boot. Broker and result backend are
  both Redis, whose durability BDR-004 already mandates.
- 1.8 was completed earlier: four CI jobs, one per package, all green.

**Task 1.2 — new tables. D10, D11 and D16 closed.** `Zone`, `CoverageGap`,
`GatekeeperMetric` and `MissedDetection`, with the two indexes §7.4 mandates and
one it does not (see below). Additive only: no existing table is touched, so
`make demo` keeps working at every commit and the alterations stay in one place.

- **`ZoneSchedule` is a payload shape, not a table.** D10's wording ("`Zone`,
  `ZoneSchedule` models") reads as two tables, but all three authorities agree
  it is one: the ERD gives `ZONE.active_schedule` as `json "days + time
  windows"`, §7.4's index plan lists no `zone_schedules`, and the frontend type
  already models it as `ZoneSchedule[]` with no id and no foreign key. It is
  therefore a validated Pydantic shape in `app/schemas/zone.py` over a JSONB
  column. A child table would add a join and a second write path to a structure
  only ever read whole, alongside its zone, by an engine that caches it.
- Polygon coordinates are **normalised** to 0.0–1.0, not pixels, because
  FR-M02-03 allows sub-stream ingestion at a different resolution — a
  pixel polygon would silently describe a different region the moment
  ingestion switched streams.
- `coverage_gaps` gets an index not in §7.4, which predates D16. The one
  question the table exists to answer is a per-camera range scan.

**Two defects found and fixed. Both were invisible before D13 closed.**

*`001_initial` had never successfully run.* It pre-created each enum type and
then re-declared the same values inline inside `op.create_table`, where
SQLAlchemy's default `create_type=True` emitted a second `CREATE TYPE` and
aborted with `type "userrole" already exists`. Postgres DDL being transactional,
the whole migration rolled back — an empty database and no clue as to why. Every
column now references the pre-created object with `create_type=False`.

*Every incident insert failed.* SQLAlchemy persists enum **member names** by
default, so `CrimeClass.FIGHTING = "Fighting"` was written as `'FIGHTING'` into
a type whose labels are `'Fighting'`, `'Assault'`, … — the values SRS_v2 §7.1
and both frontend type files specify. The result was
`invalid input value for enum crimeclass: "FIGHTING"` on **every** write to
`incidents`, i.e. the feature did not work at all against a real database.
`CrimeClass` is the only enum where name and value differ; the other eight
satisfied the rule by coincidence. Fixed with a shared `values_callable`
(`app/db/base.py::enum_values`) applied to **all nine** enum columns rather than
only the broken one, so the next display-cased enum cannot reintroduce it, and
guarded by a test that walks `Base.metadata` and fails on any column persisting
names.

Both bugs were unreachable while standing up a database was a manual chore. That
is the argument for D13 being ranked the biggest demo risk in the repo, made
concrete rather than asserted — and the second bug means no incident could ever
have been recorded, which no amount of code review had caught.

> **Warning for task 1.1.** `alembic revision --autogenerate` emits
> `sa.Enum(..., name="crimeclass")` with **no** `create_type=False` for types
> that already exist. Migration `002` written from raw autogenerate output will
> fail exactly the way `001` did. Add the flag by hand, or pre-create and
> reference as `001` now does.

**Verified, not assumed:** `up --wait` exits 0 with all six services healthy ·
`001` round-trips (upgrade → downgrade → upgrade, ending at 6 tables / 5 enum
types / version `001`, with the downgrade dropping every table and type) ·
`/health` returns `{"status":"ok"}` · a task round-trips through the broker
(`celery inspect ping` → `pong`) · Redis reports `appendonly yes`,
`appendfsync everysec`, `maxmemory-policy noeviction` with AOF files on disk ·
the `nigraan` bucket exists and is private · `make test` and `make lint` pass
inside the container.

**Verified for 1.2:** all four tables register in `Base.metadata` ·
autogenerate proposes exactly those four tables and three indexes with no
spurious diff and no proposed drop · an `Incident` round-trips through Postgres
storing `'Fighting'` and reading back as `CrimeClass.FIGHTING` · 27 tests pass
locally and in the container, up from 1.

**Tasks 1.1, 1.3, 1.4 and 1.10 — the schema is now aligned.** Two migrations,
split as argued above.

- **`002_new_tables`** — `zones`, `coverage_gaps`, `gatekeeper_metrics`,
  `missed_detections`, `evidence_records`, plus the `gapcause` and
  `gatekeeperstage` types. **D10, D11, D16, D17** and D24's Phase-1 part.
- **`003_realign_existing`** — `users.language`; `cameras` loses
  `is_ptz_capable`, gains `prefer_substream`, and `zone_id` becomes a real FK;
  `incidents` gets `weapon_signal`, `source`, `zone_id`, `guard_outcome`,
  `correlation_id`, a bounded `dismissal_reason`, the six BDR-008 routing
  columns and a `camera_id` FK; `incident_events` gets `client_action_id` and
  `correlation_id`; `crimeclass` gains `UNCLASSIFIED` and `CAMERA_OFFLINE`.
  **D1-D9, D15, D18, D19.**
- **1.3 is closed inside `003`.** `client_action_id` carries a *partial* unique
  index on `(incident_id, client_action_id) WHERE client_action_id IS NOT NULL`.
  Partial matters: server-originated transitions carry no client id, and a
  plain unique index would allow only one such row per incident.
- **1.4** — Pydantic schemas realigned. `IncidentOut` matches
  `nigraan-frontend/src/types/index.ts` field for field, minus `person_id`
  (Phase 5, D24). `DismissBody.reason` changed from free `str` to the
  `DismissalReason` enum: FR-M07-06 forbids free text, and the API was the last
  place still accepting it.
- Three §7.4 composite indexes replaced single-column indexes from `001` that
  were prefixes of them, and therefore redundant.

**Verified against a real Postgres, not asserted:**

- `make nuke && make demo` reaches `003` from destroyed volumes in 92 s.
- Each migration round-trips, and `downgrade base` leaves exactly one table
  (`alembic_version`) and **zero** orphaned enum types.
- `alembic revision --autogenerate` on the finished schema emits `pass` — the
  phase exit criterion met. Models and database agree exactly.
- A live insert exercises the result: a `ZONE_RULE` Intrusion carrying a zone
  FK; a `SYSTEM` incident using the new `UNCLASSIFIED` value with JSONB
  `contributing_sources`; a guard with `language=UR`; a camera with
  `prefer_substream`. **Replaying a `client_action_id` is rejected by the
  index**, while two events with a NULL one both insert — D6 demonstrated
  rather than claimed.
- 27 tests and ruff pass locally and in the container.

> **Reversing D18 is not free.** Postgres has no `ALTER TYPE ... DROP VALUE`, so
> `003`'s downgrade rebuilds `crimeclass` and swaps both columns over. It fails
> by design if any row actually uses `UNCLASSIFIED` or `CAMERA_OFFLINE` —
> silently rewriting those rows to another class would corrupt the very
> training data the active-learning export reads.

**Task 1.7 — seed data.** `app/seed.py`, wired into `make demo` as
`up -> migrate -> seed -> urls`. Five users (one per role), 8 cameras, 3 zones,
12 incidents, 32 lifecycle events, 2 coverage gaps.

- **Idempotent.** `make demo` runs it every time, and a demo that breaks the
  second time it is run is worse than no demo. A second run is a no-op that
  exits 0; `make reseed` wipes and reloads.
- **Deterministic ids.** Every primary key is a UUIDv5 over a fixed namespace,
  so incident `05` is the same UUID after every reseed. A demo script can name
  a specific incident, and the frontend's fixtures can line up with real rows.
- **All eight statuses and all four sources are represented**, because a queue,
  its filters and its empty states cannot be demonstrated — or reviewed —
  against one shape of row. The awkward rows are deliberate: a CRITICAL
  auto-verified fast path, a stale backlog replay, a dedup carrying two
  contributing sources, an unassignable camera-loss event, and a panic press
  recorded as `UNCLASSIFIED` because a panic button says "help", not what is
  happening.
- **Urdu deferred.** Task 1.7 originally specified the seeded guard at
  `language=UR`. Every seeded account is `EN` until the guard app is actually
  localised — otherwise the standing demo renders half in a language nothing
  else in the system speaks yet. The column stays (BO-7); only the seed value
  changed.

**Third defect found and fixed: `hash_password` raised for every password.**
`passlib` 1.7.4 — its final release, from 2020 — probes its bcrypt backend at
import with a deliberately over-long password to detect a historical wrap bug,
and reads `bcrypt.__about__`. `bcrypt` 5.x raises instead of truncating, and
removed `__about__` in 4.1. **Login, user creation and the seed were all
non-functional**, and nothing caught it because nothing tested password hashing.
`passlib` is dropped for the pyca `bcrypt` library directly, which is a dozen
lines and removes an unmaintained dependency rather than pinning `bcrypt<4.1`
and carrying an EOL pin. Cost factor is still 12 (NFR-SEC-1), asserted from the
hash itself. Nine tests now cover it, including the 72-byte boundary measured
in bytes rather than characters.

That is three bugs, all of the same species: **code that had never been run
against a real dependency or a real database.** Each was invisible to review and
each was found within minutes of it becoming easy to run the thing.

**Build time, measured and fixed.** A container rebuild was taking 20+ minutes
and had already failed once on a PyPI read timeout. Measurement rather than
guesswork: the link here runs at **~50 KB/s** (1 MB from Cloudflare in 20.1 s),
so the build was almost entirely download wait. Two changes:

- **A BuildKit pip cache mount**, replacing `PIP_NO_CACHE_DIR=1`. The cache
  lives in the builder and never in the image, so the layer stays the same size
  while wheels persist across builds. Measured: a rebuild after editing
  `pyproject.toml` went from **1,304 s to 67 s**, a 19× improvement.
- **The inference stack moved to a `pipeline` extra.** opencv (107 MB),
  onnxruntime (45 MB) and the numpy they pull in (37 MB) are 189 MB of the
  361 MB installed set, and **nothing imports any of them** — `app/pipeline/`
  is seven empty `__init__.py` files totalling 2.3 KB. Phase 2 task 2.0 turns
  them back on.

For a three-person team on links like this, one person should build and push
the image to a registry rather than each paying the download; a pull also
resumes on failure, which a pip install does not.

**Task 1.9 — RS256. D14 closed, and Phase 1 with it.**

HS256 used one shared secret to both sign and verify, so every component able
to *check* a token could also *mint* one — which is exactly the risk M01-R1
names. Tokens are now signed with an RSA-2048 private key and verified with the
public half.

- **Keys live at `/run/secrets/`**, Docker's own secret mount point, so one set
  of paths serves both worlds: a `keys-init` one-shot generates a development
  pair into a volume, and production mounts a real Docker secret at the same
  path with no code or config change. `api` and `worker` mount it **read-only**.
- **`SECRET_KEY` is gone**, not merely unused. It existed only for HS256, and
  `config.py` had promised the shipped default would "disappear rather than
  being ignored". A default signing secret in a public repository is a real
  weakness that whoever forgot to override it would never notice.
- **`algorithms` is pinned to RS256 on verification.** Two tests forge tokens by
  hand — one using the public key as an HMAC secret with `alg: HS256`, one with
  `alg: none` — and assert both are refused. They are assembled without library
  help on purpose: `jose.jwt.encode` refuses to build such a token, which is a
  good guard but is the library's, not ours, and going through it would leave
  our verifier untested.
- **Rotation is cheap, and the procedure is documented** (M01-R1) in
  `nigraan-backend/README.md`. Refresh tokens here are opaque strings in Redis
  rather than JWTs, so replacing the keypair invalidates only access tokens — at
  most 15 minutes of them. Every session survives and nobody is logged out.

**Verified against the running stack, not asserted:** a real login returns a
token whose header reads `{"alg":"RS256"}` with a **256-byte signature**
(2048-bit RSA; an HMAC would be 32) and `exp - iat = 900s` · that token
authorises `GET /incidents` and returns the 12 seeded rows · a tampered token
gets HTTP 401 · the private key is `0600`, the mount is read-only, and a write
attempt from `api` fails · re-running `keys-init` reports "already present —
leaving it alone".

**A fourth defect, found by testing the thing rather than trusting it.** The
first login attempt failed with HTTP 422, not from the auth work but from the
seed: every account was at `@nigraan.local`, and `email-validator` rejects
`.local` as an RFC 6762 special-use name. **All five seeded accounts were
unusable**, and `make demo` had reported success. Addresses moved to
`.example` (RFC 2606, reserved for exactly this and unable to collide with a
real domain), and `tests/test_seed_data.py` now validates every seeded address,
plus the zone geometry, the camera and zone references and the status coverage,
before any of it reaches a database.

---

### Phase 1 — schema and infrastructure complete, lifecycle outstanding

The original ten tasks are done. `git clone && make demo` brings up a migrated, seeded,
healthy five-service stack in ~40 s on a warm cache, and every drift item in
scope for the phase — **D1–D11, D13–D19** and D24's Phase-1 part — is closed.

#### Tasks 1.11 and 1.12 — done

**D25, D26 and D30 closed; D32 partly.**

`POST /incidents/{id}/transitions` replaces all seven verb endpoints — they now
return 404, and the state machine is enforced at one point as FR-M06-05 asks.

- **Idempotent replay works** (FR-M06-06): a repeated `client_action_id` returns
  the current incident with 200, writes no second event, and persists the key.
  The replay check runs **before** validation, deliberately — a resend of an
  action that already succeeded must not be refused for being illegal *now*. The
  guard sent it when it was legal; the response was lost, not the action.
- **The concurrent race is handled.** Two simultaneous identical requests both
  return 200 and exactly one event is written: the unique index catches the
  loser, which then returns what the winner produced.
- **The actor comes from the token.** `TransitionRequest` has no `actor_id` field
  at all, so no client can attribute a transition to someone else on an
  append-only record. Verified by sending one and confirming it is ignored.
- **Dispatch to an unknown guard is 422, not 500** (part of D32), and a real user
  who is not a FIELD_GUARD is refused too.
- **`guard_outcome` is captured on resolve** (D30).

**The verification was kept, not thrown away.** `tests/test_transitions.py` holds
unit tests that always run plus live tests that skip when no stack is reachable.
`make test` runs them from inside the container — **79 passed** — while the host
and CI skip them: **67 passed, 12 skipped**. `NIGRAAN_E2E_URL` points them
elsewhere.

#### Task 1.13 — done

**D27 closed.** The table was rewritten against the state diagram in SRS_v2 §6
rather than against the prose, because the diagram is exhaustive and the prose
is not. That turned up **three edges nobody had scoped**, including one in
neither the review nor the plan entry:

- `PENDING_VERIFICATION → VERIFIED` and `→ DISMISSED` were OPERATOR-only; the
  spec gives both to Security Command as well (FR-M06-02a's HIGH tier puts an
  incident in both queues, and "either role may verify or dismiss it").
- **`VERIFIED → DISPATCHED` now permits the operator** (FR-M06-03a) — the
  latency correction made to the documents long ago and never to the code.
- `VERIFIED → DISMISSED` and `DISPATCHED → DISMISSED` are the recall path
  (FR-M06-02b), previously absent, so an auto-dispatch could not be reversed.
- **`DISPATCHED → VERIFIED` — a guard declining an assignment.** Missing
  entirely and not in the drift register either. It clears `guard_id` so the
  incident returns to the dispatch queue: the incident is still real, only the
  assignment failed, and routing it to `DISMISSED` would discard a genuine
  incident because one guard could not attend.
- CRITICAL now enters at `VERIFIED` with `auto_verified = true` (FR-M06-02a).

> **Auto-dispatch is deliberately not implemented.** FR-M06-02a also wants a
> CRITICAL incident sent to the nearest on-duty guard, and there is no duty
> roster to ask — see **D33**. A CRITICAL therefore arrives verified and waits
> for a dispatcher. That is the safe half of the requirement rather than a guess
> at the other half, and it is recorded rather than quietly skipped.

**Testing, given that an error here is expensive in both directions** — a
missing edge blocks real work at three in the morning, a spurious one grants an
authority the design withholds, and neither shows up on a happy path:

- **The whole `status × status × role` product is asserted**, all 320
  combinations, with no sampling. 409 (not from here) and 403 (not by you) are
  checked separately, because a client acts on the difference.
- **`test_the_table_matches_the_specification`** compares the table to the
  diagram edge by edge, transcribed by hand rather than derived from the code —
  a test that computes its expectation from the code under test proves only that
  the code equals itself.
- Structural guarantees: every status reachable from `DETECTED`, no self-loops
  (the 60 s and 90 s escalations are events, not progress), `RESOLVED` terminal
  and `DISMISSED` not, no guard may dismiss, no society manager may transition,
  and ADMIN holds no operational authority.
- **401 → 421 tests.** In-container `make test` runs the live ones too and all
  pass.

**A seeded state the system can no longer produce.** Implementing the routing
rule made incident `04` — CRITICAL sitting in `PENDING_VERIFICATION` — an
impossible state, so the demo would have displayed one. It is now HIGH, which is
also the more faithful reading of BDR-007: a weapon raises priority *by one
level* and never reaches CRITICAL without corroboration. Two tests now hold the
seed to both rules.


#### Task 1.14 — done

**D28 closed.** Recall already worked once 1.13 added the edges; this added the
reopen window, the mandatory reasons and the event types that make both
legible afterwards.

- **Reopen** — `DISMISSED → PENDING_VERIFICATION` within **24 hours**, by
  OPERATOR, SECURITY_COMMAND **or ADMIN**, with a mandatory reason, an
  `INCIDENT_REOPENED` event and `reopened_at` set. The dismissal reason is
  cleared: it described a judgement that has been reversed, and leaving it would
  misreport the incident to the active-learning export.
- **Past the window is 409, not 403.** The window closing is a fact about the
  incident, not about who is asking — no other user could succeed where this one
  failed, and the distinction is what a client acts on.
- **Rejection** now requires a bounded reason (FR-M06-17), recorded as an
  `ASSIGNMENT_REJECTED` event.

**Two document defects fixed on the way.**

**Four requirements shared two numbers.** `FR-M06-13` and `FR-M06-14` were each
defined twice — reopen/guard-outcome and stale-events/assignment-rejection — in
**both** SRS_v2 and MODULES_v2, the same transcription error propagated across
documents. The second pair is renumbered **FR-M06-16** and **FR-M06-17**; nothing
cited them by number, and FR-M11-05's cross-reference was repointed. Every M06
requirement is now defined exactly once in both files.

Worth noting what the duplication hid: the second FR-M06-14 specified assignment
rejection, which task 1.13 found through the state diagram and recorded as an
*unscoped* edge. It had been specified all along, under a number that pointed
somewhere else.

**No document defines the bounded rejection reasons.** FR-M06-17 and FR-M11-05
both require the reason to be bounded and neither enumerates the set.
`RejectionReason` — `ALREADY_ENGAGED`, `TOO_FAR`, `OFF_DUTY`, `NEEDS_BACKUP`,
`OTHER` — is therefore **proposed, not transcribed**, and is the only enum in the
backend invented rather than copied from the chain. It wants team confirmation
before the guard app builds a picker on it. It rides in `incident_events.notes`
because the ERD has no column and FR-M06-17 asks only that the rejection be
recorded there; a column and a migration are the answer if analytics later needs
to group by it.

**Testing.** The 24-hour boundary is asserted from both sides — 25 hours refused,
23 hours accepted — by backdating the row in the database, since there is no
endpoint for time travel and there should not be. Asserting only the closed case
would pass just as happily if the window were accidentally zero.

**The state-machine test earned its keep.** Adding ADMIN to the reopen edge broke
`test_the_table_matches_the_specification`, and the *test* was wrong: `SPEC_EDGES`
was transcribed from the diagram, which shows edges but not roles, so control-room
had been inferred where FR-M06-13's prose names all three roles explicitly.
Corrected, with a note on that edge that it is read from the requirement rather
than the picture.


#### Task 1.15 — done

**D29 and D30 closed.** `audit_logs` held only `LOGIN` and `LOGIN_FAILED`: not
one incident transition was recorded, while the backend README listed "every
state-changing route writes an audit log entry" under **rules that are not
negotiable** and NFR-SEC-11 requires an append-only trail retained 90 days. The
system was quietly violating a rule it stated.

Now every outcome is recorded — `INCIDENT_CREATED`, `INCIDENT_TRANSITION`,
`INCIDENT_TRANSITION_DENIED` and `INCIDENT_TRANSITION_REPLAYED` — with actor,
IP, the from/to pair and, on a refusal, the status code and reason.

**Refusals are audited, and that is the point.** "A guard tried to dismiss an
incident" is worth more to a security review than the successes around it, and
it is exactly the record that disappears when auditing happens only on the happy
path. It needs a rollback first and a commit of its own, because the refusal
must survive while the half-applied change must not.

Validation moved into `_validate_and_stage` so the audit wrapper around it stays
readable: every refusal is raised in one function and caught in one place.

**A real async-ORM trap, found by the tests.** Auditing a refusal returned
**500** instead of the 403 it was recording. `db.rollback()` expires every
loaded instance, so reading `current_user.user_id` afterwards triggered a lazy
reload outside the greenlet context and SQLAlchemy raised `MissingGreenlet` —
the audit of a refusal was destroying the refusal. Both handlers now capture the
actor id as a plain value before any rollback can expire it. Worth remembering
generally: **anything read after a rollback must already be a plain value.**

**Verified in the database, not just in assertions.** After a suite run,
`audit_logs` holds 229 `INCIDENT_TRANSITION`, 109 `INCIDENT_CREATED`, 28
`INCIDENT_TRANSITION_DENIED` and 6 `INCIDENT_TRANSITION_REPLAYED` rows against
the previous two action types. Tests read the table directly, because there is
no audit-browser endpoint yet — that is M13, task 6.6 — and the trail has to
exist in the store rather than merely in a response. One test asserts a refused
dispatch leaves `guard_id` untouched, which is the case the rollback ordering
exists for.

> **The other half of NFR-SEC-11 is not done.** "Append-only (no UPDATE/DELETE
> grants)" is a database grant on a restricted role, and retention is a
> scheduled job. Both are deployment concerns belonging to M13 rather than to
> this endpoint, and neither is implied by the rows now being written.


#### Task 1.16 — done

**D31 closed, and FR-M01-05 with it.**

The previous defence was the attack. Counting failures per account and hard-locking
it is not a brute-force countermeasure — it hands an attacker a way to disable the
control room, which is precisely what **M01-R3** names: fail five logins against
each operator account and the night shift cannot sign in. Five requests per
operator was the whole cost.

- **Per-IP limiting on every `/auth/*` route**, as a router-level dependency
  rather than a call inside each handler, so an endpoint added later cannot be
  left unprotected. It runs before the handler body and therefore before the
  account is looked up — that ordering *is* FR-M01-04.
- **30 requests per address per minute**, deliberately generous. The control
  room shares one LAN address, so a tight limit would lock out the room it
  protects. Brute force against bcrypt at cost 12 is hopeless at that rate
  regardless.
- **OPERATOR is never locked**, only delayed: nothing for the first two
  mistakes, then 2, 4, 8, 16, 32 seconds, **capped at 60**. An unbounded delay
  is a lock wearing a different hat. A minute per guess still defeats brute
  force while an operator who fumbled a password waits a minute instead of
  losing a shift. Every other role keeps the hard lockout.
- **`make unlock EMAIL=…`** and `make locked` (FR-M01-05). A console command,
  not an endpoint: an admin-only unlock route fails exactly when it is needed,
  because a locked-out control room includes the administrator. Shell access to
  the edge server is the authorisation, and a stronger one than a password.

**A dead setting turned out to be a live bug.** `FAILED_WINDOW_MINUTES` existed
in config and was never read. FR-M01-04 says five failures **within a 10-minute
window**; the code counted forever, so four failures last month plus one typo
today locked the account. The counter now lives in a Redis key whose TTL *is*
the window — a column cannot expire — and `users.failed_attempts` is kept in
step because the ERD declares it.

**Verified:** ten wrong passwords against an operator, then the correct one
still works · an admin hard-locked at five · a 429 with `Retry-After` for an
email belonging to no account, which is the proof the limiter fires before the
account is considered · `/auth/refresh` limited too, not just login · a
successful sign-in clears the window · and the unlock path exercised for real —
locked, listed by `make locked`, cleared by `make unlock`, signed in again.
**458 tests pass in-container, none skipped.**

> **Not done: "alert admin on repeated lockouts"**, the third mitigation listed
> under M01-R3. It needs the notification fan-out that arrives in Phase 4
> (task 4.10), and is noted here rather than quietly dropped.


#### Task 1.17 — done. **Phase 1 is complete.**

**D32 closed**, and with it the last item in the phase.

- **Typed query filters.** `camera_id` and `priority` were declared `str` and
  compared against a UUID column and an enum column, so a malformed value
  travelled to Postgres and returned a 500. Declaring the real types moves the
  refusal to FastAPI, which answers 422 and names the offending parameter.
- **`incident_events.actor_id` is a nullable foreign key** (migration `004`),
  `ON DELETE RESTRICT`: deleting a user must not erase who did what.
- **System events carry no actor.** Routing on creation is not something a
  person did, and attributing it to whoever posted the incident misreported the
  decision. The all-zeros UUID that stood in for this would have violated the
  new constraint the first time the Phase 2 triage consumer created an incident
  with no operator behind it — the placeholder was a latent break, not a
  cosmetic one.
- **`language` is exposed on `/auth/me`** (D9, BO-7). The client had nowhere
  else to learn it.
- **`UserCreate` deleted.** No endpoint used it, user management is task 6.6,
  and it declared `min_length=8` with no upper bound while `hash_password`
  raises above 72 bytes — so the first long password would have been a 500 for
  whoever wired it up. It gets written with the policy it belongs to.

**Verified:** five malformed filter values each return 422 · well-formed filters
still match, and an unknown-but-valid camera id is an empty page rather than an
error · system events have a null actor while human transitions keep theirs · a
hand-written INSERT naming a nonexistent actor is refused **by the database**,
not only by the model · `004` round-trips · autogenerate proposes nothing.

---

### Phase 1 complete — 2026-08-16

All seventeen tasks are done. `git clone && make demo` reaches a migrated,
seeded, healthy five-service stack with a working RS256 login in about two
minutes cold, forty seconds warm. **470 tests pass in-container, none skipped.**

**Closed:** D1–D11, D13–D19 and D25–D32 — every schema item, and every
behavioural item the review found.

**Closed in Phase 2:** **D12** Socket.IO (task 2.1) · **D20** session revocation
(task 2.10) · **D34** the web client's API base path.

**Still open, each with a home — and as of v3.4 that claim is true.**
**D21** assistant locality (**6.11**) · **D22** export privacy (**5.11**) ·
**D23** evidence backup (Phase 6) · **D24** six ERD tables, each scheduled to
the phase that fills them · **D33** the duty roster, which blocks auto-dispatch,
is why the CRITICAL fast path stops at `VERIFIED`, and is why every 90-second
escalation currently resolves to `UNASSIGNABLE`.

> Three of those had no task row when Phase 2 opened. D20 appeared in no phase
> table at all; D21 was assumed covered by 6.3, which answers a different
> question; and D22 depended on an active-learning export that §9 asserted a
> property of and no phase built. The sentence above had been true when it was
> written and quietly stopped being true — the same failure as the five
> `IDEA.md` §19 deliverables, found the same way: by checking rather than
> re-reading.

**Nine defects surfaced during this phase, and they were all one species: code
that had never been executed against a real dependency, a real database or a
real request.**

1. `001_initial` had never successfully run — a duplicate `CREATE TYPE`.
2. Every incident insert failed: SQLAlchemy persisted enum *names*, the type
   held *values*.
3. Every password hash raised — `passlib` 1.7.4 against `bcrypt` 5.x.
4. Every seeded account was unable to log in — `.local` is a reserved name.
5. The single transitions endpoint was seven, enforcing the machine in seven
   places, two of them colliding.
6. `client_action_id` was accepted and discarded, so the mobile double-apply
   was live behind a guard that never fired.
7. The state machine refused the operator dispatch its own specification
   grants, and lacked the guard-reject edge entirely.
8. No transition wrote an audit row, against a rule the README called
   non-negotiable.
9. Account lockout *was* the denial of service it was meant to prevent.

None were catchable by reading. Each was found within minutes of the relevant
thing becoming easy to run, which is the argument for D13 having been ranked the
biggest risk in the repository — now evidence rather than assertion.

Two document defects were fixed alongside: four requirements sharing two
numbers, in both SRS_v2 and MODULES_v2, and §8's placement of the compose file
contradicting Phase 1's own exit criterion.

**Next: Phase 2**, opening with task **2.0** — restore the `pipeline` extra to
the Dockerfile, or the first inference import fails.


the malformed-`camera_id` 500, the `actor_id` FK, `language` on `UserOut`, and
the dead `UserCreate` schema.


**Tasks 1.11-1.17 remain**, added after a line-by-line review of `incidents/`
and a live end-to-end exercise of the API found eight behavioural defects
(**D25-D32**) that a schema-only register could not see. Two of them —
D27's operator-dispatch rule and D26's dropped idempotency key — are
corrections already made to the documents and never to the code.

**Task 1.3 was recorded as complete in error.** Its wording covered both the
column and the endpoint; only the column shipped. The endpoint is now 1.12, and
1.3 is narrowed to what it actually delivered. Recorded here rather than quietly
amended, because the plan is only useful if its "done" means done.

Still open elsewhere, and scheduled rather than forgotten: **D12** (Socket.IO,
Phase 2), **D20** (session revocation), **D21–D23** (assistant locality, export
privacy, evidence backup) and the remaining six tables of **D24**.

**Four bugs surfaced during this phase, all of one species: code that had never
been executed against a real dependency, a real database or a real request.**
`001_initial` had never run; every incident insert failed on enum casing; every
password hash raised; and every seeded account was unable to log in. None were
catchable by review, and each was found within minutes of the relevant thing
becoming easy to run. That is the argument for D13 having been ranked the
biggest risk in the repo, and it is now evidence rather than assertion.

**Exit:** `git clone && make demo` brings up the stack with data, on a machine that has only Docker. Migrations `002` and `003` each round-trip (`upgrade` then `downgrade`), and `alembic revision --autogenerate` on the finished schema proposes **no changes** — the strongest available proof that the models and the database agree.

**Demo after this phase:** *"Here is the system running from a clean clone in one command, with the full data model the design documents specify."* Modest, but it is the foundation every later demo stands on.

---

### Phase 2 — Real-time spine and the pipeline seams

**Owner:** S (2.1–2.3, 2.8–2.9) · H (2.4–2.5) · A (2.7) · **~42–52 h** · Parallel after 1.4

| # | Task | Output |
|---|---|---|
| 2.1 | Socket.IO server with **handshake JWT auth**; rooms derived from role; guards see only their own dispatches (D12) | FR-M01-08 |
| 2.2 | Redis **Streams** `detection` + consumer group; **dedicated Triage consumer process** (not in a web worker) | FR-M06-01, BDR-004 |
| 2.3 | Triage consumer: event → priority → `Incident` row → Socket.IO emit. Idempotent on stream-message id | Detection becomes an incident, live |
| 2.0 ⚠ | **Add the `pipeline` extra to the Dockerfile's install** — `pip install -e ".[dev,pipeline]"` | onnxruntime and opencv were moved out of the default install in Phase 1 because nothing imported them; **2.4 and 2.5 below are the first code that imports them**, so this runs immediately before 2.4 — not at the top of the phase, where it would re-add ~190 MB to every rebuild during 2.1–2.3, which need none of it, or it will fail on `ModuleNotFoundError` |
| 2.4 | `BinaryScreener` / `Tier2Classifier` Protocols + `HeuristicScreener` + `ScriptedClassifier` (§3.1) | The GPU seam exists |
| 2.5 | `MotionStackBuilder` — 3-channel composite `[frame_t, abs(frame_t − frame_t−5), abs(frame_t − frame_t−10)]` | Feeds Tier-1 whichever impl is active |
| 2.6 | **RTSP simulator** — MediaMTX + FFmpeg looping fixture clips as real RTSP endpoints | Development and demos need no cameras |
| **2.7a** | **LAN discovery — the server half.** `/.well-known/nigraan.json` so a client can confirm what it found and learn the paths, plus an mDNS advertiser that refuses to announce an unreachable address | BDR-009, FR-M06-09a. **Done** |
| **2.7b** → **4.9** | **LAN discovery — the client half.** Foreground Socket.IO connection held by the guard app through Android Doze and iOS background suspension | **Moved to 4.9**, where the guard app is rewired. See the note below |
| 2.8 | **Priority-tiered routing** in the Triage consumer: CRITICAL auto-verify + auto-dispatch, HIGH to both queues, recall path | FR-M06-02a/02b |
| 2.9 | **Two escalation timers** (60 s `PENDING_VERIFICATION`, 90 s `VERIFIED`) as Celery Beat sweeps, plus `UNASSIGNABLE` handling | FR-M06-04/04a/04b |
| **2.10** | **Session revocation (D20)** — deactivate / lock / delete / role change blacklists the token in Redis **and force-closes the user's open sockets within 5 s**, with a `SESSION_REVOKED` audit row. The 5-minute socket re-authorisation of FR-M01-14 ships with 2.1, since it is the same handshake code; this task is the immediate half | FR-M01-13/14/15. **Was in no phase table at all** until v3.4, despite §1.3 claiming every open drift item had a home |

> **⚠ Task 2.7 was split, and the reason is that half of it cannot be verified here.**
> BDR-009 needs two things: the server must be *findable*, and the guard app must *hold a connection*. The first is ordinary backend work with a testable failure mode — **2.7a, done**. The second depends on Android Doze and iOS background suspension, which vary by device and vendor and cannot be exercised from a container.
>
> Writing it now would mean shipping mobile code whose central claim — *it stays connected* — was untested, next to a guard app that is already scheduled for a rewire at **4.9**. So it moves there, where it can be run on a real handset against a real network. **Budget 8–12 h and treat the estimate as soft**; if it proves intractable inside Expo managed, the fallback is a short foreground-service ejection, and that call should be made early rather than at the end.
>
> **The configured-host path is complete without it.** A guard app given an address — typed once, or pushed by MDM — can already confirm the server and connect. mDNS only removes the typing.

**Exit:** publishing a synthetic `DetectionEvent` to the stream creates an incident and lights up the operator dashboard in under a second. Killing and restarting the Triage consumer loses nothing (the group re-delivers unacked messages). **A guard device on the LAN receives a dispatch with the WAN interface disabled.**

**Demo:** *"Watch — I publish a detection, and the alert appears on the operator screen, the guard's phone buzzes, and the audit trail records who saw it when. Now I kill the consumer mid-flight and restart it; nothing is lost."* The restart is worth rehearsing — durability is hard to assert and easy to show.

### Phase 2 progress

**Task 2.1 — the real-time spine is authenticated. D12 closed.** A Socket.IO
server mounted at `/socket.io`, refusing any handshake that does not carry a
valid token, and placing every accepted socket in exactly the rooms its identity
earns: `role:{ROLE}`, plus `guard:{user_id}` for field guards.

- **Three files, split along the module boundary.** `app/auth/socket_auth.py`
  (M01) validates and derives rooms and imports no `socketio` at all, so that
  logic is testable without a server, a loop or a client. `app/realtime/`
  holds the server, and is the only place in the codebase that imports
  `socketio`. The emitter lands with 2.3 in `app/incidents/`, per MODULES §M06.
  `app/realtime/` is not named in MODULES — it is infrastructure both M01 and
  M06 need and neither should own, and having M01 import M06's emitter to reach
  the server would be worse.

- **The client manager is `AsyncRedisManager`, and that is load-bearing.**
  BDR-004 puts the Triage consumer in its own process. An in-process manager
  would deliver its `incident:created` to the zero sockets that process holds —
  and an emit to nobody raises nothing, so the system would look healthy and
  never alert. `test_an_emit_from_another_process_reaches_a_connected_socket`
  exists to make that failure loud.

- **The role comes from the database row, not the token's role claim.** A token
  minted before a demotion carries the old role for up to fifteen minutes. Read
  the row and a demotion takes effect at the next handshake or the next sweep.

- **FR-M01-14 shipped with it**, because it is the same handshake code: a
  five-minute sweep re-validates every socket and reconciles rooms **in both
  directions**. `reconcile_rooms()` is extracted and separately tested for one
  reason — an implementation that only ever *joins* passes every test about
  receiving events while leaving a demoted `SECURITY_COMMAND` in the command
  room until they happen to reconnect. The remaining half of D20 (blacklisting
  the token, force-closing sockets on deactivation) is task 2.10.

- **Mounted, not wrapped.** `socketio.ASGIApp(sio, other_asgi_app=app)` is the
  usual pattern and it replaces the exported `app` with something that is no
  longer FastAPI — breaking `TestClient(app)` and every later `include_router`.

- **The handshake accepts the auth payload only.** `MODULES_v2.md` §M01
  specifies `io(url, {auth: {token}})`. No header path and no query parameter:
  a query parameter puts the token in access logs, and a second undocumented
  path is how a contract grows a version the documents do not describe. If the
  guard app needs another shape at 2.7, the contract changes first.

**Verified for 2.1:** 31 tests, 16 of which need no stack · the engine.io
handshake answers on `/socket.io/` with a websocket upgrade offered ·
`app.main` imports with Redis unreachable, so CI does not break on the new
manager · a guard receives their own dispatch and **not** one addressed to
another guard — and a mutation check confirms that test fails when the emit
goes to `role:FIELD_GUARD` instead, so it is not vacuous · an operator does not
receive guard-addressed traffic · a deactivated account cannot open a socket,
with a positive control proving the same account connects while active · an
`alg:none` forgery is refused · **501 pass in-container, 440 pass with no stack
and no Redis reachable**, ruff clean.

**Not covered:** the sweep *loop* is not exercised end to end — only
`reauthorise()` and `reconcile_rooms()`, which is where the logic is. Proving
the 300-second timer fires would mean either waiting five minutes or making the
interval a setting purely for a test to shorten. Recorded rather than papered
over.

**Tasks 2.2 and 2.3 — detection becomes an incident, live.** The `detection`
Redis Stream, a `triage` consumer group, and the Triage Agent running in its own
container. Publishing an event now creates a routed incident and lights up the
operator's socket with no HTTP request anywhere in the path.

- **Exactly-once, enforced by the primary key.** A consumer group is
  at-*least*-once: crash after the commit and before the `XACK` and the entry is
  redelivered. So `incident_id = uuid5(NAMESPACE, stream_message_id)` and the
  duplicate insert is refused by Postgres. **No `processed_ids` table and no
  Redis set** — both are a second store that has to stay in step with the first,
  and neither can be written atomically with the incident row. The primary key
  already is. The seed has used deterministic ids since Phase 1, so this is the
  established pattern rather than a new one.

  *Stated rather than buried:* stream ids are unique and monotonic for the life
  of the stream, so deleting and recreating it could in principle re-issue an id
  and drop a genuinely new event as a duplicate. Nothing deletes the stream, and
  `make nuke` clears Redis and Postgres together.

- **Priority is a pure function, in its own module.** `app/incidents/priority.py`
  has no database, no clock and no I/O, so FR-M06-02's table is tested
  exhaustively at its boundaries rather than inferred from what the consumer
  happened to do. That includes the two rules easiest to get subtly wrong: a
  weapon signal **bumps one level and saturates** (BDR-007 — it never raises an
  alert alone, so a weapon on a 0.10 detection is MEDIUM, not CRITICAL), and
  `UNCLASSIFIED` is MEDIUM regardless of confidence (FR-M03-17 — that number is
  an anomaly score with no class behind it).

- **LOW returns an empty room tuple, and that is the requirement.** FR-M06-02a
  says *"silent log, no surface"*. The incident is written — analytics and the
  active-learning export read it — and interrupts nobody.

- **Every path acknowledges.** An entry that is never acked is retried forever,
  so one malformed message would wedge the group and stop every later detection.
  Created, already-existed, and unusable all ack; the third is a deliberate
  poison-message policy, because retrying a foreign key against a camera that
  does not exist cannot ever succeed.

- **`XAUTOCLAIM` reclaims what a dead consumer left pending**, or that detection
  is never turned into an incident — the precise loss the durable stream was
  chosen to prevent.

- **The session factory is injected.** Production always passes `SessionLocal`,
  but an asyncpg pool belongs to the loop that created it and pytest-asyncio
  gives each test a fresh one. Reaching for the module global surfaced as
  `InterfaceError: another operation is in progress`, a message that describes
  the symptom and hides the cause.

**Verified for 2.2/2.3:** 34 tests, 25 of which need no stack · `docker compose
up --wait` exits 0 with **all six** services healthy in 43 s warm ·
**535 pass in-container, 465 with no stack and no Redis reachable** · ruff clean.

Two mutation checks, because both guarantees are the kind that pass vacuously:
making `incident_id_for` random produces **two** emits from one message id, so
the redelivery test genuinely fails on a broken key; and
`test_two_different_detections_create_two_incidents` catches the opposite error,
a dedup so broad it never creates a second incident at all.

**The Phase 2 exit criterion, proven manually on 2026-09-06:** the consumer was
stopped, a detection published (incident count: 0), and the consumer restarted —
the incident appeared in about five seconds, `HIGH` / `PENDING_VERIFICATION`.
Written up as `DEMO_SCRIPT.md` §3. Not automated: reproducing "no consumer is
reading" in-process means stopping the deployed one, and a test that races it
would be flaky rather than durable.

**Still open in Phase 2:** 2.4–2.6 (the pipeline seams and the RTSP simulator,
with 2.0 immediately before them), 2.7 (LAN discovery), 2.9 (escalation timers),
2.10 (session revocation). **2.8's routing half landed here** — priority
determines the rooms and CRITICAL is created `VERIFIED` — and its auto-dispatch
half stays blocked on D33's duty roster, which is why the CRITICAL fast path
stops short of `DISPATCHED`.

**Tasks 2.0, 2.4 and 2.5 — the GPU seam exists, and the pipeline can be
assembled without a single trained weight.**

- **2.0.** The `pipeline` extra is back in the image. It went in immediately
  before 2.5 rather than at the top of the phase, because 2.1–2.3 import none of
  it and it costs **513 MB → 941 MB**. That is the price of the seam and it is
  worth paying once, here, rather than on every rebuild since 2.1.

  **It did not install cleanly, and the failure is worth recording.**
  `opencv-python-headless==4.9.*` aborts on import under NumPy 2 —
  `numpy.core.multiarray failed to import` — because wheels before 4.10 carry
  the NumPy 1.x C ABI. The pin was the defect: `TECH_STACK_REVIEW` §8.1
  specifies "OpenCV 4.x" and pins no minor, so `>= 4.10` stays inside the
  contract while `== 4.9.*` had silently narrowed it. **NumPy is now declared
  explicitly** too — three packages in that extra share its C ABI, so which
  major resolves is a compatibility decision, not an implementation detail of
  whichever dependency pip consults first. Left alone, this would have surfaced
  in Phase 5 with a GPU booked and a deadline.

- **2.4.** `BinaryScreener` and `Tier2Classifier` as `runtime_checkable`
  Protocols, with `HeuristicScreener` and `ScriptedClassifier` behind them, and
  `app/pipeline/factory.py` as **the only module that names a concrete
  implementation**. Everything else takes the Protocol. That is the property the
  GPU deferral rests on: Phase 5 is `TIER1_IMPL=onnx` plus a file, not a search
  for call sites.

- **`ModelCrimeClass` has four members and the tests enforce it.** BDR-003 is
  the decision most easily undone by accident — adding `Intrusion` to the
  classifier's output looks like a one-word improvement, and would set a learned
  guess against a rule that is correct by construction. `UNCLASSIFIED` is
  excluded for a different reason: it is what M06 records when Tier-2 *did not
  answer* (FR-M03-17), and letting the model emit it would blur "I looked and
  could not tell" into "I never ran".

- **The stubs announce themselves at WARN on construction**, per risk R3 and
  plan §9, and a missing weights file falls back rather than crashing — an edge
  box that will not boot because a model is absent is worse than one running the
  heuristic and saying so, since nothing in the alert path needs Tier-1 to exist
  at all (BDR-003). A *typo* in the config falls back too, but at **ERROR**:
  silently defaulting `TIER1_IMPL=onxn` to the stub is how a deployment believes
  it is running a model.

- **One deviation, deliberate.** Plan §3.1 describes the heuristic as
  "optical-flow magnitude + **person-count** + motion-ratio", but the Protocol is
  `score(motion_stack) -> float` and the trained EfficientNet-B0 consumes the
  stack and nothing else. A required parameter the real implementation ignores
  would corrupt the seam, so `person_count` is an **optional keyword** outside
  the Protocol: Bouncer-2 has just counted people when it decides to run Tier-1
  and passes the real number, while anything calling through the bare Protocol
  omits it and a spatial-spread proxy stands in.

- **2.5.** `MotionStackBuilder` produces
  `[frame_t, |frame_t − frame_(t−5)|, |frame_t − frame_(t−10)|]` from a bounded
  per-camera ring buffer. Two details carry real bugs: differences are computed
  in `int16` because **uint8 subtraction wraps**, so 10 − 20 becomes 246 and a
  small darkening reads as a huge change — a screener that fires on shadows; and
  a cold builder returns `None` rather than a padded stack, because padding
  hands Tier-1 a confident "nothing is happening" for the first ten frames after
  every reconnect.

**Verified for 2.0/2.4/2.5:** 36 tests, **all of which run with no stack at
all** · `numpy 2.4.6 / cv2 4.14.0 / onnxruntime 1.29.0` all import ·
`up --wait` still exits 0 with six healthy · **571 pass in-container, 501 with
no stack and no Redis** · ruff clean.

**Task 2.9 — the escalation timers.** Two deadlines, two different holes, both
run by a **separate `beat` container**.

- **60 s in `PENDING_VERIFICATION`** (FR-M06-04): nobody has looked. Siren,
  command notified, `TIMEOUT_ESCALATED` recorded — and **no status change**,
  because the incident still needs a human verdict and moving it would report
  that one had been given.
- **90 s in `VERIFIED`** (FR-M06-04a): somebody agreed it was real and then
  nobody dispatched. BDR-008 is blunt about why this one exists — the original
  design escalated operator inattention and left dispatcher inattention open,
  with `SECURITY_COMMAND` characterised as *"often off-site"*.

- **Idempotency comes from the event log, not a new column.** The sweep runs
  every 15 s against a 60 s deadline, so without a marker one unattended
  incident produces four sirens a minute. `incident_events` is append-only and
  already authoritative, so the query asks it directly — no migration, and no
  second store that could disagree with the first.

- **The 90-second clock keys on `updated_at`, not `created_at`.** FR-M06-04a
  applies again after a guard declines and hands the incident back;
  `created_at` cannot express that, and would escalate a two-hour-old incident
  the instant it was verified.

- **`find_nearest_on_duty_guard()` is a stub that returns `None`, on purpose.**
  D33 means `USER` has no duty state. The alternatives were both worse: guess a
  guard — dispatching a real person on an ordering that means nothing, and
  *looking* like it works — or skip the timer entirely and ship the escalation
  path untested next to the roster it depends on. Instead the seam exists, the
  timer runs through it, and `None` routes to **FR-M06-04b**, which already
  covers exactly this: flagged `unassignable`, banner, ADMIN and
  SECURITY_COMMAND told. The log says *which* reason produced the `None`.

- **`UNASSIGNABLE` is a flag, not a status.** SRS §6 has eight statuses and this
  is not one of them; the incident stays `VERIFIED`, waiting.

- **Beat is its own container, not `worker -B`.** Embedded beat saves a
  container and its failure mode is silent: a second worker would schedule the
  same sweep and every escalation would notify twice.

**Verified for 2.9:** 17 tests · the **deployed** beat+worker escalated a
planted incident within ~3 polls, with a null actor and `SYSTEM` role · polled
60 times across several sweep cycles and the escalation count stayed at **1**,
so the deployed sweep is idempotent and not merely the unit test's copy of it.

> **Caught by running it, not by testing it.** All 17 tests passed while the
> deployed worker was logging `Received unregistered task`. `up -d` had not
> recreated the worker — its own config had not changed — so the process
> predated the task module. The unit tests called the sweeps directly and could
> never have seen it. The e2e check is the only reason it was found.

**Task 2.10 — session revocation. D20 closed.** Revocation now means revoked.

- **Access tokens: a revocation epoch, not a token blacklist.** There is no
  `jti` and no record of which tokens exist, so `revoked:{user_id}` holds a
  timestamp and any token whose `iat` predates it is refused. One key, O(1),
  and it expires by itself once every token it could refuse has expired anyway.
- **Refresh tokens are deleted**, via a new reverse index — the forward mapping
  is token → user, and scanning every key to find one user's tokens is O(all
  sessions) at exactly the moment somebody is being locked out.
- **Sockets close over pub/sub.** The FR-M01-14 sweep would notice in up to five
  minutes; FR-M01-13 says five seconds. Same control-plane pattern BDR-004 keeps
  for config hot-reload — a signal worthless if stale.
- Every socket now joins `user:{user_id}`, which carries no events and exists
  only so one person's connections can be found and closed.

> **A real security bug, found by a failing test.** The first version used
> `int(time.time())` for the epoch. JWT `iat` is whole seconds, so a token
> minted at 10.7 s carries `iat = 10` — and `10 < 10` is false, so **any token
> issued in the same second as the revocation survived for its full fifteen
> minutes.** When the revocation is a lockout triggered by an attacker guessing
> passwords, that surviving session may be theirs. Fixed by rounding the epoch
> **up**: everything issued during the current second is revoked, at the cost of
> a legitimate re-login inside that same second also being refused. Over-revoking
> for under a second is the safe direction.

> **And a second gap the tests caught:** the check was added to
> `deps.get_current_user` but not to the socket handshake, so a revoked user
> could have their socket closed and open a new one two seconds later with the
> same token. `test_a_socket_cannot_be_reopened_with_the_revoked_token` failed
> until the handshake checked too.

**Verified for 2.10:** 16 tests · a token that worked a moment earlier returns
**401** immediately after revocation · an open socket closes within the
five-second budget · a new socket with the same token is refused · the account
can sign in again a second later · revoking one user leaves another's session
untouched · `SESSION_REVOKED` carries all four fields FR-M01-15 names · and the
**lockout path** — the one trigger that exists today — revokes in-process.

> **`connections_closed` is the count closed by the revoking process.** With one
> API process holding every socket, and revocation always triggered inside it,
> that is the total. A test revoking from pytest sees 0 while the API does the
> closing over pub/sub, which is why there is a separate in-process test.

**`tests/conftest.py` now clears the per-IP auth budget before each test.** The
limiter is 30/minute and correct — a control room shares one address (M01-R3) —
but the suite is a far denser client than any control room, and past thirty it
began refusing logins with a 429 that looks like a product bug. Resetting
between tests keeps each test's traffic its own; `test_rate_limiting.py` still
spends the budget inside one test and asserts the refusal.

**Task 2.6 — the RTSP simulator.** MediaMTX serving seven camera paths, each
publishing a generated scene through ffmpeg, and the seeded cameras now point at
it: `enc::rtsp://rtsp:8554/cam-01` is an address something can actually read.

- **`cam-08` is deliberately absent.** The seed marks it `OFFLINE`; serving it
  anyway would make that status unfalsifiable, since every health check would
  find a working stream behind it. Reading it returns `400`, which is what an
  offline camera *is* — a configured address that does not answer.

- **`runOnDemand`, not `runOnInit`.** ffmpeg starts when something reads the
  path and stops ten seconds after the last reader leaves. Seven idle x264
  encoders would be a strange standing cost for a fixture on a box whose CPU
  budget SC-2 measures.

- **A real clip wins if one is present.** Drop `rtsp/fixtures/cam-01.mp4` and it
  is served instead of the synthetic scene, with no config change. That is the
  route to demoing against real pilot footage (IDEA §R7). Nothing is committed —
  `.gitignore` excludes the clips, because they are somebody's real CCTV and
  carry both a licence and people who did not consent to being in this
  repository.

- **Only RTSP is enabled.** MediaMTX serves HLS, WebRTC, SRT and RTMP by
  default; M02 speaks RTSP and the rest are ports for no benefit.

> **The fixture set was silently useless, and measuring is the only reason we
> know.** The first version drew the moving "person" with ffmpeg's `drawbox`.
> It parses `x='mod(t*80,700)-60'` without complaint, draws the box, and then
> evaluates the expression **once at initialisation** — so every stream was a
> still frame with a rectangle in it. Scored through the real
> `MotionStackBuilder`, busy cameras read **1.10** against **1.09** for quiet
> ones: a simulator that satisfied "an RTSP endpoint exists" and exercised no
> part of the gatekeeper, while looking entirely fine. `overlay` re-evaluates
> per frame; busy cameras now read **3.69** against **1.09**.
>
> Nothing about "seven healthy RTSP streams" would have revealed this. The check
> that did was scoring the streams with the code that has to consume them.

**Verified for 2.6:** 11 tests, 7 of which need no simulator · `ffprobe` reports
`h264 640x360 @ 10 fps` on a real path · `cam-08` returns 400 · a busy camera
scores more than twice a quiet one through `MotionStackBuilder`, and
`test_the_generator_uses_overlay_rather_than_drawbox` fails if anyone
"simplifies" it back · `up --wait` exits 0 with every service healthy ·
**616 pass in-container, 514 with nothing reachable** · ruff clean.

**The service count is no longer written down in the README or
`DEMO_SCRIPT.md`.** It changed twice in one phase — five, then six, now eight —
and each time the two documents disagreed for a while. "Every service reports
healthy" is both true and stable.

**Task 2.7a — LAN discovery, the server half. Phase 2 is complete.**

BDR-009 exists because the one actor standing inside the perimeter had their
notification path running through Google's cloud. On a partition the operator
verified, command dispatched, and the guard was never told — E2's own fallback
sentence gave it away: *"the sound in the control room is what reaches the
on-site guard."* The contingency was shouting.

A LAN socket only helps if the phone can find the server, and BDR-009 permits
"mDNS **or** configured host". The two turned out to be very different jobs.

- **`/.well-known/nigraan.json` is the load-bearing half**, and it works
  everywhere. Given a host — typed once, pushed by MDM, or found by mDNS — the
  app confirms it is talking to a Nigraan **edge** server rather than a captive
  portal or the wrong site, and learns where the API and socket live. A
  well-known URI rather than a path under `/api/v1`, because the client does not
  yet know where the API is; unauthenticated, because it reads this *before* it
  can log in.

  It is therefore readable by anyone on the LAN, so it is deliberately dull: an
  allow-list of eight fields, no counts, no internals, no names. A test asserts
  the field set exactly, so anything added later has to be argued for.

- **mDNS ships off by default, and that is not caution.** A container on
  Docker's bridge network *can* join the multicast group — measured — but only
  reaches the bridge, so it would advertise `172.18.0.x`. **A record pointing
  somewhere unreachable is worse than no record**, because the client believes
  it found the server and stops looking. So the advertiser refuses a loopback
  address outright, warns loudly on Docker's `172.16/12` range, and requires an
  explicit `LAN_HOST` — there is nothing sensible to guess, and the container's
  own address is precisely the wrong answer.

**2.7b — the client half — moved to task 4.9**, and the reasoning is recorded
in the phase table. Holding a connection through Android Doze and iOS background
suspension is device behaviour that cannot be exercised from a container.
Writing it now would mean shipping mobile code whose central claim is untested,
next to a guard app already scheduled for a rewire. The configured-host path is
complete without it; mDNS only removes the typing.

**Verified for 2.7a:** 20 tests, 18 of which need no stack · the endpoint
answers unauthenticated · **the paths it advertises are followed and exercised**
— a login through the returned `api_base` and an engine.io handshake through the
returned `socket_path`, because a discovery document that is confidently wrong is
worse than none · loopback and non-addresses are refused, Docker ranges warned ·
a disabled advertiser registers nothing and stops cleanly · **636 pass
in-container, 532 with nothing reachable** · ruff clean.

---

### Phase 2.5 — Operator client rebuild

**Owner:** A · **~26–34 h** · After 2.1-2.3 · **Blocks 3.6, 4.8**

Named a rebuild, not a de-mocking, because §1.1a found the problem is deeper than
wiring. There is **no data layer at all** beyond `authApi` — the 3,205-line operator
module imports fixtures from `data/mock.ts` directly, and the whole application
contains one RTK Query hook. Its `Alert` type carries 10 fields against the ERD's
24, its status union covers 3 of 8, and its camera states disagree with the backend
in both spelling and meaning.

**The component tree, layout, command palette, theming and shadcn primitives all
survive.** The fixture layer and the type vocabulary built on it do not.

Placed here deliberately: earlier and there is no real API or socket stream to
consume; later and 3.6 and 4.8 get written twice against a model that is about to
change.

| # | Task | Output |
|---|---|---|
| 2.5.1 | **Delete `data/mock.ts` and `src/mocks/`**, drop `VITE_USE_MOCKS`, point RTK Query at `/api/v1`. Not a flag flip — a toggle left in place is a toggle that rots | One code path, exercised every run |
| 2.5.2 | **Retire the `Alert`/`Camera` vocabulary.** The operator module re-types against `Incident` and `Camera` from the ERD-aligned `types/index.ts`, generated from the contract rather than hand-written beside it | One vocabulary, and it is the contract's |
| 2.5.3 | Real auth flow — RS256 access token, refresh rotation, `401 → refresh → retry` interceptor, logout revoking server-side | The auth work from Phase 1 becomes reachable |
| 2.5.4 | Socket.IO client with handshake auth; incident list updates live from the stream rather than by polling | Phase 2's exit criterion becomes literally true |
| 2.5.5 | Render the fields the UI has never modelled: **`source`** (BDR-003, the only way to see that an Intrusion came from a rule), **`auto_verified`** (FR-M06-02b requires a Recall action while true), **`is_stale`** (FR-M06-14 forbids showing it as live), `weapon_signal`, `guard_outcome`, `contributing_sources` | Three MUST requirements currently have no surface at all |
| 2.5.6 | Support all **eight** statuses, not three, and the real `HEALTHY/DEGRADED/OFFLINE` camera states | The queue can represent the lifecycle it drives |
| 2.5.7 | Tests that hit a **running API**, not mocks. The current 8 prove only that the mocks are self-consistent | A green suite means something |

**Exit:** the operator dashboard runs against `make demo`, shows the twelve seeded
incidents with their real fields, and updates live when a detection is published to
the stream. No mock layer remains in the repository.

**Demo:** *"This is the actual system — the dashboard is reading the same database
you just watched migrate, and this alert appeared without a refresh."*

> **The guard app is not in this phase**, and it is not a rebuild. §1.1a found it
> already types against the ERD, already has an offline queue and idempotency, and
> already calls the single-transitions route FR-M06-05 mandates. It needs rewiring,
> not rewriting, and it needs dispatch and notifications to exist first — so it
> stays at 4.9.

### Phase 2.5 progress

**Tasks 2.5.1 – 2.5.7 done. The operator dashboard reads the API.**

- **2.5.1 — the mock layer is gone.** `src/data/mock.ts`, `src/mocks/` and
  `VITE_USE_MOCKS` deleted, not disabled. The flag defaulted to *fixtures*, so
  the API path was the untested one — which is how the base URL sat without
  `/api/v1` for months (D34).

- **2.5.2 — types are generated, not mirrored.** `pnpm types:api` emits
  `src/types/api.ts` from the live OpenAPI document, and `types/index.ts` is now
  aliases over it plus the domain notes a generator cannot produce. The old file
  said *"SOURCE OF TRUTH … Do NOT diverge"* and had already diverged: a
  `person_id` the API has never returned, no `event_onset_time`, `created_at` or
  `updated_at`, and a required `correlation_id` the API returns nullable. A
  hand-written mirror of a contract drifts silently — the compiler agrees with
  you the whole time.

- **2.5.3 — real auth.** Login returns **tokens only**; the client follows with
  `/auth/me`. The mock returned `{user, access_token, refresh_token}` and the
  client read `result.user.role`, against a response the API has never produced.
  `401 → refresh → retry once`, with a **single shared in-flight refresh**:
  refresh tokens rotate, so six queries hitting 401 together would send six
  refreshes and five would lose, logging the user out during routine renewal.

- **2.5.4 — the socket drives the cache.** Events invalidate RTK Query rather
  than feeding a parallel state tree, and a reconnect refetches, because the
  stream is not replayed to a client that was away.

- **2.5.5 / 2.5.6 — the fields and the states.** `IncidentFlags` surfaces
  `source`, `weapon_signal`, `is_stale`, `auto_verified` and `unassignable`;
  confidence renders as "Deterministic" for a rule-raised incident, because 0 %
  next to a correct zone-rule finding reads as a failed detection. All eight
  statuses, and `HEALTHY/DEGRADED/OFFLINE` rather than `online/offline/degraded`.

- **2.5.7 — tests against a running API.** Ten of them, plus the five type
  pins. They assert what the contract actually answers: login carries no `user`,
  the row carries all six previously-unmodelled fields, camera statuses use the
  backend's vocabulary, a malformed filter is 422.

> **Three client-side implementations of FR-M06-02, all disagreeing.**
> `useLiveAlerts` had a `PRIORITY_FLOOR` table mapping crime class straight to
> priority. `utils.ts` had `priorityForConfidence`, with a *third* set of
> thresholds that invented **CRITICAL at 0.95 confidence** — which the server
> never does, because CRITICAL requires a corroborating weapon signal or a panic
> press (BDR-008). The Triage consumer derives priority from
> `(crime_class, confidence, weapon_signal)`. Both client copies are deleted:
> priority is a server decision and the client displays it.

> **What was fabricated, and is now absent.** `deriveEvents` synthesised an
> incident timeline from its current status — `VERIFIED at +22s by OP-204`,
> `ACKNOWLEDGED at +41s by GUARD-09` — for incidents nobody had touched, and
> rendered it on the evidence panel beside real data. It is replaced by
> `toTimeline(events)` over the append-only `incident_events` rows, which also
> carry the distinction a synthesised log cannot make: `actor_role = SYSTEM`
> with a null actor for automatic transitions. `SystemStatus` listed six
> services at "99.98 % uptime" that nothing measured. `PersonTrailView` and
> `TrailPolylineMap` drew a four-camera Re-ID trail for `PERSON-0047`, a person
> and a capability that do not exist (D24). Each is now an empty state that
> names what is missing and which phase supplies it.

**Two defects found by building against the real thing:**

- **A Recall button with no legal transition.** FR-M06-02b requires recall while
  `auto_verified` holds, so the first version offered it at `VERIFIED` and
  `DISPATCHED`. The state machine has twelve edges and
  `VERIFIED → PENDING_VERIFICATION` is not one: what BDR-008 makes reversible is
  the auto-*dispatch*, not the auto-verification. At `VERIFIED` the button would
  have posted a 409 every time. Today **every** auto-verified incident sits in
  exactly that state, because D33 has no duty roster — so the queue now shows
  that group with no action and says why.

- **`401` and `403` were inverted.** FastAPI's `HTTPBearer(auto_error=True)`
  answers a *missing* credential with **403**, which RFC 7235 reserves for
  "authenticated and still not permitted". The client refreshes on 401 and
  routes to login when that fails, so a signed-out operator would have been sent
  to a permission-denied screen, and a genuine role refusal was
  indistinguishable from an expired token. Now 401 with `WWW-Authenticate` for
  absent credentials, 403 kept for role refusals.

**Verified for 2.5:** typecheck clean across both packages · **15 frontend
tests, 10 of them against the running API** · production build succeeds · **5
lint errors, all pre-existing and documented in the README** — the three added
during the rebuild were fixed, including replacing a `setState`-in-effect with
`useSyncExternalStore` for socket connection state · backend **636 pass**, ruff
clean.

**Not done here, and recorded rather than assumed:**

- **D35 — no playback key on `CameraOut`.** M07-R1 puts HLS on the focused
  camera view, MediaMTX now serves HLS, and `useHls` is wired — but the contract
  exposes no safe way to *address* a camera's stream. `rtsp_url_encrypted`
  carries credentials and must never reach a browser, and deriving a path from a
  naming convention would work against the simulator and break against real
  cameras. The fix is a `stream_key` on `CameraOut`.
- Notifications are **session-scoped**, fed by the socket. The `notifications`
  table and its fan-out are task 4.10.

### End-to-end verification before Phase 3 — 2026-09-06

Everything built through Phase 2.5, exercised by running it rather than reading
it. Two probes walked the system as a client would: **45 REST checks** (auth for
all five roles, the full lifecycle through every legal edge, every illegal one,
idempotency, input validation) and **24 spine checks** (detection → triage →
socket, priority routing, guard isolation, revocation, stream durability).

**One real defect, and it was invisible to both reading and the test suite.**

> **`incident:status_changed` was never emitted.** `RealtimeEmitter` had the
> method; nothing in the codebase called it. Transitions were committed, audited
> and returned correctly — and no client was ever told. One operator verifying
> an incident left every other screen stale until something unrelated triggered
> a refetch.
>
> It survived a 636-test suite because every test drove one client and checked
> its own response. It survived reading because **the absence of a call is not
> something the eye catches** — the emitter existed, was well-documented, and
> looked wired. Only a probe holding a socket open while a *different* request
> transitioned an incident could see it.
>
> Fixed in the transitions endpoint: emitted after the commit, never before, and
> a failed emit does not fail the transition. Guarded by
> `test_a_transition_emits_incident_status_changed`, **mutation-checked** —
> removing the emit fails the test, restoring it passes.

**Two defects of my own, found the same way:**

- **`contributing_sources` was rendered nowhere.** Task 2.5.5 names six fields
  and the plan recorded six as done; the surface had five. Found by grepping the
  production bundle for each field rather than trusting the record. FR-M03-18
  suppresses a duplicate when a zone rule and the classifier both fire, and two
  independent mechanisms agreeing is stronger evidence than either alone — so it
  now shows as **Corroborated**, naming the other source.

- **A frontend test asserted a data distribution, not a property.** It required
  six distinct statuses among the first hundred incidents, which held against a
  fresh seed and stopped holding the moment the probes created incidents in
  bulk. Rewritten to filter each of the eight statuses and assert the API accepts
  them — the question it was actually asking.

**One property confirmed by accident, and worth keeping.** The host restarted
between sessions with Docker stopped. On restart **all eight services came back
healthy unattended** — `restart: unless-stopped` doing its job, exercised for
the first time. `alembic check` then reported no model drift, so the schema and
the ORM still agree after four migrations.

**Verified:** backend **637 pass** with the stack up, **532 pass / 105 skipped**
with nothing reachable, ruff clean, no alembic drift · frontend **0 typecheck
errors, 15 tests, build succeeds, 3 lint errors** (all pre-existing, all in
files untouched since) · REST probe **45/45** · spine probe **24/24** · the RTSP
fixture set still discriminates (busy 3.67 against quiet 1.08) and HLS serves ·
the deployed Beat and worker escalated a planted incident with a null actor and
`SYSTEM` role.

**And a fourth, found by CI rather than locally.** The backend job installed
`.[dev]` while the image installs `.[dev,pipeline]` — they diverged at task 2.0
and nothing noticed, because every local run had numpy. In CI,
`test_pipeline_seams.py` and `test_rtsp_simulator.py` failed to **collect**,
taking 47 tests with them including the BDR-002/BDR-003 four-class boundary.

Guarding the imports and skipping was the other option and it is worse: CI would
have gone green while silently testing nothing, which is the same failure as the
mock layer, the autouse fixture in `test_rate_limiting`, and a socket test that
skipped every run. CI now installs what the image installs, and
`tests/test_ci_parity.py` fails if the two lists diverge again — it runs in a
checkout, so it runs in CI, which is exactly where the drift bites.

**Still owed: a clean-slate run.** Every result above is against a stack whose
volumes have accumulated for days. `make nuke && make demo` — migrations from an
empty database, a fresh keypair, a consumer group created before anything is
published — is the one path this verification did not cover, and it is the Phase
1 exit criterion. It needs a deliberate destroy of the four named volumes.

---

### Phase 3 — Zone rules end-to-end ⭐

**Owner:** H (engine) + A (editor) · **~22–28 h** · The first genuine detection

This is the phase that makes the system real without any trained model.

| # | Task | Output |
|---|---|---|
| 3.1 | `ZoneRuleEngine` — Shapely point-in-polygon against `zones.polygon`, ground-point of each Bouncer-2 person box | FR-M03-08 |
| 3.2 | `ScheduleMatcher` — day + time-window predicate, correctly handling windows that wrap midnight | FR-M03-08 |
| 3.3 | `ZoneEvent` → same Redis Stream, `source=ZONE_RULE`, `crime_class=Intrusion`, priority from the zone's default | BDR-003 |
| 3.4 | Bouncers 1-3 (MOG2 motion · YOLOv8n person · Farneback chaos) — **the whole gatekeeper**, ported from `nigraan-ai` | FR-M03-02 |
| **3.4a** | **`StreamReader` — M02 ingestion.** Persistent RTSP per camera, reconnect with capped backoff, downscale at ingest, thread-safe latest-frame accessor. **Plus FR-M02-05**: Fernet at rest and a credential log filter | FR-M02-01/03/04/05/09 · *M02 had no task in any phase* |
| 3.5 | `PipelineRunner` — asyncio orchestrator per camera, consuming M02 frames | M03 becomes a running service |
| 3.6 | **Operator zone editor** — draw/edit polygons on a still frame, set schedule, priority, guard-zone flag. **Plus the funnel chart**, which existed as a hardcoded fabrication and is now wired to 3.8's endpoint | FR-M07-09, FR-M10-03 |
| 3.7 | Zone CRUD + config publish to `config:pipeline`; M03 hot-reloads within 5 s **without restart** | FR-M13-04 |
| 3.8 | `gatekeeper_metrics` per-stage counters → funnel chart | FR-M10-03 |
| **3.9** | **`zones.camera_id`** + `/cameras/{id}/snapshot` (a JPEG the pipeline publishes, not a stream the API opens), so a polygon knows whose frame it is drawn in and the editor has something to draw on | FR-M03-08, FR-M07-09 · **D35** narrowed to live HLS playback only |

**Exit:** an operator draws a zone on a live camera, sets it active, walks into frame, and an Intrusion alert fires within 2 seconds — with no model in the path and no service restart.

**The exit criterion needs two artefacts that are not in the repository**, and
neither is a code gap:

1. ~~**`models/yolov8n.onnx`**~~ — **done at 3.15.** Exported from Ultralytics'
   own release inside a throwaway container (`make weights`), so torch never
   touches the host and only the 12 MB graph remains; checksums and provenance
   are in `models/README.md`. No fine-tuning was needed — YOLOv8n is
   COCO-pretrained and class 0 is `person`, which is why this stage is not GPU
   work. The deployed pipeline now reports `IMPL=onnx`.

   Exporting it exposed two things. The graph carries **no NMS**, so one subject
   arrived as a cluster: **37 detections for a photo of four people**, the top
   four differing in the third decimal. And it is **expensive** — see **D43**.
2. **A fixture containing an actual person** at `rtsp/fixtures/<camera>.mp4`.
   The synthetic scene's "person" is a flat `26x64` `#d8d8d0` rectangle, which
   YOLOv8n will never classify as a person — it has no texture, no limbs and no
   person shape. Task 2.6 already built the precedence path for exactly this: a
   real clip in `rtsp/fixtures/` wins with no config change.

Everything between the camera and the alert is built, tested and running. What
remains is a 12 MB file and a video clip.

**Demo — this becomes the centrepiece:**

> *"I'll draw a restricted zone on this camera and set it active for the current hour. Now watch the feed — someone steps inside, and the alert fires in about a second. Note what did **not** happen: no model ran. Intrusion is a fact about a person, a place and a time, so we detect it with a rule. It's faster, it's explainable, and it's deterministic — which is exactly what you want in a live demo."*

That answers "show me your AI system" with something that works every single time, which no trained classifier can promise.

### Phase 3 progress

**Tasks 3.1, 3.2, 3.3 and 3.7 done — Intrusion works, with no model in the
path.** Publishing a zone match produces an incident carrying
`source = ZONE_RULE`, `crime_class = Intrusion`, `confidence = 0.0` and the
zone's own priority, through the deployed consumer.

- **3.2 — `ScheduleMatcher`.** The whole difficulty is midnight and timezone.
  `22:00-06:00` is the night shift, the window everyone will actually configure,
  and it fails a naive `start <= now <= end`. Getting the *day* right matters
  more: at Tuesday 03:00 the armed window is **Monday's**, so the matcher looks
  back at yesterday's entry — asking whether Tuesday is listed silently disarms
  every zone at midnight. And the window is wall-clock time at the site:
  evaluating a Karachi zone against UTC arms it at 03:00 and disarms it at
  11:00. `SITE_TIMEZONE` makes explicit what `celery_app` already assumed.

- **3.1 — `ZoneRuleEngine`.** Shapely point-in-polygon against the **ground
  point**, not the box centre. A standing person's box centre is their chest,
  and on any camera not looking straight down it projects well inside a boundary
  they are standing outside of — so a centre-based zone fires early on approach
  and keeps firing after they leave, which reads as a jittery rule rather than a
  wrong reference point. Prepared geometry, because the budget is 1 ms and the
  engine runs per person per frame.

- **3.3 — publishing, and mostly *not* publishing.** A person standing still is
  matched at frame rate; without suppression that is six hundred incidents a
  minute and the queue is destroyed by the feature working correctly. `SET NX EX`
  claims the window atomically — a get-then-set would let two frames a
  millisecond apart both publish. FR-M03-18's cross-source half is there too:
  a classifier firing inside the window marks the incident **corroborated**,
  which is what the operator surface renders.

- **3.7 — CRUD and hot-reload.** Five routes, soft deletes so incidents keep a
  resolvable `zone_id`, every mutation audited and announced on `config:pipeline`
  inside the **5 seconds** FR-M07-09 and FR-M13-04 both demand. Pub/sub rather
  than a stream, for BDR-004's own reason: a config change is worthless if stale,
  and a process that was not running reads the database when it starts. The
  message carries no configuration — the subscriber re-reads, so a missed
  message cannot leave a stale polygon armed forever.

- **FR-M06-02's per-zone priority override landed with it.** The stub note in
  `priority.py` said it would arrive in Phase 3, and it has: the consumer reads
  the zone's `default_priority`, falling back to HIGH when the zone has been
  deleted — an intrusion whose zone is gone is still an intrusion, and dropping
  it to LOW because the configuration moved is the wrong direction to fail in.

**Verified:** 65 new tests · both mutation-checked — replacing the midnight
lookback with "today" fails three tests, and using the box centre instead of the
ground point fails three more · end-to-end through the **deployed** consumer,
where a MEDIUM zone produces a MEDIUM incident rather than the HIGH default ·
the 5-second budget measured with a real subscriber on the channel · **703 pass**
in-container, ruff clean.

> **The restart trap bit a second time, and is now fixed.** `make restart` was
> `api worker` — written before the `triage` and `beat` services existed. The
> API runs `--reload` and picks up edits; the others do not, and
> `docker compose up -d` will not recreate a container whose *configuration* is
> unchanged. That silently produced two wrong results: task 2.9's escalation
> tasks were "unregistered" against a worker predating them, and a zone event
> took the default priority against a consumer predating the per-zone lookup.
> Both times the code was right and the running process was old.

**Tasks 3.4, 3.4a, 3.5, 3.8 and 3.9 done — M03 is a running service.** Eight
`StreamReader` threads on real RTSP, a three-stage gatekeeper per camera, the
zone engine on every person detection, and a funnel that measures itself. The
deployed pipeline reports **7 of 8 cameras HEALTHY** — `cam-08` is deliberately
unserved and reads OFFLINE — and the live funnel reads
**20 196 frames in → 6 735 past frame skip (33.3 %) → 1 111 past motion
(16.5 %) → 0 past person**. **801 pass** in-container, ruff clean.

- **3.4 was scoped as "Bouncer 3, completing the gatekeeper". There was no
  gatekeeper.** Bouncers 1 and 2 existed only in
  `nigraan-ai/training/run_two_stage_gatekeeper.py` — the research package that
  by its own README "produces `.onnx`; runs nothing in production" — while
  `MODULES_v2.md` marked them `[implemented]`. All three stages are now backend
  code. Bouncer 2 runs the *exported* `.onnx` through ONNX Runtime rather than
  ultralytics, which pulls torch: multiple gigabytes on an 8 GB box with no GPU,
  and the thing CI already refuses `requirements.txt` for.

- **The motion gate is a band, not a floor.** Above 60 % it is the *camera* that
  moved — someone knocked it, the exposure jumped, the stream glitched. That
  half is the one people leave out, and without it a camera being repositioned
  floods the pipeline with frames that are entirely "motion".

- **Chaos is speed × disagreement, and neither term works alone.** A mean
  magnitude calls a bus driving past the most violent thing on camera; direction
  alone calls windblown foliage a brawl. Directions are averaged as **unit
  vectors**, because 359° and 1° average arithmetically to 180° — the exact
  opposite of the truth.

- **`people` is carried on every result from Bouncer 2 onward, including frames
  Bouncer 3 drops.** Bouncer 3 gates *Tier-1*, not the zone rules: Intrusion is
  a fact about a person, a place and a time (BDR-003), and gating it behind a
  chaos score would mean somebody walking calmly into a restricted area raises
  nothing — the single likeliest intrusion there is.

- **3.4a exists because M02 did not.** Task 3.5 orchestrates "M02 frames" and
  4.4 buffers them; `cv2.VideoCapture` appeared in **zero** production modules,
  so the gatekeeper, the motion stack and the zone engine all took an
  `np.ndarray` nothing could supply. Ten requirements, seven of them MUST,
  scheduled nowhere — found the same way as the five `IDEA.md` §19 deliverables,
  by grepping the task tables rather than trusting the sentence that claimed
  coverage.

- **FR-M02-05 was unimplemented and the column was named as though it were
  not.** `rtsp_url_encrypted` held `enc::rtsp://…` — a literal prefix — with
  `Fernet` appearing only in a comment; the seed's own note said "encryption
  arrives with M02". There was also no credential log filter, which protects the
  likelier leak: an RTSP URL is `rtsp://admin:pw@…`, on an estate the same
  password is usually on every camera, and a connection error gets pasted into a
  chat far more casually than a database gets dumped. Both now exist, keyed off
  the same `/run/secrets` bootstrap as the JWT pair.

> **Four defects found by running, none of them findable by reading.**
>
> 1. **A camera that accepts TCP and sends no video was reopened in a hot
>    loop** — 97 reconnects in 1.4 seconds, measured. Backoff applied only to a
>    *refused* connection, and a rebooting camera or a wrong path is neither
>    refused nor delivering.
> 2. **A stream that dropped and reopened immediately counted zero
>    reconnects**, because the counter only incremented after a failed connect.
>    That is the commonest fault on an estate, and `reconnects` is the one
>    number an operator would use to find it.
> 3. **Every healthy camera reported DEGRADED.** `nominal_fps` was a global
>    default of 25 while the streams run at 10. Nominal is a property of the
>    *stream* and the stream declares it, so the reader now takes
>    `CAP_PROP_FPS` on connect. Under FR-M02-04a camera state is a security
>    event, so this would have been continuous noise about eight cameras that
>    were fine.
> 4. **`fps` returned `0.0` both for "slow" and for "not measurable yet"**, and
>    0.0 classifies as DEGRADED — so every camera flapped for the opening frames
>    of every connection and after every reconnect.
>
> **And the restart trap struck a third time, in a new place.** `keys-init` was
> the one backend service with no source bind-mount, so it ran
> `python -m app.core.crypto` from an image built before the module existed.
> `test_compose_parity.py` now fails if a bind-mounting service is missing from
> `make restart`, **or** if a service built from the backend image does not
> mount the source at all. Both mutations were checked; the first names
> `['beat', 'pipeline', 'triage']`.

**Task 3.6 done — Phase 3 is complete.** The operator draws a polygon on a live
camera still, sets its hours, priority and guard-zone flag, and a running
pipeline picks it up in **10 ms** against a five-second budget.

- **Coordinates are normalised because the SVG does the conversion.** The
  overlay is `viewBox="0 0 1 1"`, so a point in user space *is* a normalised
  coordinate — there is no pixel arithmetic to get wrong and no dependence on
  the rendered size, which matters because FR-M02-03 lets ingestion switch to a
  sub-stream at a different resolution. The vertex handles are HTML rather than
  SVG: in a unit viewBox an `r` big enough to grab is a sixth of the frame, and
  scaling it back reintroduces exactly the arithmetic the viewBox removed.

- **Saving requires a camera, and that is not a form nicety.** A zone with no
  `camera_id` is *skipped* by the rule engine, not tested against every camera.
  Allowing the save would produce a zone that looks right in the editor,
  appears in the list, and silently never fires.

- **The schedule editor states the two things this schema gets wrong.** `days`
  is `0 = Sunday` (the backend converts Python's `weekday()` specifically so
  the two agree), and `days` is *the day the window starts* — so a `22:00–06:00`
  window listed for Monday is spelled out in words as "Mon 22:00 until Tue
  06:00". The overnight shift is the single most likely thing anyone
  configures, and the other reading arms the wrong night.

- **`GatekeeperFunnel.tsx` was a fabrication and is now measured.** It shipped
  six literal stages with invented percentages — 38.4 %, 11.6 %, 5.7 %,
  0.82 %, 0.11 % — on the operator dashboard behind a green **PASS** badge and
  a "99.89 % reduction" figure derived from those constants, plus an "Eval set:
  UCF-Crime + CRxK · dual held-out" claim for a model that does not exist and
  an `EVAL_PLAN.md` that is unwritten Phase 5 work. It also contradicted the
  requirements it cited: `ingest` as a stage where the first stage is frame
  skip, Bouncer 3 as "sustained motion ≥ 0.4 s" when it scores speed against
  direction incoherence, and Tier-1 as "per-frame crime probs" where FR-M03-04
  says Tier-1 is binary and **shall not assign a crime class**. Same species as
  the "99.98 % uptime" removed at 2.5, and it survived that sweep because
  nobody grepped for hardcoded arrays behind a chart.

> **The editor's validators were cross-checked against the live API rather than
> reasoned about**, because a client mirror that permits more than the server
> hands the operator a 422 they cannot interpret. Eighteen cases — polygons and
> schedules, accept and reject — put through the real endpoint: **17 agreed,
> one did not.**
>
> The one was `08:00–08:00`. The API accepted it, and `Window.covers` evaluates
> `start <= minute < end` — false for **every minute of the week**, measured.
> The zone then sat in the operator's list reading "Sun–Sat 08:00 to 08:00",
> looked armed, and raised nothing. Risk **M03-R6** in its quietest form, and
> the wrap check cannot catch it because `end < start` is false when they are
> equal.
>
> **Fixing it produced a worse bug, which is the part worth writing down.** The
> check first went on `ZoneSchedule` — which `ZoneOut` inherits, and Pydantic
> validates on the way *out* too. One row stored before the rule existed made
> `GET /zones?include_inactive=true` return **500 for the whole list**. Any
> estate that had saved such a window before upgrading would have lost the
> endpoint, not the zone. The check is now input-only, on `ZoneCreate` and
> `ZoneUpdate`: **validate what arrives, serialise what is already there.** A
> read path must never fail on data the database already holds. Both halves
> have regression tests, and the cross-check now reports **0 mismatches of
> 18**.
>
> Also fixed: the suite left ten disarmed, camera-less `probe-*` zones behind
> on every run — 24 had accumulated — so the pipeline's "N active zones have no
> camera and will never be evaluated" warning fired constantly and a real
> misconfiguration would have been buried in test noise.

---

> **Phase 3 verified by running, before Phase 4.** Three probes drove the real
> stack — real RTSP, the real cascade, the deployed triage container — with a
> scripted person detector standing in for the weights nobody has yet. **The
> exit criterion has now been observed rather than asserted**: a person inside
> an armed polygon produced an `Intrusion` with `source = ZONE_RULE`,
> `confidence = 0.0` and the zone's own `HIGH` priority, on an operator's socket
> **0.36 s** after the detection. 16 checks on the happy path, 21 on the
> negative cases: outside the schedule raises nothing, a zone with no camera is
> skipped rather than applied everywhere, `LOW` reaches zero rooms, a zone saved
> through the API arms a running pipeline in **0.2 s** and disarming it stops
> the same person firing, no stored URL is readable and a logged credential is
> redacted while its address survives.
>
> **The most valuable single result:** the chaos gate dropped **17 of 21 frames**
> and the Intrusion fired anyway. That is the cascade's load-bearing exception
> (BDR-003) confirmed in production, not in a unit test with a fake either side.
>
> **Five defects found, and none of them were findable by reading.**
>
> 1. **Bouncer 1 was passing nothing at all.** Every funnel measured before this
>    showed the gate passing 16-33 %, but those windows were all warm-up — a
>    cold MOG2 model calls the whole frame foreground and passes everything by
>    design. Once warm: **0 of 171 frames** cleared the floor, on the *busy*
>    camera. The pipeline decoded all day and discarded everything at stage one.
> 2. **The port had dropped MOG2's morphological cleanup** — `MORPH_OPEN` then
>    `MORPH_DILATE`, which the research script does and this one did not. So it
>    measured speckle instead of subjects, and `bouncer1_motion.py`'s own
>    docstring claimed the two "cannot disagree about what a passing frame is".
>    They did.
> 3. **The fixture could not clear the floor, for two independent reasons.** Its
>    subject was 0.72 % of a frame against a 2 % floor; and it retraced the same
>    pixels every 8.75 s while MOG2 holds 500 frames — a Gaussian *mixture*
>    absorbs a periodic subject as background. Now 56x140 with a sinusoidal
>    drift: **median 2.21 %, 98 of 171 frames pass on a busy camera, 0 of 171 on
>    a quiet one.** Task 2.6 had validated this set with `MotionStackBuilder`,
>    which is Tier-1's input rather than the gate that decides — validating
>    against a proxy instead of the consumer, the same mistake as the `drawbox`
>    bug it documents.
> 4. **A 10 fps stream reported 429 fps.** FFmpeg flushes its buffer on connect,
>    so a rate measured across the first instant is a decoder artefact. It never
>    produced a wrong verdict, but SC-2's published throughput must not be taken
>    during the burst.
> 5. **The restart trap, a fourth time.** The deployed pipeline ran 21-hour-old
>    code for this entire session, so every funnel read from it was stale. And
>    `pathlib.write_text` on Windows silently rewrites LF as CRLF: it put a
>    `
` on `publish.sh`'s shebang and Linux reported `no such file or
>    directory`. `.gitattributes` pins `*.sh eol=lf`, so **git would have
>    normalised it on commit and a fresh clone would have worked** — the break
>    existed only in the working tree the containers bind-mount, which is the
>    worse kind.
>
> **What the measurements say, including the unflattering parts.** Detection to
> incident row is **0.067-0.24 s** on a host with headroom and **1.4-2.6 s**
> with the eight-camera rig running — so the two-second budget is met with room
> to spare, and marginal when this laptop is saturated. The saturation is the
> *simulator's*: **2.69 cores to fake eight cameras against 2.54 to consume
> them** (D41), enough that host-to-API `/health` timed out at 10 s under load
> and answered in 53 ms without it. `_probe_latency.py` is left **failing** on
> this host rather than retuned until it passes, because the number is the
> finding. New drift items **D39-D42**; **D38** (the editor's UI in a browser)
> stands.

---

### Open items carried into Phase 4

Everything below is outstanding as of v3.16. Nothing here blocks Phase 4 work
from starting; two of them block *claiming* Phase 3 is demonstrable.

**Owner: the team, not this plan.**

| # | Item | Why it is not code |
|---|---|---|
| O-1 | **Partly done at 3.31, extended at 3.36 — still open.** The face fixture now also serves **`cam-01` (Main gate — entry)**, which is one of the three cameras carrying an armed zone: the synthetic rectangle is correctly rejected by YOLOv8n (**D44**), so before this the zone rules never fired on their own and FR-M03-08 could only be demonstrated by hand. They now fire unprompted, which is what let NFR-OBS-2's first hop be *observed* rather than argued. Both fixtures are gitignored; `rm rtsp/fixtures/cam-01.mp4 && docker compose restart rtsp` returns the gate to the synthetic scene. `tests/_make_face_fixture.py` builds a clip with a **real face** on a moving subject and `cam-02` now serves it, which is what made FR-M05-03 provable at all (12 face detections in the stored original, 0 in the published copy). It is still a composited head on a rectangle body: it does not exercise YOLOv8n on a real person, and FR-M05-06's timing is still measured against synthetic frames. **A fixture clip with a real person** at `rtsp/fixtures/<camera>.mp4`. **Also closes FR-M05-06's measurement**: evidence extraction takes 16.0 s on the simulator's noise against a 10 s budget, and 200 identical frames encode in 4.2 s against 14.0 s for 200 noisy ones — the number is the fixture's, not the product's | The simulator's subject is a flat rectangle. YOLOv8n is right to reject it, and right to occasionally accept it (**D44**). Real footage is the only fix, and task 2.6 already built the precedence path — drop the file in, no config change |
| O-2 | **A clean-slate `make nuke && make demo`** | Every measurement in Phases 2–3 is against volumes that have accumulated for days. It is also the §11 rehearsal requirement, and it must be run by someone who did not build the feature |
| O-3 | ~~**Open the zone editor in a browser**~~ **Done 3.72** (**D38**) | Its coordinate conversion is mutation-checked, but jsdom is not a browser: pointer capture during a drag and `<img>`/SVG alignment at real viewport widths are invisible to a render test |
| O-4 | **Decide how to close SC-2's gap** (**D43**) | Measured, the gatekeeper alone needs 0.53 cores per camera against a 0.33 budget that must also cover Tier-1 and Tier-2. The three options — a 320px export, a larger frame-skip stride, or detecting on the motion region only — trade recall against cost, which is a project decision rather than an implementation one. `tests/_bench_person.py` is the harness |

**D50 — a pre-signed evidence URL names a host no browser can reach.** Found at 3.18 by *reading the output of a working request* rather than its status code: `GET /evidence` returned `http://minio:9000/nigraan/evidence/…/clip.mp4`, which is correct, correctly signed, fetchable from every container — and unresolvable in an operator's browser. Every check inside the network said the link worked. **It cannot be fixed by rewriting the host**: an S3 v4 signature covers the host header, so a swapped URL fails authentication instead of resolving; the signing client has to be built for the public address. `MINIO_PUBLIC_ENDPOINT` now does that and is **empty by default** — right for every test and every in-network caller, and the same decision `LAN_HOST` makes for the same reason. Setting it is a deployment step, and it becomes load-bearing the moment the operator UI plays a clip (task 4.8). **Closed at 3.31.** That moment arrived and the setting was still unset, so the demo stack served browser-unreachable URLs for every clip it produced: `docker-compose.yml` now passes `MINIO_PUBLIC_ENDPOINT` on the `api` service, defaulting to the port it already publishes. Worth noting how it survived three weeks — the backend probe fetched the URL from *inside* the network, where `minio:9000` resolves and the link genuinely works. Only a browser could see it, and only once something pointed a `<video>` at it.

**D51 — JSON `null` is not SQL NULL, and the difference would have audited a lie.** SQLAlchemy's JSON types default to `none_as_null=False`, so a Python `None` written to a JSONB column is stored as the JSON *value* `null`: it reads back as `None` in Python while, in SQL, `IS NULL` is false and **`IS NOT NULL` is true**. Found at 3.19 by running task 4.4b's sweep against a date forty days out — it claimed **18 due records, 10 of which had nothing to delete**. Each would have been marked `original_deleted_at`, had an `EVIDENCE_ORIGINAL_DELETED` entry written against it, and then answered an unmask with "deleted under the retention policy" for footage that never existed. Fixed at three levels: `none_as_null=True` on **every** nullable JSONB column in the schema (the mistake is a property of the default, so anywhere it applied is suspect), migration **008** to repair what was already stored, and a `jsonb_typeof(...) = 'array'` predicate in the sweep so the query cannot be fooled again. After: **8 due, 0 with nothing to delete**.

**D52 — the API process was importing OpenCV and Shapely, and one line of an enum tuple was why.** `app/pipeline/snapshots.py` exists, by its own docstring, so "the API can name the key without importing the runner — and with it OpenCV, Shapely and eight cameras' worth of machinery — to read one string". Task 3.8's analytics router then imported `CASCADE_ORDER` from `gatekeeper/cascade.py`, which imports the bouncers, which import both. Found at 3.20 by asking `sys.modules` what each router had loaded, after task 4.7 nearly repeated the mistake with `HEARTBEAT_KEY`. `CASCADE_ORDER` is a tuple of enum members and now lives beside the enum in `app/models/metrics.py`; the heartbeat constants moved into `snapshots.py` where the snapshot key already was. **Measured after: `cv2` and `shapely` are both out of the API process.**

**D53 — every dismissal from the operator dashboard was rejected with a 422, and a cast hid it.** `DismissReasonSheet` declared its own lowercase reason set (`"friends_playful"`) while the API's enum is `FRIENDS_PLAYFUL`; `OperatorPage` bridged the two with **`reason as never`**, which silenced the type error and shipped a request the server refuses. Found at 3.21 by posting both spellings at the running API — 422 and 200 — while measuring task 4.6's click counts. The sheet now aliases the **generated** `DismissalReason`, so the compiler checks it; note `ANIMAL_VEHICLE`, which upper-casing the old `animal_or_vehicle` would still have got wrong. All five values verified end to end and persisted. **The lesson is the cast**: `as never` is not a type annotation, it is a instruction to stop checking, and the one place it was used is the one place the contract was broken.

**D54 — the frontend had a linter CI never ran, and three errors had collected behind the silence.** The backend has enforced `ruff check` and `ruff format --check` since Phase 1; the frontend workflow ran `tsc`, `test` and `build` and **never `pnpm lint`**, though the script and a considered `eslint.config.js` had been there from the start — the config even argues, correctly, that *"linting vendored code you cannot change just trains people to ignore the linter"*, while nothing ran the linter at all. Found at 3.21 while checking whether task 4.6's lint failures were mine; they were not. Cleared at 3.22: **`use-mobile.tsx` deleted** (an unused shadcn hook — dead code failing a rule), **`usePreferences` split out of `PreferencesContext`** so the module exports only a component (Fast Refresh), and **one narrow suppression in `useHls`** with the reasoning written down, because that rule is pointing at a real design smell whose fix is a consumer-wide refactor belonging with the scheduled frontend restructure, not smuggled into a lint pass. `pnpm lint` is now a CI step beside `ruff check`. The mobile app has no lint script to run, and is rewired at 4.9.

**D55 — FR-M08-01 asks for zone polygons on a map, and zone polygons are not on the earth.** `zones.polygon` holds **normalised camera-frame coordinates** — the model says so in as many words, *"these are points in a camera frame, not on the earth"* — because that is what point-in-polygon against a detection's ground point requires (FR-M07-09). Rendering them on OSM tiles needs camera **pose**: heading, field of view, height, and a ground projection. Nothing models any of it; the only geographic data in the entire system is `cameras.gps_lat/lng`. Found at 3.24 while building task 4.8, by checking what the map could actually be fed. **The map therefore rings cameras that own an armed zone rather than drawing a shape on the ground**, which is true; a projected polygon would be invented, and this project has already paid for one fabricated overlay. Closing it is a modelling decision for the team — either camera pose plus projection, or a second, geographic polygon on the zone, which means drawing every zone twice.

**D56 — the generated API types were 2 429 lines behind the API, and nothing checked.** `package.json` has had `types:api` and a `types:check` that diffs against the live schema since the beginning; neither runs in CI, the same shape as **D54**'s unrun linter. Regenerating at 3.24 produced *+2 429 / −1 523* — every endpoint from tasks 4.4 through 4.8a, plus older drift. Nothing pre-existing broke against the truth, so the staleness was additive; it also immediately caught a `Camera.location_description` this task had assumed and that does not exist. `types:check` needs a running API, which the frontend CI job does not have, so wiring it up is a decision rather than a one-liner.

**D57 — the backend suite is OOM-killed inside the `api` container.** Running `pytest tests/` in `api` dies at about 84 % with **exit 137** (SIGKILL), which for three runs looked like flaky failures and truncated output. It is neither: the container is `mem_limit: 512m` (640 MiB as inspected) and sized for *serving* — uvicorn idles at 34 MiB — while the suite imports OpenCV, ONNX Runtime, PyAV, NumPy and Shapely across the gatekeeper and evidence tests. Phase 4 added enough of those to cross the line. **The product is unaffected and so is CI**, which runs pytest on a runner rather than in this container. What it changes is the verification recipe: run the **full** suite on the host (915 pass) and only the **live-stack** files in-container (618 pass), which is what the 3.30 verification did. Raising the limit would also work and would size a production container for a test run.

**D58 — map search only sees the page of incidents the client happens to have loaded.** `CommandPage` fetches `page_size: 100` and FR-M08-08's search filters that array, so an operator typing `gate` gets **no results** while gate incidents sit in the database — measured: the first 100 incidents come from three cameras and none of them is a gate. Searching `lane` returns 75 and `park` 23, so the matching itself is correct; the *corpus* is wrong. A server-side search endpoint is the fix, and it is a Phase 6 concern rather than a Phase 4 defect — recorded here so nobody re-discovers it as a matching bug, which is what it looks like.

**Scheduled, and therefore not open questions:** **D37** → task 4.4a *(done)* · **D46** is a document defect the code already works around · **evidence stays unblurred until 4.5**, which is why that row is now load-bearing · **D39** →
task 6.6a · **D41** (pre-encode the RTSP fixtures) is demo-rig tuning with no
task, and **D40**/**D42** are records rather than work.

---

### Phase 4 — Incident lifecycle, evidence and dispatch

**Owner:** S (lifecycle) + A (surfaces) · **~30–38 h** · Parallel with Phase 3 after 2.3

> Tasks 4.1 and 4.2 moved to Phase 1. 4.9 grew from a mock swap into a rebuild.
> Net effect is roughly neutral on hours.

| # | Task | Output |
|---|---|---|
| ~~4.1~~ | **Moved to Phase 1 (1.13, 1.15).** The triage consumer built in Phase 2 drives this state machine; it could not be left until here | — |
| ~~4.2~~ | **Moved to Phase 1 (1.11, 1.12).** Same reason, and task 1.3 had already promised it | — |
| ~~4.3~~ | **Done in Phase 2 (2.9, 2.10).** Both timers run on the `beat` container, idempotent through the event log, with the 90-second clock keyed on `updated_at`. 17 tests. Listed here until 3.16 because nothing checked the table against the code | FR-M06-04 |
| ~~**4.4**~~ | **Done at 3.17.** A per-camera ring of JPEGs at the stream's own 640×360, 5 fps, **75 s** — measured at **4.1 MB against the 150 MB ceiling**, so duration binds and the byte cap is the safety net it was meant to be. Extraction is hosted **inside the pipeline process**, because the frames are in its memory and Redis is disqualified (`--appendonly yes` × 440 KB/s of JPEG is ~38 GB/day of AOF into a 192 MB `noeviction` instance that the `detection` stream shares). M06 asks on the `evidence` stream with a `not_before`; the consumer waits the post-roll in its own task so the entry stays *pending* and survives a restart. **Everything written is restricted and `is_blurred` is `False`** until 4.5 — asserted, not remembered | FR-M02-02/02a, FR-M05-01/01a/01b/02/06 · **NFR-PER-8** |
| ~~**4.4a**~~ | **Done at 3.16 — D37 closed.** `cameras.status` persisted from the reader's own measurement on the pipeline heartbeat; `coverage_gaps` opened and closed as a **level** (an unhealthy camera has an open gap) while the `CAMERA_OFFLINE` incident fires as an **edge**, once, on the way down; `GET /coverage/gaps` answers FR-M02-04b with overlap arithmetic rather than containment | FR-M02-04/04a/04b · closes **D37** |
| ~~**4.4b**~~ | **Done at 3.19 — FR-M05-04b, and it was in no phase table.** A daily Beat sweep (03:30 Asia/Karachi) deletes unblurred originals past their 30 days, **the object before the row forgets where it was** — clearing first and failing the delete leaves bytes in the bucket that nothing points at, invisible to every later pass. One audit entry **per record**, because "what happened to this incident's footage" is not answerable by a line reading "deleted 143 originals". Migration **007** adds `original_deleted_at` so FR-M05-05's 410 can carry the deletion timestamp and, more importantly, so a swept record stops being indistinguishable from one whose extraction never produced an original | FR-M05-04b · **NFR-SEC** |
| ~~**4.5**~~ | **Done at 3.18.** Public copies are blurred with **YuNet**, and the substitution for MediaPipe is forced rather than preferred — see the revision row. `build_face_blurrer()` returns **`None` rather than a stub that finds no faces**, because a stub would blur nothing while the extractor wrote the result to the operator-facing prefix and set `is_blurred = True`: a missing file would become a privacy breach. `is_blurred` is derived from **what was written**, never from whether a blurrer was configured. Migration **006** adds `original_keyframe_urls`, which 4.4 had parked in the column its own model documents as the blurred set | FR-M05-03 |
| ~~**4.5a**~~ | **Done at 3.18 — FR-M05-04 *and* FR-M05-05, both of which were in no phase table.** `GET /incidents/{id}/evidence` signs the blurred copy; `POST /incidents/{id}/evidence/unmask` is the only path to the original — `SECURITY_COMMAND` or `ADMIN`, a reason in words, and the `UNMASK_REQUESTED` audit entry **committed before the URL is generated**, because a URL handed out first and an audit row lost to a rollback is unblurred footage with no record of who asked. 410 with the deletion timestamp when the original has expired. **`EVIDENCE_URL_TTL` was 900 s where FR-M05-04 says one hour** — a stricter deviation nobody had recorded, now following the requirement, with a separate **300 s** TTL for the unmask on FR-M05-04b's own reasoning that the original is the larger liability | FR-M05-04, FR-M05-05 |
| ~~**4.5b**~~ | **Done at 3.18 — FR-M05-07, and it was in no phase table.** The stills are now written **before** the clip is attempted: three JPEGs are under a second, the clip is two x264 passes measured at 33 s, so whatever runs out of budget runs out after the affordable half is stored. The trigger is **lateness** — how long the request waited behind other extractions, measured by the consumer *after* it acquires the semaphore — not this clip's own duration, because one slow clip on an idle host is not burst load and degrading on elapsed time would drop the clip from **every** extraction on a slow machine. A second check skips the blurred re-encode if the original already blew the budget, leaving the public stills. `degraded` is a separate flag from `is_partial`: one says the system chose to do less, the other says the footage itself is incomplete | FR-M05-07 |
| ~~**4.5c**~~ | **Done at 3.19 — FR-M05-08.** A MinIO lifecycle rule expires the operator-facing copies after 90 days, applied at pipeline start-up and **only rewritten when it differs**, so the log line means "this changed". **`restricted/` is deliberately excluded, and the omission is the design**: a bucket lifecycle deletes *silently*, which would violate FR-M05-04b's requirement that destroying unblurred footage be logged, and would give storage a second, quieter way to remove the objects 4.4b's audited sweep is accounting for. The counterpart is that nothing else deletes them, so the sweep now says so at WARNING when a full batch suggests it is falling behind | FR-M05-08 |
| ~~**4.6**~~ | **Done at 3.21 — and the requirement is FR-M07-05, which this row used to misattribute to FR-M07-06.** Measured by counting real clicks through the real components, not by reading: **one to verify, three to dismiss** — open the sheet, choose a reason, press a separate confirm. Exactly the gradient R6 says turns an alert queue into rubber stamps. Both are two now: choosing a reason *is* the dismissal, and verifying gained a confirmation step. **The measurement also found that dismissal did not work at all** — see D53. FR-M07-06's "free text SHALL NOT be permitted" was violated by the "Other" path demanding four characters of prose; the box is gone. **New task 4.6a** for FR-M07-07, a MUST that was cited nowhere | FR-M07-05, FR-M07-06 · NFR-USA-2 · SC-5 |
| ~~**4.6a**~~ | **Done at 3.21 — FR-M07-07's ten-second undo, which was in no phase table.** It half-existed: the dismissal toast already posted a real `DISMISSED → PENDING_VERIFICATION` (legal within 24 h per FR-M06-13), but its window was **6000 ms against the required 10 s**, and nothing anywhere cited the requirement. Now `UNDO_WINDOW_MS`, named because a requirement with a number in it does not belong inline in a toast option | FR-M07-07 |
| ~~**4.7**~~ | **Done at 3.20.** `POST /missed-detections` records a real event the system did not alert on; the pipeline cuts the clip from M02's buffer on its own stream and attaches it. **The record is committed before the clip is asked for, and the order is the design** — the buffer holds ~75 s, so a report about yesterday never gets a clip, and making the clip a precondition would refuse exactly the reports about events old enough that the system's silence went unnoticed longest. **The clip is blurred or it does not exist**: a training artefact has no unmask path and nothing scheduled to delete it, so an unblurred one would be the archive FR-M10-09a exists to prevent | FR-M07-08 |
| ~~**4.8a**~~ | **Done at 3.23 — D33 closed, and it was blocking six requirements, not the three its row recorded.** Auditing M08 for 4.8 found FR-M08-02/03/04 and FR-M07-16 waiting on the same missing roster as FR-M06-02a and FR-M06-04a. Migration **009** adds duty state (`OFF_DUTY`/`ON_DUTY`/`ON_SCENE`, per FR-M11-03) and the latest GPS fix to `USER`; `find_nearest_on_duty_guard` has a real body. **`ON_DUTY` outranks `ON_SCENE`** — FR-M11-05 says a busy guard must be able to *decline*, which is not the same as being the default while a colleague is free — and **a stale fix is not a position**, so a guard on shift whose phone has not pinged in three minutes is assignable but not rankable by distance, and the response says `by_distance: false` rather than passing a guess off as a measurement. **FR-M06-02a's immediate CRITICAL dispatch is wired with it**: the fast path no longer stops at `VERIFIED` | FR-M06-02a · FR-M06-04a · FR-M08-02/03/04 · FR-M07-16 · closes **D33** |
| ~~**4.8**~~ | **Done at 3.29 — all eight requirements.** **Six were in no phase table**; only FR-M08-01 was ever cited. The Leaflet/OSM map with one pin per camera and a count (**01**, minus zone polygons — **D55**), on-duty badges at 30 s (**02**), assignment with the nearest guard pre-selected and overridable (**03/04**), detail tabs (**05**), the print-stylesheet report (**06**), the historical density overlay (**07**) and search by id, location or crime type (**08**). The Suspect Trail tab is empty and says why — Re-ID sightings arrive at task 5.10 | FR-M08-01…08 |
| ~~**4.9**~~ | **Done at 3.28 — and the rewire needed backend first.** Of the six routes the guard app called, **four did not exist**: two were renameable (`/guards/duty-status` → `/guards/me/duty`, `/incidents/transition` → `/incidents/{id}/transitions`) and two had to be **built** — a field guard gets **403** on `/incidents`, correctly, so FR-M11-03's assignment card needed `GET /guards/me/incidents`, and FR-M11-07's panic button needed `panic_alerts` (migration **011**, another D24 entity) plus `POST /guards/me/panic`. `actor_id` is **removed from the type**, not made optional. The client's `GUARD_TRANSITIONS` survives — FR-M11-08 makes the app offline-first and a guard in a basement still needs the right button — but the server now sends `allowed_transitions` and wins whenever it is reachable. **2.7b** ships as `serverUrl.ts`: configured value, then build-time, then mDNS *left unimplemented on purpose* — a discovery that resolves to an unroutable bridge address is worse than none | Workflow C4 · FR-M11-03/04/07/08 · **plus 2.7b** |

> **On `actor_id`.** The mock contract puts the actor in the request body. The real
> endpoint (1.11) takes it from the JWT and ignores any client-supplied value —
> otherwise a guard could attribute a transition to another user on a permanent,
> append-only audit record. Implementing the mobile shape as found would have built
> that hole in, which is the argument for auditing a client before coding to it
> rather than after.
| ~~**4.10**~~ | **Done at 3.27 — and it was four requirements, not one.** The row cited FR-M06-07; the work is **FR-M06-09** (fan out on `VERIFIED` via Celery, 3 tries at 10 s), **FR-M06-09b** (delivery acknowledgement), **FR-M06-10** (durable queue, idempotent replay within 60 s) and **FR-M06-11** (`NOTIFICATION_FAILED` when every channel fails) — the last three in **no phase table at all**. Migration **010** adds the `notifications` table, another of D24's seven missing ERD entities, with `idempotency_key` unique: that constraint *is* the replay guarantee, because a check-then-act has a window two workers both pass through and a unique index has none. **The LAN socket is the only live channel and the others say so** — an unconfigured FCM returns `UNCONFIGURED`, never `SENT`, so a deployment with no credentials gets a visible `NOTIFICATION_FAILED` instead of a dashboard showing a guard notified while nobody is coming | FR-M06-09/09b/10/11/12 · closes part of **D24** |

**Exit:** an alert travels camera → zone rule → incident → operator verify → command dispatch → guard phone → acknowledge → on-scene → resolve, with evidence attached and every step audited.

**Demo:** the full loop, plus the partition test — **physically unplug the network cable**. Detection, dashboards and the guard app on local WiFi keep working; outbound messages queue; plug it back in and they send exactly once. This is the demo that separates the project from a cloud wrapper, and it needs no GPU.

---

### Phase 5 — Learned detection

**Owner:** H · **~40–50 h** · Scheduled here because it is the only GPU-dependent work

Runs when GPU-backed training capacity is in the schedule. Nothing in Phases 1–4 or 6 waits on it.

| # | Task | Output |
|---|---|---|
| ~~**5.0a**~~ | **Done 3.34 — `DATA_PLAN.md` written.** Every licence row is `UNVERIFIED` by design; task 5.1 fills them and **no dataset may be used before its row is verified.** Write `DATA_PLAN.md` — dataset roles, licences, access status, splitting discipline, self-collection protocol | **Blocks 5.1–5.3.** SCOPE §24 row 9 |
| ~~**5.0b**~~ | **Done 3.34 — `EVAL_PLAN.md` written and pre-registered before any training.** Write `EVAL_PLAN.md` — event-level matching rule, three-test-set protocol, false-alarm methodology, ablation design | **Blocks 5.6–5.8 and SC-1.** SCOPE §24 row 10 |
| 5.1 | Dataset assembly per IDEA §13 — UBI-Fights, RLVS, ShanghaiTech, NWPU, DarkFace; licences recorded | Data ready before compute |
| ~~**5.2**~~ | **Done 3.83 — Tier-1 v3, trained on Kaggle.** EfficientNet-B0 over a motion-only stack, validation AUC **0.83**, recall **0.95** at its calibrated threshold 0.10 (training notebook's own validation split — not an `EVAL_PLAN.md` result; see 5.6–5.8). **Tier-1 binary screener** trained on motion-stacked input, exported ONNX | BO-1 |
| ~~**5.3**~~ | **Done 3.83 — Tier-2 v4, trained on Kaggle, with three classes rather than four (D61).** VideoMAE-base, top four blocks fine-tuned, 5-fold macro-F1 **0.67 ± 0.08** over 288 events (training notebook's cross-validation — not an `EVAL_PLAN.md` result). fp32 and int8 exports. **Tier-2 VideoMAE** fine-tune, 4 classes, exported ONNX | BO-1 |
| ~~**5.4**~~ | **Done 3.83 — the trained models are the default.** `TIER1_IMPL=onnx`, `TIER2_IMPL=videomae`; the recipe is read from each model's own config (`preprocessing.json`, `tier2_config.json`), and `tests/test_model_parity.py` proves the pipeline builds byte-identical Tier-1 stacks and element-identical Tier-2 tensors to the training reference, with matching real-model probabilities. A checkout without the files falls back to the stubs. `OnnxScreener` + `VideoMAEClassifier` swapped in by config | §3.1 |
| ~~**5.5**~~ | **Done 3.82 — wired.** Built 3.49 (Redis window, K-of-N vote, FR-M03-05a onset) and now fed by `learned_path.py` between Tier-1 and Tier-2, with Tier-2 off the frame loop inside FR-M03-17's 1.5 s budget and `UNCLASSIFIED` on timeout, error, short clip or no model. 16 tests, 2 mutations caught. **Found D59**: the SRS's own K=8/N=10 defaults are unreachable on a median camera inside its 15-second window. Sliding-window K-of-N aggregator (Redis-backed) wired between them | FR-M03-05 · FR-M03-05a |
| 5.6 | **Scene-bias ablation** — background-only control with person regions masked | SC-10 |
| ~~**5.7**~~ | **Done 3.52 — the module every accuracy figure this project reports runs through.** §9.1's rule exactly: ±5 s tolerance on intervals, **one-to-one**, greedy by start. Twenty overlapping predictions across one fight score **1 TP and 19 FP** — without the one-to-one clause they would score twenty and perfect recall, while an operator sees one event and twenty alerts. Weighted by ground-truth count, not macro. `ThreeSetReport` has **no combined figure and a test asserts none exists**, per EVAL_PLAN §2. A class with no ground-truth events reads `n/a`, never `0.000`. 28 tests, 3 mutations caught. **Event-level matching** (±5 s, one-to-one, greedy by start) + three-test-set report | SRS Ch. 9 · FR-M10-04/05 |
| ~~**5.8**~~ | **Done 3.51 — and proven live: 149 shadow alerts recorded, zero incidents created.** Migration **016** adds the `shadow_alerts` table FR-M10-07 actually asks for; the pre-existing `--shadow` path only wrote log lines, and **SC-9 is a rate, which cannot be computed from logs that rotate**. The denominator is *observed* camera-hours with `coverage_gaps` subtracted — using wall clock would mean an estate with failing cameras reports a steadily improving false-alarm rate. `python -m app.shadow_report` exits non-zero when SC-9 is missed. 17 tests. **Shadow mode** — decisions logged, alerting suppressed → alerts per camera-hour | FR-M10-06/07 · SC-9, workflow E5 |
| ~~**5.9a**~~ | **Done 3.84 — the weapon branch, on CPU, with no training.** Detector behind a factory (`weapon/detector.py`): a weapon model if one is installed, else Bouncer 2's COCO YOLOv8n decoding class 43 `knife` — **which cannot see firearms**, and says so at boot. The branch (`weapon/branch.py`) is WORKFLOW B3 step for step: 1 in `weapon_detector_stride` Bouncer-2 passes, 3-sample persistence, carrier by containment/overlap/distance, suppression inside a guard zone **during that zone's own schedule** (the zone schedule *is* the registered shift, so no `guard_shifts` table), `AUTHORISED_GUARD` audited once per zone per window. Otherwise the weapon is **held** in Redis for the window — an alert raised inside it is created weapon-flagged — and a `weapon_signal` goes on the stream for M06 to attach to an alert already open: **+1 level once, timeline-annotated, never an alert alone** (FR-M03-11). Weapon sub-detector + zone/shift suppression + priority elevation | FR-M03-09/10/11 |
| 5.9b | **Weapon fine-tune** on Roboflow / ACF / Sohas (licences `UNVERIFIED` in `DATA_PLAN.md`) — the firearm classes COCO lacks. Drop the export and `weapon_classes.json` into `models/weapon/`; no code changes | FR-M03-09 |
| ~~**5.12**~~ | **Done 3.84 — and it had no task until the 2026-10-29 audit**, although FR-M03-01 is a MUST, SC-4 a success criterion and BO-3 a business objective: it appeared in this plan only as a config field that "reaches nothing" (O-11), and not on the descope ladder either — so it had not been cut, only forgotten. `pipeline/enhance.py`: CLAHE (clip 2.0, 8×8) on the Y channel plus a gamma LUT (1.8, FR-M03-01's 1.5–2.0), on frames whose mean Y is below 60, **before MOG2**; hysteresis of 8 grey levels so a scene at the threshold does not flicker — a flip reads to MOG2 as the whole frame moving. Enhances what the **Bouncers** see; Tier-1/Tier-2 and the evidence buffer keep the original. `ai_config.low_light_enabled` is live and **on by default** — migration **026**: seeded `false` when nothing read it, which would have shipped a MUST switched off; the enhancer only acts below the threshold, so the toggle is an override, not an opt-in. **SC-4's protocol written** (`EVAL_PLAN.md` §6a) with its two tools — `app.pipeline.replay` and `evaluation.lowlight`. Low-light enhancement (CLAHE + gamma) + SC-4 protocol | FR-M03-01 · SC-4 · BO-3 |
| 5.12b | **SC-4 measured** on genuinely dark labelled footage (≥ 20 events, `EVAL_PLAN.md` §6a), and the **YOLO low-light fine-tune on DarkFace** (`SCOPE_v2.md`, `DATA_PLAN.md`) — GPU, and the dataset licence is `UNVERIFIED` | SC-4 · NFR-ACC-4 |
| ~~**5.11**~~ | **Done 3.50 — closes D22, the largest missing feature the audit found.** Three label sources, and **an all-negative export is refused rather than warned about**: `bias_guard` raises before anything is written, because a half-written biased export on disk is a dataset somebody will find and use. Blurred copies only, proven two ways - an AST test that the restricted column is never named, and a check of the produced JSONL that nothing `restricted/` arrived by another route. 180-day retention, `GET /admin/exports` reporting the size. **Run for real: 75 samples across all three sources.** 14 tests, 2 mutations caught. Active-learning export from the three dismissal/outcome sources, reading the blurred public copies and never the retained originals | FR-M10-09/09a/09b |
| **5.10** | **Backend done 3.48 — and inert in every deployment, see O-25.** Migration **015** supplied `persons`, `person_sightings` and `incidents.person_id`, the three D24 claimed existed. IoU tracker with FR-M04-02's rate bound (30 s of one person costs **15 embeddings, not 300**), OSNet embedder behind a factory that **declines rather than stubs**, Redis cosine index with retention trimmed on every write, trail assembly with FR-M04-06 blind spots, and `GET /incidents/{id}/trail` with the subject **required by the contract**. 74 tests. **Still open**: FR-M04-09's purge, FR-M04-10's unlink, FR-M04-08's accuracy report, and the audited action that sets `incidents.person_id`. Re-ID trail (OSNet pretrained, rate-bounded 1 embedding/track/2 s) | FR-M04-01/02/03/04/04a/05/06/07 |

> **Sequencing note — 5.0a and 5.0b are not optional and not GPU work.** Both were scheduled as milestone 0.5 in `SCOPE_v2.md` §23 at **High** priority and neither has been written; until this revision the implementation plan did not mention them at all, which is how a High-priority blocking deliverable went eight months unnoticed. `EVAL_PLAN.md` in particular must be written **before** training, not after: an evaluation protocol chosen once the numbers are visible is not a protocol, and SC-1 is measured against it. Write both now — they are a day's work between them and they sit on the critical path.
>
> 5.1 and 5.10 are likewise not GPU work and should be pulled forward into Phase 3 or 4 if there is slack. Assembling and licence-checking the datasets in particular is pure legwork that would otherwise sit on the critical path once compute is available — do it early so training starts the day capacity opens.

**Exit:** the four learned classes report per-class precision/recall/F1 on three held-out sets under event-level matching, with the ablation control published alongside.

**Demo:** the funnel chart with all five stages carrying real numbers, the three-set table, and the ablation — *"here is what the model scores when we mask out the people, which is how we show it learned the action and not the room."*

---

### Phase 6 — Assistant, analytics and operational hardening

**Owner:** A (6.1–6.4) + S (6.5–6.8) · **~30–38 h** · Parallel with Phase 5

| # | Task | Output |
|---|---|---|
| **6.0** | **Frontend restructure — planned in detail in `docs/FRONTEND_PLAN.md` (v1.0, 2026-10-14).** Design direction and typography approved 2026-10-14. That file holds the design system, ten phases, the backend work they need (B0–B10), and a matrix placing **all 247 SRS requirements** and **all 43 API routes**; `test_frontend_plan_coverage.py` fails CI if either drifts. **Gates 6.4, 6.5 and 6.6**, which it absorbs as F6, F7 and F5 | The UI surface grew a phase at a time and was never consolidated |
| ~~**6.0a**~~ | **Done 3.61 — F0, design language, signed off 2026-10-16.** Tokens, type, motion, sound, voice; a specimen route; `DESIGN_SYSTEM.md` | FRONTEND_PLAN §6 |
| ~~**6.0b**~~ | **Done 3.65 — F1, foundation: built 3.63, closed out 3.64, signed off on review 2026-10-21 with the sign-in's redesign moved to F2.** Structure by domain, semantic tokens, generated types, cookie auth (B1), app shell with status header and persistent banners (B12, B13), shared states, load budget | FRONTEND_PLAN §6 |
| **6.0c** | **F2 — Set up and run the estate** (administrator: sign-in redesign, users, cameras, zones, AI configuration, status, audit, backups; M13, D38, O-17) — absorbs 6.6 | FRONTEND_PLAN §6 |
| **6.0d** | **F3 — Respond to an incident** (operator console M07, command map M08, guard app M11: detection to resolved) — with 6.0e absorbs 6.5 | FRONTEND_PLAN §6 |
| **6.0e** | **F4 — When things go wrong** (undo, recall, escalation, decline, panic, partition, offline-first, camera loss, missed detections) | FRONTEND_PLAN §6 |
| **6.0f** | **F5 — Investigate and report** (detail tabs, trail, unmask, search D58, printable report, assistant M12, O-7) | FRONTEND_PLAN §6 |
| **6.0g** | **F6 — Review and improve** (shift briefing, analytics M09, model performance M10, exports) — absorbs 6.4 | FRONTEND_PLAN §6 |
| ~~**6.0h**~~ | **Retired 3.65 — F7, the mobile phase of the first order**, folded into 6.0d and 6.0e | FRONTEND_PLAN §6 |
| **6.0i** | **F8 — Project page**, replacing the landing page | FRONTEND_PLAN §6 |
| **6.0j** | **F9 — Hardening**: accessibility, performance, visual regression, cross-browser, print | FRONTEND_PLAN §6 |
| ~~**6.1**~~ | **Done 3.37 — eight templates, live against the estate, plus FR-M12-07 and -08.** **FR-M12-06's SELECT-only Postgres role is NOT done** and is the one MUST this task leaves open. Assistant intent router + **parameterised SQL templates**; the model never composes SQL | FR-M12-01/02/07/08, BDR-005 |
| ~~**6.2**~~ | **Done 3.38 — bounded payloads, a deterministic narrator and the 06:00 briefing.** The prose improves at 6.3; what a narrator *knows* is fixed here. Incident narration + scheduled shift briefing | FR-M12-03/04/05/10 |
| ~~**6.3**~~ | **Done 3.40 — the seam, the refusals and the disclosures. The ~2 GB GGUF is not in the repository**, so `build_narrator()` returns the rule-based narrator and says which is missing; dropping the file in and installing the `assistant` extra is the whole switch. On-device model fallback so briefings generate while partitioned | FR-M12-05 |
| ~~6.4~~ | **Absorbed into 6.0g (F6), 2026-10-14.** Analytics — heatmap, temporal trends, patrol-planning view from counts and recency (no composite risk score) | FR-M09-03 → `FRONTEND_PLAN.md` |
| ~~6.5~~ | **Absorbed into 6.0h (F7) and 6.0e (F4), 2026-10-14.** Urdu / RTL across the mobile app and assistant output | BO-7 → `FRONTEND_PLAN.md` |
| ~~**6.6a**~~ | **Done 3.35 — measured at 0.9-2.1 s against the 5 s budget, driven end to end.** The four gatekeeper thresholds are live; Tier-1 confidence, K/N, weapon rate, low-light and the Re-ID pair are stored and served but reach nothing until their Phase 5 components exist, and the API says which is which. **AI configuration store + hot reload.** Gatekeeper thresholds, frame-skip stride and the rest of FR-M13-05's list persisted and re-read on `config:pipeline` within 5 s, no restart | FR-M13-05 · closes **D39**. The channel and the subscriber already exist from 3.7 |
| ~~6.6~~ | **Absorbed into 6.0f (F5), 2026-10-14.** Admin panel — users, cameras, zones, AI config, audit browser, plain-language status page | M13 → `FRONTEND_PLAN.md` |
| ~~**6.7**~~ | **Done 3.42 — drilled, not scripted. **The drill was run, not written: 1,647 incidents, 82 evidence records and 18,262 audit rows restored into a scratch database, and a restored incident's clip decoded 201/201 frames.**** Nightly `pg_dump`, redacted config export and a two-way evidence mirror at 04:00, **half an hour after the retention purge** — the ordering is load bearing and asserted, because backing up first would carry off originals FR-M05-04b has just destroyed. `GET /admin/backups` reports how stale the newest snapshot is. **Closes D23.** Nightly `pg_dump` + **restore drill actually executed once** | FR-M13-08 · FR-M13-08a |
| ~~**6.8**~~ | **Done 3.36 — all five services, and the chain observed from a real frame batch.** Structured JSON logging with correlation IDs end-to-end | NFR-OBS-1/02 |
| ~~**6.11**~~ | **Done 3.39 — closes D21.** Two policies, not one: classification may use the cloud, generation may not. **Assistant stays on the premises (D21)** — the local model is the default for phrasing, narration and briefing **in connected mode too**; cloud generation is an off-by-default admin setting that redacts camera names, zone names and incident ids | FR-M12-12/13. 6.3 covers the *partitioned* fallback, which is a different requirement: it says what happens when the cloud is unreachable, not that the cloud is off by default when it is |
| **6.9** | **Write `RUNBOOK.md`** — operational recovery procedures, written *from* the drills in 6.7 and plan 7.3 rather than imagined ahead of them. **The backup-and-restore chapter already exists** as `docs/RESTORE_RUNBOOK.md`, written from the drill rather than ahead of it; what remains is everything else an operator needs at 3am — a camera that will not reconnect, a full disk, a stuck Celery queue, a certificate that expired | IDEA §19 row 13 |
| ~~**6.10**~~ | **Done 3.43 — `docs/SECURITY.md`, and writing it found a MUST nobody had recorded.** All thirteen NFR-SEC rows checked against the code rather than recalled: **five fall short**, one cannot be judged until 5.10. **NFR-SEC-4 is the new one (O-19)** — JWTs are Bearer tokens in `localStorage`, which is precisely what HttpOnly cookies exist to prevent. Threat model plus the consolidated security requirements scattered across NFR-SEC, M01-R2/R3 and BDR-005 | IDEA §19 row 14 |

> **Sequencing note — where 6.0 sits, and why not later.** The instinct to redesign once, against a settled
> contract, is right; "once all the backend is done" is the wrong reading of it. **Phase 5 does not change the
> frontend contract** — an incident carries the same fields whether a heuristic or a fine-tuned VideoMAE raised
> it, and 5.10 fills the Suspect Trail tab, whose `PersonTrailView` and `TrailPolylineMap` already exist as
> placeholders. Waiting for Phase 5 therefore costs months and buys the redesign nothing. What *does* change the
> frontend is Phase 6, which adds three surfaces that do not exist yet — analytics (6.4), the admin panel (6.6)
> and the assistant (6.1–6.3) — plus Urdu and RTL across all of them (6.5).
>
> So the gate is **after the Phase 6 backend, before the Phase 6 UI**: restructure once against the complete API
> surface, then build the new screens *on* the new structure rather than migrating them into it afterwards, and
> localise once rather than twice.
>
> **Deferring it past Phase 6 has a cost already paid once.** Task 4.5a found the operator's evidence panel had
> never been wired to M05 at all: it rendered `<img src={undefined}>`, six invented keyframes and a face count
> derived from a hash of the incident id, displayed as "PRIVACY - N faces blurred". That is what "the frontend
> can wait" produces — backend capability lands, no one connects the screen, and nothing catches it because both
> halves typecheck independently. The longer the UI lags the API, the more of that accumulates silently.
>
> **And Phase 7 is not a place to put it.** Phase 7 is deliberate slack for load testing, bug burn-down and
> rehearsal; a large UI rewrite landing there consumes the buffer that exists to absorb overruns, on a project
> with a fixed submission date.

### Open items carried out of Phase 6's backend — audited 2026-09-15

Tasks 6.1, 6.2, 6.3, 6.6a, 6.8 and 6.11 are done and verified. This is what they
**did not** do, checked against the code rather than recalled — every row below
was verified by grep or by running the thing. Nothing here is a defect; each is
either scheduled elsewhere or genuinely deferred, and the point of writing it
down is that an unwritten deferral is indistinguishable from an oversight three
weeks later.

**Two of these are MUST requirements** (O-5, O-6) and are the rows to read first.

| # | Item | Where it lands |
|---|---|---|
| ~~**O-5**~~ **CLOSED 3.53** | **FR-M12-06 — the `GRANT SELECT`-only Postgres role.** Done: migration **017** creates `nigraan_readonly`, the assistant's templated queries execute through it, and its audit row still goes through the application role — recording the question is not part of answering it. Verified live: the query session connects as `nigraan_readonly` and an `INSERT` through it is refused by the database | Done |
| **O-6** | **FR-M12-09 — answering in the user's selected language, including Urdu. MUST, and not implemented.** All three skills answer in English. `users.language` exists and is seeded; nothing in `app/assistant/` reads it | **6.5** (Urdu / RTL), already gated behind **6.0**. The template descriptions, the narrator's phrase tables and `FALLBACK_LIMITATION` are the three places to translate, and all three are string tables rather than logic |
| **O-7** | **M12 has no user interface at all.** The backend serves `/assistant/ask`, `/narrate/{id}`, `/briefing` and `/capabilities`, and nothing in `nigraan-frontend/src/` references any of them. So FR-M12-11's example chips and FR-M12-05's expected-duration indicator are *served on every response and displayed nowhere* | **6.0** then **6.4**. The data is already shaped for it — a UI gap, not a contract gap |
| **O-8** | **FR-M12-04's "delivered … by email or WhatsApp".** The briefing is generated, stored and served to the dashboard. The two remote channels exist in `notifications/channels.py` only as `_Unconfigured` placeholders, which is honest and is not delivery | Whenever a provider is chosen. The outbox already handles retry and idempotency, so this is a channel implementation rather than new machinery |
| **O-9** | **FR-M12-13's cloud client.** The policy, the off-by-default switch, the enumerative redactor and the plain-language statement all exist and are tested. **Nothing actually calls a cloud API** — with the switch on and no endpoint configured, generation stays local and says so | Only if cloud generation is ever wanted. Worth stating plainly: the *safety* half is built and the *capability* half is not, which is the right order and an odd thing to discover without this note |
| **O-10** | **The on-device model is declared, not installed.** `llama-cpp-python` is an optional extra the Dockerfile does not install, and the ~2 GB Q4 GGUF is not in the repository. `build_narrator()` returns the rule-based narrator and names which of the two is missing | A deployment step; `TECH_STACK_REVIEW` §10.3's demo needs it. Until then every briefing is rule-written — correct, and plainer than the requirement imagines |
| ~~**O-11**~~ **CLOSED 3.84 except Re-ID** | **Six `ai_config` fields are stored and served but reach nothing.** *Now live: Tier-1 confidence, K, N (5.4/5.5), the weapon rate — now `weapon_detector_stride`, D64 — (5.9a) and the low-light toggle (5.12); `AIConfig.live_fields()` and its test updated, which 5.4/5.5 had not done, so for one revision the admin API said Tier-1's threshold reached nothing while the learned path read it. The two Re-ID values stay inert under O-25.* Tier-1 confidence, aggregator K and N, the weapon-detector rate, the low-light toggle and the two Re-ID values. The API reports which four fields are live, so no surface implies otherwise | **5.4** (Tier-1), **5.5** (K-of-N), **5.9** (weapon), **5.10** (Re-ID). Each wires to an existing column rather than adding configuration afterwards, which is why they are there early |
| **O-12** | **`NarrationPayload.trail_summary` is wired and still resolves to `None` on every incident — narrowed at 3.48, not closed.** `trail_summary_for` reads `incidents.person_id` and summarises that identity's sightings; **nothing sets `person_id`.** That is deliberate: FR-M04-04a requires a trail's subject to be chosen explicitly, a narrator has no operator to choose, and a 06:00 briefing has nobody at all - so summarising a *fresh* search would put a guessed subject into prose where no one would see the guess being made | The audited link action, with 6.4's evidence panel. The contract half is done and tested; what remains is a `POST` that records who made the claim |
| ~~**O-13**~~ **CLOSED 3.60** | **The worker health probe is cheap now, and the floor 3.55 recorded turned out to be bytecode, not Celery.** 3.55 cut the probe from 19.7 s to 14.9 s worst case and left the rest as "interpreter start, Celery app construction and the round trip". Measured on 2026-10-15, most of it was none of those: the official `python:3.11-slim` image **ships no `.pyc` files**, this image sets `PYTHONDONTWRITEBYTECODE=1` and runs as a non-root user who could not write a cache anyway, and the editable install's import hook loads `pathlib`, `re`, `collections` and `contextlib` on every start — so **every Python process compiled the standard library from source, every time**. The Dockerfile now precompiles `/usr/local/lib` in the install layer (+20 MB, ~20 s of build). Bare start **0.99 s → 0.27 s**, the probe's import 3.67 s → 1.38 s, and the real `inspect ping` **3.4–3.7 s with the pipeline at 464% CPU** — 46.4 s that morning, ~8× inside the 30 s timeout | Done. The worker self-reporting liveness, which 3.55 proposed for a sub-second probe, is no longer needed at this margin; worth revisiting only if a probe is ever measured near its timeout again |
| ~~**O-14**~~ **CLOSED 3.46** | **The drift register closed items three different ways, so it could not be counted.** Counting mechanically returned 46 of 49 outstanding, which was wrong. **The 2026-09-16 audit settled every item against the running system** - the Postgres catalogue, the live OpenAPI schema and the estate's own data - and found **35 of the 45 apparent open items were already fixed**, each recorded in the decision log with the row never struck through | Done. The register now strikes every closed row and counts to **10 genuinely open**: D22, D35, D36, D38, D40-D44, D46. See `AUDIT_2026-09.md` |
| **O-15** | **The "secondary disk" is a named Docker volume on the same physical disk as `pgdata`.** FR-M13-08 says *secondary*, and the entire point of the word is that a backup on the drive that fails alongside the database is not a backup. The code is indifferent — it writes to a path — so this is one line of `docker-compose.yml` and a decision about hardware. **This is the largest remaining gap in the backup story** | Pilot deployment. Documented in `RESTORE_RUNBOOK.md` §5 as well, because it is the sort of thing a reader assumes has been handled |
| **O-16** | **No off-site copy and no encryption at rest.** A society-office fire takes the estate and its backups together; and the dump carries resident names while the mirror carries footage of them, on a volume whose stated purpose is to be carried elsewhere. `rsync` to a remote target and `gpg --symmetric` over the snapshot directory are the two smallest fixes | Out of scope for the FYP deployment and stated rather than discovered. Revisit with O-15, since both are answered by the same hardware decision |
| **O-17** | **`GET /admin/backups` has no user interface** — the same shape as **O-7**, found in the same week. An administrator can see the age of the newest snapshot over the API and nowhere else | **6.6**'s admin panel, whose brief already names a plain-language status page. The endpoint was built to its shape so that task wires rather than designs |
| ~~**O-18**~~ **CLOSED 3.44** | **The backend test suite could not finish inside the `api` container, and had not been finishing for some time.** `pytest tests/` was SIGKILLed at ~80% of 1,283 tests - exit **137**, the OOM killer, against `mem_limit: 640m`. **Diagnosed by measurement, and the first two guesses were wrong**: it is not unreleased `cv2.VideoCapture` handles (batch 3 holds exactly one, and it is released) and there is no leaking file - **402 tests in one process pass, 62 pass, the same 464 together are killed**. It is accumulation across a long-lived process. `make test` now runs `scripts/run_tests.py`, which sizes batches by *collected test count* (file count is a bad proxy: one 4-file batch held 62 tests, one 3-file batch held 402) and treats **exit 137 as its own loud outcome**. All 1,283 tests execute again | Done. **Raising `mem_limit` was the tempting fix and the wrong one** - it moves the cliff rather than removing it, and hides it again at the new height |
| ~~**O-19**~~ | **Closed 3.62 (F1 part 2, B1): the web console's tokens are `HttpOnly` cookies with a double-submit CSRF token; the mobile app keeps `expo-secure-store`.** **NFR-SEC-4 - JWTs in HttpOnly `SameSite=Strict` cookies with CSRF double-submit. MUST, not implemented, and not recorded anywhere before 6.10 went looking.** Tokens are `Authorization: Bearer`, held in `localStorage` by `nigraan-frontend/src/store/authSlice.ts` - **the exact pattern the requirement was written to exclude**, since HttpOnly exists to make an XSS unable to read the token. Mitigating and not sufficient: the dashboard is LAN-only, React escapes by default, `ALLOWED_ORIGINS` is a single origin. The exposure is an XSS away rather than an internet away | **6.0**, the frontend restructure - the auth flow is being rewritten there anyway and doing it twice is the waste. Bearer-in-`localStorage` is also what makes the mobile app simple, so the answer is probably cookies for web and `expo-secure-store` for mobile, which is what NFR-SEC-4 already says |
| **O-20** | **One security gap left — (a) closed at 3.53, (b) at 3.54.** *(a)* ~~NFR-SEC-11's audit grants~~ **done**: `nigraan_app` holds `SELECT, INSERT` on `audit_logs` and `UPDATE`/`DELETE` are revoked, enforced rather than conventional. *(b)* ~~NFR-SEC-13's ungated `openapi_url`~~ **done**: all three of `docs_url`, `redoc_url` and `openapi_url` are now gated on `DEBUG`, asserted against `main.py`'s AST because the app is built once at import and cannot be rebuilt in-process to observe. *(c)* **NFR-SEC-7**: no TLS anywhere — credentials and footage cross the estate LAN in clear text | *(c)* pilot deployment, with the internal CA the requirement asks for rather than self-signed certificates |
| ~~**O-21**~~ **CLOSED 3.45** | **`test_a_busy_camera_is_separable_from_a_quiet_one` was intermittently red, and the defect was in the test rather than in anyone's data.** It hardcoded `cam-02` as its quiet reference, and **`cam-02` later acquired a documented fixture role** - `_probe_blur.py` needs a real face on it to prove FR-M05-03 blurs anything. Any camera with a clip at `rtsp/fixtures/<camera>.mp4` serves that clip instead of the synthetic scene, and real footage of a person is **busy**: measured 7.88 against 1.21 for a quiet synthetic camera. So the quiet reference silently became a busy one. **Intermittent rather than flat, which is worse** - the two streams are sampled at different offsets, so it passed about one run in four and read as flakiness | Done. Both tests now measure against **`cam-04`**, which has no fixture role in any probe or test, and the failure message names the trap. Three consecutive clean runs. No fixture was moved or deleted to achieve it |
| **O-22** | **An unexplained `ERROR` in the suite, seen once and never reproduced.** One batch-3 run reported `1 failed, 210 passed, 1 error`; every run since reports the failure without the error, and it was never named because the runner printed only each batch's last line at the time. An *error* rather than a failure means a fixture or teardown problem, not an assertion | Watch for it. `scripts/run_tests.py` now passes `-rfE`, so the next occurrence names itself instead of costing a nine-minute re-run |
| ~~**O-23**~~ **CLOSED 3.57** | **FR-M01-02's Postgres RLS — built, enforced and measured.** Migration **019** puts `SELECT` policies on `incidents`: a **FIELD_GUARD sees only their assigned rows**, the other four roles and `SYSTEM` see the estate, and `ANONYMOUS` — what a request carries before a user is resolved — sees nothing. `app/db/rls.py` stamps `app.role` and `app.user_id` on every transaction from a `contextvars` actor; `RLSActorMiddleware` marks each request anonymous and `get_current_user` upgrades it. Measured as `nigraan_app`: SYSTEM 12, OPERATOR 12, guard-own 5, guard-other **0**, ANONYMOUS **0**, unset **0**. Three mutations red. `test_rls.py`, 18 tests | Done. **The plan's framing of this item was wrong and the requirement said so.** It was scoped as per-user row ownership needing `SET LOCAL app.user_id` across fourteen session factories; FR-M01-02 is *role*-based, and there is exactly **one** row-level rule in the system — a guard sees only their own incidents — which was enforced by a single Python `if`, in three places, with **no test asserting any of them**. What remains for a later task: write-side RLS. It is deliberately advisory for authorised actors, see 3.57 |
| ~~**O-24**~~ **CLOSED 3.54** | **FR-M01-03 — `/refresh` and generic permission denials now write audit rows.** All four events the requirement names are recorded: `/refresh` writes `TOKEN_REFRESHED`, and the role dependency writes `PERMISSION_DENIED` with the path, method, role held and roles required — a row saying only *denied* cannot answer what was attempted. **The near-miss is the part worth keeping**: `audit_logs` held no `LOGOUT` row and the first reading was "logout is not audited". It is — nobody on this estate has ever logged out. The eight tests in `test_audit_completeness.py` therefore *perform* each action and look for the row it produced, rather than asserting on what the table happens to hold | Done. Verified live against the running stack |
| ~~**O-28**~~ **CLOSED 3.60** | **A lock file now pins what CI and the images resolve.** `nigraan-backend/requirements.lock` holds 98 exact pins, generated with `pip-compile` inside python:3.11-slim and **seeded with the versions the 1,443-test suite had just passed on**, so the lock records what was verified rather than whatever resolved that day. CI and the Dockerfile install the lock, then the project with `--no-deps`. All six images were rebuilt from it and their installed sets compared package by package: **zero differences**, and for the first time all six agree. `make lock` refreshes it, keeping existing pins unless a package is named for upgrade; `test_dependency_lock.py` fails CI if a dependency is declared but not pinned, or pinned outside its declared range — three mutations, all red | Done. Hashes (`--generate-hashes`) were left out: they would harden the supply chain and roughly quadruple the file, and are worth adding as a deliberate step rather than bundled into this one |
| **O-27** | **Write-side RLS on `incidents` is deliberately advisory — recorded at 3.57, not a gap somebody forgot.** The `SELECT` policies enforce FR-M01-02's one row-level rule. The `INSERT`/`UPDATE`/`DELETE` policies refuse `ANONYMOUS` and otherwise permit any authenticated actor, because **a row a guard can insert but not select is a row they cannot update**: the panic button inserts with `guard_id = NULL` and immediately updates, and a guard declining an assignment removes their own visibility mid-transaction. Both are safety-critical. So `create_incident` and `apply_transition`, and each one's read-back, run inside `system_scope()` — meaning a guard's `UPDATE` executes as `SYSTEM` and the **database no longer independently stops a guard modifying another guard's incident**. The Python check in the transition handler does, and `test_a_guard_cannot_act_on_another_guards_incident` covers it | Making writes enforce would need a policy expressing *"the row as it was before this statement"*, which `USING` gives and the panic insert has no before-state for. The likely shape is a `created_by` column on `incidents` so a guard can see what they raised, plus `WITH CHECK` clauses per command. Worth doing, and worth tracing every write path first rather than discovering them one 500 at a time |
| **O-25** | **Threshold measured on real crops at 3.86 (0.80) and the index made to work through a decoding Redis client; FR-M04-08's pilot-site report still owed.** *Before that:* **The OSNet export exists, the width is decided, and the feature is still off — narrowed at 3.55, width settled at 3.56.** `scripts/export_reid_weights.{sh,py}` and `make weights` produce `osnet_x0_25.onnx`: one self-contained opset-12 file, **565 parameters and 0 untrained** (only the 1000-class ImageNet head is discarded, which eval-mode inference never reaches), verified through the backend's own ONNX Runtime and the real `OSNetEmbedder` — 512-D, unit norm, margin **+0.1125**. **`REID_MODEL_PATH` is deliberately still empty.** Measured through the graph: same subject **0.9686-0.9854**, different **0.7116-0.8560**, and `REID_SIMILARITY_THRESHOLD` is **0.75** — which falls *inside* the unrelated band, so **7 of 10 unrelated pairs clear it** | **What remains is the threshold, and only the threshold** — calibrated by FR-M04-08 against real person crops; synthetic garment-colour patches show the distribution and cannot choose a production number. **A floor inside the band is worse than one that is uniformly too low**, because it rejects some strangers and accepts most, so the wrong links look selective rather than obviously broken. `build_embedder()` therefore **warns at every start-up** while the threshold sits at or below 0.75 — a warning, not a refusal, since calibrating it means running this embedder over real crops. `test_reid_threshold_guard.py`, 5 tests, both mutations red. **Inert is worse than working; wrong is worse than inert** |
| ~~**O-26**~~ **CLOSED 3.54** | **`nigraan-ai/` is linted and format-checked in CI.** A `pyproject.toml` mirroring the backend's ruff configuration, `ruff check` and `ruff format --check` added to the AI job, and `tests/test_lint_parity.py` — seven tests that fail if the two packages' rules drift, mutation-checked against seven kinds of drift. The first run found three real errors in `training/run_two_stage_gatekeeper.py`. **And a third unlinted location, found at 3.55**: `scripts/` sits beside both packages, so the backend job (`working-directory: nigraan-backend`) and the AI job covered neither — it holds the test runner and both weight-export scripts. Now linted from the repository root against the backend's config | Done. See 3.54 for what running it found in the *backend* |
| ~~**O-29**~~ **CLOSED 3.64** | **An unknown email now costs a bcrypt check too.** It was refused without one, so the response time told an attacker which emails have accounts: a 171 ms median for unknown emails against a full cost-12 check for a real one, behind the same *Invalid credentials*. `_check_credentials` now checks the typed password against a stand-in hash at the configured cost, made once per process, in the same worker thread as a real check. Measured afterwards: 701 ms for an unknown email, 742 ms for a real account. A test fails if the unknown-email path skips the check, and another that the stand-in costs what a real hash does. Found in F1 while fixing the sign-in stall (3.63) | The lockout message still names a locked account after repeated failures, by the SRS's choice (FR-M01-04), bounded by the per-IP budget. The rate-limit tests' bursts are now sent concurrently: sent one by one, each refusal's bcrypt check let the burst outlast the one-minute window |
| **O-30** | **Re-ID's cost, and its index retention.** With Re-ID on, every Tier-2 check took 5-7 s longer on the dev laptop (15-17 s against 8.6-10 s, back to back). The IoU tracker loses and restarts tracks, and every new track is embedded at once, so the 2 s interval does not bound the rate; each sighting also stores a face-blurred picture and searches the index on the camera's event loop. The index keeps 6 h where FR-M04-03 says 60 minutes. Deferred by the project lead (2026-11-27) to a later optimisation stage: fix track churn, one picture per track, the search off the event loop, the TTL to 60 minutes; measure each on and off back to back |
| **O-31** | **No clean test set for the trained models.** EVAL_PLAN §2.1 requires a committed UCF-eval partition nothing trains on; Tier-2 v5 cross-validated on all 288 events and was then trained on all of them. T2 (campus proxy) and T3 (the staged set) do not exist. Tier-1 v3 scores AUC 0.59 on unseen CCTV and flags 81-90% of ordinary footage at its threshold, so about 60% of Tier-2's work live is confirming Normal. Sent to the training team with a list of steps (held-out split, Tier-1 trained on what reaches it, CCTV hard negatives, person-focused motion, more Shooting data) |


**Exit:** an operator asks *"how many incidents at the north gate last week?"* in Urdu and gets a table plus a sentence, with the executed template id recorded in `assistant_queries` and **no generated SQL anywhere in the system**.

---

### Phase 7 — Integration, buffer and rehearsal

**Owner:** all · **~20–26 h**

Deliberate slack. Historically this is where multi-camera load testing, the CPU-budget measurement against §3.2.1's estimates, accumulated bug-fixing, and demo rehearsal actually happen. A plan without a buffer phase does not lack risk — it just fails to say where the overrun will land.

| # | Task |
|---|---|
| 7.1 | 8-camera concurrent load test; **measure** actual CPU per model and reconcile against SRS §3.2.1's estimates |
| 7.2 | Full demo rehearsal, from clean clone, run by someone who did not build the feature |
| 7.3 | Failure-path rehearsal — partition, consumer restart, camera drop, replayed transition |
| 7.4 | Bug burn-down |
| **7.5** | **Write `PILOT_PLAN.md`** — consent template, install checklist, shadow-mode protocol, demo runbook |
| **7.6** | Final pass over `DEMO_SCRIPT.md`: every section rehearsed end to end from a clean clone by someone who did not build it |

---

### The working sequence across Phases 5-7, with no GPU available

**Agreed 2026-09-13, after Phase 4 was verified end to end.** The phase tables above say *what* each phase
contains; this says *what order to actually do it in* given the one constraint that currently binds — **there is
no GPU access yet** — and given that the frontend restructure (6.0) is now a scheduled task rather than an
intention. Phase 6 is already marked *"Parallel with Phase 5"*, so nothing here re-sequences a dependency; it
resolves the parallelism into one order a person can follow.

**Only three tasks in the whole of Phase 5 need a GPU** — 5.2, 5.3 and 5.9, all fine-tunes. Everything else in
Phases 5, 6 and 7 is CPU work, which is what makes the order below possible at all. That property was bought
deliberately at task 2.4: `BinaryScreener` and `Tier2Classifier` are Protocols with `factory.py` as the only
module naming a concrete implementation, so swapping in trained weights is *"`TIER1_IMPL=onnx` plus a file, not a
search for call sites"*.

**Start immediately, and in the background:** task **5.1**'s dataset licence and access requests. They queue for
weeks and nothing else blocks on starting them. Compute arriving before the data does is the one avoidable way to
waste a booked GPU.

| Stage | Tasks | Why here |
|---|---|---|
| **1 — Phase 6 backend, and Phase 5's paperwork** | **5.0b** `EVAL_PLAN.md`, then **5.0a** `DATA_PLAN.md` · **6.6a** config store + hot reload · **6.8** structured logging · **6.1** → **6.2** → **6.11** → **6.3** assistant · **6.7** backups + restore drill · **6.10** `SECURITY.md` | `EVAL_PLAN.md` must exist **before** training — a protocol chosen once the numbers are visible is not a protocol, and SC-1 is measured against it. **6.6a closes D39**: gatekeeper thresholds currently need a process restart, and Phase 5 evaluation means tuning them constantly. **6.8 comes before 5.8**, because shadow mode *is* logging decisions and counting alerts per camera-hour |
| ~~**2 — the CPU half of Phase 5**~~ **COMPLETE 3.52** | **5.10** Re-ID trail *(backend done, inert without weights — O-25)* · **5.5** K-of-N aggregator *(built, unwired until 5.4)* · **5.11** active-learning export · **5.8** shadow-mode mechanism · **5.7** event-level matcher | All CPU. `onnxruntime` is already a dependency and Bouncer 2 runs YOLOv8n through it, so 5.10 needs no new machinery. **Run 5.8 against the current heuristic**: that gives a real SC-9 baseline, which is the number a trained model has to beat, and it is worth having *before* the model exists. 5.10 lands before stage 3 so the Suspect Trail tab has real data to be redesigned around |
| **3 — the restructure** | **6.0** frontend restructure and UI redesign | The API surface is complete at this point: Phase 4's, plus everything stage 1 added. See the sequencing note under Phase 6 for why this is the gate and not "after all backend work" |
| **4 — Phase 6's UI, on the new structure** | **6.4** analytics · **6.6** admin panel · **6.5** Urdu / RTL | Built *on* 6.0's structure rather than migrated into it afterwards, and localised once rather than twice |
| **5 — when GPU capacity opens** | **5.2** · **5.3** · **5.9** · **5.4** config swap · the reports for **5.6**, **5.7**, **5.8** | The only stage that cannot start today. By now the datasets are assembled, the evaluation protocol is written, the aggregator and export exist, and the swap is one config value |
| **6 — Phase 7** | **7.1**–**7.6**, plus **6.9** `RUNBOOK.md` | 6.9 is written *from* the drills in 6.7 and 7.3, not ahead of them — so it belongs here regardless of when the rest of Phase 6 lands |

> **What this ordering protects.** Stage 5 is the only one with an external dependency, and by the time it starts
> everything that does not need a GPU is already done — so booked compute is spent on training and nothing else.
> The frontend restructure lands at stage 3 rather than in Phase 7, whose slack exists for load testing, bug
> burn-down and rehearsal on a project with a fixed submission date.
>
> **If GPU access slips indefinitely**, stages 1–4 still produce a complete, demonstrable system on the heuristic
> gatekeeper: the assistant, analytics, the admin panel, Urdu, the Re-ID trail, backups and a redesigned UI, with
> a measured false-alarm baseline. The four learned classes and SC-1 are the only exit criteria that would remain
> open, and §3's GPU boundary already isolates them.

---

## 6. The standing demo script

`docs/DEMO_SCRIPT.md` gains a section per phase. **Only working steps go in.**

> **It was missing.** This file was a Phase 1 deliverable and a Definition-of-Done item (§11), Phase 1 was declared complete, and it had never been written — so for three phases the rehearsal rule below governed a document that did not exist. **Created at v3.3** with sections 0 and 1, each step run and observed first. Writing it immediately found D34: the web client's API base path was missing `/api/v1`, so no browser request could ever have reached the backend.

Structure:

| Section | Available from | Length | The point it makes |
|---|---|---|---|
| 0 · One-command startup | **Phase 1 ✅ written** | 1 min | It runs anywhere, from scratch |
| 1 · Login, roles and the audited lifecycle | **Phase 1 ✅ written** | 3 min | Five roles; a state machine that refuses illegal moves **and records the refusal** |
| 2 · Live alert arriving | Phase 2 | 2 min | The real-time spine works |
| 3 · Consumer restart mid-flight | Phase 2 | 1 min | Durability, shown not claimed |
| 3.5 · Five roles, five surfaces | Phase 2.5 | 2 min | The operator client against the real contract |
| 4 · **Draw a zone, walk into it** | Phase 3 | 3 min | **Detection that works every time, no model** |
| 5 · Gatekeeper funnel | Phase 3 | 1 min | The CPU-viability argument |
| 6 · Verify → dispatch → guard → resolve | Phase 4 | 4 min | The complete operational loop |
| 7 · **Unplug the network cable** | Phase 4 | 3 min | Partition tolerance, physically |
| 8 · Evidence + blur + audited unmask | Phase 4 | 2 min | The privacy position |
| 9 · Three-set results + ablation | Phase 5 | 3 min | Methodological seriousness |
| 10 · Assistant in Urdu | Phase 6 | 2 min | Accessibility + the no-SQL security model |

**Rehearsal rule:** before any milestone review, one person runs the whole script start to finish from a clean clone. Any step that fails is either fixed or removed from the script — never left in as "it usually works".

---

## 7. Interfaces — the seams that let work run in parallel

Defined in Phase 1–2, frozen thereafter. Changing one requires updating the doc chain first.

| Seam | Contract | Producer → Consumer |
|---|---|---|
| Detection events | Redis Stream `detection`, discriminated by `source` | M03 → Triage consumer |
| Tier-1 | `BinaryScreener.score() -> float` | pipeline → screener impl |
| Tier-2 | `Tier2Classifier.classify() -> (ModelCrimeClass, float)` | pipeline → classifier impl |
| Zone rules | `ZoneRuleEngine.evaluate(point, ts) -> Zone \| None` | M03 → M03 |
| API ↔ web/mobile | OpenAPI → `openapi-typescript` generated types, checked against `types/index.ts` in CI | backend → clients |
| Real-time | Socket.IO events `incident:created`, `incident:status_changed`, `incident:escalated`, `incident:notification_failed`, `camera:health_changed`, `guard:location_updated` — **the names in `MODULES_v2.md` §M06/§M07**. Rooms are `role:{ROLE}` plus `guard:{user_id}` | M06 → clients |
| Model artefacts | `nigraan-ai/` emits `.onnx`; `nigraan-backend/app/pipeline/` consumes by path convention. **Notebooks are never imported into production** | AI research → production |
| Idempotency | `client_action_id` on every client-originated transition | mobile/web → M06 |

---

## 8. Repository layout

Current layout is correct and needs only additions:

```
nigraan/
├── docs/                     # the locked chain + DEMO_SCRIPT.md
├── nigraan-ai/               # research + training only; emits .onnx
│   ├── notebooks/  training/  weights/  tests/
├── nigraan-backend/
│   ├── app/
│   │   ├── auth/  cameras/  incidents/  models/  schemas/
│   │   ├── zones/            # [new] Phase 1
│   │   ├── pipeline/         # [new] Phase 2-3 — production inference
│   │   │   ├── gatekeeper/  tier1/  tier2/  zones/  weapon/
│   │   ├── triage/           # [new] Phase 2 — dedicated consumer process
│   │   ├── evidence/  notifications/  analytics/  assistant/  admin/
│   │   └── tasks/celery_app.py   # [new] Phase 1 — the worker's entrypoint
│   ├── alembic/versions/     # 001_initial, 002_realign_v21 [new]
│   ├── Dockerfile            # [new] Phase 1 — serves both api and worker
│   └── .dockerignore         # [new] Phase 1
├── nigraan-frontend/         # + modules/command, modules/admin, zone editor
├── nigraan-mobile/           # + Urdu/RTL
│
├── docker-compose.yml        # [new] Phase 1 — the whole stack
├── Makefile                  # [new] Phase 1 — the single entry point
└── .env.example              # [new] Phase 1 — every value already defaulted
```

**On the placement of `docker-compose.yml` and `Makefile`.** Earlier drafts of this
section put both inside `nigraan-backend/`. They are at the **repository root**
instead, for two reasons this plan already contains: Phase 1's own exit
criterion is `git clone && make demo`, which is a root-level command, and
Phase 2 task 2.6 adds MediaMTX — an RTSP simulator that is not a backend
concern and would have to be described from inside a backend-scoped compose
file. The two statements disagreed; the exit criterion won.

---

## 9. Testing and evidence standards

| Surface | Tooling | Bar |
|---|---|---|
| Backend | PyTest | 80 % on `incidents/`, `auth/`, `zones/`, `triage/` |
| Pipeline | PyTest | 80 % on decision logic (gatekeeper, zone rules, aggregator) |
| Frontend | Vitest + RTL | 70 % on operator module; 100 % on domain-type contracts |
| Mobile | Jest | State machine + offline queue reconciliation |
| Integration | PyTest + testcontainers | The five listed below |

**Ten tests that exist because of specific decisions in this chain** — write these deliberately:

1. Deactivate a user with an open Socket.IO connection; assert the socket **closes within 5 s** and the token is rejected — not that it expires 15 minutes later.
2. Change a user's role mid-session; assert their room membership changes without a reconnect.
3. Kill the Triage consumer mid-stream; restart; **no event lost, none duplicated**.
4. Replay a transition with a seen `client_action_id`; expect **200 and no second state change**.
5. Connect a guard socket; assert it **cannot** receive another guard's dispatch.
6. Ask the assistant something outside the template set; assert **`UNSUPPORTED`**, and assert no SQL string is ever constructed from model output.
7. Generate a shift briefing with the cloud engine unreachable; expect the local engine to produce one.
8. Dispatch a guard with the WAN interface down; assert the phone receives it over the LAN.
9. Run the active-learning export; assert **every exported clip is a blurred copy**, never an original.
10. Restore from a nightly backup; assert a restored incident can still **play its clip** (FR-M13-08a).

### 9.1 Hard rule on stub output

**No number produced by `HeuristicScreener` or `ScriptedClassifier` may appear in any evaluation table, report, figure or slide.** Evaluation numbers come only from trained models on held-out sets under the event-level matching rule. The stubs exist to keep the system runnable and testable, not to generate results. Any table containing a metric must name the model version and the test set that produced it.

---

## 10. Risks

| # | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R1 | **Schema realignment (Phase 1) is deferred "until later"** and later phases write against drifted shapes | M | **H** | It is Phase 1 and blocks everything. The cost of D1–D11 grows with every file that reads those fields |
| R2 | GPU capacity arrives later than scheduled | M | M | §3.1 — the entire system runs and demos without it. Only the four learned classes wait |
| R3 | Stub output leaks into a results table | M | **H** | §9.1 is a hard rule. Stub implementations log `IMPL=heuristic` at WARN on every boot |
| R4 | Demo fails live because it was only ever run on the builder's machine | M | **H** | §2.1 — clean-clone rehearsal by a non-builder is part of every phase's exit criterion |
| R5 | Measured CPU exceeds SRS §3.2.1's *estimates* (they are arithmetic, not measurements) | M | M | Phase 7.1 measures. Capacity claim is stated as 8–12 cameras and revised to whatever we measure — not defended |
| R6 | Tier-1 recall is inadequate even after training | M | H | Fallback is a small 3D CNN / TSM as Tier-1 (TECH_STACK §8.5). The Protocol makes this a swap, not a rewrite |
| R7 | Three people, uneven module load | M | M | M12 assistant is the designated release valve — it is the most self-contained deliverable |
| R8 | Zone editor UX proves fiddly (polygon drawing on video is harder than it looks) | M | M | Phase 3 budget assumes two iterations. Fallback: rectangle-only zones, which satisfy FR-M03-08 |
| R9 | Dataset licences block a planned corpus | L | M | Phase 5.1 pulled forward; licences recorded before training, not after |

### 10.1 The descope ladder

`IDEA.md` §19 promised a `WBS.md` carrying "schedule with declared buffer and
descope ladder". The schedule landed in `SCOPE_v2.md` §23 and §12 below, and the
buffer is Phase 7 — **but the descope ladder was never written anywhere**, which
left the most valuable third of that document missing.

It belongs here, and it belongs *now*. A descope ladder decided under time
pressure is not a plan, it is a panic: whoever is most tired argues for cutting
whatever they personally find hardest. Deciding the order in advance, while
nothing is on fire, is the entire point.

**Cut in this order. Never out of order, and never below the floor.**

| Rung | Cut | Costs us | Why it goes first |
|---|---|---|---|
| 1 | **M12 assistant** (6.1–6.3) | Nothing measured. It is a convenience surface | Already named the release valve in R7, and the most self-contained thing we own — removing it touches no other module |
| 2 | **Urdu / RTL** (6.5) | BO-7 | Real accessibility loss, but the system is fully operable in English and the strings can land after the deadline |
| 3 | **Analytics depth** (6.4) — heatmap and trends | Nothing measured | The counts are in the database; a panel can be shown a query. Only the visualisation goes |
| 4 | **Re-ID trail** (5.10) | FR-M04-02 | Genuinely impressive and genuinely optional. Nothing else depends on it |
| 5 | **Weapon fine-tune** (5.9b) — the CPU branch, 5.9a, is built | FR-M03-09/10 | BDR-007 already demoted it from an alert source to a priority nudge, so cutting it changes a priority, not a decision |
| 6 | **Tier-2 VideoMAE** (5.3) | **SC-1** | The last rung before the floor. We would ship Tier-1 screening plus zone rules, and report honestly that classification was descoped — *"here is the screener's operating curve; the four-class head was not trained in time"* |

**The floor — never cut, at any cost:**

- **Zone rules end-to-end (Phase 3).** This is the demo that works every time in
  front of a panel because no model is in the loop. It is also the whole of
  BDR-003. A Nigraan with no learned classes still detects intrusions.
- **The incident lifecycle and dispatch loop (Phase 1 + 4).** Detection with
  nowhere for the incident to go is not a product. SC-5, SC-6, SC-7.
- **One-command startup and `DEMO_SCRIPT.md`.** If it cannot be shown, none of
  the rest of this matters.
- **Evidence capture with the privacy blur (4.4, 4.6).** The ethics position is
  not a feature; cutting it changes what the project *is*.
- **Event-level evaluation of whatever models do ship (5.7).** Fewer models is a
  descope. Measuring the surviving ones loosely is a methodology failure, and
  the panel will read it as one. **SC-10's ablation survives every rung above** —
  it costs hours, not days, and it is the single most defensible thing in the
  results chapter.

**The rule:** descoping is a decision recorded in this table with a date and a
reason, not something discovered afterwards in a status meeting. If a rung is
taken, say so in the revision history and say so to the panel — a declared cut
reads as judgement, an undeclared one reads as failure.

---

## 11. Definition of Done — per phase

A phase is done when **all** of these hold:

- [ ] Every task in the phase table is merged to `main`
- [ ] `make demo` works from a clean clone
- [ ] The new `DEMO_SCRIPT.md` section has been run by someone who did not build it
- [ ] Test bar met for the touched surfaces (§9)
- [ ] CI green
- [ ] No new drift against the locked chain (`SRS_v2` v2.4 · `MODULES_v2` v2.3 · `WORKFLOW_v2` v2.4) — or the doc chain is updated *first* and the change recorded as a BDR
- [ ] Effort actuals recorded against the estimate, so later phases get calibrated

---

## 12. Effort summary

| Phase | Owner(s) | Hours | GPU? |
|---|---|---|---|
| 1 · Schema, startup **+ incident lifecycle** | S | 22–28 **+ 16–22** | ❌ |
| 2 · Real-time spine + pipeline seams | S, H, A | 42–52 | ❌ |
| **2.5 · Operator client rebuild** | **A** | **26–34** | ❌ |
| 3 · **Zone rules end-to-end** | H, A | 22–28 | ❌ |
| 4 · Evidence, dispatch, guard-app rewire | S, A | 30–36 | ❌ |
| 5 · Learned detection **+ `DATA_PLAN` / `EVAL_PLAN`** | H | 40–50 **+ 6–8** | ✅ *(the two documents are not)* |
| 6 · Assistant, analytics, hardening **+ `RUNBOOK` / `SECURITY`** | A, S | 30–38 **+ 4–6** | ❌ |
| 7 · Integration + buffer **+ `PILOT_PLAN`** | all | 20–26 **+ 4–6** | ❌ |
| **Total** | | **262–336** | |

Roughly 87–112 h per person. **Only Phase 5 requires GPU**, and it is ~17 % of the total — the remaining 84 % can proceed in any order the schedule allows.

Up from 206–262. The increase is **+16–22 h** of incident-lifecycle work pulled
into Phase 1 and **+26–34 h** for the operator client rebuild that no phase had
budgeted, less **2 h** as the guard app turns out to need rewiring rather than
rebuilding.

None of it is new scope. It is work the system always needed, which the plan had
either scheduled too late, costed against the wrong client, or — in the case of
the web client's absent data layer — never seen at all. The estimate rose because
the review replaced an assumption with a measurement, which is the only honest
direction for it to move.

**v3.3 adds a further 14–20 h**, all of it documentation the chain had already promised: `DATA_PLAN.md` and `EVAL_PLAN.md` (a High-priority milestone in `SCOPE_v2.md` §23 that this plan had never carried), `RUNBOOK.md`, `SECURITY.md` and `PILOT_PLAN.md`. Again not new scope — five deliverables named in `IDEA.md` §19 that no phase had ever costed.

---

## 13. Revision History

| Version | Date | Change | Reason |
|---|---|---|---|
| 1.0 | 2026-05-05 | 30% milestone plan against the v2.0 chain | Initial |
| **2.0** | **2026-08-05** | **Complete replacement.** 30% milestone recorded as done; current state re-verified on disk; §1.2 drift register (D1–D13) added; plan restructured around demo-always (§2.1) and a GPU boundary with a stub strategy (§3); zone rules promoted to the earliest genuine-detection phase; standing demo script (§6); interface contracts (§7); hard rule against stub output in results (§9.1) | v1.0 planned a finished milestone against a superseded document chain; the team needs a forward plan that stays demonstrable and does not block on training capacity |
| **2.1** | **2026-08-06** | **Drift register extended to D19** (routing/state columns, `COVERAGE_GAP`, evidence originals, expanded enums); **Phase 1 gains task 1.10**; **Phase 2 gains tasks 2.7–2.9** including LAN service discovery for the guard app; **effort revised 186–234 h → 206–262 h** | BDR-008 and BDR-009, plus the second pipeline review pass (evidence anchoring, retained originals, Re-ID subject selection, panic fan-out). LAN discovery is genuinely new work with soft estimates, flagged as such rather than absorbed silently |
| **2.2** | **2026-08-06** | **Drift register extended to D23** (session revocation, assistant locality, export privacy, evidence backup); verification list grown from 5 tests to 10 | Third review pass over auth, assistant, active learning, analytics and ops |
| **2.3** | **2026-08-16** | **Phase 1 tasks 1.5, 1.6 and 1.8 recorded as done** with a verification list; **§8 corrected** to place `docker-compose.yml` and `Makefile` at the repository root rather than inside `nigraan-backend/`; `Dockerfile`, `.dockerignore`, `celery_app.py` and `.env.example` added to §8; a defect in `001_initial` recorded as found and fixed | First execution of the plan. §8 and the Phase 1 exit criterion contradicted each other on where the compose file lives, and the exit criterion (`git clone && make demo`) is the one Phase 2 task 2.6 also depends on. The `001_initial` defect is recorded because it demonstrates the argument for D13 rather than merely asserting it |
| **2.4** | **2026-08-16** | **Task 1.2 recorded as done** — D10, D11, D16 closed; D10 clarified as one table plus a payload shape, not two tables, on the authority of the ERD, §7.4 and the frontend types; a **second defect recorded**, in which every `incidents` insert failed because SQLAlchemy persisted enum member names rather than the values the ERD specifies; a warning added for task 1.1 about autogenerate and `create_type` | Executing 1.2 required resolving D10's ambiguous wording against the ERD, and surfaced a bug that made the incidents feature non-functional. Both are recorded because neither is inferable from the code that fixes them |

| **2.5** | **2026-08-16** | **Task 1.1 split into `002_new_tables` and `003_realign_existing`**; **D24 added** — seven ERD entities and `incidents.person_id` have no model, which the register never caught because it was built by diffing models that exist; `evidence_records` pulled into Phase 1 because D17 adds columns to it; exit criterion strengthened to require a clean autogenerate | A single migration would have coupled risk-free `CREATE TABLE` work to data-destroying `ALTER` work, so one mistake rolls back both and neither can be reverted alone. D17 as written was unclosable: it named columns on a table that has never existed |

| **2.6** | **2026-08-16** | **Tasks 1.1, 1.3, 1.4 and 1.10 recorded as done** — migrations `002_new_tables` and `003_realign_existing` close D1-D11, D15-D19 and D24's Phase-1 part; model-schema parity verified by a clean autogenerate; D6's idempotency guard demonstrated by a rejected replay; `DismissBody.reason` changed from free text to the bounded enum FR-M07-06 requires | Executing the split confirmed it was the right shape: `003` alone carries every operation capable of losing data. Recording the D18 downgrade limitation matters because Postgres cannot drop an enum value, so that reversal is conditional on the data |

| **2.7** | **2026-08-16** | **Task 1.7 recorded as done** — idempotent seed with deterministic ids, wired into `make demo`; the seeded guard is `EN` rather than `UR` and Urdu is deferred until the guard app is localised; a **third defect recorded**, in which `passlib` 1.7.4 made every `hash_password` call raise against `bcrypt` 5.x, leaving login and user creation non-functional | The seed is what makes the standing demo show anything, so it has to survive being run twice. The passlib failure is the third bug of the same species — code never run against a real dependency — which is the pattern worth recording, not just the fix |

| **2.8** | **2026-08-16** | **Task 1.9 recorded as done and Phase 1 marked complete** — RS256 with the key as a Docker secret, `SECRET_KEY` removed rather than left unused, algorithm pinning tested against hand-forged confusion and `alg:none` tokens, rotation procedure documented; a **fourth defect recorded**, in which all five seeded accounts were unable to log in because `.local` is an RFC 6762 special-use name | D14 was the last open item in the phase. The seed-email defect is recorded because it is the fourth of the same species and was found the same way — by exercising the system rather than reading it |

| **3.0** | **2026-08-16** | **Codebase review.** Drift register extended with **D25-D32**, the first behavioural items it has ever carried; **tasks 1.11-1.17 added to Phase 1**, pulling the incident lifecycle forward from 4.1/4.2; **new Phase 2.5** budgets the client foundation no phase had costed; §1.1's "✅ Rich" / "✅ Functional" claims for frontend and mobile corrected; **task 1.3 recorded as having been marked complete in error**; task 1.4's reference changed from the frontend type files to the ERD; 4.9 rescoped from a mock swap to a rebuild; total **206-262 h → 242-308 h** | A line-by-line read of `incidents/` and a live end-to-end API exercise found eight behavioural defects. The register could not have caught them: it was built by diffing models, and behaviour has no model. Most were scheduled for Phase 4, but Phase 2's triage consumer drives this state machine, so building it first would mean writing it twice. The frontend gap was real — ~10,000 lines that have never spoken to the API, with three later tasks depending on their shape |

| **3.1** | **2026-08-16** | **Full client audit (§1.1a).** Both clients read end to end. The web client has **no data layer beyond auth** — one RTK Query hook in the whole application, and 3,205 lines of operator UI importing fixtures directly against a parallel `Alert` vocabulary of 10 fields where the ERD has 24, covering 3 of 8 statuses. Phase 2.5 rescoped from de-mocking to rebuild, **18–24 h → 26–34 h**. The guard app was found **healthier than assumed** — ERD-typed, offline queue and idempotency already correct, already calling the single-transitions route the backend lacks — so 4.9 dropped from rebuild to rewire. Total **242–308 → 248–316 h** | The plan had the two clients' difficulty backwards, and would have under-resourced the one that needed the work while over-resourcing the one that did not. The web client's missing fields are not cosmetic: `source`, `auto_verified` and `is_stale` each carry a MUST requirement about what the operator must be shown |

| **3.2** | **2026-08-16** | **Phase 1 complete.** Tasks 1.11-1.17 done: one idempotent transitions endpoint replacing seven, the state machine corrected against the spec diagram, recall and a 24-hour reopen window, an audit row on every outcome including refusals, per-IP rate limiting ahead of account lockout with a console recovery path, and migration `004` making `actor_id` a real foreign key. **D25-D32 closed.** 470 tests, none skipped | Nine defects surfaced, all of one species — code never executed against a real dependency, database or request. Two were latent breaks rather than cosmetic: the enum placeholder for `actor_id` would have violated the new constraint the first time the Phase 2 triage consumer created an incident, and account lockout was itself the denial of service it was meant to prevent |

| **3.3** | **2026-09-05** | **Document-chain audit — the last pass over `docs/` and `archive/` before Phase 2.** Duplicate FR ids eliminated (`FR-M07-11/12`, `FR-M12-09/10/11` renumbered); `FR-M13-12` resolved, which meant *"manual restart"* in the SRS and *"CI pipeline"* in MODULES; `FR-M06-12a` merged into `FR-M06-09b` as the same requirement under two ids; SRS gained `FR-M07-16/17`, which its own revision history claimed it already had. **Both documents now define an identical 183-requirement set with zero duplicates and zero dangling references.** The `ADR/` contradiction resolved — `IDEA.md` mandated a directory, `SCOPE_v2.md` §24 said the records stay in the SRS; the SRS appendices won and IDEA was corrected. Both lineage tables rewritten to agree, and the four H1 titles carrying a version that disagreed with their own version line six lines below had it removed, so the version is now stated exactly once per document. Supersession banners added to all five `archive/*.md`. **Five deliverables named in `IDEA.md` §19 were scheduled nowhere:** `DATA_PLAN.md` and `EVAL_PLAN.md` — a **High**-priority milestone in `SCOPE_v2.md` §23 — now Phase **5.0a/5.0b** and blocking; `RUNBOOK.md`/`SECURITY.md` now **6.9/6.10**; `PILOT_PLAN.md` now **7.5**. `DEMO_SCRIPT.md` was a Phase 1 deliverable and a §11 Definition-of-Done item that had never been written while Phase 1 was declared complete — **written**, sections 0 and 1, every step run first. Writing it found **D34**: the web client's API base path omitted `/api/v1`, so no browser request could ever have reached the backend, hidden because `VITE_USE_MOCKS` defaults to true. **§10.1 descope ladder added** — the one part of the promised `WBS.md` that existed nowhere. Effort 248–316 h → **262–336 h** | Final document review before Phase 2. Nothing here is new scope: every item is either a contradiction between two documents that both claimed authority, or a deliverable the chain had promised and no phase had costed |

| **3.4** | **2026-09-05** | **Phase 2 opens; task 2.1 done — D12 closed.** Authenticated Socket.IO with role-derived rooms, `guard:{user_id}` isolation and the FR-M01-14 five-minute re-authorisation sweep. **Three drift items had no phase table row**, contradicting §1.3's claim that every open item had a home: **D20** appeared nowhere at all and is now **2.10**; **D21** was assumed covered by 6.3, which answers a different question, and is now **6.11**; **D22** depended on an active-learning export that §9 asserted a property of and no phase built, now **5.11**. **§7's real-time seam contradicted `MODULES_v2.md`** — it listed `incident:detected` / `incident:updated` / `connectivity:status`, which are the *stale web client's* names; corrected to the six events M06 and M07 actually specify. Task **2.0** moved from mid-table to immediately before 2.4, where it belongs — at the top of the phase it would re-add ~190 MB to every rebuild during 2.1–2.3, which import none of it | The same failure as the five `IDEA.md` §19 deliverables, found the same way: by grepping the task tables rather than re-reading the sentence that claimed coverage. And a seam that names the wrong events is worse than one that names none, because both sides implement it confidently |

| **3.5** | **2026-09-06** | **Tasks 2.2 and 2.3 done — the detection spine is live.** The `detection` Redis Stream, a `triage` consumer group, and the Triage Agent as its own compose service. **Exactly-once is enforced by the primary key**: the incident id is `uuid5(namespace, stream_message_id)`, so a redelivered entry is refused by Postgres rather than by a bookkeeping table that could drift out of step with it. Priority extracted to `app/incidents/priority.py` as pure functions and tested at its boundaries — the weapon bump saturates and never fires alone (BDR-007), `UNCLASSIFIED` is MEDIUM regardless of confidence (FR-M03-17), and **LOW returns an empty room tuple**, which is FR-M06-02a's "silent log, no surface" rather than an oversight. **2.8's routing half landed with it** (priority decides the rooms; CRITICAL is created `VERIFIED`); the auto-dispatch half stays blocked on D33. `DEMO_SCRIPT.md` gains **sections 2 and 3**, and the Phase 2 exit criterion — kill the consumer, publish, restart, lose nothing — was **run and observed** before being written down. The stack is now **six** services; the README's own count was already wrong in one place and right in another, and both now say six | The durability claim is the one a panel will probe, and it is invisible when it works. The exactly-once claim is the one that fails silently in production — an operator seeing the same alert twice after every restart — so both got mutation checks rather than assertions that pass whether or not the mechanism exists |

| **3.6** | **2026-09-06** | **Tasks 2.0, 2.4 and 2.5 done — the GPU seam exists.** Two `runtime_checkable` Protocols with `HeuristicScreener` and `ScriptedClassifier` behind them, `app/pipeline/factory.py` as the only module naming a concrete implementation, and `MotionStackBuilder` producing the 3-channel composite BDR-002 specifies. Phase 5 is now a config value plus a file drop. **`ModelCrimeClass` is four members and the tests enforce it** — `Intrusion` excluded per BDR-003, `UNCLASSIFIED` excluded because it is what M06 records when Tier-2 did not answer, not something a model says. Restoring the `pipeline` extra (2.0) exposed a **real dependency defect**: `opencv-python-headless==4.9.*` aborts under NumPy 2 with `numpy.core.multiarray failed to import`, because wheels before 4.10 carry the NumPy 1.x C ABI. Relaxed to `>= 4.10` — `TECH_STACK_REVIEW` §8.1 says "OpenCV 4.x" and pins no minor, so the `4.9` pin had silently narrowed the contract — and NumPy is now declared explicitly, since three packages in that extra share its ABI. Image 513 MB → 941 MB. **One deliberate deviation from §3.1:** the heuristic takes `person_count` as an *optional keyword* outside the Protocol, because the Protocol is `score(motion_stack)` and the trained EfficientNet-B0 consumes the stack alone; a required parameter the real implementation ignores would corrupt the seam it exists to protect | Left alone, the opencv pin would have surfaced in Phase 5 with a GPU booked and a deadline. The seam is the whole reason Phases 2–4 and 6 can proceed without training capacity, so the thing worth testing is not that the stubs work but that **swapping them changes no call site** |

| **3.7** | **2026-09-06** | **Tasks 2.9 and 2.10 done — D20 closed.** Both escalation timers on a **separate `beat` container**, idempotent through the append-only event log rather than a new column, with the 90-second clock keyed on `updated_at` so FR-M06-04a's "the same rule applies after a guard declines" actually holds. `find_nearest_on_duty_guard()` is a deliberate stub: D33 means there is no duty state, so it returns `None` and routes to **FR-M06-04b**, which already covers "nobody could be assigned" — rather than guessing a guard, which would dispatch a real person on an ordering that means nothing while *looking* like it works. Session revocation replaces "revoked in fifteen minutes, live feed open indefinitely" with a revocation epoch, deleted refresh tokens, and sockets closed over pub/sub inside the five-second budget. **Two defects found by running rather than reading:** all 17 escalation tests passed while the deployed worker logged `Received unregistered task` — `up -d` had not recreated it, and unit tests calling the sweeps directly could never have seen it; and the first revocation epoch used `int(time.time())`, so **any token minted in the same second as a revocation survived its full fifteen minutes**, which for a lockout triggered by an attacker may be the attacker's own session. A third gap — the handshake honouring revocation, not just the HTTP path — was caught by a failing test. `tests/conftest.py` now resets the per-IP auth budget per test, since the suite is a denser client than the control room the 30/min limit was sized for | The escalation timers are the half of the lifecycle no human triggers, so nothing else would have noticed them not running. And "we revoked their access" has to be a verifiable claim rather than an assurance — which is why FR-M01-15 names the four fields and why the audit records the connection count |

| **3.8** | **2026-09-06** | **Task 2.6 done — the RTSP simulator.** MediaMTX serving seven camera paths on demand, each generating a scene through ffmpeg, with the seeded cameras repointed at it so a seeded camera is one something can actually read. `cam-08` is deliberately unserved, so its `OFFLINE` status is a fact rather than an unfalsifiable flag. A real clip in `rtsp/fixtures/` takes precedence with no config change — the route to demoing against pilot footage (R7) — and nothing is committed, because the clips are somebody's CCTV. **The fixture set was silently useless at first**: `drawbox` accepts a moving-`x` expression, draws the box, and evaluates the expression once at initialisation, so every stream was a still frame with a rectangle in it. Scored through the real `MotionStackBuilder`, busy cameras read 1.10 against 1.09 for quiet ones; with `overlay` they read 3.69 against 1.09. **The service count is no longer written in the README or `DEMO_SCRIPT.md`** — it went five → six → eight inside one phase and the two documents disagreed each time | "Seven healthy RTSP streams" was true of the broken version. The only check that distinguished them was scoring the streams with the code that has to consume them — which is the same lesson as Phase 1's nine defects, arriving in a new place |

| **3.9** | **2026-09-06** | **Task 2.7a done — Phase 2 complete.** `/.well-known/nigraan.json` lets a guard's phone confirm it has found a Nigraan **edge** server and learn where the API and socket live, unauthenticated because it is read before login and therefore restricted to an eight-field allow-list a test enforces exactly. The mDNS advertiser ships **off**: a container on Docker's bridge network can join the multicast group — measured — but only reaches the bridge, so it would advertise `172.18.0.x`, and a record pointing somewhere unreachable is worse than none because the client stops looking. It refuses loopback, warns on Docker's `172.16/12`, and requires an explicit `LAN_HOST`. **Task 2.7 was split**: the client half — a foreground Socket.IO connection surviving Android Doze and iOS background suspension — **moves to 4.9**, where the guard app is rewired and it can be run on a real handset | Half of 2.7 had a testable failure mode and half did not. Shipping unverifiable mobile code next to a guard app already scheduled for a rewire would have meant a central claim — *it stays connected* — asserted rather than shown, which is the one habit this project has been trying to break. The configured-host path BDR-009 permits is complete without it |

| **3.10** | **2026-09-06** | **Phase 2.5 complete — the operator dashboard reads the API.** The mock layer is deleted rather than disabled; types are **generated** from the live OpenAPI document instead of hand-mirrored (the old file said "Do NOT diverge" and carried a `person_id` the API has never returned); login follows the real contract of tokens-then-`/auth/me`; the socket invalidates the RTK Query cache rather than feeding a parallel queue; and the six previously-unmodelled fields — `source`, `weapon_signal`, `is_stale`, `auto_verified`, `contributing_sources`, `unassignable` — finally have a surface. **Three client-side implementations of FR-M06-02 were found and deleted**, one of which invented CRITICAL at 0.95 confidence, which the server never does. Three fabrications removed: a synthesised incident timeline, six services at "99.98 % uptime" that nothing measured, and a four-camera Re-ID trail for a person and a capability that do not exist. **Two defects found by building against the real thing:** a Recall button offered where the state machine has no edge (it would have 409'd on every auto-verified incident, which today is all of them), and **`401`/`403` inverted** — FastAPI answers a *missing* credential with 403, so a signed-out operator would have been sent to a permission-denied screen. New drift item **D35**: `CameraOut` exposes no safe way to address a camera's video stream | The client had been built against a fixture that was easier to satisfy than the contract, and every disagreement between them was invisible because both sides type-checked. Generating the types removes the class of bug rather than the instances |

| **3.11** | **2026-09-06** | **End-to-end verification before Phase 3.** Two probes walked the whole system as a client — 45 REST checks and 24 spine checks — and found what 636 tests and several readings had not: **`incident:status_changed` was never emitted.** The emitter had the method and nothing called it, so transitions committed correctly and no client was ever told; one operator verifying an incident left every other screen stale. It survived the suite because every test drove one client and checked its own response, and survived reading because the absence of a call is not something the eye catches. Fixed, and guarded by a **mutation-checked** regression test. Two further defects of my own: **`contributing_sources` was rendered nowhere** despite task 2.5.5 naming six fields and the plan recording six as done — found by grepping the production bundle for each field rather than trusting the record — and a frontend test that asserted a data distribution rather than a property, which passed on a fresh seed and failed once the probes created incidents in bulk. Also confirmed by accident: after a host restart with Docker stopped, **all eight services recovered unattended**, and `alembic check` reports no model drift | The one bug worth the whole exercise was cross-client: two processes, one holding a socket while the other made a request. No single-client test can see it, and no amount of reading the emitter reveals that nobody calls it. A clean-slate `make nuke && make demo` is still owed — every result here is against volumes that have accumulated for days |
| **3.12** | **2026-09-07** | **M03 is a running service — tasks 3.4, 3.5, 3.8 done, plus two the plan did not have.** **Task 3.4 said "Bouncer 3, completing the gatekeeper"; there was no gatekeeper** — Bouncers 1 and 2 lived only in `nigraan-ai`, the package that by its own README runs nothing in production, while `MODULES_v2.md` marked them `[implemented]`. All three ported, Bouncer 2 on ONNX Runtime rather than ultralytics. **And M02 had no task in any phase**: 3.5 orchestrates "M02 frames", 4.4 buffers them, and `cv2.VideoCapture` appeared in zero production modules — ten requirements, seven MUST, scheduled nowhere. New task **3.4a** builds the reader, and with it **FR-M02-05**, which was unimplemented behind a column named `rtsp_url_encrypted` that held `enc::rtsp://…` with `Fernet` only in a comment. New task **3.9** adds `zones.camera_id` — a polygon is stored in normalised *frame* coordinates and had no camera to be normalised against; the only link ran the other way and allowed one zone per camera, so an operator could draw the gate or the flower bed but not both — and `/cameras/{id}/snapshot`, a JPEG the pipeline publishes rather than a stream the API opens. **Four defects found by running:** a camera accepting TCP and sending no video was reopened **97 times in 1.4 s** because backoff covered only *refused* connections; a stream that dropped and reopened counted **zero reconnects**, which is the commonest estate fault and the number an operator would search on; **every healthy camera read DEGRADED** because `nominal_fps` was a global 25 against 10 fps streams, now taken from the stream's own `CAP_PROP_FPS`; and `fps` returned `0.0` for both "slow" and "not measured yet", so every camera flapped after every reconnect. **The restart trap struck a third time**: `keys-init` was the one backend service with no source mount and ran a module that existed only on disk. `test_compose_parity.py` now fails on either half of that. New drift items **D36** (two FKs between cameras and zones in opposite directions — a real cycle needing `use_alter` and a two-phase seed) and **D37** (the reader measures HEALTHY/DEGRADED/OFFLINE and nothing acts on it; "camera loss is a security event" is unimplemented until 4.4a). **801 pass** in-container, ruff clean; the live funnel reads 20 196 → 6 735 → 1 111 → 0 | The two scoping gaps are the same species and were found the same way — by grepping the task tables instead of trusting a sentence that claimed coverage. The four runtime defects share a shape too: each one is a *number that was wrong while everything still worked*, so no test asserting success could see them and no amount of reading the code would either. Only watching eight real cameras for ten minutes did |
| **3.13** | **2026-09-08** | **Task 3.6 done — Phase 3 complete.** The operator zone editor: draw a polygon on a live camera still, set hours, priority and guard-zone flag, save, and a running pipeline picks it up in **10 ms** against a five-second budget. Coordinates are normalised because the SVG overlay is `viewBox="0 0 1 1"`, so a click *is* a normalised coordinate — no pixel arithmetic and no dependence on rendered size, which matters because FR-M02-03 permits a sub-stream at a different resolution. The schedule editor spells out the two things this schema gets wrong: `days` is `0 = Sunday`, and it names the day a window *starts*, so `22:00–06:00` on Monday is written out as "Mon 22:00 until Tue 06:00". **`GatekeeperFunnel.tsx` was a fabrication on a live surface** — six literal stages with invented percentages behind a green **PASS** badge and a "99.89 % reduction" derived from those constants, plus an "Eval set: UCF-Crime + CRxK" claim for a model that does not exist. It also contradicted the requirements it cited, calling Tier-1 "per-frame crime probs" where FR-M03-04 says Tier-1 is binary and shall not assign a class. Now driven by 3.8's endpoint; the production bundle was grepped to confirm each fabricated string is gone and each real one present. **The editor's validators were cross-checked against the live API rather than reasoned about** — 18 cases through the real endpoint, **17 agreed and one did not**: `08:00–08:00` was accepted and `Window.covers` matches **zero minutes of the week**, measured, so the zone read as armed and raised nothing (risk M03-R6, and the wrap check cannot catch it because `end < start` is false when equal). **Fixing it produced a worse bug**: the check first went on `ZoneSchedule`, which `ZoneOut` inherits, and Pydantic validates on the way *out* — one legacy row made `GET /zones?include_inactive=true` return **500 for the whole list**. Now input-only. Also: the suite left ten camera-less `probe-*` zones behind per run (24 had accumulated), burying the pipeline's "zones have no camera" warning in its own noise; and my own snapshot query leaked an object URL on every refetch, now a data URL with no lifetime to manage. New drift item **D38**. **825 backend · 44 frontend pass**, ruff and eslint clean, `tsc -b` and `vite build` clean | The cross-check is the lesson: a client-side mirror of server validation that permits *more* than the server hands the operator a 422 they cannot interpret, and no amount of reading either file reveals the disagreement — 18 requests did, in nine seconds. And the fix for it demonstrates the rule it violated: **validate what arrives, serialise what is already there.** A read path that fails on data the database already holds turns one bad row into a dead endpoint |
| **3.14** | **2026-09-09** | **Phase 3 verified by running, before Phase 4.** Three probes drove the real stack with a scripted person detector standing in for the absent weights; everything else was production. **The exit criterion is now observed rather than asserted** — an `Intrusion` on an operator's socket **0.36 s** after the detection, with `source = ZONE_RULE`, `confidence = 0.0` and the zone's own priority. 16 checks on the happy path, 21 on the negative cases. The single most valuable result: **the chaos gate dropped 17 of 21 frames and the Intrusion fired anyway** — BDR-003's load-bearing exception confirmed in production rather than in a unit test with a fake on either side. **Five defects, none findable by reading.** Bouncer 1 was passing **0 of 171** frames once warm, and every earlier funnel reading had been warm-up; the port had silently dropped MOG2's `MORPH_OPEN`/`MORPH_DILATE`, falsifying its own docstring's claim that it could not disagree with the research script; the fixture could not clear the 2 % floor for two independent reasons — a subject at 0.72 % of frame, and a path that retraced itself every 8.75 s while MOG2 holds 500 frames and absorbs periodic subjects as background; a 10 fps stream read **429 fps** from a decoder flush; and the restart trap struck a fourth time, with `pathlib.write_text` rewriting `publish.sh` as CRLF so Linux reported its shebang as `no such file or directory` — invisible to git, which normalises `*.sh` on commit, so a fresh clone would have worked and only the bind-mounted working tree was broken. **Task 2.6 had validated that fixture with `MotionStackBuilder`** — Tier-1's input, not the gate that decides — which is the `drawbox` mistake in a new place. Measured and reported unflattering: detection to row is **0.067–0.24 s** with headroom and **1.4–2.6 s** with the eight-camera rig up, because the *simulator* costs **2.69 cores against the pipeline's 2.54** and saturates the host. New drift items **D39** (FR-M13-05 has no task anywhere), **D40** (SC-2's budget looks tight), **D41** (pre-encode the fixtures), **D42** (the suite shares mutable state with live workers). **826 backend · 44 frontend pass** | Every one of the five came from watching numbers that were *wrong while everything still worked* — a funnel that narrowed plausibly, a frame rate that classified correctly, a fixture that separated busy from quiet under the wrong measurement. None of them fails a test, throws, or logs an error. `_probe_latency.py` is left **failing** on this host instead of retuned until it passes, because the number is the finding |
| **3.15** | **2026-09-10** | **Bouncer 2 has weights — the last Phase 3 blocker that was ours to remove.** No fine-tuning: YOLOv8n is COCO-pretrained and class 0 is `person`, which is all this stage asks (plan §3). Exported from **Ultralytics' own release** inside a throwaway container (`make weights`, `scripts/export_person_weights.sh`) so torch never touches the host and only the 12 MB graph remains; both checksums and the graph's shape are recorded in `models/README.md`. The deployed pipeline reports `IMPL=onnx`. **Exporting it exposed a defect the stub could never have shown.** The graph carries **no NMS** — `export(format="onnx")` adds none and neither does `nigraan-ai`'s `export_onnx` — so one subject arrives as a cluster: **37 detections for a photo of four people**, the top four differing in the third decimal. Nothing would have crashed, because the zone rule's `SET NX EX` claim still makes one incident per occurrence, but every consumer would have been wrong about how many people it saw and both the weapon sub-detector and Re-ID run per person. Suppression added, decode extracted to a free function so it is testable without weights (`.onnx` is git-ignored, so a test needing a session would fail on a fresh clone), and the channels-vs-anchors axis test made explicit with a guard instead of a silent heuristic. **Six mutations checked, all caught** — including two the first version of those tests missed: nothing verified that the decode *applies* suppression, and the overlap test passed its own threshold so the default constant was never exercised. **And it made the cost measurable for the first time.** The pipeline went from 2.54 to **4.25 cores for 8 cameras** — 0.53 per camera against SC-2's implied 0.33 for everything including the two-tier models. `PERSON_INTRA_OP_THREADS = 1` is now a measured choice rather than an argued one: one thread is **5-8x more CPU-efficient** than ONNX Runtime's default of one thread per core, and 4 or 8 are worse than 2 in *both* latency and efficiency. New drift items **D43** (SC-2's gap, with three named options and none chosen) and **D44** (the detector calls the simulator's rectangle a person 0.2 % of the time, so the demo can raise a spurious Intrusion until real footage exists). **838 backend · 44 frontend pass**, ruff and eslint clean. | The stub had been honest about what it could not do — `NoPersonDetector` said so at WARN on every start — but it could not be wrong in the way a real model is wrong. The missing NMS was invisible to every test that used a scripted detector, and only appeared when a photograph of four people came back as 37. The CPU figure is the same shape: not a bug, but a number nobody could have quoted before today, and it does not flatter SC-2 |
| **3.16** | **2026-09-11** | **Phase 4 opens; task 4.4a done — D37 closed.** Camera loss is now a security event rather than a Redis key with a 35-second TTL: `cameras.status` persisted from the reader's own measurement, `coverage_gaps` opened and closed, a `CAMERA_OFFLINE` incident published onto the same detection stream everything else uses, and `GET /coverage/gaps` answering FR-M02-04b. Verified by **taking the RTSP server away**: 8 cameras to OFFLINE, 8 open gaps, 7 incidents (the eighth was already offline, so no edge), then restored — 7 back to HEALTHY, 7 gaps closed, one still open for the camera nothing serves. **Auditing the phase table against the code first found two rows that were already wrong**: 4.3's escalation timer was built in Phase 2 as tasks 2.9/2.10 and has 17 tests, and 4.6 is mostly done — what remains of it is the *equal interaction cost* claim itself, which nothing has measured. **And the SRS was being ignored in the quietest possible way.** FR-M02-04a specifies a camera loss at MEDIUM, or HIGH when the camera covers a currently-active zone. `base_priority` implemented neither, so a camera going dark fell through to the confidence ladder — and `confidence = 0.0`, correct because no model ran, put it at **LOW, which routes to no rooms at all**. An incident nobody is told about is not a security event. Measured after the fix: HIGH for the five cameras covering armed zones, MEDIUM for the two without. **Two defects found by running, both in the code meant to prevent exactly them.** A restart raised a camera-loss alert for *every* camera, because a reader reports OFFLINE before its first connection and starting is not the same as lost — 7 of 9 stored gaps were under 30 seconds, all restarts (**D45**). And reacting only to *transitions* meant a camera already down at startup never got a gap at all, so FR-M02-04b could not answer "were we blind here?" for precisely the camera that was: gaps are now a **level** and the incident an **edge**. **The restart trap, a fifth time** — the first verification showed LOW because `triage` had not been restarted with the new priority code, only `pipeline` had. **856 pass, 5 skipped**, ruff clean. | The phase-table audit is the habit that keeps paying: two of ten rows were wrong before a line was written. And the priority defect is the shape this project keeps producing — a *zero* that is a fact rather than a weak prediction, routed by a ladder built for predictions. The zone rule hit it, the panic button hit it, and camera loss hit it again |
| **3.17** | **2026-09-12** | **Task 4.4 done — evidence capture end to end.** A per-camera ring of JPEGs at the stream's own 640×360, extraction hosted **inside the pipeline process** because that is where the frames are, and a stream seam so M06 never has to know that. **Redis as the buffer was the obvious alternative and the compose file disqualifies it**: 8 cameras × 5 fps × 11 KB is 440 KB/s of AOF writes — ~38 GB a day of disk churn to hold four megabytes — into a 192 MB `noeviction` instance the `detection` stream shares, where a full-memory write failure drops alerts. **Three findings, all from measuring rather than reading.** `cv2.VideoWriter` **cannot encode H.264 in this image at all** (**D48**) — opencv-headless ships FFmpeg without libx264, every H.264 fourcc fails to open, and the one that succeeds, `mp4v`, uploads cleanly and renders as a black box in every browser; the first person to find out would have been an operator opening evidence. **FR-M02-02a's 30 s floor does not satisfy FR-M05-01's own window** (**D46**): the cut runs 20 s after an incident that lags onset by 5–7 s and reaches 20 s before it, so 45–47 s of history is needed and a conforming buffer returns clips that begin after the event did. And **`DetectionEvent.bbox` was named by FR-M03-07, typed in pixels, and set by no producer anywhere** (**D47**) — FR-M05-02's overlay would have drawn nothing on three stills. **A privacy decision made structurally rather than remembered**: there is no blur until 4.5 and `EvidenceRecord.is_blurred` *defaults to True*, so everything 4.4 writes goes under the restricted prefix with the flag written `False`, and the invariant — an unblurred record has no presignable object on it — is asserted in the suite and by the probe. **Measured live**: buffers hold **74.9 s and 9.6–14.8 MB across 8 cameras against a 1200 MB ceiling**, so duration binds and bytes do not, by a factor of ~100; extraction completes in **3.0 s** against FR-M05-06's 10 s; a 30-minutes-ago onset produces a row marked partial with no clip rather than a clip of the wrong moment. **And two ceilings were wrong, one of them mine.** The start-up line this task added reports the buffer ceiling — and at 8 cameras it printed **1200 MB against the pipeline container's `mem_limit: 1g`**, before the ~690 MB OpenCV, ONNX Runtime and eight readers already hold. FR-M02-02's 150 MB is *per camera*; NFR-PER-8 separately requires the **total** to be bounded, and a per-camera cap reachable only by being OOM-killed first is not a bound. The effective budget is now `min(150 MB, total / cameras)` with a 128 MB estate total — **16 MB each**, still 8x what eight cameras actually use — and it is re-divided when a camera is activated, so a ninth camera splits the same total rather than raising it. **And the configured 5 fps is not achieved** — readers decode at 10.1 fps, the buffer fills at **2.4–3.9 fps**, because `_process` runs the gatekeeper before taking the next frame and that costs more than 200 ms (**D43** again, from a new angle). Nothing is violated and `resample` keeps the clip's timing true, but the sampling gate is presently inert and the setting is aspirational. **FR-M05-06's 10 s budget is exceeded on this fixture — 16–18 s — and the fixture is most of the reason.** Broken down on the same host: x264 over 200 **identical** frames is 4.2 s and 34 KB; over 200 frames of the simulator's per-pixel noise it is **14.0 s and 13.3 MB**. Noise is the worst possible input to a codec — nothing to predict, every macroblock new — and real CCTV is nearly static, so the true number is much closer to the first. **Recorded, not tuned**: dropping to `ultrafast` to make a fixture-derived number go green is exactly what D44 warns against, and **O-1**'s real footage is what makes the measurement mean anything. The budget warning fired correctly, which is the part that had to work. **The measurement did find one cost that was ours, though**: a 40 s window holding 45 buffered frames produced **200 decodes**, because `resample` repeats a frame across every slot it covers and the encoder was handed a materialised list. Two faults, neither the fixture's — four times the decode work, and **138 MB** of decoded frames held at once in a container with 1 GiB and 730 MB already spoken for. Repeats from `resample` are always *consecutive*, so a one-entry cache and a streaming encoder fix both — measured in an isolated process, peak RSS for one 40 s clip falls from **+174 MB to +45 MB**, and at `MAX_CONCURRENT_EXTRACTIONS = 2` the old shape would have put 348 MB on top of a 730 MB baseline in a 1 GiB container, which is an OOM kill rather than a slow clip. **And chasing that number found a real defect**: the clip was coming out at **187 frames of a 201-slot grid — 37 s of a 40 s window, missing its opening**. `resample` renders a slot by holding the most recent frame at or before it, and extraction handed it only frames *inside* the window, so the leading slots had nothing to hold and were dropped. The lost seconds are the pre-roll, which is the entire reason the buffer exists. `covers()` was right throughout and `is_partial` therefore said the clip was complete — coverage was correct, the slice of it was not. `window(..., lead=True)` now includes the frame that was on screen when the window opened, and a clip that still comes out materially short is marked partial on its own evidence rather than on the buffer's extent. **Task 4.4b added: FR-M05-04b's retention sweep was in no phase table** — 4.4 now writes `original_expires_at` on every row and nothing reads it. A **flaky test** fixed on the way: `uptime` is a `time.monotonic()` difference and Windows resolves that at **15.625 ms** via `GetTickCount64()`, so the assertion failed four runs in six locally and never once in Linux CI. **88 evidence tests, 49 mutations applied.** One was missed and the miss was the instructive part: the sparse-buffer test passed whether or not extraction asked for the lead frame, because the fixture happened to land a frame exactly on the window's start. It proved nothing until the timing was offset — a test that is green for a reason unrelated to the thing it names. | The encoder finding is this project's recurring shape at its purest — everything worked, the file was the right size, and the artefact was useless. It could only be caught by decoding the bytes back and reading the codec name, which is now what the test does. And the two scheduling gaps, D46 and 4.4b, came from the same habit as the last three: reading the requirement list against the task tables instead of trusting a sentence that claimed coverage |
| **3.18** | **2026-09-13** | **Task 4.5 done — evidence is blurred before anyone can see it.** **MediaPipe, which the plan named, cannot be installed here**: `pip install mediapipe` resolves `opencv-contrib-python 5.0` — a different *major* version of the OpenCV the pipeline decodes, tracks and muxes with, in the **non-headless** build that needs an X stack the image does not have — plus matplotlib and an audio library. Two `cv2` distributions in one environment is broken by the OpenCV project's own account. `cv2.FaceDetectorYN` (YuNet) ships inside the OpenCV already installed, weighs **233 KB**, and was checked before the swap was made: 0.92 confidence on a 30x39 px face. **The design was chosen from measurements, not preferences.** Detection costs **47.9 ms per 640x360 frame on four dedicated cores against 13.9 ms at 320x180** — 9.6 s versus 2.8 s for a 201-frame clip, where FR-M05-06's entire budget is 10 s and nothing has been encoded yet; so detection runs downscaled and the boxes are scaled back. **The privacy guarantee is structural rather than remembered.** The obvious fallback for a missing model is a stub that finds no faces — and a stub that finds no faces blurs nothing while the extractor writes the result to the *operator-facing* prefix and sets `is_blurred = True`. A missing file would become a privacy breach, so `build_face_blurrer()` returns **`None`**, and `is_blurred` is derived from **what was written**, never from whether a blurrer was passed in. Both are asserted, and both mutations were caught. **Auditing M05 against the task tables first found three MUSTs scheduled nowhere** — FR-M05-04 (the blurred copy exposed only via a 1-hour presigned URL: `presign` exists, the row exists, and **nothing anywhere serves either**, so an operator has no route to a clip at all), FR-M05-07 (degrade to keyframes-only over budget) and FR-M05-08 (the 90-day lifecycle) — now tasks **4.5a/4.5b/4.5c**. **Two test defects found by mutation, both green for the wrong reason.** The sparse-buffer test passed whether or not extraction asked for the lead frame, because the fixture landed a frame exactly on the window's start. And `FaceBlurrer.detect`'s coordinate scaling — the arithmetic that, wrong, blurs the sky while the detector works perfectly — was covered only by tests that **skip without weights**, which is every run outside Docker; they now find the model in the repo as well as at the container path. **Two flaky tests fixed on the way, both measuring the host rather than the code.** `test_a_failing_frame_does_not_end_the_camera` slept a fixed 0.1 s and asserted the loop had iterated twice — a *rate*, not the property; it failed in a full-suite run and passed in isolation on the same machine. And FR-M03-08's 1 ms zone-rule budget read **1.154 ms** with the estate running and **1.727 ms** on the *first* run of an idle box, passing on the second and third — it measured cold, paying for Shapely building its prepared geometries, while claiming to report steady-state cost. Warm-up plus best-of-three, **threshold untouched**: retuning a budget to make a contended measurement go green is what D44 warns against. Both are the same species as the ten funnel errors and now stand as **D41's fifth and sixth symptoms** — on a box measured at ~7.8 of 8 cores with the pipeline alone at 440-483 %, any test that times something is timing the scheduler. **Measured live**: blur loads and reports its settings at start-up; a 40 s clip produces a public copy with **no face surviving in the published artefact** — the probe now re-runs the detector over the stored clip rather than comparing bytes, which would fail on working code whenever there is nothing to blur. **And the budget is now badly overrun: 33.1 s against 10 s**, up from 12.4 s, because the clip is encoded **twice** and detection on the saturated host costs **47.4 ms/frame, 3.4x the dedicated-core figure**. Most of it is still the fixture's per-pixel noise (two x264 passes over it), which is what **O-1** settles — but it is what makes **4.5b** real work rather than paperwork. **Tasks 4.5a and 4.5b landed with it.** 4.5a is the one that changes what an operator can actually do — before it, storage existed and **no endpoint served any of it**. And a fourth scheduling gap turned up there, this one **mine**: rewriting the 4.5 row to name FR-M05-03 alone dropped **FR-M05-05, the audited unmask**, out of every table in the plan. Caught by grepping for it rather than by remembering. **Three more tests green for the wrong reason, all found by mutation.** The unmask reason validator could be deleted with the suite still passing, because every case tried — `""`, `"x"`, three spaces — was already shorter than the `min_length` floor and never reached it; the validator exists for *ten* spaces. And the live unmask test **skipped**, reporting coverage it did not have: it picked the first incident with any evidence row, got a correct 410 because that row had no original at all, and skipped — the GET already answers `original_available`, so it now asks. **And the last defect of the task was found by reading a successful response instead of its status code** (**D50**): `GET /evidence` returned a perfectly valid pre-signed URL naming `minio:9000` — the compose-internal host, which resolves in every container and in no operator's browser. A string swap does not fix it, because an S3 v4 signature covers the host header; the signing client must be built for the public address, which `MINIO_PUBLIC_ENDPOINT` now does. **839 pass, 154 skipped** locally, **11/11 evidence-API tests against the running stack with no skips**, ruff clean; 30 blur tests, **27 mutations applied, 3 missed and closed** — four of them run against the deployed container, because a privacy boundary enforced by a role dependency cannot be mutation-tested any other way. **Task 4.5b landed with it** — see its row: the measurement above is what turned FR-M05-07 from an unscheduled line in the SRS into the thing standing between a backed-up queue and an operator with no evidence at all. | The substitution is the lesson worth keeping: the plan named a library, and the library could not coexist with the one the product already runs on — which a `--dry-run` answered in ninety seconds and no amount of reading would have. And the privacy fallback is this project's recurring shape once more: the *safe-looking* default, a detector that finds nothing, is the one that publishes faces |
| **3.19** | **2026-09-13** | **Task 4.4b done — the unblurred originals are actually destroyed.** Task 4.4 wrote `original_expires_at` on every row and **nothing read it**, so the estate accumulated unblurred footage behind an expiry column that was decoration: the privacy story was two-thirds built and the missing third is the part that protects anybody. A daily Beat sweep now deletes them, **the object before the row forgets where it was** — clearing first and failing the delete leaves bytes in the bucket that nothing points at, invisible to every later pass. One audit entry **per record**, because "what happened to this incident's footage" cannot be answered by a line reading "deleted 143 originals". Migration **007** adds `original_deleted_at`, and it earns its place immediately: without it a swept row is indistinguishable from one whose extraction never produced an original — which FR-M05-07's degraded path produces routinely — and FR-M05-05's 410 would report a deletion that never happened. The endpoint now answers **410 with the deletion timestamp**, **404 "never produced"**, or the URL, and all three were verified against the running stack. **The defect of the task was found by running the sweep against a date forty days out** (**D51**): it claimed **18 due records, 10 of which had nothing to delete**. `none_as_null=False` is SQLAlchemy's JSON default, so a Python `None` is stored as the JSON *value* `null` — reads back as `None`, and in SQL satisfies **`IS NOT NULL`**. Each of those ten would have been marked deleted and audited as a destruction that never occurred, in the one artefact whose entire value is being trustworthy. Fixed at three levels — `none_as_null=True` on **every** nullable JSONB column (the mistake is a property of the default, so anywhere it applied is suspect), migration **008** to repair what was stored, and a `jsonb_typeof(...) = 'array'` predicate so the query cannot be fooled again. After: **8 due, 0 empty**. **Two more things the tooling caught rather than a human**: `alembic check` found migration 007's partial index undeclared on the model, and six tests failed because a hand-rolled `Row` double had quietly stopped resembling `EvidenceRecord` — now the real model, which cannot drift. **Task 4.5c landed with it** (FR-M05-08): a MinIO lifecycle expires the *blurred* copies after 90 days, and `restricted/` is deliberately left out — a bucket rule deletes silently, which would both violate FR-M05-04b's logging requirement and give storage a second, quieter way to remove what the audited sweep is accounting for. Two more mutations missed there and closed, both the same shape as the audit defect: a rule that is **switched off**, and one with **no prefix filter** — each looks configured, each means something other than what it appears to, and the second would silently expire the unblurred originals. **858 pass, 154 skipped**, ruff clean, no model drift; 20 retention tests, **15 mutations applied, 3 missed and closed**. | The audit finding is the one to keep. Every earlier defect of this shape produced a wrong answer; this one would have produced a **confident false record** of footage being destroyed — and an audit trail that is believed and wrong is worse than none. It was invisible to Python, which reads JSON `null` as `None`, and only appeared when the question was asked in SQL |
| **3.20** | **2026-09-13** | **Task 4.7 done — the system can now be told it was wrong in the direction nothing else measures.** Verifications and dismissals answer *of the things we alerted on, how many were real* — precision, on which a model tuned to stay silent scores perfectly. Risk **R11** is four gates in series each shaving recall while nothing notices, because nothing asks; `POST /missed-detections` is the asking. **The record is committed before the clip is requested**, and the ordering is the whole design: the buffer holds ~75 s, so a report about yesterday never gets a clip, and making the clip a precondition would refuse exactly the reports about events old enough that the silence went unnoticed longest. **The clip is blurred or it does not exist** — a training artefact has no unmask path and nothing scheduled to delete it, so an unblurred one is the archive FR-M10-09a was written to prevent. Verified live end to end: report → 201 with `clip_expected: true` → clip attached in ~15 s → fetches as `video/mp4`, cut as **201 frames from 37 buffered**. **The defect of the task was one I was about to introduce** (**D52**): the router imported `HEARTBEAT_KEY` from the runner, which is precisely what `app/pipeline/snapshots.py` exists to stop — and checking `sys.modules` to confirm the fix showed **the API was already importing OpenCV and Shapely**, because task 3.8's analytics router took `CASCADE_ORDER` from `gatekeeper/cascade.py`. A tuple of four enum members, dragging two native libraries into every API worker. Both moved; `cv2` and `shapely` measured out of the API process. **A mutation that changed nothing was the other lesson**: removing the empty-window guard left every test green, because the encoder raises on an empty grid anyway — the guard's real value is the *diagnostic* that tells an operator why their report got no clip, so that is what the test now asserts. **And one test passed locally, failed in the container, and was right to.** `blurrer=None` meant "not supplied, build the default", so there was **no way to express "deliberately no blurrer"** — the state carrying the entire privacy meaning, since `build_face_blurrer()` returns `None` when the model is missing and every caller reads that as *write nothing public*. Locally the test passed because no model sits at the container's path, so `None` came back anyway; in the container it built a real blurrer and the assertion collapsed. A `DEFAULT_BLURRER` sentinel now separates the two, in both consumers. **875 pass, 160 skipped** locally, **23/23 live with no skips**, ruff clean; 23 missed-detection tests, **13 mutations applied, 1 missed and closed**. | The import finding is the shape worth keeping: a module written specifically to prevent a cost, a later task quietly reintroducing it through a different door, and neither a test nor a review catching it — because nothing was broken. It took asking the interpreter what it had actually loaded |
| **3.21** | **2026-09-13** | **Tasks 4.6 and 4.6a done — and measuring the requirement found that the feature did not work.** 4.6's remaining work was the *equal interaction cost* claim, which nothing had measured; counting real clicks through the real components gave **one to verify against three to dismiss** — open the sheet, choose a reason, press a separate confirm. Precisely the gradient risk **R6** says turns an alert queue into rubber stamps, and precisely what FR-M07-05 exists to forbid. Both cost two now: choosing a reason *is* the dismissal, and verification gained a confirmation step. **The row had the requirement wrong too** — it cited FR-M07-06, which is about bounded reasons; the symmetry is **FR-M07-05**, with NFR-USA-2 and **SC-5** behind it. **Then the measurement turned up D53: every dismissal was being rejected with a 422.** `DismissReasonSheet` declared its own lowercase set while the API's enum is `FRIENDS_PLAYFUL`, and `OperatorPage` bridged them with **`reason as never`** — a cast that silences the compiler and ships a request the server refuses. Proved by posting both spellings at the running API, 422 against 200. The sheet now aliases the *generated* `DismissalReason`; note `ANIMAL_VEHICLE`, which upper-casing the old value would still have got wrong. All five verified end to end and persisted. **Two more requirement violations fell out of the same reading**: FR-M07-06 says "free text SHALL NOT be permitted" and the "Other" path demanded four characters of prose — its own copy admitted it, *"no free-form text is stored beyond the box above"* — and **FR-M07-07's ten-second undo was running at six**, half-built and cited nowhere, now `UNDO_WINDOW_MS` and task **4.6a**. **53 frontend tests pass** (9 of them the new click count), `tsc -b` and `vite build` clean. Noted in passing: the frontend has a `lint` script CI never runs, and it currently reports 3 pre-existing errors in files this task did not touch. | A cast is not a type annotation; it is an instruction to stop checking, and the single place one was used is the single place the contract was broken. The deeper lesson is that *measuring a requirement* found a defect that no test, no review and no amount of reading had — because the button looked right, the sheet looked right, and only the wire was wrong |
| **3.22** | **2026-09-13** | **The frontend's linter now runs in CI — it never had (D54).** The backend has failed builds on `ruff check` since Phase 1; the frontend workflow did `tsc · test · build` and skipped the `eslint` script that had existed since the repo started, so the config described rules no build enforced and **three errors had accumulated unseen**. Two were removable: an unused `use-mobile.tsx` (dead shadcn boilerplate) and `PreferencesContext` exporting both a provider and a hook, which breaks Fast Refresh — the hook now lives in `hooks/usePreferences.ts`. The third, `setState` called synchronously inside `useHls`'s effect, is **suppressed narrowly with the reason recorded**: the rule is right that the state machine's initial value should be derived during render, and that is a change to every consumer of the hook, which belongs with the scheduled frontend restructure rather than inside a lint fix. `pnpm lint` sits beside `pnpm exec tsc` in the workflow now, so the next three cannot accumulate. **53 frontend tests pass**, `tsc -b`, `eslint .` and `vite build` all clean. | The pattern is the same one this project keeps turning up: a tool that is configured, documented, reasoned about — and wired to nothing. The config file even contains a paragraph defending a decision about *which* files to lint, written for a linter no pipeline was calling |
| **3.23** | **2026-09-13** | **D33 closed — the oldest open blocker in the register, and it was holding six requirements rather than the three its row listed.** Starting task 4.8 by auditing M08 against the code found **only FR-M08-01 cited anywhere**: 02 through 08 were in no phase table, and 02/03/04 — guard badges, assignment, nearest pre-selection — all waited on the same absent roster as FR-M06-02a and FR-M06-04a, as did FR-M07-16. Building the Leaflet map first would have drawn guard badges over data that did not exist: the `GatekeeperFunnel` mistake with a map instead of a funnel. So the roster came first. Migration **009** puts duty state on `USER` — three values, because FR-M11-03's toggle has three and `ON_SCENE` carries real dispatch meaning — plus the **latest** GPS fix rather than a trail, since dispatch only ever reads the most recent one and eight guards pinging every 30 s would write 23 000 rows a day to answer it. **Two judgements are load-bearing.** `ON_DUTY` outranks `ON_SCENE`: FR-M11-05 says a busy guard must be able to *decline*, which is not the same as being the default while somebody free stands idle — but they are still offered when nobody else is, because flagging `UNASSIGNABLE` in front of an operator who can see a guard on the map is worse. And **a stale fix is not a position**: a guard three minutes without a ping is assignable but not rankable, and the API answers `by_distance: false` rather than dressing a guess as a measurement. **FR-M06-02a's immediate CRITICAL dispatch went in with it** and was verified both ways live — nobody on shift gives `VERIFIED` + `unassignable`, a guard on shift gives `DISPATCHED` with an assignment, on a fast path that has stopped at `VERIFIED` since Phase 2. Measured end to end: a fix 0.0009° north of a camera came back as **100.1 m**. Authorisation checked directly — a guard cannot read the roster (403), a non-guard cannot set duty (403), a body cannot name a subject other than the token's, going off duty **clears the stored position**, and a ping while off duty is refused 409, which is a privacy position rather than validation. `alembic check` caught the partial index undeclared on the model, the same omission it caught on migration 007. **889 pass, 160 skipped**, ruff clean, no drift; 14 duty tests, **7 mutations applied, none missed**. | The tripwire worked. `test_the_duty_roster_is_still_a_stub` had said *when this fails, the roster landed* — it failed, and it is now inverted rather than deleted, so a regression that restores the stub cannot pass quietly. The larger lesson is the audit: one row in a phase table said "command dashboard" and stood for eight requirements, six unscheduled, four of them blocked on a gap recorded three phases earlier |
| **3.24** | **2026-09-13** | **The command dashboard is a map instead of a placeholder — FR-M08-01/02/03/04.** Cameras at their own coordinates, incident pins at the camera that raised them, guard badges at their last ping polling every 30 s because FR-M08-02 says 30 s, and dispatch with the nearest guard pre-selected and overridable. **Every marker has a real coordinate behind it, and the one that cannot is not drawn** (**D55**): `zones.polygon` holds normalised *camera-frame* coordinates — the model says so outright — and projecting them onto OSM tiles needs camera pose that nothing models. The map rings cameras owning an armed zone instead; a projected polygon would be invented, and this project has already paid for one fabricated overlay. **FR-M08-01's second clause got the test**, not its first: pins are "colour-coded by status **with a secondary shape or icon encoding**", and a map that encodes status in hue alone is unreadable to one man in twelve while looking perfect to everyone else. Every status differs in glyph as well as colour, every marker carries an `aria-label`, and a stale guard fix is drawn dashed and faded — the badge must not look confident where the backend refuses to rank by distance. **Regenerating the API types found them 2 429 lines behind the API** (**D56**): `types:check` has existed since the start and, like the linter in D54, never ran. Nothing pre-existing broke against the truth, and it immediately caught a `Camera.location_description` this task had assumed and that does not exist. **And the linter wired up at 3.22 caught my own new code** — a `setState` in an effect in the dispatch panel, fixed the way `DismissReasonSheet` already documents: a `key` at the call site, not an effect. **62 frontend tests pass**, `tsc -b`, `eslint .` and `vite build` clean. | Two of this session's findings met here. D54's linter caught code written an hour after it was switched on, which is the entire argument for switching it on; and D56 is the same shape again — a `types:check` script, written, documented, wired to nothing |
| **3.25** | **2026-09-14** | **The map was opened in a browser, and it was lying.** 3.24 shipped it on `tsc`, `eslint`, 62 passing tests and a clean `vite build` — and every one of those was green while the page showed **eight markers for ninety-four incidents**. Driving a headless Chromium at it measured what a screenshot review would not: 94 pins occupying **8 distinct positions**, because incidents share their camera's coordinate exactly, and **0 of 8 camera markers visible**, every one buried under a pin. A map that hides 86 incidents is worse than one that shows none, because it looks complete. Now one pin per camera carrying the most urgent incident and a **count badge** — the badges read 44 · 4 · 5 · 4 · 3 · 6 · 6 · 22, which sums to the 94 in the header, and that self-consistency is the check. **The first fix was also wrong and measuring caught that too**: nudging the pin ~2 m north is *four pixels* at street zoom — still covering the camera — and would detach it from its camera when zoomed out. A pixel `iconAnchor` is the only offset that survives zoom. Verified after: 8 pins, **8 cameras visible**, guard badge drawn, 20/20 tiles loaded, OSM attribution present, no console errors. **66 frontend tests**, `tsc -b`, `eslint .` and `vite build` clean. Playwright added as a dev dependency to do it. | Four green checks and a rendered page that was wrong. Everything the suite could see was true — the markers existed, the DOM held 94 of them — and the one thing it could not see was whether a human could tell them apart. This is the *same* lesson as the funnel, the NMS and the mp4v codec, arriving on a surface instead of in a number: the artefact was well-formed and useless |
| **3.26** | **2026-09-14** | **FR-M08-05's detail tabs and FR-M08-06's report — and the third tab is empty on purpose.** Evidence (clip + blurred stills) and Response Log (events + **phase durations**) both have real data. The Suspect Trail does not: there is no `persons` table, no `person_sightings` and no endpoint, because Re-ID is task **5.10**. The tab exists, states that, and names what fills it — a polyline inferred from incident timestamps would render a moving dot that looks like a tracked person, and this project has already paid once for a surface showing numbers nothing measured. The report says the same in print rather than leaving a heading a reader takes for "no suspects seen". **The phase arithmetic got the tests**, because interval maths over an event log has three ways to be wrong and none of them throws: reading the *last* entry into a status rather than the first (and FR-M06-13 makes a reopen legal, so a status can be entered twice — measuring from the second reports a response minutes faster than it was), reporting a phase that never happened as `0s` rather than omitting it, and trusting the log's order. **Driving the page found a defect the type-checker could not**: `DispatchPanel` and `IncidentDetailTabs` were siblings both keyed `selected.incident_id`, which React reports as a collision and which can duplicate or omit a child. Namespaced. The only request still failing is a 404 on `/evidence` for an incident whose clip has not been cut — FR-M05-01b's post-roll, handled in the UI. **Print verified under `emulateMedia('print')`**: the article lays out at 519 px with Summary, Suspect trail and Response timeline, and the print button hides itself. **75 frontend tests**, `tsc -b`, `eslint .` and `vite build` clean. | The map honesty held up on its own: by the time these screenshots were taken the guard's fix had gone stale past the three-minute window, and the panel said *"not ordered by distance — everyone listed is simply on shift"* without being asked. A rule written in the backend showing up correctly on a surface nobody had tested against that case is the point of putting it there |
| **3.27** | **2026-09-14** | **Task 4.10 done — the fan-out, and three MUSTs its row never mentioned.** The row cited FR-M06-07; the work is FR-M06-09, **09b**, **10** and **11**, and the last three were in no phase table. Migration **010** adds `notifications` — another of D24's seven missing ERD entities — with `idempotency_key` unique, because that constraint *is* FR-M06-10's replay guarantee: a check-then-act has a window two workers both pass through, and a unique index has none. Verified live: a `VERIFIED` transition queued two notifications to exactly the rooms `rooms_for(HIGH)` entitles, Beat's 30-second drain sent both on the first attempt, and **three consecutive fan-outs on the same incident left the row count at one**. **The defect was found by running and it was mine**: `enqueue` called `await db.rollback()` on a duplicate key, which rolls back the *whole* transaction — discarding the other channels queued in the same fan-out and expiring every object in the session, so the next attribute access raised `MissingGreenlet`. A partial replay, which is the common kind, would have lost the notifications that were genuinely new. It is a SAVEPOINT now. **`LAN_SOCKET` is in the channel enum and not in the ERD**: §7.1 lists `FCM|SMS|WHATSAPP|EMAIL` and BDR-009 later made the LAN socket *primary* with FCM demoted, so the channel that actually carries a dispatch on site has to be representable or the record claims an FCM delivery that went over the LAN. **Unconfigured channels return `UNCONFIGURED`, never `SENT`** — the same shape as the face blurrer that finds no faces, and the reason FR-M06-11 can still fire on a deployment with no credentials instead of a dashboard showing a guard notified while nobody is coming. **913 pass, 160 skipped**, ruff clean, no drift; 24 notification tests, **13 mutations applied, 2 missed and closed**. | Two of the misses are worth keeping. One was a *bad mutation* — mine was a no-op, so the MISS said nothing about the test; the other was real and subtle: the "still running" guard is masked in the un-flagged direction, because a queued row already makes `everything_failed` false. What it actually protects is an **existing** flag from clearing mid-retry, and a banner that flickers is a banner an operator learns to ignore |
| **3.28** | **2026-09-14** | **Task 4.9 done — the guard app talks to the real server, and four of the six routes it called had to be built or renamed first.** `/guards/duty-status` and `/incidents/transition` were renames; the other two were **absent**: a field guard gets 403 on `/incidents` (correctly — they have no business reading the estate's queue), so FR-M11-03's assignment card needed `GET /guards/me/incidents`, and FR-M11-07's panic button needed `panic_alerts` (migration **011**, another D24 entity) and `POST /guards/me/panic`. **The panic path excludes the presser**, verified by the counterfactual: with the exclusion the incident is unassignable, without it the nearest guard *is* the person who pressed — dispatching somebody to their own alarm. `actor_id` is **removed from the type**, not made optional, because a field left in a type is an invitation to send it. **The client's copy of the state machine survives, with a reason and a correction**: FR-M11-08 makes the app offline-first and a guard in a basement still needs the right button, but the copy had already drifted — it offered `DISPATCHED → ACKNOWLEDGED` and silently omitted `DISPATCHED → VERIFIED`, FR-M06-17's decline path, so a guard who could not attend had no way to say so. The server now sends `allowed_transitions` from `TRANSITIONS` itself and wins whenever it is reachable. A dead `getIncidentEvents` hook was deleted rather than left: no screen used it and a guard gets 403 on that route, so it was a trap for whoever wired it up next. **2.7b** ships as `serverUrl.ts` — configured, then build-time, then mDNS **left unimplemented on purpose**, because a discovery that resolves to Docker's bridge address is worse than none: the client stops looking. **10/10 guard tests live**, ruff clean, no drift. | **D41 reached its seventh symptom and got a different answer this time.** FR-M03-08's 1 ms zone-rule budget failed two full-suite runs and passed three times in a row with the pipeline stopped. Raising the threshold is what D44 warns against — the 1 ms is the requirement's number, not ours to move because the test box is busy — so the *budget* is untouched and the *measurement* is now qualified: a calibration loop decides whether the host can time at this resolution at all, and the test skips saying so if it cannot. **Both attempts at that gate were wrong until measured.** The first guessed a 0.25 s ceiling and would have skipped unconditionally, leaving an assertion that never ran; the second took one calibration sample, which is itself noisy enough to read 0.80 s on an idle box. Min-of-three against 0.8 s, with the observed numbers written into the docstring — 0.43–0.67 s quiet against 1.26–1.33 s under the rig |
| **3.29** | **2026-09-13** | **Phase 4's last two SHOULDs, and a safeguard the panic screen never had.** FR-M08-07's density overlay draws from the **historical** set rather than the live pins — "historical incident density" is a different question from "what is happening now", and answering it with the live set would make the map brightest wherever nobody has responded yet. Circles rather than a raster heat layer: `leaflet.heat` is a dependency to render eight points, and a blurred gradient over a few hundred metres reads as a smear rather than a count. Radius grows with the **square root** of the count, so area — which is what the eye compares — stays proportional. FR-M08-08's search puts three kinds of thing behind one box, and **an id match short-circuits the rest**: somebody pasting an id has one incident in mind, and burying it under fuzzy matches for the same hex digits is the one failure that matters. It searches *everything* loaded rather than the live set, because an id read off a radio call is usually about something already resolved. **And FR-M11-07's confirm-or-cancel window was simply missing**: the panic screen sent on a single press, which on a phone in a uniform pocket is a CRITICAL incident, an auto-dispatch, and a guard walking to nothing — the exact failure the requirement names. Five seconds, cancellable from the same button the thumb is already on. Found the same way as the rest: by reading the screen against the requirement rather than trusting that a screen called `panic.tsx` implemented it. Its payload was wrong too — a client-invented `panic_id` and `user_id` the server ignores, and `FALLBACK_COORDS` hard-coded to **Lahore** while the estate is in Islamabad. **And wiring the app to my own endpoint found a design flaw in it**: `camera_id` was required, which asks a guard running one-handed which camera covers the corner they are standing in. The server resolves it now — nearest camera to the position sent, else the stored fix, else their assignment — verified live picking the exact camera at a given coordinate. **76 frontend tests** (11 for search), `tsc -b`, `eslint .` and `vite build` clean; mobile `tsc` clean. | The panic finding is the plainest case yet of the habit that keeps paying: a file existed, was named for the requirement, and did not implement its central clause. Nothing failed, nothing logged, and the only way to see it was to read the requirement and the screen side by side |
| **3.30** | **2026-09-13** | **Phase 4 verified end to end before Phase 5 — and it found five real test defects and two environmental ones.** **915 pass on the host, 618 live-stack tests in-container, 86 frontend, mobile `tsc` clean**, ruff and eslint clean, schema at **011** with no drift. **Five tests encoded a world that no longer exists**: three asserted `unassignable is True` and two that a CRITICAL incident ends at `VERIFIED` — all true when D33 meant *no duty roster could exist*, all false since task 4.8a made FR-M06-02a's immediate dispatch real. Worse than wrong, they had become **state-dependent**: their outcome read whoever happened to be on shift. Fixed with an `empty_roster` fixture that arranges the condition it tests and restores what it found, and by asserting what the requirement actually guarantees — `status in (VERIFIED, DISPATCHED)` **and** `auto_verified`, which holds either way. A sixth failure was the **deployed worker racing the suite** (**D42**), proved by stopping `beat` and watching it pass. **Two environmental findings.** The suite is **OOM-killed inside the `api` container** — exit 137 at 84 %, which for three runs looked like flaky tests and truncated output; the container is sized for serving and the suite loads OpenCV, ONNX Runtime and PyAV (**D57**). And map search only filters the 100 incidents the client loaded, so `gate` returns nothing while `lane` returns 75 (**D58**) — the matching is right, the corpus is not. **Live end to end**: evidence probe all-green with **no face surviving in the published clip**; the retention sweep deleted 4 objects and left 0 due; coverage gaps answered 89 gaps and 422'd a zero-length window; a missed-detection clip attached in 10 s; notifications sat at 246 SENT / 138 UNCONFIGURED with an empty queue; the 90-day lifecycle covers `evidence/` and **not** `restricted/`. In the browser: the map drew 8 cameras, 3 pins and a guard badge over 29 loaded tiles, the heatmap toggled, search matched on camera and priority, the detail tabs rendered — and **a dismissal went through and persisted `CAMERA_ARTEFACT` with no 422**, which is the defect 4.6 fixed, confirmed from the operator's own screen. | The five test failures are the lesson: closing a drift item does not just add behaviour, it **invalidates the tests written around its absence** — and those tests had quietly become readings of live state rather than assertions about code. And the OOM is the session's recurring shape once more: three runs of ambiguous output, and the answer was one number, `exit=137` |

| **3.31** | **2026-09-13** | **Phase 4 driven end to end rather than tested, and it found four real defects the suite could not.** 3.30 ran the suites; this ran the *system* — one incident from a detection published on the real `M03 -> M06` stream through triage, evidence, notifications, dispatch, the guard's own endpoints, the audited unmask and the retention sweep, validating the **artefact** at each step rather than the status code, plus the edges the happy path never reaches and both browser surfaces in Playwright. **(1) `GET /incidents` returned 500 for the entire estate.** `contributing_sources` (FR-M03-18) was the one field on the detection stream not coerced through its enum on the way in — `source` and `crime_class` both are — so a value this build did not know reached a JSONB column that `IncidentOut` declares as `list[IncidentSource]`. One unrecognised label emptied the operator's whole queue, and **a browser reports that 500 as a CORS error**, which points the diagnosis somewhere else entirely. Guarded at both ends (ingest drops unknown labels and keeps the incident; the schema carries rows already written) and **mutation-checked**: six of fifteen new tests fail with either guard removed. **(2) No operator could ever play a clip — drift item D50, still open in the running stack.** `MINIO_PUBLIC_ENDPOINT` existed as the designed fix and `docker-compose.yml` never set it, so every pre-signed URL was correctly signed for `minio:9000`, a name no browser can resolve. The backend probe missed it by fetching from *inside* the network, where that name works. **(3) `FR-M05-03` had never once been demonstrated.** "No face survives" had been passing against footage with no faces in it — the synthetic scene's person is a 56x140 grey rectangle — so the assertion could not fail. A positive control proved YuNet works (28 faces on a crowd photo, 0 on every estate frame), a fixture with a real face now serves `cam-02`, and the blur is checked on **both** sides: 12 detections in the stored original, **0** in the published copy, detail destroyed 70-840x. A measured consequence worth keeping: at `FACE_DETECT_WIDTH=320` a head under ~140 px in a 640-wide frame is **not detected at all**. **(4) The operator's own evidence panel was never connected**, and was not merely empty — it drew `<img src={undefined}>`, six invented keyframes wearing CSS `backdrop-filter` rectangles standing in for a blur that had not run, a hardcoded bounding box, `00:12 / 00:30` under a clip that is forty seconds, a fixed operator name on every incident, and **a face count derived from a hash of the incident id** rendered as "PRIVACY - N faces blurred". A fabricated safety claim is worse than a missing feature; all of it now comes from the response or is not shown. **Four suspicions chased and cleared**, which is the other half of the work: 287 MEDIUM incidents with no clip are ADMIN-created test fixtures (`POST /incidents` mints a uuid4; the triage consumer mints a uuid5, and every uuid5 incident that earns evidence has it — confirmed by raising a MEDIUM detection and watching the clip appear); `is_partial` on my own incidents was honest, since I set onset == detection and FR-M05-01a says real detection lags onset by 5-7 s; a clip that degraded to keyframes was FR-M05-07 working under a backlog I had created; and the permanently-dark camera raises no security event because the event is **edge-triggered** and it was already OFFLINE at startup — a real outage mid-run produced six, MEDIUM for ordinary cameras and **HIGH for the gate**, with no clip demanded of a camera that has no frames. **930 backend pass (15 new), 86 frontend, both screens clean in Chromium** with no console errors and no failed requests | The defects split evenly between two kinds, and neither kind is reachable by running tests. Two were **wiring** — a config key nobody set, a panel nobody connected — invisible to any suite because each half was independently correct. The other two were **assertions that could not fail**: a response schema no test fed an unexpected value, and a privacy check run against footage with nothing to redact. A green check on an input that cannot produce a red one is not evidence, and the only way to find out which checks those are is to drive the real thing and look at what comes out |

| **3.32** | **2026-09-13** | **The frontend restructure was in no phase table, and three Phase 6 tasks depend on it.** Ali has always intended a UI redesign — the surface has grown a phase at a time and nothing ever consolidated it — but it appeared in no plan, which is the same species of gap as 5.0a/5.0b: a known deliverable that is not a task is not scheduled. Added as **6.0**, gating 6.4, 6.5 and 6.6. **Placed after the Phase 6 backend rather than after all backend work**, against the original intent and for a reason worth stating: Phase 5 changes nothing the frontend renders — the same incident fields, whether a heuristic or a fine-tuned model raised them — so waiting for it costs months and buys the redesign nothing, while Phase 6 adds three surfaces that do not exist yet and a localisation pass over all of them. Restructure once against the complete API surface, then build the new screens on it. The cost of the alternative is already on the record at 3.31, where the operator's evidence panel turned out never to have been wired to M05 and had been showing a privacy claim computed from a hash | A redesign scheduled "when the backend is done" has no date, and the one deliverable that reliably slips is the one with no row in a table. Naming the gate — after the Phase 6 backend, before the Phase 6 UI — turns a preference into a sequence someone else can follow |

| **3.33** | **2026-09-13** | **The working order across Phases 5-7 is written down rather than re-derived.** The phase tables say what each phase contains and Phase 6 was already marked *"Parallel with Phase 5"*, but nobody had resolved that parallelism into an order — so the answer to "what do I do next, given no GPU" had to be reconstructed from three tables and a GPU-boundary section every time it was asked. Now a six-stage table under §5, agreed after Phase 4's end-to-end verification. The shape of it: **only 5.2, 5.3 and 5.9 need a GPU**, so stages 1-4 are entirely CPU work and stage 5 is the only one with an external dependency — by the time booked compute opens, the datasets are assembled, `EVAL_PLAN.md` is written, the aggregator and the active-learning export exist and the model swap is one config value. Two orderings inside it are load-bearing and were not obvious: **6.6a before Phase 5 evaluation**, because closing D39 is what makes threshold tuning not require a process restart, and **6.8 before 5.8**, because shadow mode is logging decisions and counting alerts per camera-hour, which is far cheaper on structured logging than retrofitted onto it. The frontend restructure sits at stage 3, between the Phase 6 backend and the Phase 6 UI, for the reasons recorded at 3.32 | A plan that lists tasks but not their order is only half a plan, and the missing half gets re-invented — differently — by whoever picks it up. The stage table also states what survives if the GPU never arrives, which is the question a fixed submission date eventually forces |

| **3.34** | **2026-09-14** | **Tasks 5.0a and 5.0b done — and writing them first paid for itself immediately.** Both were milestone 0.5 in `SCOPE_v2.md` §23 at High priority, neither had been written, and until revision 3.17 the implementation plan did not mention them at all. `EVAL_PLAN.md` is **pre-registered**: written and committed before task 5.2 trains anything, with an amendment log that records, for every later change, whether results had already been seen. Its substance is operationalising what SRS Ch. 9 leaves open — the matching rule is one correct sentence, and a protocol needs the rest: what a predicted event *is* (an aggregated K-of-N run, not a frame and not an incident row), the exact overlap predicate at the 5 s tolerance, a **total** ordering for the greedy sweep so results do not shift between runs, what happens to `UNCLASSIFIED` (a false positive, and separately reported, because counting it either way alone misstates the system), and which classes are excluded from SC-1 at all — `Intrusion` comes from a rule and would inflate model accuracy with a number no classifier earned. **The finding that justifies the sequencing:** `IDEA.md` §13.2 assigns Tier-2's training clips to "UCF-Crime **test-split** segments" — the 290 videos are the only ones carrying the temporal annotations trimming needs — while SC-1 reports test set T1 on "the UCF-Crime test split". **Those are the same videos**, no caveat about the overlap exists in `IDEA.md`, `SCOPE_v2.md` or `SRS_v2.md`, and training and evaluating on them as written would have inflated the headline number and broken comparability with the published baselines it is defended against. Resolved in both documents by partitioning the 290 once, scene-aware and class-stratified, into UCF-train and UCF-eval, committing the manifest before training, and renaming T1 "UCF-Crime held-out" so no reader mistakes it for the full benchmark split. Lineage tables in `SCOPE_v2.md` §24 and `IDEA.md` §19 updated row for row, and milestone 0.5 closed | The plan's own argument for writing these first was that an evaluation protocol chosen once the numbers are visible is not a protocol. The actual return was different and better: reading two specification documents against each other, with the intent of making them executable, surfaced a train/test overlap that neither document noticed on its own and that no amount of careful training would have revealed — the number would simply have been too good |

| **3.35** | **2026-09-14** | **Task 6.6a done, closing D39 — and the three defects in it were all mine, all found by running.** Gatekeeper thresholds lived in `settings` and were read when a `Gatekeeper` was constructed, so changing one needed a restart. Now `ai_config` (migration 012, one row, `CHECK (config_id = 1)`, nine range constraints), an ADMIN-only audited `GET`/`PATCH /admin/ai-config`, and a `config:pipeline` reload measured at **0.86-2.06 s** against FR-M13-05's 5 s — verified by PATCHing the live estate and reading the other container's log, not by asserting a float changed. **The design decision is `retune` in place rather than rebuild.** A rebuild would also "apply the change", pass an obvious test, and be wrong: MOG2's background model would go with it, and a cold motion gate **passes every frame** by design, so an operator who *tightened* a threshold would watch the pipeline flood for thirty frames. Mutation-checked — making `retune` call `reset()` fails the test that exists for it. **Three defects, none reachable without running.** (1) `load_ai_config` handled a missing *row* but not a missing *table*, so the first `compose up` after adding it left the pipeline crash-looping on `UndefinedTableError` — the exact deploy-ordering case its own docstring claimed to survive. (2) The fix introduced the next one: `session.rollback()` expires **every** object in the session, so the runner's already-loaded `cameras` detached underneath it and `camera.frame_skip` raised `DetachedInstanceError`. Now a SAVEPOINT, the same answer the notification outbox reached. (3) `dict(result)` over a SQLAlchemy `Result` takes the *mapping* protocol, because `Result` has `.keys()` — `'ChunkedIteratorResult' object is not subscriptable`, from a line that reads like it should work. A fourth, in the API rather than the pipeline: `AIConfigOut` is built `from_attributes=True`, and its `applied_today` field silently bound to `AIConfig.applied_today` **the method**, serving a function object and 500-ing the endpoint; the model's method is now `live_fields()` and a test fails on any future response field shadowed by a callable. **956 pass, `alembic check` clean, all 8 cameras retuned with the 7 live ones still decoding at 10 fps** | Every one of the four was invisible to reading and to the unit tests, and three of them only exist *because* of the fix before them — the crash-loop fix caused the detach, and the detach fix had to be a savepoint. That is the ordinary shape of this work: the second and third defects are not evidence the first fix was wrong, they are what running it tells you next |

| **3.36** | **2026-09-15** | **Task 6.8 done — NFR-OBS-1 and NFR-OBS-2, and the second was not a logging change at all.** Five processes wrote four different plain-text formats with no service name and no correlation id in any of them. Now one JSON line per event from `api`, `pipeline`, `triage`, `worker` and `beat`, each naming itself — the two Celery processes are told apart by argv, because a scheduling fault looks nothing like an execution fault in a log. **The id travels in a `ContextVar`, not a parameter**: the interesting lines come from `stream_reader`, from SQLAlchemy, from three frames down, and threading an argument through all of that does not survive contact with the code. **NFR-OBS-2 was the real work, and it was a data gap rather than a formatting one.** `correlation_id` was a column every layer carried faithfully — and **nothing ever generated one**, so every chain began and ended as `NULL`. Two of the five hops the requirement names could not carry it at all: `ExtractionRequest` had no such field, so the trace died at the incident and the clip was unattributable, and the notification fan-out ran under whatever context the API request happened to have. The pipeline now mints an id at the frame batch, the extraction request carries it across its stream, and `fan_out` scopes to `incident.correlation_id` rather than the operator's click. **Observed, not asserted**: `0a7f4b6977fc` minted in a pipeline log line, found on incident `f5f21bbf`, with the evidence hop logging 11 lines under the same id in a different container. **Three defects of my own, each invisible to the tests that passed.** (1) `_peek_correlation` was appended *below* `if __name__ == "__main__"`, so importing the module reached the `def` and every unit test passed while the running service died on `NameError` at its first message — `asyncio.run(main())` never returns, so that line never executes. A structural test now walks the AST of every service entrypoint and fails on anything defined below the guard, because no amount of importing a module can reproduce it. (2) A blanket `session.rollback()` would have expired the caller's rows; already fixed as a SAVEPOINT at 3.35 and the same shape again. (3) The probe itself lied twice: `docker logs --since` returns **nothing** for a container whose log has a timestamp discontinuity — the host slept mid-run, `--since 5m` gave 0 lines for `worker` while `--since 2026-01-01` gave all 18,769 — and `--tail` past a rotation boundary returns nothing rather than what is there, at a different depth per container. Both read as a silent service. **Found and fixed alongside**: the `worker` healthcheck timed out at 10s while exiting 0, because `celery inspect ping` spends **5.7s importing the app** before a byte reaches Redis, and under the four-core load SC-2 specifies the round trip takes 14-23s. Docker was condemning a working worker on exactly the load it is designed for, and restarting it would kill in-flight evidence extraction. Timeout raised to 30s with the measurement recorded. **986 pass, ruff clean, all five services verified live** | The lesson repeats and sharpens: the formatting half of this task was provable by unit test and was right first time; the half that mattered — does one id actually reach five processes — was only provable by running it, and that is where all three defects were. The `__main__` one is the sharpest this project has produced: a test suite that imports a module **cannot** see it, so passing tests were positive evidence of nothing |

| **3.37** | **2026-09-15** | **Task 6.1 done — the assistant answers from the incident record, and no model is involved anywhere in the path.** That is FR-M12-05 rather than a shortcut: templated queries must execute *"with no model involvement at all"* when the link is down, so the deterministic resolver is the **primary** implementation and task 6.3's model improves selection on top of it. A resolver that only worked with a 2 GB model loaded would fail the partition requirement on the day it matters. Eight templates, an intent router over four skills, migration **013** for `assistant_queries` — **the seventh and last of D24's missing ERD entities** — a 30/hour/user rate limit and the role gate. Verified live: *"which camera saw the most incidents last week"* returns Main gate — entry with 211, a guard is refused 403, a manager is allowed, and the 31st request in an hour is a 429. **BDR-005's security claim is now checkable rather than asserted.** The decision buys R9 dropping from High to Low because *"the escape class does not exist"*, which is a claim about code that nothing was checking. A test now **walks the AST** of `templates.py` and fails if any `sql=` is anything but a plain string constant — mutation-checked by turning one into an f-string — with companions proving every bind marker is a declared slot, every declared slot is actually bound, every statement is a `SELECT`, and the registry is a `MappingProxyType` no import point can extend. Validation is written as if the resolution came from somewhere untrustworthy, because at 6.3 it will: a template id outside the closed set, a crime class outside the enum and a `camera_id` that is not a uuid are each 422 rather than a query that happens to match nothing. **Three defects, two of them only reachable by running it.** (1) `\d{1,3}` in the limit parser meant "top 100000" did not match at all and fell back to the default — so the cap, the thing actually protecting the `LIMIT` clause, was dead code for exactly the input it exists for; caught by the test that asserts the cap. (2) Postgres **cannot infer the type of a parameter that appears only in `IS NULL`** and raises `AmbiguousParameterError` rather than guessing, so every optional slot now names its type and the enum columns compare as `::text`. The templates were valid SQL and not valid *parameterised* SQL, which is a distinction no amount of reading catches. (3) The failure path then tried to write its own audit row inside the aborted transaction and lost it to `InFailedSQLTransactionError` — the one row that would have explained the failure was the row the failure destroyed. **1025 pass, migration 013 clean, `alembic check` clean** | The unit tests passed on the first run and the first live request returned a 500. Both defects that reached the database were about the *database's* rules — a parameter's inferrable type, a poisoned transaction — and neither is visible in Python. The AST test is the opposite lesson and the more useful one: the guarantee that matters most here is not behavioural at all, so the test that protects it does not execute the code |

| **3.38** | **2026-09-15** | **Task 6.2 done — and FR-M12-03's requirement turned out not to be about prose at all.** It reads *"the model SHALL NOT receive database access, arbitrary rows, or free-form retrieval"*, which is a statement about a call signature: BDR-005 shut the free-form door on the query skill, and **narration is the other door into the same data**. A narrator that could ask follow-up questions of the database would put the whole class straight back. So `payloads.py` is the only thing on this path that touches Postgres, it returns a frozen dataclass with a closed field set, and a test asserts by `inspect.signature` that a narrator takes a payload and nothing it could query with — **mutation-checked** by adding a `db=None` parameter, which fails it. The field set is asserted exhaustively too, because every field here is one that FR-M12-13 would have to redact if cloud generation were ever enabled, and a payload of joined rows cannot be redacted field by field. **The narrator is deterministic and that is not a placeholder**: FR-M12-05 restricts model generation to scheduled or explicitly requested operations because the local model competes with the pipeline for CPU (R15), so something has to write a briefing when a model is too expensive — and 6.3 now has a baseline to be worth more than. What it refuses to say is the interesting part: a zone rule carries confidence 0.0 by design, and rendering that as "0% confidence" would report a certainty as a failed detection, so `source` is read before `confidence` and sometimes instead of it; a weapon signal is described as **raising a priority** rather than as a detection, because BDR-007 says it never raises an alert alone; auto-verification is stated rather than hidden, since a report that omits it reads as though an operator agreed. The briefing is generated once by Beat at 06:00 Asia/Karachi and **stored in `assistant_queries`** rather than recomputed per reader — a handover is a shared document, and one that quietly changes between two operators opening it cannot be referred to in a conversation. **One defect, and only running it could have found it:** three incidents against a trailing average of 84.1 is a ratio of 0.036, which one decimal place renders as **"0.0x the average"** — reading as "nothing happened" on a night when three things did. Now phrased as "far below" under 0.1x and without false precision above 10x. **1051 pass**, and the exhaustive beat-schedule test did exactly what its own docstring promised: it failed on the new timer and cost one line to declare it | The two tests worth keeping here do not check any sentence. One inspects a signature and one enumerates a field set — both are about what the code *can* do rather than what it does, which is the only durable form a "the model must not" requirement takes. Prose can be reviewed by reading it; a capability cannot |

| **3.39** | **2026-09-15** | **Task 6.11 done, closing D21 — and D21 is not the question task 6.3 answers.** The plan already recorded that it *"was assumed covered by 6.3, which answers a different question"*, and building it made the difference concrete: **6.3 asks whether generation still works when the link is down; this asks where generation happens when the link is up.** A system that quietly uses a cloud model whenever it can reach one satisfies 6.3 perfectly and breaks `IDEA.md` §4's promise that resident data does not leave the site. So the default is local **in connected mode as well as partitioned**, and a configured cloud endpoint is explicitly *not* a reason to use one — mutation-checked, because "cloud if reachable" is the one-line change that would pass every other test in the suite. **Two policies rather than one switch**, which FR-M12-13 is explicit about: intent classification sees only the user's own question — *"how many fights last week"* says nothing about the estate — so it may use a cloud model regardless; **generation sees the answer**, which is the incident record, and may not. Collapsing them would either forbid something harmless or permit what the requirement forbids. **The redaction is enumerative, not subtractive**, and that is the difference between a guarantee and a habit: `for_cloud` builds a fresh structure of counts and classes rather than copying a payload and deleting the sensitive fields, so a field added to `NarrationPayload` next month cannot start being transmitted. Proved by serialising the output and searching it for every identifying value that went in — camera name, zone name, the incident uuid **and its hex form**, and timestamp fragments, since *"02:00 last Tuesday at the Block-C gate"* is the example FR-M12-12 itself objects to. Both mutations — cloud-if-reachable and a subtractive redactor — fail it. FR-M12-13's *"state in plain language exactly what is transmitted"* is **generated from the policy** rather than written beside the switch, because a sentence maintained by hand next to a boolean drifts from it and this is the one sentence nobody should discover was out of date. **One defect, found by the suite rather than by reading**: `ai_config` is a singleton now shared by the pipeline and the assistant, and adding a column for FR-M12-12 broke `AIConfigSnapshot.defaults()`, which splatted the whole row into a constructor with no such parameter — six pipeline-runner tests, and every pipeline start, the moment that column existed. The snapshot now takes only its own fields, and a test asserts the shared table may hold more. **1069 pass, migration 014 clean, `alembic check` clean, pipeline healthy on the migrated schema** | The interesting work was deciding what *not* to send, and then proving it rather than asserting it. Both the enumerative redactor and the generated statement share one shape: make the safe thing structural, so the unsafe thing requires someone to deliberately write it rather than merely forget something |

| **3.40** | **2026-09-15** | **Task 6.3 done, and three of FR-M12-05's four obligations are refusals rather than generation.** `TECH_STACK_REVIEW` §10.3 is blunt about why — a ~2 GB Q4 3B model on the edge CPU competes with eight cameras of decoding, MOG2 and optical flow (**R15**) — and states the principle this task is built around: *"a stated constraint is a strength; a discovered one is a defect."* So: **one generation at a time, refused rather than queued** (two concurrent runs each take twice as long while stealing twice as much from the pipeline, and the second caller is better served by correct text now than better text later); an **expected-duration indicator** that becomes the last measured run rather than staying a constant, because a number that never moves is a guess wearing a measurement's clothes; and the no-interactive-chat limitation stated in one place so every surface quotes the same sentence. **The plain narrator is the prompt.** The model is handed the finished deterministic text and asked to improve it, not the payload — so it cannot omit a fact the rules included, a failure or an empty completion degrades to text that was already correct, and "is the model actually better than the rules" is answerable at every call rather than as a one-off judgement. `llama-cpp-python` is declared as an **optional extra and not installed**, exactly as `pipeline` was before Phase 2, and the weights are not in the repository; `build_narrator()` degrades and **names which of the two is missing**, because "no model is installed" and "the model failed" read identically on a screen and call for different actions. **Tested against a fake `llama_cpp`**, which is what makes the contention behaviour observable without 2 GB of model on the machine. The mutation results are worth recording: leaking the semaphore on the error path fails four tests, and changing the refusal to a **blocking** acquire *deadlocks the suite outright* — a stronger signal than a failure, and a fair demonstration that "be helpful, queue it" is the plausible change this design exists to prevent. FR-M12-05's *"no model involvement at all"* for templated queries is asserted **structurally**: a test walks the imports of `service.py` and fails if the query path can reach a narrator at all. **1083 pass** | The task was mostly deciding what the feature must decline to do, and every one of those decisions is a line somebody could reasonably delete while making the product feel better. That is exactly the set worth pinning with tests — and the deadlock proves the semaphore is load-bearing rather than defensive |

| **3.41** | **2026-09-15** | **An audit of what Phase 6's backend deferred, written down as O-5-O-14 before moving on.** Asked for after six tasks landed in a row, and the reasoning is sound: an unwritten deferral is indistinguishable from an oversight three weeks later, and this plan has been bitten by exactly that twice - five `IDEA.md` S19 deliverables and three drift items that had no task row, both found by checking rather than remembering. Every row was **verified against the code**, not recalled: grep for a read-only role, for any language handling in `app/assistant/`, for a cloud client, and for any frontend reference to the assistant at all. **Two are MUST requirements and neither was obvious.** FR-M12-06's `GRANT SELECT`-only role is not implemented - defensible, since BDR-005 removes the class it guards and the requirement itself calls it defence in depth, but it must not be ticked off without building it. FR-M12-09's Urdu answering is not implemented either, and is gated behind the frontend restructure rather than behind anything in M12. **The sharpest finding is O-7**: the whole of M12 has no user interface. Four endpoints work and nothing in `nigraan-frontend/src/` references any of them, so FR-M12-11's example chips and FR-M12-05's expected-duration indicator are *served on every response and displayed nowhere* - precisely the shape of the evidence-panel gap found at 3.31, caught this time before it aged. **O-14 is about the audit itself**: the drift register closes items three different ways, so counting what is outstanding mechanically returns 46 of 49, which is simply wrong | The request was to make later auditing easy, and answering it produced a finding that reading the code for any single task would not have: a module can be complete on the backend, tested, verified live, and reach nobody. Checking what a stretch of work *did not* do is a different activity from checking that what it did do is correct |

| **3.42** | **2026-09-15** | **Task 6.7 - the nightly backup, and a restore drill that was executed rather than scripted. Closes D23.** FR-M13-08 asks for the restore procedure to be *executed successfully at least once*, and the requirement is worded that way because the failure mode of backups is silent. **Running it found four defects that reading it did not.** *(1)* The backup could not write a byte: `/backups` is a named volume, Docker initialises one from the image's directory at that path - ownership included - and the image did not create it, so all three artefacts failed with `EACCES` under uid 10001. **The Dockerfile had already written this lesson down eight lines earlier, for `/run/secrets`.** *(2)* `pg_dump` is **17** against a server on **15** - `python:3.11-slim` tracks trixie now, and the comment claiming 15-for-15 was wrong. It emits `SET transaction_timeout = 0`, which server 15 rejects and ignores; the drill now tolerates that error **by name**, because the blanket *"errors ignored"* tolerance it replaced would equally have passed a restore that dropped a table. *(3)* `/backups/evidence/evidence/<id>/clip.mp4` - MinIO keys already begin with `evidence/`. *(4)* **The sharpest one: the clip check passed on a broken clip.** Opening a file and reading one frame proves it is an MP4 and nothing more - a real clip cut to 3% of its bytes still opened, still reported `201 frames` from the container header, and still handed back frame 1, because frame 1 is inside the first 20 KB. It decodes to the end now and compares counts: 3% fails at 2/201, 50% fails at 100/201, 95% passes at 183/201. **Two design decisions came out of the same reasoning.** Evidence is **mirrored** because FR-M13-08a's drill clause cannot be satisfied without it, and the mirror **propagates deletions** - FR-M05-04b destroys unblurred originals at 30 days, and an add-only mirror would have kept them another 28 on a disk built to be carried off-site, turning a retention guarantee into a retention claim. The backup therefore runs at **04:00, after the 03:30 purge**, and the ordering is asserted rather than commented | The test for the clip check is the one worth remembering. The obvious fixture - an MP4 written by `cv2.VideoWriter` - puts its `moov` atom at the *end*, so truncating one makes it unopenable and the test passes **against the bug it exists to catch**. It had to use a clip the estate actually produced. A green tick on an input that cannot produce a red one is the recurring hazard in this project, and this is the third time it has appeared |

| **3.43** | **2026-09-15** | **Task 6.10 - `SECURITY.md`, written against the code rather than against the design.** The requirements were spread across `SRS_v2.md` §6.4, `MODULES_v2.md`'s M01 risk table and BDR-005, and consolidating them was the stated job. **Checking each one against the implementation was the useful half**, and it found a MUST that had gone unrecorded through four phases: **NFR-SEC-4 asks for JWTs in HttpOnly `SameSite=Strict` cookies with CSRF double-submit, and the system uses Bearer tokens in `localStorage`** - the exact pattern the requirement exists to exclude. Recorded as **O-19**, for 6.0. Three smaller gaps became **O-20**: audit append-only is enforced by the application and not by grants, `openapi_url` is ungated where `docs_url` is gated, and there is no TLS. **Two rows came out better than expected by running rather than reading** - FR-M01-05's console unlock exists as `app/unlock.py` behind `make unlock`, exercised rather than assumed; and NFR-SEC-8's "AES-256 (Fernet)" is **the requirement's error, not the code's**, since Fernet is AES-128-CBC with HMAC-SHA256 and `app/core/crypto.py` had already said so | The instinct when writing a security document is to describe the system as designed, and that is the one version nobody can act on. Five of thirteen falling short is the finding; a document claiming thirteen of thirteen would have been worse than not writing it, because it is the file a reviewer trusts |

| **3.44** | **2026-09-15** | **O-18 closed - the suite runs to completion again, and the interesting part was how the failure read.** `pytest tests/` was OOM-killed at ~80% for long enough that nobody knows when it started. **The kill was never the dangerous part**: piped through `tail`, which is what anyone does with 1,283 progress dots, the shell reports the *pipeline's* exit code, so a killed run prints a plausible tail and exits 0 - it looks exactly like a pass, and that is how it survived. I reported the suite green from exactly that mistake earlier the same day before checking pytest's own exit code. **Two hypotheses were measured and both were wrong**: not leaked `cv2` handles, and not a single heavy file - 402 tests in one process pass and 464 are killed, so it is accumulation. `make test` now batches by collected test count and treats 137 as its own category. **The runner then failed its own standard**: it printed only each batch's summary line, so a red batch said *"1 failed, 210 passed, 1 error"* and left you to re-run eleven files for nine minutes to name it. Fixed with `-rfE`. Final state: **1,273 passed, 1 failed, 9 skipped**, all 1,283 accounted for, and the one failure is **O-21**, a local duplicated fixture rather than a repository defect | Three claims in this session turned out to rest on a pipeline's exit code rather than the program's. The general lesson is narrow and worth keeping: **`cmd | tail` reports `tail`**, and every "the suite is green" in this plan predating today was produced that way |

| **3.45** | **2026-09-16** | **O-21 closed - and the first two fixes I proposed would each have destroyed something.** The symptom was a flaky RTSP test; the visible cause was that `rtsp/fixtures/cam-01.mp4` and `cam-02.mp4` were byte-identical. Deleting the duplicate `cam-01.mp4` was safe and **did not fix it**, because `cam-02.mp4` remained and is genuinely busy footage sitting on a camera the fixture set designates as quiet. The next proposal - move or delete `cam-02.mp4` - was put to the user, and **grepping before acting found that `cam-02` is the face fixture**: `_probe_blur.py` states it serves footage with a real face in it, placed there deliberately in Phase 4 to prove FR-M05-03. Moving it breaks the blur probe; deleting it destroys an un-backed-up fixture. **The actual defect was in the test**, which hardcoded a camera that later acquired a role, so both tests now measure against `cam-04` and no data moved | Two lessons, and the second is the one worth keeping. The measurements corrected me twice: the synthetic busy scene scores ~10, not the ~3.7 `publish.sh` claims, and the problem was never a scale mismatch. But the decisive step was **grepping for other users of a file before touching it** - a one-line check that stood between an authorised cleanup and a broken probe plus an unrecoverable deletion |

| **3.46** | **2026-09-16** | **The cross-phase audit - and the headline is that the plan understated the build by 35 drift items.** Counting the drift register mechanically reported **45 of 49 open**; checking each against the running system found **10**. Every fix had been recorded in the decision log and no one had come back to strike the row, so the "current state" column still described conditions corrected phases earlier. **D25 is the clearest**: it read *"seven verb endpoints"* while the live OpenAPI schema exposed a single `POST /incidents/{id}/transitions` and the router carried a comment saying it had replaced them. **The method is the transferable part**: the OpenAPI schema for routes, `information_schema` and `pg_enum` for columns, enums and foreign keys, and queries against the estate's own data for whether a feature actually runs - *89 of 5,774 events carry a `client_action_id`* settles D26 in a way that reading `service.py` does not. **A citation-count pass was tried and abandoned**: scanning the source for requirement ids reports 144 requirements "referenced nowhere", 62 of them MUST, including `FR-M01-01` *authenticate users*, which has worked since Phase 1. That is a noise floor, and publishing it as a finding would have been exactly the failure the audit exists to prevent. **The sharpest real gap is D22**: there is no export module at all - FR-M10-09 has no code, no partial implementation, and no task row owning it | Closes **O-14**. The audit's own biggest gap is stated in `AUDIT_2026-09.md` §3 rather than hidden: the functional requirements have not been walked one by one, and the drift register plus the phase table is the coverage record. Being wrong in the safe direction - work done, paperwork lagging - still made the register useless for the one question it exists to answer |

| **3.47** | **2026-09-16** | **D24 was closed prematurely, and the audit found it while checking its own premises before starting 5.10.** The register said D24 closed at 3.37, whose log entry called `assistant_queries` *"the seventh and last of D24's missing ERD entities"*. Four of the seven exist. **`persons`, `person_sightings` and `model_evaluations` have no model file, no migration and no table**, and `incidents.person_id` does not exist - checked against `information_schema` with Alembic at head 014. **This is the opposite error from the 35 items closed at 3.46 and the more dangerous one**: those understated the build, this one claims work that was never done. Reopened, with the true state recorded. It changes the shape of **5.10**, which now has to create `persons` and `person_sightings` rather than fill them, and of **5.6**, which needs `model_evaluations` | The audit had just finished congratulating itself on the register being accurate. Checking the premises of the *next* task is what caught it - 5.10 needs `person_sightings`, so the first question was whether the table existed, and the answer contradicted the register. **A closure is a claim like any other and deserves the same check as an open item**; 3.46 verified the open rows and took the four closed ones on trust |

| **3.48** | **2026-09-17** | **Task 5.10's backend - Re-ID from schema to endpoint - and the two defects that only running found.** Migration 015, an IoU tracker whose job is *cost* rather than tracking (30 s of one person costs 15 embeddings, not 300), an embedder behind a factory that returns `None` rather than a stub, a Redis cosine index trimmed on every write, trail assembly with blind-spot markers, and two endpoints where **the subject is required by the contract** - a request without one is a 422 before any handler runs, and the OpenAPI schema says `required: true` so a generated client cannot express the guess. **Defect one: `person.box` is a `BoundingBox` of normalised corners, not a pixel `(x, y, w, h)` tuple.** Every unit test passed tuples because that is the shape the module documents, so the mismatch lived exactly where the two met - and because `observe` runs *before* the zone gate, it took every camera's detection down with a `TypeError` per frame while the estate silently stopped raising alerts. **Defect two: migration 015 added `incidents.person_id` to the database and not to the model.** The 78 assistant tests passed immediately after wiring `trail_summary`, which I read as evidence the change was safe; they exercise the narrator with constructed payloads, never `narration_payload` against a real incident, so the one path touching the new field was the one path they did not cover. It would have raised on every narration and every 06:00 briefing | Three lessons, and the third is the general one. **A green suite is evidence about what it covers, not about what you changed.** **Verifying the schema is not verifying the model** - I checked `information_schema` after 015 and called it done. And the test that caught the second defect was the *negative* one, written expecting to pass trivially: the cheapest test in the file found the most. Recorded **O-25** because 5.10 is complete and the feature does not exist for a user - there is no OSNet export, so the whole path is correctly and permanently inert |

| **3.49** | **2026-09-18** | **Task 5.5's aggregator, and a question that was worth measuring rather than answering.** The K-of-N window is Redis-backed per camera, reads K and N per call so FR-M03-05's *"without restart"* is structural rather than promised, and records FR-M03-05a's onset as **the first anomalous sample in the run** - not the escalation moment, because by then the event has been under way for seconds and anchoring evidence to *now* cuts a clip that starts mid-fight. **It also clears the window on escalation, which the requirement does not mention and reality demands**: without it the next frame still sees K anomalies and one event becomes ten incidents. Both mutations caught - `onset = at` failed three tests, removing the clear failed five. **The finding is D59.** `ai_config` shipped K=3, N=5 against an SRS that says 8/10, with no recorded reason, and the obvious move was to 'fix' the config to match the requirement. Measuring first showed the requirement is the part that does not fit: the median camera delivers **~6 samples per 15-second window**, so N=10 never fills and K=8 can never be reached. 3/5 was right and undocumented | Asked which of two numbers was correct, the useful answer was *neither, and here is why*. Changing the config to match the SRS would have looked like diligence and would have silently disabled Tier-2 escalation on every ordinary camera - a requirement satisfied on paper and a system that stopped escalating. **The measurement cost one query.** Caveat recorded in D59: it is synthetic footage, and the same numbers are owed from pilot cameras |

| **3.50** | **2026-09-18** | **Task 5.11 - the active-learning export, closing D22.** The audit found FR-M10-09/09a/09b with no code at all, while `SCOPE_v2.md` §9 asserted that *"every exported clip is a blurred copy"* of an export nobody had built. Each of the three requirements forbids a different shortcut, so each is structural: **dismissals-alone is refused**, not warned about - they are abundant (134 against 65 missed detections), cost nobody any effort, and a model trained on them learns to say *nothing happened*, which scores well on every metric except the one the system exists for; **the guard runs before any write**, asserted by walking the AST for call order rather than by behaviour, because "no file exists" is also what a crash produces; and **the unblurred original is unreachable**, proven both by AST and by grepping the produced JSONL. **Two defects in my own code, both found by tests.** The export window had no upper bound, so `now` named the output directory and nothing else - a test asked for an empty window in 2018 and got 243 samples. And the AST ordering test had its own bug: `ast.walk` yields the `Module` node, which has no `lineno`. **Then I repeated a documented mistake**: `/exports` mounted root-owned and the worker could not write it - exactly what happened to `/backups` at 3.42, whose fix is commented eight lines above in the same Dockerfile | Two things worth keeping. **A note is not a habit**: the `/backups` ownership lesson was written down carefully in task 6.7 and did not generalise, so the Dockerfile now says that *any* new named volume this image writes to belongs in that block. And **ruff's ASYNC240 caught a blocking `iterdir` in the new endpoint but could not see the identical blocking walk inside `/admin/backups`'s helper functions** - the linter sees syntax, not calls, so the older endpoint had been stalling the event loop silently. Both moved to `to_thread` |

| **3.51** | **2026-09-18** | **Task 5.8 - shadow mode, and the difference between a mechanism and a measurement.** A `--shadow` path has existed since Phase 3: it counted frames and wrote a log line per suppressed alert, which is enough to see the mechanism work and **not enough to measure anything**. SC-9 is *"≤ 2 unverified alerts per camera per 8-hour shift"* - a rate, and a rate cannot be computed from log lines that rotate. Migration 016 adds the `shadow_alerts` table FR-M10-07 names, **deliberately not a flag on `incidents`**: every query in the system would have had to learn to exclude shadow rows, and each one that forgot would leak a suppressed alert into somebody's evidence. **Proven live - 149 alerts recorded, zero incidents created.** Also corrected a citation `runner.py` had carried for three phases: the shadow branch cited **FR-M03-17**, which is the Tier-2 timeout requirement and has nothing to do with suppressing alerts | **The test failure was the finding.** Four tests failed because `observed_hours` returned 0, and the code was right - the fixture's `select(Camera).limit(1)` had picked the one camera offline since 2026-09-11. Chasing it exposed a vacuous pass: **a camera with no observed hours has no rate, and `alerts / 0` guarded to `0.0` made a blind camera the best-behaved on the estate**. Unmeasurable now fails rather than passes, and an empty report does not pass either. Second lesson, the same species as 5.10's Redis pollution: the live run used `config_label="baseline"` and so did two tests, which then counted 149 real alerts - `measure` is estate-wide by design, so tests scope by a unique label, which is what the column is for |

| **3.52** | **2026-09-18** | **Task 5.7 and the end of Stage 2 — the CPU half of Phase 5 is complete.** The event matcher is §9.1's rule and not a better one: a Hungarian assignment would maximise matches and score marginally higher, and the SRS specifies greedy-by-start because it is deterministic and **reproducible by hand from a table of timestamps**. A metric nobody can recompute is not falsifiable, which is the whole reason §9.1 exists. **Two clauses carry the honesty of every number this project reports.** One-to-one: twenty overlapping predictions across one fight score 1 TP and 19 FP rather than twenty TP and perfect recall - the second reading is what an operator experiences. Weighted rather than macro: ten `Fighting` found and one `Shooting` missed is 0.95 weighted against 0.50 macro, and macro would report half the system as broken. **The report refuses to produce a combined figure**, per EVAL_PLAN §2, and a test asserts no such attribute exists - because the pressure to add it is social rather than technical: somebody asks *"so what's the F1?"* and one line answers them | **Stage 2 is complete with two honest asterisks**, both recorded rather than implied: 5.10 is inert in every deployment until an OSNet export exists (**O-25**), and 5.5 is built but unwired because 5.4 produces the samples it counts. Also recorded **O-26**: `nigraan-ai/` runs pytest in CI and **no linter**, so the package computing every reported accuracy number has no error-class enforcement — noticed only because a stray executable bit surfaced while testing this task |

| **3.53** | **2026-09-19** | **Database-level security — and the check that changed what the task was.** Three requirements (FR-M01-02's RLS, FR-M12-06's read-only role, NFR-SEC-11's append-only audit) were all to be enforced by the database, and all three were **unimplementable as written**, which was proved rather than assumed: `nigraan` is a **superuser**, and superusers bypass both RLS and table grants. Measured before building — a deny-all policy returned every row, and `UPDATE` succeeded after `REVOKE`. Adding policies and revokes to that role would have produced **decorative security**: `pg_policies` populated, requirements looking satisfied, nothing enforced. Migration **017** therefore creates the roles first — `nigraan_app` (DML, no DDL, no superuser, no `BYPASSRLS`) for every running service, and `nigraan_readonly` (`GRANT SELECT` only) for the assistant. **O-5 and O-20(a) are closed and verified live**; O-23 is unblocked. Suite: **1,394 passed, 0 failed** with every service on the constrained role | **Running it found the one real consequence.** `pg_dump` failed on `alembic_version`, and the fix was not to widen the grant: a constrained role does not fail cleanly on tables it cannot read, it **silently omits them and exits 0** — a backup missing tables that looks complete. Backups and the restore drill now use the owner DSN, like Alembic. Also caught before it broke: `make migrate` runs through the API service's environment, which had just been switched. **And a mistake of my own worth recording**: the file-editing helper used through this session opened each file for writing — which truncates — *before* computing the new contents, and an assertion between the two left `app/assistant/router.py` at zero bytes. Recovered from git; the helper now computes first |

| **3.54** | **2026-09-19** | **FR-M01-03 completed, NFR-SEC-13 closed, and a linter that found its first bugs in the package it was not written for.** Three items, each small: the audit log now records all four events FR-M01-03 names (**O-24**), `openapi_url` and `redoc_url` join `docs_url` behind `DEBUG` (**O-20b**), and `nigraan-ai` gains the ruff configuration and CI steps it never had (**O-26**), with `test_lint_parity.py` to keep the two packages' rules in step — mutation-checked against seven kinds of drift, every one of which goes red. **The linter's real yield was in the backend, not the AI package.** Pointing the same ruff at the backend tree found **four `ASYNC210` errors and eight files the formatter would rewrite** — every one of them a file touched during this sprint. The backend's lint job has been failing on this branch and nobody looked, because the work was verified by running the suite and the suite is a different job. The `ASYNC210`s were real: `test_audit_completeness.py` called the synchronous `httpx` helpers inside `async def`, blocking the loop the tests run on; rewritten on `httpx.AsyncClient` and re-run live, 8 passed | **Two configuration traps, both found by running rather than reading the documentation.** `per-file-ignores` for `notebooks/**` does not silence the notebooks: ruff lints `.ipynb` cells, an ignore list of `["E","F","B","S"]` still leaves `I001` firing, and **`ruff format` does not read `per-file-ignores` at all** — it is a formatter, not a rule — so the format check wanted to rewrite 500 lines of a Kaggle transcript. And the fix for that, a plain `exclude`, **replaces ruff's built-in exclude list rather than adding to it**, which pulled the whole of a local `.venv` into the run — 15MB of findings from `pip._vendor`. `extend-exclude` is the one that means what it looks like. The backend carried the same latent `exclude`, hidden only because ruff honours `.gitignore` inside a checkout: protection from a different mechanism than the one that appears responsible. Both packages now use `extend-exclude` |

| **3.55** | **2026-09-20** | **Four backend items, and every one of them changed shape once it was run.** **D36** looked cosmetic — two foreign keys between `cameras` and `zones` under one name — and was not: `pipeline/health.py` used the singular, wrong-direction `cameras.zone_id` to answer **FR-M02-04a**, so the gate's *exit* camera consulted the guard post's arming schedule rather than the zone in its own frame, and a camera covering two zones could only ever consult one. Migration **018** makes the label `cameras.area` (free text, no FK), covering zones resolve from `zones.camera_id`, and **any** armed one escalates. The cycle, `use_alter` and the seed's two-phase insert are all gone. **O-13**: the probe now targets a Celery app with no task imports — worst case **14.9s against 19.7s**. **O-26 was incomplete**: `scripts/` is a third Python location no CI job linted, found because `run_tests.py` needed reformatting. **O-25**: OSNet exports, 558 parameters, 0 untrained, verified through the backend's own runtime — and the feature stays **off**, because the threshold does not fit the embedding | **Three measurements that contradicted what I expected, and one defect the data was hiding.** *(a)* I assumed O-13's cost was the task registry; `import celery` is **1.1s** and **`import redis` is 6.2s**, so the obvious rewrite would have been *slower* than what it replaced. *(b)* `EMBEDDING_DIM = 128` was commented as "OSNet-x0.25's native output" — it is **512**, and 128 is the last conv stage's channel count; the export's completeness guard proved it by failing on a `classifier.weight` shaped for 512 inputs. *(c)* torch's default exporter **ignored `opset_version=12`**, failed to down-convert while exiting 0, and wrote weights to a separate `.onnx.data` — so copying the `.onnx` alone, which is what anyone would do, gave a model that fails at load. *(d)* **`person_sightings` held 303 rows and `persons` 80**, in clusters of exactly 25 at the times of past test runs, every one carrying the fixture's hardcoded timestamp. Nothing had ever written a real sighting — `build_embedder()` has returned `None` in every deployment there has ever been — because the fixture cleared Redis and not Postgres. That is the **mirror of O-24's near-miss**, where an empty `audit_logs` read as "logout is not audited" and meant "nobody has logged out": absence in data is not absence of a feature, and **presence in data is not presence of one either** |

| **3.56** | **2026-09-20** | **The Re-ID embedding is 512-dimensional, where FR-M04-01 says 128 — a deviation decided on a measurement and recorded rather than quietly taken.** OSNet-x0.25's own output is 512: the architecture ends in an `fc` layer projecting the last conv stage's 128 channels up to it, followed by a BatchNorm. **The requirement's 128 is that channel count**, read off the wrong line. The only way to emit 128 is to remove `fc`, which also removes the BatchNorm — and that BatchNorm is what makes cosine distances mean anything, because pooled ReLU activations are non-negative with a large shared mean and cosine between them concentrates near 1. Measured on identical inputs, both variants fully pretrained: **128-D margin +0.0338 (558 params), 512-D margin +0.0917 (565 params)** — 2.7x better separation, cross-subject scores from 0.72 rather than 0.86. Re-measured through the exported graph, where the head-strip and resize also apply, the 512-D margin is **+0.1125**. `EMBEDDING_DIM = 512`, and `test_the_dimension_is_a_recorded_deviation` pins it with the reasoning so a future change has to be argued rather than typed | **Two things made this the right moment rather than a later one.** The switch is only free while nothing is stored — `index.py` enforces the width on every write — and `person_sightings` and the Redis index held nothing, which was itself only true because the 303 rows of test residue found at 3.55 had just been cleared. **And the test that would have hidden it**: `test_a_wrong_sized_vector_is_refused` matched the index's error with `match="128"`. At 512 that would still have found a number in the message and still raised `ValueError`, so it would have gone on passing for the wrong reason — a test that cannot tell which width it is guarding is not guarding one. It matches `EMBEDDING_DIM` now. The requirement's *intent* is an embedding that can tell two people apart; 512 serves it and 128 defeats it, which is the argument an examiner should be given rather than a silent edit. **And a claim of mine that the measurement corrected**: I wrote that at 0.75 "every pair matches". Counted against the exported graph it is **7 of 10** — the floor sits inside the unrelated band, not below it, which is a different and worse failure, because selective wrong links look like a working feature. Corrected in the code, the README and the start-up warning |

| **3.57** | **2026-09-21** | **FR-M01-02's row-level security, and five measurements that each changed the design.** *(1)* Both obvious ways to tell Postgres who is asking are wrong: `SET LOCAL` is **lost on commit** and plain `SET` **leaks to the next request** on the same pooled connection, so the actor is re-stamped on every transaction. *(2)* Wiring it to `get_db` gave an operator **0 of 2,901 incidents with a 200** — `get_current_user` had already opened a transaction to look the user up, stamped `ANONYMOUS`, and the handler reused it; `adopt()` re-stamps the live transaction as well as the context. *(3)* `FOR ALL` write policies would have **OR-ed into SELECT** and silently undone the guard restriction while `pg_policies` looked full. *(4)* **A row a guard can INSERT but cannot SELECT is a row they cannot UPDATE** — Postgres applies the SELECT policy when finding rows to modify — which broke the **panic button** (it inserts with `guard_id = NULL` so the alarm is not dispatched back to the presser, then updates to VERIFIED) and a guard **declining an assignment**, which nulls their own visibility mid-transaction. Resolved by *read as the actor, write as the system once the application has authorised*. *(5)* The stamping covered ORM sessions only, so `engine.begin()` was unstamped and an `UPDATE` **silently matched 0 rows** — then adding a second listener made every ORM transaction stamp twice. Counting which event fires for what showed `Engine` "begin" covers both kinds, and the ORM listener was pure duplication | **One observable change, and it is an improvement**: a guard reading or acting on an incident that is not theirs now gets **404 rather than 403**, because the row is invisible before any check runs. A 403 confirms the incident exists, so a guard enumerating ids learns which are real; 404 says nothing. Pinned in two tests so a future reader finding 404 where the handler plainly says 403 is told why. **And a mistake of mine, of exactly the kind this project keeps cataloguing**: my first mutation run reported GREEN on "RLS disabled" — a vacuous pass. Two causes, both mine: I ran concurrent `docker compose` commands while the loop was running, which broke its test runs, and the probe treated *absence of the word "failed"* as a pass, so a run that never started read as green. That is the piped-exit-code trap in a new costume. Re-run serially with a probe requiring positive evidence: 5 failed, correctly red |

| **3.58** | **2026-10-11** | **The phase-5 PR failed CI, and the cause was not phase 5's code but an undeclared dependency a library release exposed — with phase 5's tests waiting behind it.** CI died collecting `test_ai_config.py`: *"The SQLAlchemy asyncio module requires that the Python 'greenlet' library is installed."* Every 2.0.x release installed greenlet by default on x86_64; **2.1.0 (2026-09-24) moved it behind the `asyncio` extra alone**, and `pyproject.toml`'s bare `sqlalchemy>=2.0,<3.0` let CI resolve 2.1.4. The local images, whose dependency layer is cached until `pyproject.toml` changes, kept 2.0.x and stayed green. Fixed by declaring what was always true: `sqlalchemy[asyncio]`. **Then the second layer**: pytest stops at a collection error, so it had been hiding **46 phase-5 tests that need Postgres or Redis and carried no stack guard** (51 failure reports — five failed in the body and errored again in teardown) — the aggregator, Re-ID recorder and trail, shadow mode and export. Twenty-three older files guard with `live`; these were written and run inside the stack, so nothing ever asked. Guarded at the root fixtures through a new `requires_stack` fixture in `conftest.py`, so dependent fixtures inherit the skip and the pure-logic tests in the same files keep running in CI. Reproduced CI exactly in a fresh `python:3.11-slim` container with CI's install line — same error, same line — then **1,180 passed, 276 skipped, 0 failed**, and ruff 0.17.0 clean | **One more CI failure was a real bug of mine, and CI was the first place it could be seen.** `app/tasks/healthprobe.py` (O-13) fell back to `redis://redis:6379/0` beneath a comment claiming it matched the app, which defaults to `redis://localhost:6379/0`. Every container sets `REDIS_URL`, so inside the stack both read the variable and `test_the_probe_and_the_real_app_share_a_broker` passed; CI sets nothing and the test, correctly, failed. **And the stack had never been one environment**: `api` ran 2.0.54, `worker` and `beat` 2.0.53, `triage` and `pipeline` 2.0.52, because each service builds its own image and only some were ever rebuilt — my own `docker compose build api` on 09-19 among them. All six now run 2.1.4. **And 2.1 was not only a packaging change.** With the whole stack moved to 2.1.4, the live suite broke a guard **declining an assignment** with a 500: *new row violates row-level security policy*. `session.execute(text(...))` autoflushes pending ORM changes on 2.1 and did not on 2.0 — measured on both — so entering `system_scope` flushed the guard's pending `guard_id = NULL` *before* the SYSTEM stamp ran, and wrote it as the guard. The stamp now executes on the connection, which does not autoflush on either version, and `system_scope` flushes before handing the identity back. `test_stamping_the_actor_does_not_flush_pending_changes` pins it, mutation-checked. The general lesson is about where tests are run rather than how they are written: **a test only ever run in the environment it was written in has never been asked what it assumes.** Recorded **O-28** for the missing lock file — had there been one, 2.1 would have arrived as a deliberate upgrade with this suite run against it, instead of as a CI failure on an unrelated PR |

| **3.59** | **2026-10-14** | **The frontend restructure is planned, and its completeness is checked by the build rather than trusted.** `docs/FRONTEND_PLAN.md` records the approved design direction — warm-graphite dark theme where colour carries meaning only (red reserved for CRITICAL, LOW deliberately neutral), Archivo + IBM Plex Mono + Noto Nastaliq Urdu, all self-hosted so the console works partitioned — plus guardrails enforced in code (Tailwind's default palette removed, raw hex rejected by lint), measurable quality gates, ten phases (6.0a–6.0j), the backend work they need (B0–B10, starting with O-28's lock file and O-19's cookie auth), and **a matrix placing every one of the 247 SRS requirements and all 43 API routes**. `test_frontend_plan_coverage.py` fails CI if a requirement or route is unplaced, if the plan lists one that no longer exists, or if a status leaves the vocabulary — five mutations, all red | **Covering the whole SRS rather than the obviously visual rows was the point, and it paid immediately**: classifying all 247 mechanically surfaced **eight M10 model-performance requirements** — per-class P/R/F1 with pass/fail, confusion matrix, three test sets, scene-bias ablation, version history, per-zone alert rate, dismissal trend — that the hand-written roadmap had left out entirely, and two constraints it had not stated: NFR-POR-2's **1280×720 minimum** and FR-M13-09's status page being readable by **every** role. 157 requirements have a UI surface (120 ready, 37 waiting on a backend item); 90 do not. Measured the approved palette before recording it: main text 13–15:1, every state colour above 4.5:1 except CRITICAL on the raised surface at **4.3:1**, which F0 resolves |

| **3.60** | **2026-10-15** | **B0 — the lock file — and, found while verifying it, the reason every Python process in the stack started slowly.** `nigraan-backend/requirements.lock` pins 98 packages, generated with `pip-compile` inside python:3.11-slim and **seeded with the versions the 1,443-test suite had just passed on**, so it records what was verified rather than what resolved that day. CI and the Dockerfile install it, then the project with `--no-deps`; `make lock` refreshes it; `test_dependency_lock.py` fails CI if a dependency is declared but unpinned or pinned outside its range — three mutations, all red. All six images rebuilt from it with **zero package differences**, and a from-scratch run of CI's new install path passed **1,199 / 0**. **O-28 closed.** **Then four services showed unhealthy** on the rebuilt images. They were working — the worker was processing its escalation tasks — but their probes timed out, and a bare `python -c pass` took 4.4 s in the worker image against 0.5 s in stock python:3.11-slim. The image, not the host and not the lock: the base image strips all bytecode, `PYTHONDONTWRITEBYTECODE=1` and a non-root user stop it ever being cached, and the editable-install hook imports four stdlib modules on every start, all compiled from source. Precompiling in the install layer took the probe to **3.4–3.7 s under 464% pipeline load**. **O-13 closed** | **The latent cost had been mistaken for something else twice.** 3.55 measured `import redis` at 6.2 s and concluded the library was heavy; most of that was the standard library being compiled underneath it. The probe's "floor" was the same thing. It only became visible because a loaded host pushed it past a timeout — on the day the lock was being verified, which made the lock the obvious suspect. **Comparing against a stock container is what separated them**: a bare interpreter there took 0.5 s, so the cost lived in the image. **And a mistake of mine**: I marked B0 done in both plans *before* checking the recreated stack's health. The lock was not at fault, so the record stood, but the order was wrong — health is part of verifying an image, not a step after declaring it good |

| **3.61** | **2026-10-16** | **F0, the design language, signed off.** `docs/DESIGN_SYSTEM.md` records every decision and its reason; `src/design-system/` holds the tokens for both themes, self-hosted fonts, nine primitives and a development-only `/design` specimen rendering them on real `IncidentOut` data. **Measured, then guarded in CI:** every text token clears 4.5:1 and every control border 3:1 in both themes, and only CRITICAL may be red (`tokens.contrast.test.ts`); no em or en dash in any interface string (`copy.test.ts`); a looping CRITICAL siren starts at half amplitude and never exceeds full (`sound.test.ts`). axe-core found **0 violations** (WCAG 2.2 AA) in both themes and with the CRITICAL dialog open. **Found on the way:** the plan's CRITICAL red failed AA on the raised surface (4.25:1, now `#E7555A` at 4.63); light HIGH and MEDIUM failed on their own badge tint (4.11 and 4.15), caught by the contrast test; a reduced-motion rule scoped so it would have skipped the whole app; browsers silence alert audio after a reload of a signed-in console (F2 must arm it); `index.html` loads Google Fonts from a CDN, against NFR-PART-1 (F1 removes it); and the SRS contradicts itself on HIGH's sound (FR-M07-03 chime, NFR-PART-4 siren), decided as chime on arrival and the escalation siren if still pending after 60 s | **Measurement proved the design correct; only the review showed whether it was right.** Every ratio passed, yet the first typeface read as the generic pairing of generated designs and the first sounds as too loud to live with over a shift. Both changed on review: Atkinson Hyperlegible won a side-by-side test on lookalike characters (`cam-01` and `cam-0l`), and the sirens lost 12 dB of the 2 to 4 kHz energy that makes alarms grating while keeping their patterns. The numbers and the review that changed them are both on the record |

| **3.62** | **2026-10-16** | **B1, the web session on cookies, closing O-19, and two older defects it uncovered.** `/auth/session` signs the web console in, restores and refreshes the session and signs it out, setting the access and refresh tokens as `HttpOnly`, `SameSite=Strict` cookies; the body carries the user, the CSRF token and the access expiry, never a token. FR-M01-09's double-submit check sits in `get_current_user`, so every protected state-changing route has it the moment it requires a user, and a refusal is audited as `CSRF_REJECTED`. The mobile app keeps bearer tokens and `/auth/login`. **Defect 1: `/auth/refresh` revoked the presented token and never issued a successor**, so the client kept a dead refresh token and every session ended about thirty minutes in. It now rotates (FR-M01-07), claiming the token atomically with `GETDEL` and recording it as superseded; a superseded token presented again after a 20-second grace is treated as theft and revokes every session for the user (OAuth 2.0 Security BCP §4.14.2). **Defect 2: signing out only cleared the tab**, leaving the refresh token live for seven days. The socket handshake accepts the session cookie, with `SameSite=Strict` and the `Origin` allow-list against cross-site WebSocket hijacking | **The browser tests found what the unit and API tests could not**: a signed-out page's reload check (three auth calls) finished after a quick sign-in and signed the new session straight back out. A session epoch now makes a stale failure inert, and a page with no CSRF cookie skips the check, which also stops every anonymous page load spending three requests of the per-IP auth budget. 23 backend tests run against the live stack, the full backend suite green, 157 frontend tests and 4 browser journeys |
| **3.63** | **2026-10-21** | **F1, the foundation, done: the app shell, and the two backend gaps it exposed (B12, B13).** Every screen now sits under one status header (FR-M07-11): the connection read from the socket itself, the pending count asked of the server, the time in Pakistan, who is signed in, the theme and sign-out. Navigation lists only the screens a role may open and every route checks the role again (FR-M01-02); each screen has an error boundary; loading, empty, error, offline and stale states are built once; screens load on demand, taking the sign-in download from 444 to 178 KB gzip under a 200 KB budget that CI enforces. **B12: nothing on the server knew whether the internet link was up**, so the partition banner FR-M07-11 and NFR-PART-3 require had nothing real to show; the legacy console's offline banner was a local toggle with a hard-coded count. A Celery beat task now probes the uplink every 15 seconds, down after two failed rounds and up after one success so a single lost probe does not flash the banner, keeps the state in Redis, broadcasts `system:uplink` on a change and serves `GET /system/status`. **B13: the persistent banners needed counts the API could not give.** `GET /incidents` gains `notification_failed`, `unassignable` and `open`, so the NOTIFICATION_FAILED (FR-M06-11) and UNASSIGNABLE (FR-M06-04b) banners count every affected incident. **Revocation reaches an open console inside FR-M01-13's five seconds**, shown in the browser with a real revocation: a rotated refresh token replayed after the grace window. Re-authorisation (FR-M01-14) is tested with the socket faked | **Both banners looked buildable from the client alone, and neither was.** The legacy console shows what that produces: it counted pending alerts within the 100 incidents it had loaded, 60 against a true 1,846, the page-limited count B13 exists to prevent. The unit test for socket recovery first passed its sign-out case for the wrong reason (jsdom's `AbortSignal` broke every request before it was sent, and any failure signs out); it now asserts the server refused both calls. **A sign-in froze the API**: the bcrypt check ran inline in the async handler, so `/health`, every socket handshake and every live alert waited 1.1 s behind each sign-in under the demo load; it runs in a worker thread now (bcrypt releases the GIL), the worst wait is 0.3 s against a 50 ms baseline, and a test fails if the check returns to the event loop. 176 frontend tests, 13 browser journeys and 17 backend tests against the stack, plus 101 auth, session, socket, rate-limit and revocation tests after the sign-in fix; ruff, types, lint, format and the plan coverage check green. **O-29 opened**: reading the sign-in path for the stall showed an unknown email is refused without a bcrypt run, so response time reveals which emails have accounts. Carried forward: B2's account changes must call `revoke_sessions` (F5); the legacy console's own header goes in F2 |
| **3.64** | **2026-10-21** | **F1 reopened for a close-out, and six defects in its own work fixed before it may close.** A review of what F1 left found that its browser suite could not pass reliably on the machine it runs on, and why. **The revocation test signed other tests out**: it revokes every session of the shared operator account, which eight other tests used, so two workers could collide; it now revokes the society manager, which no other browser test uses, and its first test fails if one ever does. **The suite signed in about ten times a run**, each a cost-12 bcrypt check measured at up to 11 s under the demo stack's load against a 10 s wait; tests not about signing in now reuse one session per account per worker, replaced after ten minutes so no page ever rotates a shared refresh token, and the rest wait for bcrypt: 14 of 14 in 1.9 minutes at 60 to 84% CPU, where it had taken up to 8.4 minutes and failed five sign-ins. **Socket recovery could be skipped**: one 30-second limit covered refused handshakes and server-side closes alike, so a revocation shortly after an API restart never reached the console (FR-M01-13); closes now have their own limit and a close during a renewal gets one more check. **The partition banner's live path** is now tested from the Celery task's real probe through Redis and the emitter to a real socket, and from the event to the banner in the browser. **The residual 0.3 s sign-in stall was contention**: 31 to 44 ms on a quiet machine against an 11 ms baseline. **O-29 closed**. **The full backend suite, run for the first time since 3.63, found two more**: B12's Beat timer was missing from the test that asserts the whole schedule, a 3.63 regression its targeted runs missed, and the new live uplink test's listening target existed only inside the API's container, not in the one-off container `make test` uses; both fixed | **A suite that fails on load teaches people to ignore it**, and this one had started to: its failures looked like the product and were the harness. Each fix was shown failing first where it could be (the recovery test, the banner test with the listener removed, the O-29 test). Decided with the user that every defect in a phase's own work is fixed in that phase, and what belongs to a later one is written into that phase in `FRONTEND_PLAN.md` rather than left in a log. The order of the phases after F1 is to be reviewed before F2 starts |
| **3.65** | **2026-10-21** | **F1 signed off, and the rest of 6.0 re-planned by user journey.** The user accepted the shell and closed F1; the sign-in, judged too plain on review, is redesigned as the first scene of the next phase. The phases after F1 now follow the people who use the system, in the order they meet it: **F2 set up and run the estate** (the administrator creates the accounts, adds the cameras, draws the zones, sets the AI, then runs the estate), **F3 respond to an incident** (operator, command and guard, detection to resolved), **F4 when things go wrong** (undo, recall, escalation, decline, panic, partition, camera loss), **F5 investigate and report** (trail, unmask, search, report, the assistant) and **F6 review and improve** (briefing, analytics, model performance). F7 is retired into F3 and F4; the IDs are kept so the 247 requirement rows and 48 routes could be re-mapped in place, each by hand, with a check that refused any row left in an old phase. The re-plan's backend check found three gaps the plan did not list, now `FRONTEND_PLAN.md` B14 (no stream address for live video, D35), B15 (the assistant answers only in English, O-6) and B16 (no empty-estate start for the setup journey); B3 now also publishes the camera topic the pipeline already listens for | **The first order was by module, and the product is a story across modules**: a detection answered by an operator, dispatched from the map and resolved on a guard's phone could not be shown until the mobile phase, ninth of ten. Ordered by journey, every phase ends in a scene someone can watch, which is also the order the demo is told in. Of the two journey orders weighed, the user chose real-life chronology (setup first) over risk-first (the response loop first): it costs the first phase five missing endpoints, and buys a demo that starts from an empty estate |
| **3.66** | **2026-10-22** | **F2's first scene, the sign-in, and a refresh that no longer loses the session (B17).** The sign-in sets the camera frame's dark panel beside the form: the name in Nastaliq, and a plate of live facts from the public discovery document (which system this is, whether its server answers) with the time in Pakistan. Chosen on review over a one-column layout. Its browser run found an older test reloading a page mid-refresh, and behind that race a real defect: the server rotated the token, the browser never stored the successor, presented the old token and was signed out. Inside the 20-second grace a token now gets its unspent successor back, with a fresh access token; a spent successor leaves the old token refused, and a replay after the grace still revokes every session | **The resend keeps theft detection whole**: a thief inside the twenty seconds receives the same successor as the owner, the two then race to spend it, and the loser's next attempt is a replay like any other. Issuing a second successor instead would have given a thief a branch of their own. The alternative of doing nothing cost a real user their session at a reload, rarely but for no reason they could see |
| **3.67** | **2026-10-22** | **Sign-in hardened by requirement (SRS v2.6), before the accounts screen is built.** A review of sign-in security, asked for by the project lead, found it strong against guessing and theft (cost-12 bcrypt, the per-IP budget before any lockout, equal timing for unknown and real accounts, `HttpOnly` `SameSite=Strict` cookies with CSRF, rotation with replay detection, revocation inside five seconds, every attempt audited) and weak on how long a session lives and on the powerful roles: an open page renewed itself indefinitely, a closed browser resumed for seven days without a password, the administrator and security command signed in with a password alone, and nothing set a password's length. Adopted, and placed in `FRONTEND_PLAN.md` F2 as backend items B18 to B21: a **TOTP second factor for `ADMIN` and `SECURITY_COMMAND`** with recovery codes and a console reset (FR-M01-12, COULD to MUST), **sessions that end twelve hours after sign-in** (FR-M01-16), **idle sign-out after fifteen minutes for desk roles** (FR-M01-17) and **password rules** (FR-M01-18); the guard app's biometric re-login raised to MUST with an app lock (FR-M01-11, F3); **HTTPS on the LAN** (NFR-SEC-7, O-20(c)) confirmed for before any pilot | **Two scoping choices carry the reasoning.** The operator console is exempt from idle sign-out: an operator watches without touching, and a quiet console signed out stops delivering alerts at night, so the twelve-hour limit bounds it instead. The second factor is required of the two roles whose compromise costs most (configuration and unmasking), not of operators on a shared guard-room PC who may not carry phones on duty. HTTPS waits for deployment because it changes no screen, and would put certificate warnings into every development cycle |
| **3.68** | **2026-10-22** | **F2's accounts screen, and the two rules it settled (SRS v2.7).** The administrator creates, edits, locks and unlocks, deactivates and reactivates accounts and sets new first passwords, on `/admin/users` (B2) with the password rules (B21). **A password an administrator sets must be replaced** at the person's next sign-in, and until then the server refuses them everything but restoring the session, signing out and changing the password, the socket included (new FR-M01-19). **Accounts are deactivated, never deleted** (FR-M13-02 amended): no `DELETE` route exists. Both decided with the project lead before the build. A session issued straight after its owner's others were revoked would have been refused for up to a second, since the revocation epoch is rounded up; the fresh token now takes the epoch as its issue time. `alembic check` had failed since migration 015 (an index the model never declared), found and fixed while checking migration 020 | **The refusal lives in the dependency every protected route runs**, as the CSRF check does, so a route added later is covered without anyone remembering, and a page that skipped its redirect still gets nothing. The administrator's lock is its own column rather than a far-future `locked_until`, so the automatic pause after wrong passwords and an administrator's decision are never read as each other, and the sign-in says which one it is |
| **3.69** | **2026-10-22** | **F2's accounts screen revised on the project lead's review (SRS v2.8).** **Badge numbers become staff IDs** (FR-M13-02a, migration 021): a sequence and `next_staff_number()` give `NG-0007` at creation, role-neutral, unique, never reused or edited, with existing accounts renumbered by creation order; `GET /admin/users/next-badge` shows the likely next one on the form. **The administrator gains a home** (FR-M13-16) at `/admin`, with accounts at `/admin/accounts`. **A console password reset** (FR-M01-05a, `make reset-password`) covers the only administrator's forgotten password, which nothing could reset. **Composition rules declined** with the lead (FR-M01-18 clarified); the generated password grows to 16 characters with a digit. **Found on the way: `make unlock` never cleared the Redis failure count** (FR-M01-05), because it imported `redis_client` before `init_redis()` bound it; fixed in both console commands, with a test shown to fail without the fix. The accounts screen gains a `Select` control, a status filter, quieter states, a row menu and banners in the page's column | Asked for by the lead on reviewing the screen; the badge must not depend on role because roles change, and the recovery gap was found while answering whether losing administrator access could block the system |
| **3.70** | **2026-10-22** | **F2 scene 3, signing in safely (B18, B19, B20), built while the project lead was away; their review pending.** A password sign-in starts a **session** (`app/auth/sessions.py`) whose id every token carries; the server refuses any request or refresh past **twelve hours** (FR-M01-16) and, for administrator, command and manager web sessions, past **fifteen minutes without reported interaction** (FR-M01-17), with the page warning before each. **TOTP** for administrator and command (FR-M01-12): RFC 6238 written out and checked against its vectors, enrolment confirmed by a first code, hashed single-use recovery codes, codes accepted once, a wrong-code limit, `make reset-totp`, and an administrator's reset (SRS v2.9). The live tests sign in through `tests/signin.py`, which computes codes from the development secret | Adopted at SRS v2.6; the decisions taken in the lead's absence are listed in `FRONTEND_PLAN.md` §6 F2 scene 3 for review |
| **3.71** | **2026-10-22** | **F2 scene 4, cameras (B3, B11), built while the project lead was away; their review pending.** The camera registry's writes and Test Connection (one frame over FFmpeg, a deadline, `rtsp://` only, the address never echoed), each change published on `config:pipeline`; the pipeline now also restarts a camera whose stream changed. **Two gaps found:** FR-M02-03's sub-stream preference had no sub-stream address (migration 023 adds one, ingested when preferred), and `cameras.last_heartbeat` is written only on a health change, so `GET /cameras` now reports the pipeline's live snapshot instead. The seed's names lose their em dashes | B3 and B11 as planned; the two gaps were found by looking at the screen |
| **3.72** | **2026-10-22** | **F2 scene 5, zones, built while the project lead was away; their review pending; D38 closed.** The zone editor rebuilt in the administrator's screens over each camera's current frame, carrying over the legacy canvas's normalised geometry and validators: draw, edit, remove, hours that say when they run past midnight, priority and the guard-zone flag. Its first real-browser session found nothing wrong: the stored polygon lands within 1% of the clicks and the pipeline reloads its zones within seconds. "Tripwire" in FR-M07-09 read as the zone rule itself (BDR-003), so no line-crossing feature was added | D38 had waited since 3.6 for exactly this pass |
| **3.73** | **2026-10-22** | **F2 scene 6, AI settings, built while the project lead was away; their review pending.** The AI configuration's screen, in plain words, marking the four settings that act today apart from those stored for components not yet built. **Saved is not applied:** the pipeline now records the version of `ai_config` it applied after each reload (`pipeline:ai_config_applied`), and `GET /admin/ai-config` reports whether a pipeline is running and has applied the stored version; a live test shows a real change applied within FR-M13-05's five seconds. Cloud generation's switch carries the server's own disclosure. Building it put a syntax error in the pipeline briefly (a constant inserted between a decorator and its class), caught by the pipeline's crash loop before anything else ran | FR-M13-05 and FR-M12-13; the acknowledgement makes "applies within 5 s" something the page can show rather than assert |
| **3.74** | **2026-10-22** | **F2 scene 7, running the estate (B4, B5), built while the project lead was away; their review pending.** The plain status for every role on `/system/status`, the administrator's service health on `/admin/health` (each service judged by the signal it already gives off: a heartbeat, a probe's time, a consumer group, a ping; no Docker socket), backups on the same page, and the audit log browser with CSV, its export audited. **B10 deferred** with FR-M13-14 (SHOULD): a restart from the browser needs the Docker socket, root on the host. **Found:** FR-M13-07's SMS to administrators has no watcher, recorded as B22 for F4 | F2's last scene; the restart deferral and B22 are listed in FRONTEND_PLAN §6 for review |
| **3.75** | **2026-10-22** | **F2 meets its exit, built while the project lead was away; their review pending.** B16's empty estate (`make empty-estate`). The exit journey ran on an empty estate stood up beside the development stack (its own database, Redis index, API, pipeline and dev server, removed afterwards, so the development data was never touched): authenticator set up at the first sign-in, accounts made, a camera healthy within a minute, a zone the pipeline loaded, the status page. `DEMO_SCRIPT.md` 1.5 adds §1.5 from the run. Everything decided in the lead's absence is listed per scene in `FRONTEND_PLAN.md` §6, and what to test and commit in §12 | F2's exit criteria; the separate estate kept the lead's own test data intact |
| **3.76** | **2026-10-22** | **F3 meets its exit, built while the project lead was away; their review pending; D35 closed.** The operator console rebuilt (camera wall, the queue in priority order built from the socket's own events, the CRITICAL dialog and HIGH banner with their sounds, two-step verify and dismiss with bounded reasons, dispatch with the nearest guard, recall, the keyboard), the legacy console deleted. The grid's frames come over the console's one socket, HLS only for the full-size camera (B14, M07-R1): **a grid of HLS streams took the browser's six connections per server and the operator's verify waited behind video**, found in the first browser run. The command console on the estate's own vector tiles (no outside tile server), pins counted over every open incident (B23). The guard app rebuilt: English and Urdu from the first screen, right to left, secure-store tokens, the fingerprint, a five-minute lock, duty, assignments by LAN socket acknowledged back (B25), accept, decline, on scene, resolve with the outcome, GPS every 30 s. **Found:** a dispatch waited up to 30 s for the notification sweep against FR-M06-12's ten (B24, a drain started at once; 0.35 to 0.66 s measured after); the frontend's typecheck command had been checking nothing (`tsc -p .` on a references-only config). The exit journey: detection verified and dispatched by keyboard alone, resolved on the phone. Decisions taken in the lead's absence are listed in `FRONTEND_PLAN.md` §6 F3; still to measure on a quiet machine, the grid's 5 fps (about 2.3 delivered at a load of 28) and FR-M06-07's 500 ms | F3's exit criteria; B24 is the first FR-M06-12 measurement end to end, which is what found it |
| **3.77** | **2026-10-22** | **F4 meets its exit, built while the project lead was away; their review pending.** Undo held for ten seconds before the dismissal is sent, never written and reversed; reopening a day's dismissals with a reason; the server's escalations on screen (the unattended siren and banner, the auto-assignment); the guard app's outbox (every step kept with its state and sent on reconnection, 3.9 to 11.4 s measured, applied once); the partition banner on the phone; a colleague's panic on every phone; coverage on the status page; the missed-event report. **Found:** the 90-second auto-assignment never told the guard (B27); a panic reached one colleague, not every guard on duty (B28, FR-M11-07a); and the first click after a reload could land on the wrong control, because arming sound removed a strip on `pointerdown` and moved the page under the pointer. The full backend suite at F3's exit (1,549 passed) turned up fifteen failures, all in tests: a fake camera without F2's sub-stream fields, and evidence tests that assumed a clip and fetched a URL signed for the browser. **B22 deferred** (no SMS provider; no notification path outside incidents) and **B26 waits for Tier-2** in the pipeline. The exit: the uplink cut while an incident was open, the banner on both screens, the dispatch on the phone in 2.5 s over the LAN | F4's exit criteria; the decisions taken in the lead's absence are listed in `FRONTEND_PLAN.md` §6 F4 |
| **3.78** | **2026-10-22** | **F5 meets its exit, built while the project lead was away; their review pending.** The incident's record (evidence, the trail built to its API and honest while re-identification has no model, the response log with its phases), unmask behind an audited reason, search across every incident (B7), the assistant's page with cited answers, usage and the briefing, answers in Urdu for Urdu readers (B15, closing O-6's frontend half), and the A4 report through the browser's print. **Found:** the narrator was keyed by outcomes guards never record, so every resolved incident read "The guard recorded NOTHING_FOUND."; FR-M12-05's limitation was not stated in the interface; and the assistant's text carried em dashes. **B8 deferred** with nothing to unlink until O-25, and **FR-M11-12 deferred** where it conflicts with the design that guards are not shown footage. The exit ran on the robbery F3's exit resolved | F5's exit criteria; the decisions are listed in `FRONTEND_PLAN.md` §6 F5 for review |
| **3.79** | **2026-10-22** | **F6 built, while the project lead was away; their review pending.** The manager's review on B6 (the heatmap on the estate's tiles with a class filter, trends by hour, weekday and month with peaks, patrol planning by counts and recency with no risk score, the A4 summary), the heatmap toggle on the command map, the briefing at the head of the review, and the AI's record on B9 as far as the estate records it: the funnel, shadow-mode false alarms per camera per shift against NFR-ACC-5, alerts per zone, dismissals by day flagged above 30 %, the missed reports, the exports. **The exit's model-performance half waits for 5.1 to 5.4**: no evaluation run exists, the screen says so and quotes SRS §9.1's rule, and the evaluation rows stay `needs B9`. **Found:** a summary headed 90 days printed 30 days' numbers when printed during the window change (`data` against `currentData`) | F6's exit as far as it can be met; decisions in `FRONTEND_PLAN.md` §6 F6 |
| **3.80** | **2026-10-22** | **F8 and F9 built, while the project lead was away; their review pending. 6.0's phases are all built.** The project page (`/project`, open to anyone, every figure measured). The hardening: axe clean on every screen for every role; the consoles signed in at 1.2 to 1.9 s from a cold cache with the pipeline stopped, about 2.05 s with it running on the same CPU, to measure again on the site's mini-PC; Chrome, Firefox and Edge at 1280×720; visual baselines for the specimen and the project page; reduced motion. **Found:** spinners flickered under reduced motion and the map still flew; the consoles fetched their code only after the session check; 27 requirement rows and 7 route rows still `todo` after F2 and F3; and **the API takes a client-written `X-Forwarded-For` as the caller's address, for the audit log and FR-M01-04's per-IP limit**: the deployment notes have the proxy overwrite it, and the API-side fix is for review | 6.0 built to its exits, with phone checks, evidence boxes and re-signing, B9's evaluation and B26 open; deployment notes in `FRONTEND_PLAN.md` §6 F9 |
| **3.81** | **2026-10-18** | **F2 scene 2 revised again on the project lead's review: counts on the tabs, no overview.** Each administration tab counts what needs the administrator there (accounts locked or paused, cameras offline; a dot for the internet link down), the header's *Admin* tab their total, and `/admin` opens *Accounts*, which names a role nobody holds. FR-M13-16 revised in SRS 2.10. Sign-in's link to the project page removed on the same review | The overview repeated the tabs; a count on the tab is seen without opening a page |
| **3.82** | **2026-10-29** | **The learned path is wired, and the model swap is one file per tier.** **5.5** closed: `learned_path.py` feeds every non-skipped frame to the motion-stack history and the 16-frame clip, scores Tier-1 only on frames that passed all three Bouncers (FR-M03-02), votes K of N in Redis, and runs Tier-2 as its own task so the frame loop never waits on it. **5.4's code** landed with it: `OnnxScreener` (one logit or two, sigmoid or softmax) and `VideoMAEClassifier` (`NTCHW` or `NCTHW`, label order from the manifest), both behind the existing factory, which now also falls back on a file that is present and will not load. **FR-M03-17 exactly**: timeout, error, a clip not yet full, or no loaded model — the scripted classifier counts as none — publish `UNCLASSIFIED` with the aggregator's anomaly share as confidence. Tier-2 holds a process-wide `threading.Lock` released by the worker thread, because an ONNX `run()` cannot be interrupted and an asyncio semaphore would have let a second inference start beside the abandoned one. TIER1/TIER2 now reach `gatekeeper_metrics` and the funnel endpoint (`FUNNEL_ORDER`). A generic export contract (sidecar manifest, `nigraan-ai/training/model_contract.py`) was written for the models still in training — **superseded at 3.83 and removed**, because the delivered models brought recipes of their own. **D60** recorded. 39 new backend tests; the four end-to-end ones run against the real Redis | **The models are being trained on Kaggle in parallel, so the contract had to exist before they did.** An `.onnx` file records shapes and nothing about what to put in them: a Tier-1 trained on stacks whose baselines counted *decoded* frames, deployed on stacks counting *sampled* ones, loads and runs and is wrong on every frame. **And publishing stub escalations would have been the flood 3.5's runner note refused**: with `LEARNED_PATH_PUBLISH=auto` the heuristic path runs, counts and logs, and the operator queue only hears from the learned path once a trained Tier-1 is loaded |
| **3.83** | **2026-10-29** | **The trained models are in, and the pipeline feeds them exactly as they were trained.** Tier-1 v3 and Tier-2 v4 arrived from Kaggle as bundles — `.onnx`, the notebook's config, and a reference inference script — and **neither matched the contract 3.82 had written for them**. Tier-1 resamples to 10 fps *by timestamp* and stacks three motion channels at offsets 2/5/10 with gain 4 and a blur, no raw frame (**D63**), normalising inside the graph; Tier-2 resamples to 8 fps, takes 16 frames at stride 2 on a person-centred crop resized with PIL, and has **three** classes (**D61**). So the recipe is now read from each model's own config, both buffers take every decoded frame with its timestamp, and **`tests/test_model_parity.py` runs the reference scripts beside the pipeline**: byte-identical stacks, identical resampling, element-identical Tier-2 tensors, probabilities within 1e-5 on the real model — three preprocessing mutations, all caught. **One deliberate departure from the reference**: its 10 fps counter starts at zero, which with wall-clock timestamps would accept every frame for decades; the builder anchors to the first frame. Tier-2's crop uses Bouncer 2's boxes rather than a second detector pass. **Migration 024** moves `ai_config.tier1_confidence` from the 0.50 placeholder to the model's calibrated **0.10** (recall ≥ 0.95; at 0.50 it is 0.80) — only where the row was untouched — and the runner warns at boot when the applied value and the calibrated one differ. `uncertain_below` publishes as `UNCLASSIFIED`. **Measured, and over budget: 2.4–3.1 s per Tier-2 window** on this host (**D62**), so the timeout is 4 s. `models/yolov8n.onnx` was absent on this machine, so nothing could have reached Tier-1; the 320 px export that came with Tier-2 is installed (D43's first option). `TIER1_IMPL=onnx` and `TIER2_IMPL=videomae` are now the defaults; a checkout without the files falls back to the stubs. **5.2, 5.3, 5.4 done.** 49 learned-path and parity tests, the end-to-end one against the real Redis | **A contract written before the models existed was a guess, and the models disproved it in five places.** Any one of those mismatches — counting frames instead of seconds, normalising twice, OpenCV's resize instead of PIL's — gives a model that loads, runs and scores confidently on inputs it was never trained on, and no test of the pipeline's own code can see it, because the code is self-consistent. The only defence is to run the training reference beside the pipeline and compare arrays, which is what the parity test does. **Three model-quality facts belong to the documents, not to this code**: a merged class, a latency budget the model cannot meet, and a stack recipe the SRS describes differently |
| **3.84** | **2026-10-29** | **M03 is complete on CPU: low-light, the weapon branch, and FR-M03-18's fold.** A documents audit against the code found **low-light enhancement had no task anywhere** — FR-M03-01 MUST, SC-4, BO-3 — and the weapon detector was planned only as a GPU fine-tune, with FR-M03-11's elevation and the guard-shift rule unowned. **5.12** (`enhance.py`): CLAHE + gamma on Y below mean luma 60, before MOG2, with hysteresis, reaching the Bouncers and not the models or the evidence; SC-4's protocol pre-registered as `EVAL_PLAN.md` §6a, with a replay tool that runs the deployed cascade over a file (`app.pipeline.replay`) and a scorer (`evaluation.lowlight`). **5.9a** (`weapon/`): WORKFLOW B3 step for step, on COCO's `knife` until 5.9b's fine-tune exists. **D60 closed, and it was worse than recorded**: *neither* order folded — a zone event after a model event was also published corroborated and created anyway. M03 now judges spatial overlap (it holds both boxes, `pipeline/correlation.py`) and sets `corroborates`; M06 folds (`incidents/fold.py`) keeping the higher priority and both sources, and a weapon signal attaches through the same path. A promotion to CRITICAL takes FR-M06-02a's CRITICAL path. **Two defects found on the way**: guard zones raised **Intrusions** on the guards standing in them (WORKFLOW B2 step 6 exempts them), and could mask an overlapping restricted zone; and `live_fields()` still listed four fields after 5.4/5.5 wired three more (O-11). **D64**: the weapon rate was in the wrong unit (migration 025). Low-light defaults on (026). 42 new tests across both packages, the fold and attach against the real Postgres and Redis; five mutations, one survived at first — a bump-once test starting at HIGH, where a second bump saturates at CRITICAL and hides — and was fixed by starting at MEDIUM | **The pipeline's MUSTs were complete in the tables and incomplete in the code, and the gap was one nobody owned.** Low-light had no task to be late against, so it could not appear late. The audit method that found it — every requirement, traced to a task, traced to a file — is the one worth repeating; the drift register only ever lists disagreements somebody noticed. **What remains in M03 is GPU work and measurement**: 5.9b's firearm classes, 5.12b's DarkFace fine-tune and SC-4 on real dark footage |
| **3.85** | **2026-10-30** | **Phase 5's M03 work merged onto the restructured frontend (6.0, F0 to F9).** The learned path, low-light enhancement, the weapon branch and the cross-source fold (3.82 to 3.84, written in parallel with 3.59 to 3.81 and renumbered after them) join `main` after the frontend restructure. **Migrations renumbered:** both lines of work had taken 020 to 022; the phase-5 migrations are now **024** (Tier-1's calibrated threshold), **025** (weapon detector stride) and **026** (low light on by default), after `main`'s 020 to 023. Code merged without conflicts; the two documents' version histories were interleaved by number | Two branches each numbered their own migrations and history rows from the same base; a duplicate Alembic revision id stops `alembic upgrade` outright |
| **3.86** | **2026-11-03** | **Why the console showed fights as quiet cameras, and Re-ID switched on.** Four causes, each measured. *(1)* **ONNX Runtime stopped loading** (`MSVCP140_1.dll` absent; the Visual C++ runtime is not installed), so the factories fell back to the heuristic screener, which by design publishes nothing: the grid played and no alert was ever raised. The demo's venv now carries Microsoft-signed copies; installing the Visual C++ Redistributable is the real fix. *(2)* **The tile said only *Healthy*.** Most real fights score 0.60-0.89, MEDIUM by FR-M06-02, and only CRITICAL and HIGH outlined a tile; MEDIUM now outlines too, and every open alert names itself over the frame ("Fighting · Medium", text as well as colour per FR-M07-02). **FR-M07-12 built**: the pipeline emits `camera:verifying` around each Tier-2 call (`app/pipeline/verifying.py`) and the tile shows *Verifying*. The HIGH banner names the camera's area as well. *(3)* **Tier-2's clip almost never filled live** (33 of 40 escalations `clip-not-full`): a diagnostic counted 181 clip resets in three minutes on five cameras. 19 were frame times running **backwards** by 1-9 ms, from converting each frame's monotonic stamp to wall time on its own while Windows' `time.monotonic()` ticks every ~15.6 ms (`app/pipeline/frame_clock.py` keeps one offset); the rest were 1-5 s stalls, from Tier-2 taking all four cores and the Re-ID embedder never setting a thread count (`REID_INTRA_OP_THREADS`, 1). *(4)* **Re-ID: the index could not read its own vectors** through the services' `decode_responses=True` clients (`UnicodeDecodeError` on `MGET`, 1,276 dropped sightings in five minutes); vectors are now base64, and the recorder tests use a decoding client, which turns the bug red. *(5)* **Re-ID was then the stall itself**: timed per stage, every one of 98 slow frames in two minutes was the recorder (1.5-26 s), because the embedding ran on the event loop, each search re-read and decoded every vector in the six-hour window, and the camera list was a `SCAN` of the whole keyspace. The embedding now runs in a worker thread, the index caches vectors it has read (one index shared by every camera) and keeps a `reid:cameras` set, and recording runs **beside** the frame loop: the tracker sees every frame, and a frame arriving while a recording runs records nothing. **Live, three cameras on this 4-core laptop**: 21 of 33 escalations classified (from 1-2 of ~20 before), Fighting at HIGH 0.91-0.95 on both cameras of the test8 assault; five cameras still exceed the CPU (Tier-2 `timeout`/`busy`). **Open:** identities chain (one `persons` row reached 984 sightings across three cameras, since each sighting joins its best match's identity and some stranger clears 0.80 among a thousand); trails are drawn from the subject's own vector and are usable, but blurred far-away crops match widely, so a crop-size floor for embedding is the next step. **Threshold 0.80, measured**: 1,021 embeddings from the eight test clips; stranger pairs matched 2.6 % at 0.75 and 0.44 % at 0.80, same-person pairs 70 % and 50 %. A cross-camera check on test8, which cuts between two real cameras of one assault, linked the same man across them at 0.84, with false links between blurred crops at 0.80-0.82: why FR-M04-04a's explicit subject choice and the per-sighting score matter | The demo's reports that alerts never reached the operator; O-25's calibration with real crops |
| **3.87** | **2026-11-03** | **What the operator sees: a HIGH pop-up, "Normal", the suspect's picture, and where evidence went.** *(1)* **HIGH was a strip of text above the wall** and went unnoticed; it is now a card over the wall's corner with the camera's live picture, the class, the camera and its area, the time and the confidence, Open and Later — still non-blocking, as FR-M07-03 keeps the blocking dialog for CRITICAL. The socket was verified to deliver `incident:created` through the console's proxy. *(2)* **Tiles say what is happening now**: the most urgent detection of the last minute ("Fighting · High", "Unusual activity · Medium" for UNCLASSIFIED), or **Normal**; the outline still marks every open CRITICAL or HIGH. *(3)* **FR-M04-04a's pictures**: `person_sightings.snapshot_url` existed and nothing filled it, so the subject choice was between grey boxes named "Person 1" to "Person 68". Each sighting's crop is now face-blurred with the evidence blurrer and stored (`reid/{sighting}.jpg`, `app/pipeline/reid/crops.py`), or not stored at all without a face model; the candidates route signs it. The choice is also offered in the operator's decision panel on HIGH and CRITICAL, not only on the full record. *(4)* **Evidence was produced but degraded**: of 189 records, 67 had a clip, 107 keyframes only (FR-M05-07, extraction behind schedule on this laptop) and 15 nothing an operator may see (blur failed; the original is restricted); LOW gets none by design (FR-M05-01). The seeded night zone on North wall west raised 73 Intrusions in an hour, each an extraction, and is switched off in the demo. **Live, four cameras**: the normal-traffic camera raised nothing in seven minutes; Fighting at HIGH 0.90-0.97 on all three cameras showing violence; clips on most MEDIUM and HIGH; 1,521 of 1,523 sightings with a picture | The project lead's report that evidence, suspects, pop-ups and a normal state were missing on the console |
| **3.88** | **2026-11-03** | **Is the model weaker inside the system? Measured: no.** Pipeline replay of the eight clips, fp32 against int8: both detect 6 of 6 crimes and name 5 of 6 right (test2's bag-snatch read as Fighting); correct class among named alerts 91 % (31/34) fp32 and 90 % (35/39) int8, against Tier-2's own five-fold accuracy of 69 %. Tier-1 flagging most normal footage is the model's trained operating point, not integration: its training report has 90 % of normal UCF footage flagged at the 0.10 threshold, and 82 % was measured here. A confidence differing between runs is a different four-second window of the same event, chosen by when the K-of-N window escalated. **Every alert from the model**: all three seeded zones off, so no Intrusion (a zone rule, BDR-003, not a class Tier-2 has). **D65**: HIGH sounds the siren and puts its camera full size. **All eight clips on four cameras**, as chains of normal and crime footage. **Found:** a flushed Redis left the triage consumer retrying `NOGROUP` forever (510 times while the pipeline published and no incident was created); it now recreates its group, with a test that fails without the fix | The project lead's questions on accuracy, intrusion and alerting |
| **3.89** | **2026-11-04** | **D66, and Tier-2 v5 prepared.** The alert rules moved to the model's scale (above). Live, four cameras: every alert shown was a correct Fighting, five at HIGH (0.86-0.94); the camera playing normal traffic and pedestrians showed nothing. Not yet enough: the test1 robbery and the shootings did not reach the screen live, because 30 of 53 escalations went unclassified on this 4-core laptop (timeouts and clips broken by stalls), where the replay without that load names them. **Tier-2 v5** (`nigraan-ai/notebooks/nigraan-tier2-training-v5-normal.ipynb`): v4-merged with `Normal` as a fourth class, same-camera ordinary windows labelled Normal (4 per video), hard negatives from `Training-Normal-Videos-Part-1/2`, `Testing_Normal_Videos` held out for a final false-alarm check, Normal scored in cross-validation; the backend accepts a `Normal` output and logs it. To run on Kaggle; not yet trained | The project lead's report that real events did not reach HIGH and normal traffic was called Robbery |
| **3.90** | **2026-11-09** | **Tier-2 v5 live, alerts that reach HIGH, evidence and the trail fixed, Re-ID retrained.** *(1)* **Tier-2 v5** (`models/tier2`, v4 kept in `models/tier2_v4`): on the pipeline replay of the eight clips it names 5/6 crimes right and 4/6 at HIGH, as v4 does, with 2 alerts outside the crimes against v4's 5; scored directly it calls 108/108 normal windows Normal; the robbery peaks at 0.74 and the bag-snatch is still Fighting. *(2)* **D67, D71**: a MEDIUM is raised to HIGH at the peak. *(3)* **Evidence did not load**: the console's player picked native HLS, which current Chrome then fails on (hls.js first now), and the evidence view re-signed its URLs every 4 s (it stops polling once loaded); the face detector was called from two threads, which raised `OverflowError` and twice corrupted the heap (now locked, non-finite boxes skipped, the pipeline under a watchdog with `faulthandler`). *(4)* **The trail** rewritten as steps: choose a person, the route and its stops, possibly seen elsewhere, and how it works (**D68**, **D70**); **D69** retrains its weights. *(5)* **Freezes**: Redis at 61 % CPU from six-hour Re-ID searches and WSL starved; searches cover the trail's 30 minutes, Redis calls are bounded, WSL is capped at 3 CPUs and 2 GB. **Live, 8 minutes**: 10 of 11 checked alerts right; test6's shooting missed and the bag-snatch called Fighting. Tier-2 takes a median 6.4 s live against 1.6 s alone, from memory paging on this laptop. **Tests**: the full backend suite against the live stack, 1,664 passed; the 37 failures and 7 errors were connections to Docker dropping mid-run (WinError 64) and the lockouts that followed, plus two funnel tests written before TIER1/TIER2 were reported, now updated | The project lead's reports that detection did not reach HIGH, evidence did not load, camera feeds were blank and the trail was confusing |
| **3.91** | **2026-11-27** | **The model work reviewed and fixed before its merge.** A review of `model-integration` (four commits, then `93c538b`) found the work careful and mostly sound, with these fixed on the branch itself: *(1)* a camera stopped while waiting for Tier-2 kept the gate, so every camera answered "busy" until a restart; *(2)* fp32 Tier-2 did not fit the pipeline's memory (int8 by default, the pipeline at 1.5 GiB); *(3)* four test areas failing on every run (a black test frame against the new contrast check, stand-ins missing new arguments, a malformed stream entry left behind); *(4)* the COCO knife stand-in on by default, where a false knife could auto-dispatch a guard (now opt-in); fold and weapon timeline lines written twice on redelivery; retries on timeout that could publish a detection twice; the case copy holding the Verify request; a shared Re-ID index that could drop another search's results. Then, measured on five cameras: Tier-2 timing out on every check (D62); unclassified anomalies hidden whenever the CPU was loaded (D66); the pipeline's CPU (D73); the trail followed people unasked (D72); case evidence kept for ever and originals for a year (D72, SRS v2.11); HIGH sounding the siren (D65). Re-ID's cost deferred (O-30); the models' evaluation sets open (O-31). Recipes in `models/` and `nigraan-ai/` are now tested to stay identical, and two duplicate notebooks were removed | The project lead's request to review the team's work before merging it, so the repository stays maintained as before |
| **3.92** | **2026-11-27** | **The final demo's outside world, on `feat/remote-access-notifications` (three commits).** *Reached from outside*: the console, the API and its socket, and signed evidence links on one address through a one-origin web server (`deploy/Caddyfile`) and a Cloudflare Tunnel, a quick tunnel now (`scripts/public_access.py`) and a named one once the domain is bought, changing only `.env`; `PUBLIC_URL` allowed as an origin for REST and the socket; evidence links signed for an `https://` address, which the MinIO client had refused, so evidence over HTTPS never had a working link; the caller's address from `CF-Connecting-IP` only when configured, since a forged `X-Forwarded-For` would have given every request a fresh sign-in budget. Checked through a real tunnel from a phone on mobile data. *Email* over SMTP (Mailpit in development, Brevo for the demo): a forgotten password reset by a link that works once for 30 minutes, answered alike for every address and limited to 3 an hour per account; invitations instead of handed-over passwords; verified CRITICAL incidents and the 06:00 briefing emailed to security command and the society manager; a test from *System*. *Push* to the guard app through Expo's push service to FCM, in the guard's language, with stale phones forgotten and one phone per guard. **D74** opened: SMS has no provider. Testing the branch end to end before the merge (21 checks through a real tunnel) found **a gap older than the branch that defeated it**: a CRITICAL is verified and dispatched inside `create_incident`, with no human transition to notify anyone, so the triage consumer's auto-dispatches queued **no notification at all** (116 on the running stack): the assigned guard had no push and no delivery record (FR-M06-09b, FR-M06-11), and nobody the alert email. `notify_raised` now tells the rooms, the alerting roles and the assigned guard, from the consumer and the panic button alike. It also found the API's auto-reload watcher dead for lack of memory and serving old code silently, and six new routes missing from `FRONTEND_PLAN.md` §9, which CI would have failed | The project lead's plan for the demo on 10 to 11 December: reachable from anywhere without port forwarding, the email flows a real product needs, and assignments that reach a phone in a pocket |

---

*End of IMPLEMENTATION_PLAN.md v3.92 — 2026-11-27.*
