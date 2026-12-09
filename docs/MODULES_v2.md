# Nigraan — Module Specifications

> **Document type:** Implementation-ready module specification
> **Version:** 2.21
> **Date:** 2026-11-27
> **Status:** CURRENT — supersedes MODULES v2.0 (2026-05-04) and `SRS_MODULES.md` v1.0
> **Source-of-truth:** `IDEA.md` v1.3 + `SCOPE_v2.md` v2.3 + `SRS_v2.md` v2.9 (decisions BDR-001 … BDR-009)
> **Total modules:** 13 (M01–M13)
> **Rule:** No statement here may contradict the locked upstream documents. If a contradiction is discovered, IDEA → SCOPE → SRS is updated first, then this file.
> **Revision rationale:** §Revision History.

---

## How to use this document

Each of the 13 modules below has the same structure — read it once, you can read all of them:

1. **Plain-English Summary** — one paragraph any teammate can re-explain to the panel.
2. **Boundary Contract** — what this module **OWNS** and what it is **FORBIDDEN FROM** doing. *This is the panel-killer for the "modules overlap" objection.*
3. **Functional Requirements** — full FR table with MoSCoW priority (mirrors `SRS_v2.md` §5 for self-containment).
4. **API Endpoints** — every REST route and Socket.IO event this module exposes or consumes.
5. **Database Tables Touched** — read / write, per table.
6. **Dependencies** — which other modules this one depends on, and for what.
7. **Internal Classes / Services** — the code the implementation team writes.
8. **Module-Specific NFRs** — commitments unique to this module.
9. **Module-Specific Risks** — known failure modes, with mitigation.
10. **Implementation Checklist** — granular per-FR tickbox.
11. **Owner / Reviewer** — accountability and effort estimate.

---

## Master Module Index

| ID | Module | Priority | Owner | Stack | Status |
|---|---|---|---|---|---|
| **M01** | User Authentication & Access Control | CRITICAL | Sarwat | FastAPI · `fastapi-users` · JWT RS256 · Postgres + RLS · bcrypt · Redis | Backend scaffolded; Supabase removal outstanding |
| **M02** | Video Ingestion & Stream Management | CRITICAL | Sarwat | Python · OpenCV · FFmpeg · asyncio · AES-256 (Fernet) | Pending — buffer design revised this version |
| **M03** | AI Video Pipeline + Zone Rules | CRITICAL | Hashir | Python · OpenCV · YOLOv8n · ONNX Runtime CPU · EfficientNet-B0 · VideoMAE · Shapely | **Complete on CPU**: low-light → Bouncers 1–3 → Tier-1 v3 → K-of-N → Tier-2 v4, zone rules, weapon branch, cross-source fold · GPU work left: weapon firearm fine-tune, DarkFace fine-tune |
| **M04** | Person Re-Identification & Tracking | HIGH | Hashir | Python · OSNet-x0.25 (TorchReID) · Redis index · IoU tracker | Pending |
| **M05** | Evidence Capture, Storage & Privacy Blurring | HIGH | Ali | Python · OpenCV · MediaPipe · FFmpeg · MinIO · Celery · boto3 | Pending |
| **M06** | Incident Lifecycle & Partition-Tolerant Dispatch | CRITICAL | Sarwat | FastAPI · dedicated triage consumer · Redis Streams · Celery · Socket.IO · Twilio · FCM | State machine scaffolded; rest pending |
| **M07** | Operator Dashboard + Zone Editor | HIGH | Ali | React 18 + Vite + TS + shadcn + Tailwind + RTK Query + socket.io-client + HLS.js | Substantially built; new surfaces pending |
| **M08** | Security Command Dashboard | HIGH | Ali | React 18 + Leaflet.js + Recharts + RTK Query + socket.io-client | Pending |
| **M09** | Crime Analytics & Reporting | MEDIUM | **Hashir** | PostgreSQL (indexed) + Celery Beat + React/Recharts + Leaflet heatmap | Pending |
| **M10** | Model Performance, Evaluation & Active-Learning | MEDIUM | Hashir | React + Plotly + PostgreSQL + evaluation harness + shadow-mode logger | Funnel prototype only |
| **M11** | Mobile Application for On-Site Guards | HIGH | Ali | React Native + Expo + TS + RTK Query + Expo Notifications + AsyncStorage + `i18n-js` | Scaffolded and navigating |
| **M12** | Security Intelligence Assistant | MEDIUM | **Ali** | Intent router + parameterised templates + cloud LLM + `llama.cpp` fallback + read-only role | Pending — redesigned this version |
| **M13** | Admin Panel + Watchdog + Operational Tooling | HIGH | Sarwat | React Admin + FastAPI `/admin/*` + Docker health checks + Twilio + `pg_dump` + CI | Pending |

---

## Master Boundary Contract (the panel-killer table)

> **Why this table exists:** the previous panel asked *"isn't M_X doing the same thing as M_Y?"*. **Every module declares both what it owns and what it is forbidden from doing.** No two modules' "OWNS" cells overlap.
>
> **How to use it in the defence:** if a panelist asks "doesn't M_X also do this?", look up M_X and read the FORBIDDEN column.

| Module | OWNS *(this and only this)* | FORBIDDEN FROM *(belongs elsewhere)* |
|---|---|---|
| **M01** Auth & Access | JWT issue + validate · RBAC role-guard dependency · **Socket.IO handshake authentication and role-derived room assignment** · CSRF protection · password hashing · per-IP rate limiting + lockout + console recovery · audit-log writes for security events | Storing business data · running ML · serving any UI · making outbound network calls (no SMS/Email/WhatsApp/FCM) |
| **M02** Video Ingestion | RTSP socket lifecycle · frame decoding (bytes → NumPy) · **bounded rolling per-camera buffer with a stated byte budget** · sub-stream selection · stream health · camera metadata in DB · ONVIF PTZ transport function (hook retained, no v1 caller) | Running any ML model or inference · writing to MinIO · writing incidents · generating alerts · sending notifications |
| **M03** AI Video Pipeline + Zone Rules | Low-light enhancement · 3-stage gatekeeper · **motion-stack construction** · **Tier-1 binary screener** · sliding-window aggregator · **Tier-2 temporal classifier (4 classes)** · **zone-and-schedule rule evaluation** · weapon sub-detector + zone/shift suppression · publishing events to the durable stream | Opening RTSP/network sockets · writing evidence files · writing to incidents DB directly · sending notifications · running auth checks · **rendering the zone editor UI (that's M07)** · **assigning a crime class at Tier-1** |
| **M04** Person Re-ID | OSNet embedding extraction (128-D), **rate-bounded to one crop per tracked person per ~2 s** · IoU tracker · Redis embedding index · cosine matching · forward + backward SuspectTrail construction · serving trail to M07/M08 | Crime classification · facial / biometric identification · writing to incidents DB · UI rendering |
| **M05** Evidence + Privacy | Pre-incident clip extraction · keyframe snapshots · **face auto-blur** · H.264 encoding · upload to MinIO · pre-signed URL generation · audit-logged unmask | Running ML detection · making notification fan-out decisions · maintaining frame buffers (uses M02's) · UI rendering · **licence-plate detection (deferred)** |
| **M06** Lifecycle + Dispatch | Incident state machine · **unattended-alert escalation timer** · **dedicated triage consumer on a durable stream** · Socket.IO push · store-and-forward fan-out with **idempotent replay** · durable offline queue · optional cloud metadata sync · `incident_events` audit trail | Detecting crimes · running models · capturing evidence · rendering UI · authenticating users · field-side status decisions (those originate at M11) |
| **M07** Operator Dashboard + Zone Editor | Real-time camera grid · alert queue · evidence viewer · **symmetric Verify / Dismiss with undo** · **missed-detection reporting** · **zone/tripwire drawing editor** · suspect-trail timeline · Socket.IO consumption | Server-side state changes (calls M06) · running ML · **evaluating zone rules (that's M03)** · evidence file storage · dispatching guards (that's M08) · admin user CRUD |
| **M08** Security Command Dashboard | Interactive Leaflet map · incident pins · guard location badges · dispatch with **nearest-guard default** · **print-stylesheet incident report** · phase-duration analytics · trail polylines | Operator alert verification (that's M07) · raw camera grid · running ML · admin functions · mobile-specific behaviour |
| **M09** Crime Analytics | Crime heatmap · temporal trend charts · **patrol-planning view from raw counts** · analytics summaries | Real-time alert handling · model-performance metrics (that's M10) · assistant interface (that's M12) · admin operations · **any composite risk index with unvalidated weights** |
| **M10** Model Perf + Evaluation + Active-Learning | Per-class P/R/F1 with Pass/Fail badges · confusion matrix · gatekeeper funnel chart · **three-test-set evaluation under a defined event-matching rule** · **shadow-mode false-alarm measurement** · **scene-bias ablation reporting** · active-learning export from three label sources · model version history | Crime/incident analytics (that's M09) · running training in production (export only) · admin user CRUD |
| **M11** Mobile App | React Native UI · **Urdu strings + RTL layout** · FCM push + deep-link · biometric login · embedded map · status buttons · **assignment accept/reject** · **guard outcome capture** · panic button with confirm window · **offline-first local write log with client action IDs and visible queue state** | Server-side state-machine logic (sends requests to M06; never owns truth) · running ML on device · operator-grade alert verification (that's M07) · admin functions |
| **M12** Security Intelligence Assistant | Intent routing · **parameterised query templates** · incident narration from bounded payloads · scheduled shift briefings · **on-device model fallback when partitioned** · Urdu output · request audit log · rate limiting | Pre-built dashboards (that's M09) · model-performance metrics (that's M10) · any data modification · authenticating users (uses M01) · **composing SQL** |
| **M13** Admin + Watchdog + Ops | User CRUD · camera **and zone** registry CRUD · hot-applied pipeline configuration · audit-log browser · system-health dashboard + **non-technical status page** · service health monitoring with admin SMS · **nightly backup with tested restore** · **CI pipeline and structured logging configuration** | Authenticating user requests at runtime (that's M01 — M13 manages user *records*) · running ML · serving evidence · operator workflows · field-guard workflows · **writing a bespoke process supervisor (Docker restart policies do this)** |

**Rule:** *"If a panelist asks 'isn't this the same as Module X?', read out the FORBIDDEN column for the module they're asking about. The answer is built into the design — by contract."*

---

## Cross-Module Dependency Map

```mermaid
flowchart LR
    M01 -.->|JWT + Socket.IO handshake| M02
    M01 -.->|JWT| M06
    M01 -.->|JWT| M07
    M01 -.->|JWT| M08
    M01 -.->|JWT| M11
    M01 -.->|JWT| M12
    M01 -.->|JWT| M13

    M02 -->|decoded frames| M03
    M02 -->|buffer access| M05
    M02 -.->|stream health| M07
    M02 -.->|stream health| M13

    M03 -->|DetectionEvent / ZoneEvent<br/>durable stream| M06
    M03 -->|person crops| M04
    M03 -.->|gatekeeper metrics| M10

    M04 -->|SuspectTrail| M07
    M04 -->|SuspectTrail| M08

    M05 -->|EvidenceRecord URL| M06
    M05 -->|reads buffer from| M02

    M06 -->|incident lifecycle events| M07
    M06 -->|incident lifecycle events| M08
    M06 -->|FCM push| M11
    M06 -->|notification rows| M09

    M07 -->|verify / dismiss / missed-detection| M06
    M07 -->|zone definitions| M13
    M08 -->|dispatch| M06
    M11 -->|status + outcome + panic| M06
    M11 -->|GPS pings| M08

    M09 -->|reads incidents| M06
    M10 -->|reads metrics| M03
    M10 -->|reads dismissals + missed reports| M07
    M10 -->|reads guard outcomes| M11
    M12 -->|read-only templated queries| M06
    M12 -->|read-only templated queries| M09
    M13 -->|configures| M03
    M13 -->|zone records| M03
    M13 -->|monitors| M01
    M13 -->|monitors| M02
    M13 -->|monitors| M06
```

**This map is a DAG.** In v2.0 it was not: `M03 → M02` (PTZ command generation) closed a cycle against `M02 → M03` (frames). With PTZ auto-tracking deferred (BDR-006), that edge is gone and the acyclic claim is now true as drawn — a claim a panelist can verify from the diagram rather than take on assertion.

---

# Module Specifications

---

## M01 — User Authentication & Access Control

### 1. Plain-English Summary

> *"M01 is the bouncer at the door. Every API call and every real-time connection from any frontend hits M01 first, which validates the token, checks the user's role against what the endpoint or channel requires, and then either lets it through or rejects it. M01 also handles login, logout, password reset, brute-force protection, and writes every security-relevant event to an immutable audit log. It contains no business data — only identity."*

### 2. Boundary Contract

- **Owns:** JWT issuance and validation, RBAC role-guard dependency, **Socket.IO handshake authentication and role-derived room assignment**, CSRF protection, password hashing, per-IP rate limiting and lockout with a console recovery path, audit-log writes for security events.
- **Forbidden from:** Storing business data, running ML, serving any UI, making outbound network calls.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M01-01 | MUST | Authenticate with email + password; return JWT access token (15-min TTL) + HttpOnly refresh token (7-day TTL). |
| FR-M01-02 | MUST | Enforce **5 roles** via JWT `role` claim and Postgres RLS: `OPERATOR`, `SECURITY_COMMAND`, `FIELD_GUARD`, `ADMIN`, `SOCIETY_MANAGER`. |
| FR-M01-03 | MUST | Write an immutable `audit_logs` row for every login, logout, refresh and permission denial: `(timestamp, user_id, ip, action, result)`. |
| FR-M01-04 | MUST | Apply **per-IP rate limiting on `/auth/*` before any per-account lockout**, and use progressive delay rather than immediate hard lockout for `OPERATOR`. Hard lockout after 5 failures in 10 minutes applies to other roles. |
| FR-M01-05 | MUST | Provide an **administrator unlock path that does not require a working login** (local console command), so a locked-out control room is recoverable. |
| FR-M01-05a | MUST | **Console password reset** (`make reset-password`): a temporary password without a working login, replaced at the next sign-in; lifts any lock and ends the account's sessions. |
| FR-M01-06 | MUST | Passwords stored as **bcrypt hashes (cost ≥ 12)**. Plaintext prohibited at every layer. |
| FR-M01-07 | MUST | Rotate the refresh token on every refresh; blacklist the superseded token in Redis. |
| FR-M01-08 | MUST | **Authenticate the Socket.IO handshake** by validating a JWT at connect time and assigning rooms from the role claim. A `FIELD_GUARD` SHALL receive incident events only for incidents assigned to them. Re-validate on reconnect; close on token expiry. |
| FR-M01-09 | MUST | Protect all state-changing HTTP routes against **CSRF** via `SameSite=Strict` cookies plus a double-submit token. |
| FR-M01-10 | MUST | Apply the role guard as a **FastAPI dependency at router level** for `/admin/*`, `/operator/*`, `/command/*`, `/mobile/*`. |
| FR-M01-11 | MUST | **Biometric re-login and an app lock on mobile**: the phone's own biometric unlock after the initial password sign-in, and a lock after 5 minutes in the background or idle. No biometric data reaches the system. |
| FR-M01-12 | MUST | **TOTP second factor for `ADMIN` and `SECURITY_COMMAND`** at every password sign-in, enrolled at first sign-in, with single-use recovery codes and a console reset that needs no working login. Other roles may enrol. |
| FR-M01-13 | MUST | **Immediate revocation.** Deactivation, lock, deletion **or role change** SHALL blacklist that user's tokens and **force-close every open Socket.IO connection** within **5 s** — not at token expiry. Otherwise disabling an account leaves ~15 min of API access and an indefinitely long live feed. |
| FR-M01-14 | MUST | **Re-authorise long-lived sockets** every 5 min and immediately on role change; room membership derived once at handshake goes stale the moment a role is edited. |
| FR-M01-15 | MUST | Write `SESSION_REVOKED` to `audit_logs` with `(target_user_id, actor_id, reason, connections_closed)`. |
| FR-M01-16 | MUST | **Sessions end with the shift**: no later than 12 hours after the password sign-in, however active; a refresh does not extend it; a warning 5 minutes before. |
| FR-M01-17 | MUST | **Idle sign-out** after 15 minutes without interaction for `ADMIN`, `SECURITY_COMMAND` and `SOCIETY_MANAGER`, warned a minute before and enforced by the server; **`OPERATOR` consoles exempt**, so a quiet console keeps its alerts. |
| FR-M01-19 | MUST | **A password an administrator set is replaced at the next sign-in**; until then the server refuses all but restoring the session, signing out and changing the password, the socket included. A change ends the person's other sessions. |
| FR-M01-18 | MUST | **Password rules**: 12 characters at least, 72 bytes at most, not a commonly used password; enforced on the server with the reason stated. No composition rules. |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Email + password → token pair (bearer clients: the mobile app) | Anonymous |
| POST | `/api/v1/auth/refresh` | Rotate refresh → new token pair | Holder of a refresh token |
| POST | `/api/v1/auth/logout` | Revoke refresh token | Authenticated |
| GET | `/api/v1/auth/me` | Current user profile | Authenticated |
| POST | `/api/v1/auth/session` | Web sign-in: tokens set as `HttpOnly` cookies; body is the user, the CSRF token and the access expiry | Anonymous |
| GET | `/api/v1/auth/session` | The web session, for a page that has just loaded | Authenticated (cookie) |
| POST | `/api/v1/auth/session/refresh` | Rotate the refresh cookie, renew the access cookie | Holder of the refresh cookie + CSRF |
| POST | `/api/v1/auth/session/code` | The second factor after the password: an authenticator or recovery code; the session begins (FR-M01-12) | The half-finished sign-in's cookie |
| POST | `/api/v1/auth/session/enrol` · `/enrol/confirm` | A new authenticator secret, then its first code: kept, recovery codes shown once, session begins (FR-M01-12) | The half-finished sign-in's cookie |
| POST | `/api/v1/auth/session/activity` | The person did something: a desk role's idle clock starts again (FR-M01-17) | Authenticated (cookie) + CSRF |
| POST | `/api/v1/auth/session/password` | Choose a new password; ends the person's other sessions and starts a fresh one here (FR-M01-19, FR-M01-18) | Authenticated (cookie) + CSRF, including a pending change |
| DELETE | `/api/v1/auth/session` | Web sign-out: revoke and expire the cookies | CSRF |
| POST | `/api/v1/auth/forgot-password` | Email a link to choose a new password: the same answer for every address, at most 3 emails an hour per account, the link working once for **30 minutes**; nothing for a locked or deactivated account | Anonymous |
| POST | `/api/v1/auth/link` | Whether an emailed link (an invitation or a reset) still works, and whose it is; 410 when not | Anonymous (the token) |
| POST | `/api/v1/auth/reset-password` | Choose a password from an invitation or a reset link: used once, every session ended, a reset confirmed by email. The token travels after the link's `#` and in request bodies only, so no log holds it; only its SHA-256 is stored (`account_links`, migration 028) | Anonymous (the token) |

**Socket.IO:** `connect` handler validates the JWT supplied in the handshake auth payload (the mobile app) or, absent that, in the `nigraan_access` cookie (the web console, whose token is `HttpOnly` and cannot be put in a payload), and joins the socket to `role:{ROLE}` plus, for guards, `guard:{user_id}`.

*v2.5:* the planned `GET /auth/csrf` was folded into the session resource: every `/auth/session` answer carries the CSRF token, and the CSRF cookie is readable so a reloaded page can echo it.

*v2.7:* a refresh token presented again within `REFRESH_REUSE_GRACE_SECONDS` (20 s) of its rotation gets the same successor back, with a fresh access token, while that successor is unspent; once it is spent the old token is refused, and after the grace a replay revokes every session as before. A client whose refresh answer was lost (a reload or a dropped connection mid-refresh) used to be signed out (`FRONTEND_PLAN.md` B17).

### 5. Pydantic Schemas (key)

```python
class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr

class TokenPair(BaseModel):
    access_token: str                 # 15-min JWT (RS256)
    refresh_token: str                # opaque, rotated every refresh
    token_type: Literal["bearer"]

class UserOut(BaseModel):
    user_id: UUID
    email: EmailStr
    role: Literal["OPERATOR","SECURITY_COMMAND","FIELD_GUARD","ADMIN","SOCIETY_MANAGER"]
    full_name: str
    badge_number: str | None
    language: Literal["EN","UR"]
    is_active: bool
    last_login: datetime | None
```

### 6. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `users` | ✓ | ✓ |
| `audit_logs` | ✗ | ✓ (append-only) |
| `refresh_tokens` / Redis blacklist | ✓ | ✓ |

### 7. Dependencies

- **Upstream:** PostgreSQL, Redis.
- **Downstream:** **All modules** — every request and every socket connection is authenticated here.

### 8. Internal Classes / Services

```
app/auth/
├── service.py         AuthService — login, refresh, logout, password reset
├── deps.py            require_role(role) FastAPI dependency factory
├── socket_auth.py     Socket.IO handshake validator + room assignment   [new]
├── csrf.py            Double-submit token issue + verify                [new]
├── rate_limit.py      Per-IP sliding-window limiter (Redis)             [new]
├── lockout.py         FailedLoginTracker with progressive delay
├── console_unlock.py  CLI admin unlock, no HTTP path                    [new]
├── models.py          User, RefreshToken SQLAlchemy models
├── schemas.py         Pydantic schemas
└── audit.py           audit_log() helper used by every module
```

### 9. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Token validation latency | < 5 ms p99 on the edge mini-PC |
| Socket handshake validation | < 20 ms; rejected connections closed immediately |
| Auditability | `audit_logs` grants no UPDATE / DELETE to any application role |
| Cryptography | bcrypt cost ≥ 12 · JWT signed with RS256, private key in a Docker secret |

### 10. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M01-R1 | JWT signing key leak | RS256 asymmetric; private key in Docker secret; documented rotation procedure |
| M01-R2 | Brute-force defeats lockout | Per-IP limiter evaluated **before** account lockout; progressive delay |
| M01-R3 | **Lockout used as a denial-of-service against the control room** — an attacker fails five logins per operator account and disables the night shift | Progressive delay rather than hard lock for `OPERATOR`; console unlock path (FR-M01-05); alert admin on repeated lockouts |
| M01-R4 | **Real-time channel bypasses REST authorisation** | Handshake authentication and role-gated rooms (FR-M01-08); a socket test asserting a guard cannot receive another guard's incidents |
| M01-R5 | CSRF against cookie-authenticated state changes | `SameSite=Strict` + double-submit token (FR-M01-09) |
| M01-R6 | Refresh-token replay | Rotation on every refresh + Redis blacklist |

### 11. Implementation Checklist

- [ ] `users` table + Alembic migration
- [ ] `audit_logs` table with REVOKE UPDATE/DELETE
- [ ] bcrypt hashing helper
- [ ] `fastapi-users` integration with RS256 JWT strategy
- [ ] `require_role()` dependency factory
- [ ] **Socket.IO handshake validator + room assignment**
- [ ] **CSRF double-submit issue/verify**
- [ ] **Per-IP rate limiter with progressive delay**
- [ ] **Console unlock command**
- [ ] Login / refresh / logout endpoints
- [ ] Password-reset flow (24-hour signed token)
- [ ] **Remove Supabase auth from the operator dashboard** (SRS Appendix A §A.4)
- [ ] PyTest ≥ 90 % on auth flows, including a socket-authorisation test
- [ ] Audit-log assertion in every test

### 12. Owner / Reviewer

**Owner:** Sarwat. **Reviewer:** Ali (socket contract, CSRF on the web client). **Estimated effort:** 18–22 hours.

---

## M02 — Video Ingestion & Stream Management

### 1. Plain-English Summary

> *"M02 is the postman. It opens persistent RTSP connections to every registered camera — preferring each camera's low-resolution sub-stream, because that alone saves more CPU than any optimisation we could write — decodes the bytes into frames, keeps a short buffer of recent footage so M05 can grab a pre-incident clip when an alert fires, and tells everyone whether each camera is healthy, degraded or offline. It contains zero AI. It does not look at the frames — it just delivers them."*

### 2. Boundary Contract

- **Owns:** RTSP socket lifecycle, frame decoding, **bounded rolling per-camera buffer with a stated byte budget**, sub-stream selection, stream health, camera metadata in DB, ONVIF PTZ transport function (hook retained, no v1 caller).
- **Forbidden from:** Running any ML, writing to MinIO, writing incidents, generating alerts, sending notifications.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M02-01 | MUST | Maintain a persistent RTSP connection per registered camera; auto-reconnect within **5 s** with exponential back-off (max 30 s). |
| FR-M02-02 | MUST | Maintain a rolling pre-incident buffer per camera **with an explicit budget of ≤ 150 MB per camera**, as either a ring of **encoded H.264 packets** or decoded frames at reduced rate and resolution (e.g. 5 fps at 320×180). **Storing 60 s of full-rate decoded frames is prohibited**: at 640×360×3 bytes and 30 fps that is ≈ 1.24 GB per camera, which exhausts a 16 GB host at fewer than a dozen cameras. Total allocation SHALL be bounded and reported at start-up. |
| FR-M02-02a | MUST | **Guaranteed pre-roll**: within the byte budget the buffer retains **at least 30 s** per camera. A budget without a floor can silently shrink the clip to nothing. |
| FR-M02-03 | MUST | Prefer each camera's **sub-stream profile** where available; otherwise downscale at ingest and account for the cost in the capacity budget. |
| FR-M02-04 | MUST | Classify each stream **HEALTHY / DEGRADED (< 80 % nominal frame rate) / OFFLINE**; expose via API and Socket.IO event, evaluated every 30 s. |
| FR-M02-04a | MUST | **Camera loss is a security event.** On OFFLINE, raise a `CAMERA_OFFLINE` incident and open a `coverage_gaps` row — losing sight of a place is a security fact, not a maintenance ticket. |
| FR-M02-04b | MUST | **Coverage gaps are queryable**: the dashboards can answer "were we blind here?" for any time range and camera. |
| FR-M02-05 | MUST | Encrypt RTSP URLs **AES-256 (Fernet)** at rest; a centralised log filter SHALL strip any `rtsp://user:pass@` pattern from logs, API responses and error messages. |
| FR-M02-06 | MUST | Operate fully without internet; reconnect logic SHALL NOT depend on any external service. |
| FR-M02-07 | SHOULD | Sustain **≥ 12 simultaneous RTSP sub-streams on a 4-vCPU server** without dropping frames. The measured figure SHALL be published (SC-2). |
| FR-M02-08 | SHOULD | On disconnection, flush the rolling buffer to temp disk to preserve evidence. |
| FR-M02-09 | MUST | Provide a thread-safe per-camera buffer accessor consumable by M03 and M05. |
| FR-M02-10 | COULD | Expose `send_ptz(...)` ONVIF transport as an interface for future use. **No v1 component calls it** (BDR-006). |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET | `/api/v1/cameras` | List cameras with health status | OPERATOR, COMMAND, ADMIN |
| GET | `/api/v1/cameras/{id}` | Single camera detail | OPERATOR, COMMAND, ADMIN |
| GET | `/api/v1/cameras/{id}/health` | Real-time health snapshot | OPERATOR, ADMIN |
| GET | `/api/v1/cameras/{id}/snapshot` | Still frame — used by M07's zone editor as the drawing canvas | OPERATOR, ADMIN |
| POST · PATCH | `/api/v1/cameras` · `/cameras/{id}` | Add a camera; change only the fields sent. The main and sub-stream addresses are write-only, and a new address or stream choice restarts that camera's pipeline | ADMIN |
| DELETE | `/api/v1/cameras/{id}` | Take out of service (kept, since incidents name it); `PATCH is_active` returns it | ADMIN |
| POST | `/api/v1/cameras/test-connection` · `/cameras/{id}/test-connection` | Test Connection: one frame and its size, or a reason in words, for a typed address or a saved camera's own; `rtsp://` and `rtsps://` only, and the address never echoed | ADMIN |

**Internal contracts (not over HTTP):** `frame_buffer[camera_id]` accessor consumed by M03 and M05. **Socket.IO event** `camera:health_changed` emitted to M07 and M13.

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `cameras` | ✓ | ✓ (admin only, via M13) |

### 6. Dependencies

- **Upstream:** M01 (auth on admin endpoints), PostgreSQL.
- **Downstream:** M03 (frames), M05 (buffer), M07 (health + zone-editor snapshot), M13 (registry).

### 7. Internal Classes / Services

```
app/ingestion/
├── stream_manager.py     StreamManager — asyncio task per camera
├── frame_buffer.py       BoundedRingBuffer — byte-budgeted, packet or reduced-frame  [revised]
├── substream.py          SubstreamResolver — probe and prefer secondary profile      [new]
├── health.py             StreamHealthMonitor (30-s evaluation)
├── reconnect.py          ReconnectStrategy (exponential back-off)
├── encryption.py         Fernet wrapper for rtsp_url at rest
├── log_filter.py         Strips credentials from any logged URL                      [new]
├── ptz.py                ONVIFController — transport only, no v1 caller
└── models.py             Camera SQLAlchemy model
```

### 8. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Frame buffer write latency | < 2 ms per frame |
| **Buffer memory** | **≤ 150 MB per camera; total reported at start-up** |
| Reconnect time | < 5 s typical, < 30 s worst case |
| RTSP URL secrecy | Never logged, never in API response, encrypted at rest |
| Concurrent streams | ≥ 12 sub-streams on 4 vCPU — measured, not asserted |

### 9. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M02-R1 | OpenCV RTSP timeouts on poor networks | FFmpeg fallback transport; auto-reconnect; per-camera health alarm in M07 |
| M02-R2 | **Buffer memory exhausts the edge host** | Byte-budgeted ring buffer (FR-M02-02); total reported at start-up; disk-usage alarm in M13 |
| M02-R3 | Plaintext RTSP URL leaks via logs | Centralised log filter (FR-M02-05) |
| M02-R4 | **Camera exposes no sub-stream, so decode cost doubles** | Downscale at ingest; capacity budget accounts for the mixed case (A9) |

### 10. Implementation Checklist

- [ ] `cameras` table + Alembic migration
- [ ] Fernet wrapper + key via Docker secret
- [ ] `StreamManager` with asyncio task per camera
- [ ] **Byte-budgeted `BoundedRingBuffer` with start-up memory report**
- [ ] **Sub-stream probe and preference**
- [ ] Health monitor with HEALTHY/DEGRADED/OFFLINE state machine
- [ ] Reconnect with exponential back-off
- [ ] **Credential-stripping log filter**
- [ ] Snapshot endpoint for the zone editor
- [ ] Admin CRUD endpoints with role guard + Test Connection
- [ ] Socket.IO emit on health change
- [ ] **Verify against the RTSP simulator before any physical camera access**
- [ ] PyTest ≥ 80 % on stream lifecycle and buffer bounds

### 11. Owner / Reviewer

**Owner:** Sarwat. **Reviewer:** Hashir (buffer consumer contract). **Estimated effort:** 18–22 hours.

---

## M03 — AI Video Pipeline + Zone Rules

### 1. Plain-English Summary

> *"M03 is the brain. Frames from M02 pass through five filters — frame skip, motion, person, motion-chaos — and only about 1 % survive to the heavy temporal model. The cheap model in the middle answers only one question: is this worth looking at? It never says which crime, because a single frame cannot tell you that. Naming the crime is the temporal model's job. Alongside all of this, a plain geometric rule watches for people entering restricted zones during restricted hours — that is how intrusion is detected, with no model involved at all. A weapon detector runs in parallel and raises the priority of an alert, but never raises one by itself."*

### 2. Boundary Contract

- **Owns:** Low-light enhancement, 3-stage gatekeeper, motion-stack construction, Tier-1 binary screener, sliding-window aggregator, Tier-2 temporal classifier, zone-and-schedule rule evaluation, weapon sub-detector with zone/shift suppression, publishing events to the durable stream.
- **Forbidden from:** Opening RTSP/network sockets, writing evidence files, writing to the incidents DB directly, sending notifications, running auth checks, rendering the zone editor UI, **assigning a crime class at Tier-1**.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M03-01 | MUST | Apply CLAHE (clipLimit 2.0, tile 8×8) + gamma (1.5–2.0) when mean Y-channel luminance is below a configurable threshold, **before** motion detection, so enhancement does not amplify sensor noise into false motion. |
| FR-M03-02 | MUST | Three-stage gatekeeper: **MOG2** (motion ratio 2–60 %) → **YOLOv8n** (person, conf ≥ 0.25) → **optical flow** (Farneback chaos threshold). Frames failing any stage SHALL NOT proceed. |
| FR-M03-03 | MUST | Construct a **motion-stacked input**: three channels `[frame_t, ¦frame_t − frame_{t−5}¦, ¦frame_t − frame_{t−10}¦]`. Tier-1 SHALL NOT receive a raw single RGB frame. |
| FR-M03-04 | MUST | Run **Tier-1 binary screener (EfficientNet-B0, ONNX)** on every gatekeeper-passing motion stack, producing a **binary** `normal` / `anomalous` score. **Tier-1 SHALL NOT assign a crime class.** |
| FR-M03-05 | MUST | Maintain a **15-second sliding window per camera in Redis**; escalate when **K of the last N** samples are anomalous. K and N runtime-configurable via M13 (defaults K=8, N=10). |
| FR-M03-05a | MUST | On escalation, record `event_onset_time` — the **first anomalous sample in the run**, not the escalation moment. Evidence anchors to it (M05). |
| FR-M03-06 | MUST | Run **Tier-2 (VideoMAE, fine-tuned)** on the 16-frame buffer around the trigger; output `(class, confidence)` over **4 classes**: Fighting, Assault, Robbery, Shooting. |
| FR-M03-07 | MUST | Publish `DetectionEvent(camera_id, ts, class, confidence, bbox, modality, correlation_id)` to the **durable `detection` Redis Stream** within **2 s** of Tier-2 completion — a stream, not fire-and-forget pub/sub, so no detection is lost to a consumer restart. |
| FR-M03-08 | MUST | **Evaluate zone-and-schedule rules** on every Bouncer-2 person detection: if the detection's ground point falls inside an active zone polygon during that zone's configured hours, publish a `ZoneEvent` with `crime_class = Intrusion`, **with no model involvement**. Evaluation SHALL complete within 1 ms per detection. |
| FR-M03-09 | MUST | Run a **parallel weapon sub-detector** on Bouncer-2-passing frames at a configurable reduced rate (default 1 in 3). |
| FR-M03-10 | MUST | **Suppress weapon signals** when the carrier is inside a registered guard zone during a registered guard shift. Appearance-signature matching SHALL NOT be used for suppression (BDR-007). |
| FR-M03-11 | MUST | A non-suppressed weapon signal SHALL **raise the priority of an existing action or zone alert by one level and annotate the evidence**. It SHALL NOT create an alert on its own, and SHALL NOT set CRITICAL without a corroborating detection. |
| FR-M03-12 | MUST | Log every dropped frame with stage and reason; batch counts to `gatekeeper_metrics` for M10's funnel chart. |
| FR-M03-13 | MUST | Tune every gate for **high recall** (target recall ≥ 0.95 per stage), accepting lower precision — a frame discarded by an early gate cannot be recovered downstream. |
| FR-M03-14 | SHOULD | Achieve **event-level weighted F1 ≥ 0.70** across the 4 learned classes on the campus deployment proxy, per the `EVAL_PLAN.md` protocol. |
| FR-M03-15 | SHOULD | Filter **≥ 90 % of frames before Tier-1** and **≥ 99 % before Tier-2**. |
| FR-M03-16 | MUST | Consume hot-config updates from M13 and apply them **within 5 s without restarting the pipeline**. |
| FR-M03-17 | MUST | Support **shadow mode** (M10 FR-M10-07): run the full pipeline and log candidate alerts without publishing events that create incidents. |
| FR-M03-18 | MUST | **Cross-source duplicate suppression.** Suppress an event duplicating one already published for the same camera inside the correlation window; one occurrence in the world is one row on the operator's screen. |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET | `/api/v1/pipeline/status` | Per-camera gatekeeper statistics | ADMIN, COMMAND |
| GET | `/api/v1/pipeline/metrics` | Per-stage drop counts (consumed by M10) | ADMIN, COMMAND |
| GET | `/api/v1/pipeline/config` | Current thresholds | ADMIN |
| PUT | `/api/v1/pipeline/config` | Hot-update thresholds (delegated to M13's guard) | ADMIN |

**Redis Streams published:** `detection` (DetectionEvent, ZoneEvent, weapon signal — one stream, discriminated by `source`). **Redis pub/sub consumed:** `config:pipeline` for hot updates.

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `pipeline_config` | ✓ | ✗ (M13 writes) |
| `zones` | ✓ | ✗ (M13 writes) |
| `zones` (guard zones; **the zone's schedule is its registered shift** — WORKFLOW B3) | ✓ | ✗ |
| `audit_logs` | ✗ | ✓ (`AUTHORISED_GUARD`, once per zone per window) |
| `gatekeeper_metrics` | ✗ | ✓ (batched every 60 s) |

### 6. Dependencies

- **Upstream:** M02 (frames), M13 (config + zone records), Redis (window state, stream).
- **Downstream:** M06 (consumes the stream), M04 (person crops), M10 (metrics).

### 7. Internal Classes / Services

```
app/pipeline/
├── enhance.py             LowLightEnhancer (CLAHE + gamma, hysteresis)         [new, 2.5]
├── correlation.py         Cross-source facts per camera: boxes + held weapon   [new, 2.5]
├── replay.py              Runs a video file through the deployed cascade       [new, 2.5]
├── gatekeeper/
│   ├── bouncer1_motion.py    MOG2Bouncer          [implemented]
│   ├── bouncer2_person.py    YOLOPersonBouncer    [implemented]
│   └── bouncer3_chaos.py     OpticalFlowChaosBouncer
├── motion_stack.py        MotionStackBuilder — 3-channel temporal composite   [new]
├── model_manifest.py      The export contract — sidecar .json per model       [new, 2.5]
├── tier1/
│   ├── base.py            BinaryScreener Protocol + HeuristicScreener (stub)
│   ├── binary_screener.py OnnxScreener — EfficientNet-B0 (ONNX)               [renamed]
│   └── aggregator.py      EscalationWindow (Redis-backed K-of-N)
├── tier2/
│   ├── base.py            Tier2Classifier Protocol + ScriptedClassifier (stub)
│   ├── clip_buffer.py     ClipBuffer — the 16-frame window                    [new, 2.5]
│   └── videomae.py        VideoMAEClassifier (ONNX, 4 classes)
├── factory.py             The only module naming a concrete Tier-1/Tier-2 class
├── learned_path.py        LearnedPath — stack → Tier-1 → K-of-N → Tier-2      [new, 2.5]
├── model_publisher.py     MODEL DetectionEvent publisher + FR-M03-18 claim    [new, 2.5]
├── zones/
│   ├── rule_engine.py     ZoneRuleEngine — point-in-polygon + schedule        [new]
│   └── schedule.py        ScheduleMatcher — day/time-window evaluation        [new]
├── weapon/
│   ├── detector.py        WeaponDetector (YOLO; COCO `knife` until 5.9b)       [new, 2.5]
│   └── branch.py          WeaponBranch — duty cycle, persistence, guard-zone/shift suppression, hold + signal [new, 2.5]
├── events.py              DetectionEvent / ZoneEvent dataclasses + stream publisher
├── shadow.py              ShadowModeRecorder                                  [new]
└── runner.py              PipelineRunner (asyncio orchestrator per camera)
```

*(`ptz_decision.py` from v2.0 is removed — BDR-006.)*

### 7a. The trained models and what the pipeline feeds them *(new in 2.5)*

Tier-1 and Tier-2 are trained on Kaggle and delivered as **bundles**: the `.onnx`, the config file the training notebook wrote, and a reference inference script. The pipeline reads its recipe from the config — never from constants of its own — and `tests/test_model_parity.py` runs the reference script beside the pipeline on the same frames, asserting identical stacks, identical Tier-2 tensors and matching probabilities. A config naming a class outside the learned set, `Intrusion` above all, is **refused at load** and the stub stays in place.

| | Tier-1 v3 (`models/tier1/tier1_v3.onnx`) | Tier-2 v4 (`models/tier2/tier2_videomae_fp32.onnx`) |
|---|---|---|
| Config | `preprocessing.json` | `tier2_config.json` |
| Frames | **Every decoded frame**, resampled to **10 fps by timestamp** | Every decoded frame, resampled to **8 fps by timestamp**, short side 256 |
| Input | `(N, 3, 224, 224)`: `[¦g_t − g_(t−2)¦, ¦g_t − g_(t−5)¦, ¦g_t − g_(t−10)¦] × 4`, clipped; grey → 160 → 224, blur 3; `/255` (ImageNet normalisation is inside the graph) | `(N, 16, 3, 224, 224)`: 16 frames at stride 2 (~3.9 s), RGB, cropped to the square around every person in the window (+15 %, ≥ 35 % of the short side), PIL bilinear to 224, ImageNet mean/std |
| Output | One logit → sigmoid. Calibrated threshold **0.10** (recall ≥ 0.95, validation) — the `ai_config.tier1_confidence` default since migration 024 | Three logits → softmax over `Fight/Assault, Robbery, Shooting`; `Fight/Assault` stored as **Fighting** (D61). Top probability below **0.431** → `UNCLASSIFIED` |
| Scored | On frames that passed all three Bouncers, at most every 0.5 s | On escalation, one window (validation averaged five — D62) |
| Cost here | 17 ms | 2.4–3.1 s fp32 · 1.8–2.2 s int8 (D62) |

**Person boxes for Tier-2's crop come from Bouncer 2**, filtered at the training detector's confidence (0.30), rather than from a second YOLO pass per frame — the cascade has already run the same network on most of the window, and a second pass would spend the latency budget on detection. **Selection never crashes the pipeline**: an absent or unloadable model leaves the stub running and says why (plan §3.1). Stub escalations are not published (`LEARNED_PATH_PUBLISH=auto`).

### 8. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| End-to-end latency | ≤ 1.8 s from trigger frame to event publish |
| Tier-1 inference | ≤ 80 ms per motion stack on CPU |
| Tier-2 inference | ≤ 1500 ms per 16-frame window on CPU |
| **Zone rule evaluation** | **≤ 1 ms per person detection** |
| **Weapon detector duty cycle** | 1 in 3 Bouncer-2 passes by default, configurable |
| Gatekeeper drop rate | ≥ 90 % before Tier-1, ≥ 99 % before Tier-2 |
| Weighted F1 (event-level) | ≥ 0.70 on the campus proxy |
| Recall bias | Every gate tuned for recall ≥ 0.95 |

### 9. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M03-R1 | **Tier-1 learns scene context rather than behaviour** | Binary target · motion-stacked input · frame-level-annotated training sources only · scene-bias ablation as a standing control (M10 FR-M10-08) |
| M03-R2 | Residual class imbalance hurts Shooting and Robbery | Focal loss + weighted sampling + balanced-corpus oversampling + weapon signal as a priority cue |
| M03-R3 | Tier-2 latency exceeds budget on the chosen mini-PC | 16 → 8 input frames · INT8 quantisation budgeted upfront · fallback: Tier-1 + temporal voting only |
| M03-R4 | Cascade recall drops multiplicatively if any stage is precision-tuned | All gates recall-tuned (FR-M03-13) · weapon and zone rules are **parallel branches**, not cascade stages · per-stage drop log |
| M03-R5 | **Weapon false positives flood the operator** | Never fires alone; priority booster only (FR-M03-11); reduced duty cycle |
| M03-R6 | **Zone misconfiguration produces constant intrusion alerts** | Zone editor previews the polygon over a live snapshot before save; per-zone alert-rate visible in M10 |
| M03-R7 | Aggregate CPU exceeds the host once all branches run | Weapon duty cycle, Re-ID rate bound (M04), sub-stream ingest, published per-model budget |

### 10. Implementation Checklist

- [x] Bouncer 1 (MOG2) productionised
- [x] Bouncer 2 (YOLOv8n)
- [x] Bouncer 3 (optical flow)
- [x] CLAHE + gamma enhancer, applied pre-MOG2 *(2.5; SC-4 not yet measured)*
- [x] **Motion-stack builder**
- [x] **Tier-1 / Tier-2 runtime classes and learned-path wiring** — `OnnxScreener`, `VideoMAEClassifier`, `LearnedPath`, §7a *(2.5)*
- [x] **Tier-1 binary screener trained** — v3, val AUC 0.83 *(2.5)*
- [x] Tier-1 ONNX export *(INT8 not produced; 17 ms in fp32)*
- [ ] **Scene-bias ablation control trained and reported** (feeds M10)
- [x] Tier-2 VideoMAE fine-tuned — v4, **3 classes** (Fight/Assault merged, D61), 5-fold macro-F1 0.67 *(2.5)*
- [x] Tier-2 ONNX export (+ INT8) *(2.5)*
- [x] Sliding-window aggregator with configurable K/N — *wired between Tier-1 and Tier-2 in 2.5*
- [x] **Zone rule engine + schedule matcher**
- [x] Weapon detector with reduced duty cycle *(2.5; COCO `knife` only until the 5.9b fine-tune — no firearm class)*
- [x] **Zone-and-shift suppression** (no appearance signatures) *(2.5)*
- [x] **Durable stream publisher**
- [x] Drop-log batched writer — *TIER1/TIER2 counted from 2.5*
- [x] Hot-config consumer
- [x] **Shadow-mode recorder**
- [ ] PyTest ≥ 75 % (inference mocked); zone-rule unit tests with polygon fixtures
- [ ] End-to-end test against the RTSP simulator with a recorded clip

### 11. Owner / Reviewer

**Owner:** Hashir. **Reviewer:** Sarwat (stream contract), Ali (zone-record shape shared with the editor). **Estimated effort:** 55–65 hours over Phase 3.

---

## M04 — Person Re-Identification & Tracking

### 1. Plain-English Summary

> *"M04 is the bloodhound. It looks at people M03 detects and extracts a 128-dimensional appearance signature — clothing colour, body shape, gait, never a face. It does this once every couple of seconds per person rather than on every frame, because otherwise it would quietly become the most expensive thing in the system. When a HIGH alert fires, M04 searches the last 30 minutes across all cameras for matching signatures, producing a trail: 'this person was at the main gate at 14:18, the parking at 14:24, and the incident camera at 14:31' — and keeps tracking forward to show where they went."*

### 2. Boundary Contract

- **Owns:** OSNet embedding extraction (128-D), **rate-bounded per tracked person**, IoU tracker, Redis embedding index, cosine matching, forward + backward SuspectTrail construction, serving trail to M07/M08.
- **Forbidden from:** Crime classification, facial / biometric identification, writing to incidents DB, UI rendering.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M04-01 | MUST | Extract a **128-D appearance embedding** (OSNet) from person crops produced by M03 Bouncer 2. |
| FR-M04-02 | MUST | **Bound extraction cost**: maintain a lightweight IoU tracker per camera and extract at most **one embedding per tracked person per 2 seconds** (configurable). Extracting from every crop of every frame is prohibited — it is the largest uncapped CPU cost in the system. |
| FR-M04-03 | MUST | Store embeddings in a Redis-backed index keyed by `{camera_id, timestamp, person_uuid}` with cosine search. A dedicated vector database is **not** required at this data volume. |
| FR-M04-04 | MUST | On **CRITICAL or HIGH** alert, query the last **30 minutes across all cameras** with a configurable cosine threshold (default ≥ 0.75), producing a chronological backward and forward trail. |
| FR-M04-04a | MUST | **The trail subject SHALL be selected explicitly by the operator** from the person crops in the triggering frame. A frame typically holds several people, so "the suspect" is not well defined; a wrong selection yields a confident, plausible, wrong trail. Pre-select only when exactly one person is present, and still show the choice. |
| FR-M04-05 | MUST | Persist a `person_sightings` row per matched or new person: `bbox`, `cosine_score`, `is_new_identity`, optional `incident_id`. |
| FR-M04-06 | MUST | Annotate trails with **blind-spot markers** where the gap between consecutive sightings exceeds 2 minutes. |
| FR-M04-07 | MUST | Re-ID SHALL NOT use facial features. **Audit: zero face vectors stored**, verifiable by code review. |
| FR-M04-08 | SHOULD | Report Rank-1 on **MSMT17** (multi-camera, multi-time including night) **and on ≥ 50 site-recorded cross-camera pairs**. Market-1501 SHALL NOT be the headline benchmark — it is daytime, high-resolution, and unrepresentative of our conditions. |
| FR-M04-09 | SHOULD | Purge embeddings older than **90 days** unless linked to an unresolved incident; the same job purges `persons` rows with no sightings in the retention window. |
| FR-M04-10 | SHOULD | Provide a **manual unlink** operation (invoked from M07) when two people are incorrectly merged. |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET | `/api/v1/suspects/{person_id}/trail` | Full chronological trail | OPERATOR, COMMAND |
| GET | `/api/v1/suspects/{person_id}/thumbnail` | Latest appearance thumbnail | OPERATOR, COMMAND |
| GET | `/api/v1/suspects` | Active suspects with last-seen time | OPERATOR, COMMAND |
| GET | `/api/v1/suspects/by-incident/{incident_id}` | Trail filtered to an incident | OPERATOR, COMMAND |
| POST | `/api/v1/suspects/{person_id}/unlink` | Split an incorrectly merged identity | OPERATOR, COMMAND |

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `persons` | ✓ | ✓ |
| `person_sightings` | ✓ | ✓ |

### 6. Dependencies

- **Upstream:** M03 (person crops), Redis (index).
- **Downstream:** M07 (trail timeline), M08 (map polyline).

### 7. Internal Classes / Services

```
app/reid/
├── tracker.py         IoUTracker — cheap per-camera association          [new]
├── rate_limiter.py    EmbeddingRateLimiter — 1 crop per track per 2 s    [new]
├── extractor.py       OSNetExtractor (TorchReID OSNet-x0.25, ONNX)
├── index.py           RedisEmbeddingIndex (+ cosine helper)
├── matcher.py         CosineMatcher (configurable threshold)
├── trail_builder.py   TrailBuilder — backward + forward, blind-spot annotation
├── unlink.py          IdentityUnlinkService                              [new]
├── purge.py           90-day purge job (Celery Beat)
└── models.py          Person, PersonSighting SQLAlchemy
```

### 8. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Embedding extraction + match | < 100 ms per crop at batch 1 |
| **Sustained CPU** | **Bounded by the rate limiter; budgeted at ~0.3 cores for 8 cameras** |
| Trail query latency | < 500 ms for a 30-minute lookback across all cameras |
| Rank-1 accuracy | Reported on MSMT17 **and** site-recorded pairs |
| Privacy | Zero facial features — verifiable by code review |

### 9. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M04-R1 | Lighting changes between cameras break matching | Embedding normalisation; threshold tunable in M13; report on site-recorded pairs rather than a clean benchmark |
| M04-R2 | Two people in the same uniform get merged | Conservative threshold; **manual unlink from M07** (FR-M04-10) |
| M04-R3 | **Embedding extraction becomes the dominant CPU cost** | Rate limiter (FR-M04-02) — this is the mitigation, not an optimisation |
| M04-R4 | Benchmark flatters real performance | MSMT17 plus site-recorded pairs (FR-M04-08); both reported |
| M04-R5 | Privacy concern about cross-camera tracking | Explicit no-biometrics policy; audit log of trail queries |

### 10. Implementation Checklist

- [ ] `persons` + `person_sightings` tables + migration
- [ ] **IoU tracker**
- [ ] **Embedding rate limiter**
- [ ] OSNet weights + ONNX export
- [ ] Redis embedding index + cosine matcher
- [ ] TrailBuilder backward + forward with blind-spot annotation
- [ ] **Unlink endpoint**
- [ ] 90-day purge Beat job covering embeddings **and orphan `persons`**
- [ ] Trail API endpoints with role guard
- [ ] PyTest with synthetic crops
- [ ] **MSMT17 evaluation + site-recorded pair evaluation**

### 11. Owner / Reviewer

**Owner:** Hashir. **Reviewer:** Ali (trail API consumer). **Estimated effort:** 18–22 hours.

---

## M05 — Evidence Capture, Storage & Privacy Blurring

### 1. Plain-English Summary

> *"M05 is the photo-album-maker with a privacy filter. When an incident fires, M05 grabs the recent footage from M02's buffer, pulls three keyframes, runs a face detector to blur every bystander, encodes an MP4, uploads it to local storage, and hands M06 a link that expires in an hour. Senior security command can request the unblurred original — but only through an audit-logged 'unmask' action that requires a stated reason."*

### 2. Boundary Contract

- **Owns:** Pre-incident clip extraction, keyframe snapshots, **face auto-blur**, H.264 encoding, upload to MinIO, pre-signed URL generation, audit-logged unmask.
- **Forbidden from:** Running ML detection, making notification fan-out decisions, maintaining frame buffers, UI rendering, **licence-plate detection (deferred)**.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M05-01 | MUST | On CRITICAL, HIGH or MEDIUM incident creation, asynchronously extract a clip spanning **`event_onset − 20 s` … `event_onset + 20 s`** from M02's buffer; encode H.264 MP4. |
| FR-M05-01a | MUST | **Anchor to `event_onset_time`, not incident creation** (FR-M03-05a). Detection lags onset by 5–7 s, so a window anchored at creation lands almost entirely before the event began. |
| FR-M05-01b | MUST | **Defer extraction by a 20 s post-roll** so the buffer contains the event. Incident creation, alerting and dispatch SHALL NOT wait — the operator has a live tile meanwhile. |
| FR-M05-02 | MUST | Extract **3 keyframe JPEGs** at `onset − 10 s`, `onset`, `onset + 10 s` with bounding-box overlay — approach, act, aftermath. |
| FR-M05-03 | MUST | **Auto-blur all detected bystander faces** (Gaussian σ ≥ 30) on the **public** clip and keyframes, with a conservative threshold that prefers over-blurring. **Licence-plate blurring is deferred** (`SCOPE_v2.md` §6.3). |
| FR-M05-04 | MUST | Upload the blurred copy to MinIO; expose only via **pre-signed URL, 1-hour expiry**. |
| FR-M05-04a | MUST | **Retain the unblurred original** at `/evidence/{incident_id}/original/`, recorded on `evidence_records.original_clip_url`, with **no pre-signed URL by default**. Without this FR-M05-05 has nothing to return. |
| FR-M05-04b | MUST | Originals expire on a **shorter retention than blurred evidence** (30 days vs 90); deletion is logged. |
| FR-M05-05 | MUST | `POST /evidence/{incident_id}/unmask` returns the retained original. Requires `SECURITY_COMMAND` or `ADMIN`, **requires a stated reason**, and writes an `UNMASK_REQUESTED` audit entry with `(user_id, ip, ts, incident_id, reason_text)` **before** the URL is generated. Past retention it returns **410 Gone** with the deletion timestamp. |
| FR-M05-06 | MUST | Complete extraction, blur and upload within **10 s of the post-roll elapsing**, without blocking incident creation. |
| FR-M05-07 | MUST | **Degrade gracefully under burst load**: if clip extraction exceeds its budget, produce keyframes only and mark the record partial rather than failing the incident. |
| FR-M05-08 | SHOULD | Retain evidence **90 days** via bucket lifecycle policy; incident metadata retained indefinitely. |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET | `/api/v1/evidence/{incident_id}` | Pre-signed URLs (blurred) | OPERATOR, COMMAND, FIELD_GUARD (assigned only) |
| POST | `/api/v1/evidence/{incident_id}/unmask` | Unblurred original — reason required, audit-logged | COMMAND, ADMIN |
| POST | `/api/v1/evidence/{incident_id}/regenerate` | Force re-extraction (admin debug) | ADMIN |

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `incidents` | ✓ | ✗ (M06 owns writes) |
| `evidence_records` | ✓ | ✓ |
| `audit_logs` | ✗ | ✓ (unmask events, via M01 helper) |

### 6. Dependencies

- **Upstream:** M02 (buffer), M06 (incident-created trigger), M01 (audit writes).
- **Downstream:** M07 (evidence panel), M08 (incident report), M11 (mobile viewer).

### 7. Internal Classes / Services

```
app/evidence/
├── worker.py          EvidenceWorker (Celery task on incident create)
├── extractor.py       ClipExtractor (reads M02 buffer, encodes H.264)
├── keyframe.py        KeyframeSelector
├── blur/
│   └── face.py        FaceBlurrer (MediaPipe)
├── storage.py         MinIOClient (boto3)
├── presign.py         PreSignedURLGenerator (1-hour expiry)
├── unmask.py          UnmaskService (reason required, audit-logged)
├── degrade.py         PartialEvidencePolicy — keyframes-only fallback   [new]
└── models.py          EvidenceRecord SQLAlchemy
```

*(`blur/plate.py` from v2.0 is removed — plate blurring deferred.)*

### 8. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Capture-to-URL latency | ≤ 10 s end-to-end |
| Blur SLA | Zero unblurred bystander faces in stored evidence, verified by sampling |
| Async | All work off-request via Celery; SHALL NOT block incident creation |
| Retention | 90-day automated lifecycle |

### 9. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M05-R1 | Blur misses a partially-occluded face → privacy leak | Conservative threshold (over-blur preferred); admin spot-check workflow |
| M05-R2 | Worker queue backs up under burst alerts | Tunable Celery concurrency; **keyframes-only fallback** (FR-M05-07) |
| M05-R3 | MinIO disk fills | Lifecycle policy + M13 disk-usage alarm |
| M05-R4 | Unmask used casually, defeating the privacy story | Reason mandatory; audit entry; unmask rate visible in the audit browser |

### 10. Implementation Checklist

- [ ] `evidence_records` table + migration
- [ ] MinIO bucket + lifecycle policy
- [ ] Celery worker subscribed to incident-created
- [ ] Buffer reader against M02's accessor
- [ ] H.264 encoder via FFmpeg
- [ ] Face blur (MediaPipe)
- [ ] Pre-signed URL generator
- [ ] **Unmask endpoint with mandatory reason + audit**
- [ ] **Partial-evidence fallback path**
- [ ] Regenerate endpoint (admin)
- [ ] PyTest with synthetic frames and face fixtures

### 11. Owner / Reviewer

**Owner:** Ali. **Reviewer:** Sarwat (Celery integration). **Estimated effort:** 16–20 hours.

---

## M06 — Incident Lifecycle & Partition-Tolerant Dispatch

### 1. Plain-English Summary

> *"M06 is the air-traffic controller. A separate process reads the detection stream, creates incident records and pushes them to the operator — separate, because if that logic sat inside the web server, every extra web worker would create a duplicate incident and every restart would silently drop detections. When the operator verifies, M06 sends notifications across every available channel, retrying on failure. If the internet is down, messages wait in a durable queue and send themselves on reconnection without duplicating. And if nobody touches an alert for a minute, M06 escalates it — because the whole premise of this system is that humans miss things."*

### 2. Boundary Contract

- **Owns:** Incident state machine, unattended-alert escalation timer, dedicated triage consumer on a durable stream, Socket.IO push, store-and-forward fan-out with idempotent replay, durable offline queue, optional cloud metadata sync, `incident_events` audit trail.
- **Forbidden from:** Detecting crimes, running models, capturing evidence, rendering UI, authenticating users, field-side status decisions.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M06-01 | MUST | The Triage Agent SHALL run as a **dedicated consumer process** reading the `detection` Redis Stream via a **consumer group with acknowledgement**. It SHALL NOT run in-process inside FastAPI, so that a restart cannot lose events and multiple API workers cannot each create a duplicate incident (BDR-004). |
| FR-M06-02 | MUST | Create an `Incident` within **1 s** of consuming an event, assigning priority from `(crime_class, confidence, weapon_signal)`: ≥ 90 % → HIGH, 60–89 % → MEDIUM, < 60 % → LOW (silent log). A weapon signal raises the assigned priority by one level; corroborated on a HIGH detection it yields CRITICAL. Zone events default to HIGH, configurable per zone. |
| FR-M06-02a | MUST | **Priority decides routing (BDR-008).** CRITICAL → created `VERIFIED`, auto-dispatched to the nearest on-duty guard, operator and command both notified. HIGH → operator **and** command queues simultaneously; either may verify. MEDIUM → operator queue. LOW → silent log. |
| FR-M06-02b | MUST | **Recall.** Any OPERATOR or SECURITY_COMMAND user may recall a CRITICAL auto-dispatch in one action, transitioning to `DISMISSED` with a bounded reason and standing the guard down. |
| FR-M06-03 | MUST | Enforce the state machine `DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED → ACKNOWLEDGED → ON_SCENE → RESOLVED`, with `DISMISSED` reachable from `PENDING_VERIFICATION`, `VERIFIED` and `DISPATCHED`. CRITICAL enters at `VERIFIED`. Illegal transitions return HTTP 409. |
| FR-M06-03a | MUST | **`VERIFIED → DISPATCHED` is permitted to both OPERATOR and SECURITY_COMMAND.** The operator is on site, holds the video context, and made the verification call; relaying it through an often-off-site second party adds latency without information. |
| FR-M06-04 | MUST | **Escalate unattended alerts.** If an incident remains in `PENDING_VERIFICATION` beyond a configurable threshold (default 60 s), trigger the operator siren, notify Security Command, and record a `TIMEOUT_ESCALATED` event. |
| FR-M06-04a | MUST | **Escalate undispatched incidents.** If an incident remains in `VERIFIED` beyond a configurable threshold (default 90 s), auto-assign the nearest on-duty guard, notify operator and command, record `DISPATCH_TIMEOUT_ESCALATED`. Applies equally after a guard declines. |
| FR-M06-04b | MUST | **No guard available.** If auto-assignment finds no on-duty guard, flag `UNASSIGNABLE`, show a persistent banner on both dashboards, and notify all ADMIN and SECURITY_COMMAND contacts. |
| FR-M06-05 | MUST | Expose transitions through a **single endpoint** `POST /api/v1/incidents/{id}/transitions` with body `{to, reason?, outcome?, client_action_id?}`, role-guarded per target state, so the state machine is enforced at exactly one point in the code. |
| FR-M06-06 | MUST | **Idempotent transitions.** With `client_action_id` supplied, a repeated `(incident_id, to, client_action_id)` returns the original result rather than erroring or duplicating. Required for mobile offline replay. |
| FR-M06-07 | MUST | Emit `incident:created` to authorised subscribers within **500 ms**, respecting the role-gated rooms of FR-M01-08. |
| FR-M06-08 | MUST | Record every transition in `incident_events` with `actor_id`, `actor_role`, `prev_status`, `new_status`, `ts`, `correlation_id`, optional `notes`. Append-only. |
| FR-M06-09 | MUST | On `VERIFIED`, fan out via Celery. **FCM and SMS ship live**; WhatsApp and Email are adapters against the same interface and may be stubbed. Each channel retries **3× with 10-s back-off**. |
| FR-M06-09a | MUST | **LAN-primary guard dispatch (BDR-009).** Dispatch travels over the authenticated Socket.IO connection on the local network, with FCM as secondary — so a severed uplink does not stop a guard being sent. |
| FR-M06-10 | MUST | When the link is down, persist all outbound messages to a **durable Redis queue** (AOF enabled) with `(channel, payload, target, attempt_count, idempotency_key)` and **replay idempotently within 60 s** of reconnection, with no duplicate delivery. |
| FR-M06-11 | MUST | If all channels fail after retries, flag `NOTIFICATION_FAILED` and emit a persistent banner. |
| FR-M06-12 | MUST | On `DISPATCHED`, notify the assigned guard within **10 s** — **LAN Socket.IO primary**, FCM secondary for off-site devices (BDR-009). |
| FR-M06-09b | MUST | **Transport acknowledgement** required within 10 s; absent one, mark `UNDELIVERED`, surface on both dashboards, and apply FR-M06-04a. A dispatch nobody received must not look like one that was received and ignored. |
| FR-M06-13 | MUST | **Reopen a dismissal** to `PENDING_VERIFICATION` within **24 h** (OPERATOR, SECURITY_COMMAND or ADMIN) with a mandatory reason and an `INCIDENT_REOPENED` event. |
| FR-M06-14 | MUST | **Flag stale events.** Incidents whose detection timestamp precedes creation by more than 120 s (consumer restart backlog) are flagged `STALE`, display detection time, and are excluded from response-time analytics. |
| FR-M06-16 | MUST | Accept a **guard outcome** on `RESOLVED` — `REAL_INCIDENT` / `NOTHING_FOUND` / `ALREADY_RESOLVED` — and persist it. This is the highest-quality label in the system: a human physically attended. |
| FR-M06-17 | MUST | Support **assignment rejection**: an assigned guard may decline with a bounded reason, returning the incident to `VERIFIED` for reassignment, recorded in `incident_events`. |
| FR-M06-15 | COULD | When feature-flagged and connected, push **incident metadata only** to a configured cloud endpoint. Video, keyframes and evidence files SHALL NOT be transmitted. |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET | `/api/v1/incidents` | Paginated list (date, class, status, camera, zone filters; `notification_failed`, `unassignable` and `open` for the persistent banners, so they count every affected incident) | OPERATOR, COMMAND |
| GET | `/api/v1/incidents/{id}` | Full detail + evidence + trail | OPERATOR, COMMAND, FIELD_GUARD (assigned) |
| **POST** | **`/api/v1/incidents/{id}/transitions`** | **All state changes, role-guarded per target state** | per target |
| GET | `/api/v1/incidents/{id}/events` | Full event audit trail | OPERATOR, COMMAND, ADMIN |
| POST | `/api/v1/panic` | Panic alert from mobile | FIELD_GUARD |
| GET | `/api/v1/system/status` | The internet uplink (`up`, `down` or `unknown`, and since when) for a page that has just loaded (FR-M07-11, NFR-PART-3), and the status page's plain facts: cameras in service and watched, whether detection is running, the disk, and the training export's size (FR-M13-09, FR-M10-09b) | Authenticated |

**Socket.IO emitted:** `incident:created` · `incident:status_changed` · `incident:escalated` · `incident:notification_failed` · `system:uplink` (to every connected client, when the uplink changes state).

*v2.6:* the uplink is probed by a Celery beat task every 15 seconds: a TCP connection to each of `UPLINK_PROBE_TARGETS`, down after two failed rounds and up after one success, the state kept in Redis under `system:uplink`. Nothing on the server knew the link's state before; the partition banner had nothing real to show.

> **Note on the endpoint change:** v2.0 exposed six verb-shaped routes (`/verify`, `/dismiss`, `/dispatch`, `/ack`, `/onscene`, `/resolve`). A single transitions endpoint halves the surface and, more importantly, forces every state change through one guard — so the state machine cannot be bypassed by a route someone forgot to protect.

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `incidents` | ✓ | ✓ |
| `incident_events` | ✓ | ✓ (append-only) |
| `notifications` | ✓ | ✓ |
| `panic_alerts` | ✓ | ✓ |

### 6. Dependencies

- **Upstream:** M03 (event stream), M01 (auth), Redis (stream + durable queue), Celery, Twilio / FCM.
- **Downstream:** M07, M08, M11, M09, M10, M05.

### 7. Internal Classes / Services

```
app/incidents/
├── triage_consumer.py       TriageConsumer — own process, Redis Stream group   [revised]
├── state_machine.py         IncidentStateMachine (transition table + guards)
├── escalation.py            UnattendedAlertTimer (Celery Beat + per-incident)  [new]
├── idempotency.py           ClientActionRegistry — replay-safe transitions     [new]
├── transitions_router.py    Single role-guarded transitions endpoint           [revised]
├── fan_out/
│   ├── dispatcher.py        NotificationDispatcher (Celery group)
│   ├── channel.py           NotificationChannel ABC — adapters implement this  [new]
│   ├── push.py              PushChannel: Expo push → FCM (live; app/notifications/push.py)
│   ├── sms.py               TwilioSMSChannel          (adapter until a provider, D74)
│   ├── whatsapp.py          WhatsAppChannel           (adapter)
│   └── email.py             EmailChannel: SMTP       (live; app/mail/)
├── durable_queue.py         DurableOutboundQueue — persist + idempotent replay [revised]
├── cloud_sync.py            MetadataSyncClient — metadata only, feature-flagged[new]
├── socketio_emitter.py      RealtimeEmitter (role-gated rooms)
└── models.py                Incident, IncidentEvent, Notification SQLAlchemy
```

### 8. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Incident creation latency | < 1 s from event consumption |
| Socket.IO push | < 500 ms after creation |
| Dispatch FCM SLA | ≤ 10 s connected mode |
| Retry policy | 3× with 10-s back-off per channel |
| Offline queue replay | ≤ 60 s after reconnection, **zero duplicates** |
| **Event durability** | **Zero detection events lost across a triage-consumer restart** |
| State-machine consistency | Per-incident row-level lock; single enforcement point |
| Audit | Every transition immutably logged |

### 9. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M06-R1 | Concurrent operator and command actions race the state machine | Row-level lock; HTTP 409 on illegal transition; single transitions endpoint |
| M06-R2 | Notification provider outage | Multi-channel fan-out; durable queue guarantees eventual delivery |
| M06-R3 | Operator-trust collapse from over-alerting | LOW alerts silently logged; bounded dismissal reasons feed active learning |
| M06-R4 | **Duplicate incidents from multiple API workers** | Dedicated triage consumer with a single consumer group (FR-M06-01) |
| M06-R5 | **Detections lost during a restart** | Durable stream with acknowledgement, not pub/sub (FR-M06-01) |
| M06-R6 | **Duplicate notifications on replay** | Idempotency keys on every queued message (FR-M06-10) |
| M06-R7 | **Alert sits unattended and nothing happens** | Two escalation timers — 60 s on `PENDING_VERIFICATION` (FR-M06-04) and 90 s on `VERIFIED` (FR-M06-04a). The second exists because v2.1 covered only the first, leaving a verified real incident able to wait indefinitely for an off-site dispatcher |
| M06-R8 | **Guard is dispatched but never learns of it** | LAN-primary delivery (FR-M06-12) plus a required transport ACK (FR-M06-09b); no ACK → `UNDELIVERED` → escalation. Previously FCM was the only path and failed silently during a partition |
| M06-R9 | **Nobody on duty to dispatch to** | `UNASSIGNABLE` flag, persistent banner, notification to all admins (FR-M06-04b) — the condition is made loud rather than left silent |
| M06-R10 | **A false CRITICAL auto-dispatches a guard** | CRITICAL requires a high-confidence class **plus** a corroborating weapon signal, or a panic press; one-action recall by either operator or command (FR-M06-02b) |

### 10. Implementation Checklist

- [ ] `incidents`, `incident_events`, `notifications`, `panic_alerts` tables + migrations
- [ ] Unique index `(incident_id, client_action_id)`
- [ ] State-machine class with transition table
- [ ] **Triage consumer as its own process on a Redis Stream consumer group**
- [ ] **Escalation timer**
- [ ] **Single transitions endpoint with per-target role guards**
- [ ] **Idempotency registry**
- [ ] Notification channel ABC + FCM and SMS implementations
- [ ] WhatsApp and Email adapters (may be stubbed)
- [ ] **Durable queue with idempotent replay**
- [ ] Socket.IO emitter with role-gated rooms
- [ ] **Optional cloud metadata sync behind a feature flag**
- [ ] PyTest covering all transitions (happy + illegal), replay idempotency, and a kill-the-consumer durability test

### 11. Owner / Reviewer

**Owner:** Sarwat. **Reviewer:** Hashir (stream contract), Ali (Socket.IO event shape, transitions payload). **Estimated effort:** 34–40 hours.

---

## M07 — Operator Dashboard + Zone Editor

### 1. Plain-English Summary

> *"M07 is what the night-shift operator stares at. A grid of live camera feeds, a real-time alert queue, and an evidence panel that opens when an alert is clicked — with the pre-incident video, keyframes, suspect trail, and two buttons: Verify or Dismiss. Both cost the same number of clicks on purpose, because making 'verify' the easy path is how you train an operator to rubber-stamp everything. There is also an undo window, a way to report events the system missed, and a drawing tool for marking restricted zones on a camera view."*

### 2. Boundary Contract

- **Owns:** Real-time camera grid, alert queue, evidence viewer, symmetric Verify/Dismiss with undo, missed-detection reporting, zone/tripwire drawing editor, suspect-trail timeline, Socket.IO consumption.
- **Forbidden from:** Server-side state changes (calls M06), running ML, **evaluating zone rules (that's M03)**, evidence file storage, dispatching guards (that's M08), admin user CRUD.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M07-01 | MUST | Live camera grid at ≥ **5 FPS per tile**, layouts 2×2 / 3×3 / 4×4 / fullscreen. Off-screen tiles paused via IntersectionObserver. |
| FR-M07-02 | MUST | Show new alerts within **1 s** of broadcast: priority badge, crime class, confidence, camera, elapsed time. Priority encoded **by icon or text in addition to colour**. |
| FR-M07-03 | MUST | Reserve the **blocking modal for CRITICAL only**. HIGH presents a prominent non-blocking banner with chime and auto-focus in the queue. A modal on every HIGH alert obstructs the remaining camera views precisely when they are most needed. |
| FR-M07-04 | MUST | Define **concurrent-alert behaviour**: simultaneous alerts queue in priority order with a visible pending count; a newly arriving higher-priority alert does not discard the one under review. |
| FR-M07-05 | MUST | Verify and Dismiss each reachable in **≤ 2 clicks** **and at the same interaction cost**. An asymmetry that makes verification cheaper engineers the over-trust failure mode of R6. |
| FR-M07-06 | MUST | Dismissal captures a bounded reason (Friends/playful, Camera artefact, Animal/vehicle, Low video quality, Other). **Free text NOT permitted.** |
| FR-M07-07 | MUST | Provide a **10-second undo window** on dismissal — dismissals feed the retraining set, so a misclick otherwise introduces a permanent mislabel. |
| FR-M07-08 | MUST | Provide **missed-detection reporting**: record that a real event occurred which the system did not alert on, capturing camera, approximate time (default now) and class; the backend extracts the clip from M02's buffer and files it as a positive example for M10. |
| FR-M07-09 | MUST | Provide a **zone / tripwire editor**: draw, edit and delete polygons over a still frame from the selected camera (via `/cameras/{id}/snapshot`); set active hours and days, default priority, and guard-zone flag. Changes reach M03 within 5 s. |
| FR-M07-10 | MUST | Evidence panel plays the pre-incident clip (play/pause/scrub/frame-step/fullscreen), shows keyframes with bounding boxes, and renders the suspect-trail timeline with blind-spot markers. |
| FR-M07-11 | MUST | System-status header: connection state, **partition banner when the link is down**, current operator, pending-alert count, timestamp. |
| FR-M07-12 | SHOULD | Show a **verification-in-progress state** on the relevant tile while Tier-2 runs, so the ~1.5 s gap is visible rather than silent. |
| FR-M07-13 | SHOULD | **Keyboard shortcuts** for verify, dismiss, and next/previous alert. |
| FR-M07-14 | SHOULD | **Manual person-unlink** action on the suspect trail (M04 FR-M04-10). |
| FR-M07-15 | COULD | Operator settings: alert sound, auto-expand behaviour, show LOW alerts. |
| FR-M07-16 | MUST | **Dispatch from the operator surface** (BDR-008). After verifying, the operator SHALL be able to assign a guard without leaving M07, using the same nearest-on-duty pre-selection as M08 (FR-M08-04). The operator holds the video context and made the verification call; requiring them to hand off to a frequently off-site dispatcher adds latency without adding information. |
| FR-M07-17 | MUST | **Recall an auto-dispatched CRITICAL** in one action (FR-M06-02b), and **reopen a dismissal** within the 24-hour window (FR-M06-13). A CRITICAL incident that arrived already dispatched SHALL be visually distinct from one the operator verified. |

### 4. API Endpoints (consumed)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/cameras` · `/cameras/{id}/snapshot` | Grid metadata · zone-editor canvas |
| GET | `/api/v1/cameras/{id}/live/{file}` | The full-size camera's HLS, relayed from the gateway (D35); the grid takes frames over the socket instead (M07-R1) |
| GET | `/api/v1/incidents?status=PENDING_VERIFICATION&order=priority` · `?status=VERIFIED&status=DISPATCHED&status=ACKNOWLEDGED&status=ON_SCENE&order=priority` | The queue's two lists, in priority order over the whole set; the status header's pending count |
| GET | `/api/v1/guards/nearest?camera_id=` | Dispatch from the operator surface, nearest guard pre-selected (FR-M07-16) |
| GET | `/api/v1/incidents?notification_failed=true&open=true` · `?unassignable=true&open=true` | Persistent banners (FR-M06-11, FR-M06-04b) |
| GET | `/api/v1/system/status` | Partition banner on load (FR-M07-11) |
| GET | `/api/v1/incidents/{id}` · `/evidence/{id}` | Detail · evidence URLs |
| POST | `/api/v1/incidents/{id}/transitions` | Verify / Dismiss |
| POST | `/api/v1/missed-detections` | Missed-detection report |
| GET/POST/PUT/DELETE | `/api/v1/zones` | Zone editor CRUD |
| POST | `/api/v1/suspects/{id}/unlink` | Identity unlink |

**Socket.IO subscribed:** `incident:created`, `incident:status_changed`, `incident:escalated`, `camera:health_changed`, `system:uplink`, `live:frame` (a 320-pixel JPEG of each shown camera, five a second, after the page emits `live:watch` with the cameras it shows, renewed every five seconds; M07-R1: a grid of HLS streams used up the browser's six connections per server).

### 5. Internal Components / Pages

```
src/
├── pages/Index.tsx              Main grid + queue layout
├── pages/Auth.tsx               Login (→ RTK Query M01; Supabase removal outstanding)
├── modules/operator/
│   ├── CameraGrid.tsx, CameraTile.tsx, FocusedCameraDialog.tsx
│   ├── AlertQueue.tsx, AlertsOverview.tsx, AlertBanner.tsx        [new: banner replaces modal for HIGH]
│   ├── CriticalAlertModal.tsx                                     [renamed from AlertPopup]
│   ├── AlertActions.tsx                                           [new: symmetric verify/dismiss + undo]
│   ├── DismissReasonChips.tsx                                     [new: one-click bounded reasons]
│   ├── MissedDetectionDialog.tsx                                  [new]
│   ├── EvidencePanel.tsx, PersonTrailView.tsx
│   ├── PriorityBadge.tsx  (icon + text + colour)
│   ├── StatusBar.tsx, StatusDot.tsx, SystemStatus.tsx, PartitionBanner.tsx  [new]
│   ├── Header.tsx, Sidebar.tsx, NavLink.tsx, UserMenu.tsx
│   ├── NotificationsMenu.tsx, ProtectedRoute.tsx, Settings.tsx
│   └── zones/
│       ├── ZoneEditor.tsx        Polygon drawing over camera snapshot   [new]
│       ├── ZoneCanvas.tsx                                                [new]
│       ├── ZoneScheduleForm.tsx                                          [new]
│       └── ZoneList.tsx                                                  [new]
├── hooks/  useAlerts(), useCameras(), useAuth(), useKeyboardShortcuts()  [new]
└── store/  RTK Query API slices + client-state slices
```

### 6. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Alert notification latency | ≤ 1 s from Socket.IO event |
| UI interaction response | < 200 ms |
| Browser support | Chrome / Firefox / Edge — last 2 majors |
| Min resolution | 1920×1080 (graceful 1280×720 fallback) |
| **Accessibility** | **Priority never conveyed by colour alone; alert workflow keyboard-operable; modal traps focus and announces via `aria-live`** |

### 7. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M07-R1 | Stream grid hits browser connection limits | Off-screen tiles paused; HLS upgrade for the focused view |
| M07-R2 | Operator over-trust collapses the meaning of verification | **Symmetric action cost** (FR-M07-05) · undo · dismissal-rate warning above 30 % |
| M07-R3 | **Modal storm during a busy period blocks the camera views** | Modal restricted to CRITICAL; HIGH uses a banner (FR-M07-03); concurrent-alert queueing defined (FR-M07-04) |
| M07-R4 | **Accidental dismissal poisons the training set** | 10-second undo (FR-M07-07) |
| M07-R5 | Zone drawn incorrectly floods intrusion alerts | Editor previews the polygon on a live snapshot; per-zone alert rate visible in M10 |
| M07-R6 | Lovable Supabase scaffold drift | Migration plan in SRS Appendix A §A.4 |

### 8. Implementation Checklist

- [x] Vite + React + TS + shadcn scaffold
- [x] Login + auth context (currently Supabase)
- [x] CameraGrid, CameraTile, AlertQueue components
- [x] EvidencePanel, PersonTrailView, FocusedCameraDialog
- [ ] **Migrate Supabase calls to RTK Query → FastAPI**
- [ ] `socket.io-client` wired to `incident:*` **with JWT in the handshake**
- [ ] **Banner for HIGH; modal restricted to CRITICAL**
- [ ] **Concurrent-alert queueing behaviour**
- [ ] **Symmetric verify/dismiss with one-click reason chips**
- [ ] **10-second undo**
- [ ] **Missed-detection dialog**
- [ ] **Zone editor: canvas, polygon drawing, schedule form, list**
- [x] **Partition banner** (F1, on B12's uplink probe)
- [ ] **Keyboard shortcuts**
- [ ] Priority badges with non-colour encoding
- [ ] Vitest tests for verify / dismiss / undo / missed-detection flows
- [ ] Playwright e2e for the full alert lifecycle

### 9. Owner / Reviewer

**Owner:** Ali. **Reviewer:** Sarwat (REST + Socket.IO contracts), Hashir (zone-record shape). **Estimated effort:** 32–38 hours.

---

## M08 — Security Command Dashboard

### 1. Plain-English Summary

> *"M08 is the dispatcher's map. A live map showing every camera, every zone, every active incident as a pin, every on-duty guard's position as a moving badge, and every suspect's path as a line. The dispatcher clicks an incident, the nearest available guard is already pre-selected, and they press Dispatch. They can also produce a printable incident report and see phase-by-phase response times."*

### 2. Boundary Contract

- **Owns:** Interactive Leaflet map, incident pins, guard location badges, dispatch with nearest-guard default, print-stylesheet incident report, phase-duration analytics, trail polylines.
- **Forbidden from:** Operator alert verification (that's M07), raw camera grid, running ML, admin functions, mobile-specific behaviour.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M08-01 | MUST | Interactive **Leaflet map** with OSM tiles, camera icons, **zone polygons**, and incident pins colour-coded by status **with a secondary shape or icon encoding**. |
| FR-M08-02 | MUST | Guard location badges updated every **30 s** from M11 GPS pings. |
| FR-M08-03 | MUST | Assign a guard to a verified incident; the transition triggers `DISPATCHED` in M06 plus notification over **LAN Socket.IO (primary) or FCM (off-site)** per BDR-009. The same capability exists in M07 (FR-M07-11) — M08 is not the only dispatch surface. |
| FR-M08-04 | MUST | **Pre-select the nearest on-duty guard** as the default assignment, computed from the most recent GPS pings; the dispatcher may override. |
| FR-M08-05 | MUST | Per-incident detail tabs: **Evidence**, **Suspect Trail** (timeline + polyline), **Response Log** (timestamps + phase durations). |
| FR-M08-06 | MUST | Produce a downloadable **incident report** — summary, keyframes, suspect trail, response timeline, system metadata — rendered via a **print stylesheet and the browser's print-to-PDF**. A server-side layout engine SHALL NOT be required. `SECURITY_COMMAND` and `ADMIN` only. |
| FR-M08-07 | SHOULD | Heatmap overlay toggle (consumes M09). |
| FR-M08-08 | SHOULD | Map search by incident ID, location or crime type. |

### 4. API Endpoints (consumed)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/incidents/by-camera` | Open incidents per camera and status, over the whole set: the map's pins |
| GET | `/api/v1/incidents?status=…&order=priority` · `?camera_id=&open=true&order=priority&page_size=1` | The shared queue · a pin's most urgent incident |
| GET | `/api/v1/guards/on-duty` | Guards on duty and their last position, every 30 s (FR-M08-02); `/guards/nearest` pre-selects |
| GET | `/api/v1/zones` | Zone polygons for the map layer |
| POST | `/api/v1/incidents/{id}/transitions` | Dispatch |
| GET | `/api/v1/suspects/by-incident/{id}` | Trail polyline |

**Socket.IO subscribed:** `incident:created`, `incident:status_changed`, `incident:escalated`. Guard positions are polled every 30 s, the rate the guard app reports at; there is no `guard:location_updated` event.

**Tiles:** the estate's own vector tiles, served by the console (`public/tiles/estate`, cut from a Protomaps build), so the map draws with the internet down and no tile server learns where the estate is.

### 5. Internal Components / Pages

```
src/modules/command/
├── IncidentMap.tsx, IncidentPin.tsx, ZoneLayer.tsx      [ZoneLayer new]
├── GuardBadge.tsx
├── ActiveIncidentsPanel.tsx
├── DispatchModal.tsx        (nearest-guard default pre-selected)  [revised]
├── IncidentDetailTabs.tsx
│   ├── EvidenceTab.tsx
│   ├── SuspectTrailTab.tsx
│   └── ResponseLogTab.tsx
├── HeatmapToggle.tsx
└── report/
    ├── PrintableReport.tsx   Print-stylesheet layout                [new]
    └── print.css                                                    [new]
```

*(`PDFReportModal.tsx` and the server-side ReportLab route from v2.0 are removed.)*

### 6. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Map render with up to 200 pins | No perceptible lag (clustered) |
| Report generation | Instant — client-side print rendering |
| Guard badge update interval | 30 s (matches M11 ping) |
| Access control | All routes guarded by `SECURITY_COMMAND` or `ADMIN` |

### 7. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M08-R1 | Map performance beyond 200 incidents | Pin clustering; default date-range filter of 7 days |
| M08-R2 | Print output varies across browsers | Fix the print stylesheet to a single target (Chrome), document it, test once per browser |
| M08-R3 | Nearest-guard default sends the wrong guard | It is a **default, not an assignment** — the dispatcher confirms; distance shown next to each candidate |

### 8. Implementation Checklist

- [ ] Route group shared with M07
- [ ] Leaflet + OSM tiles
- [ ] Incident-pin layer with non-colour encoding
- [ ] **Zone polygon layer**
- [ ] Guard-badge layer with 30-s polling
- [ ] Suspect-trail polyline overlay
- [ ] Active-incidents panel
- [ ] **Dispatch modal with nearest-guard default**
- [ ] Three-tab detail view
- [ ] **Printable report + print stylesheet**
- [ ] Heatmap overlay
- [ ] Search bar
- [ ] Vitest component tests · Playwright e2e for the dispatch flow

### 9. Owner / Reviewer

**Owner:** Ali. **Reviewer:** Sarwat (dispatch contract), Hashir (trail polyline shape). **Estimated effort:** 20–26 hours.

---

## M09 — Crime Analytics & Reporting

### 1. Plain-English Summary

> *"M09 is the manager's report generator. It aggregates verified incidents into a heat map showing where incidents happen, trend charts showing which hours are worst, and a patrol-planning view showing which zones and which hours deserve attention. It deliberately does not produce a single 'risk score' number, because any weighting we invented would be a made-up figure presented as an authoritative one — and the first question a panel asks about a formula is where the numbers came from."*

### 2. Boundary Contract

- **Owns:** Crime heatmap, temporal trend charts, patrol-planning view from raw counts, analytics summaries.
- **Forbidden from:** Real-time alert handling, model-performance metrics (that's M10), assistant interface (that's M12), admin operations, **any composite risk index with unvalidated weights**.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M09-01 | MUST | Render a crime heatmap from verified incident locations, filterable by date range (7/30/90/custom) and crime type (multi-select). |
| FR-M09-02 | MUST | Display temporal trend charts (hour-of-day, day-of-week, month) with peak-time annotation. |
| FR-M09-03 | MUST | Provide a **patrol-planning view** presenting busiest hours and busiest zones **derived directly from incident counts and recency**, with the counts shown alongside. The system SHALL NOT publish a composite risk score combining weighted factors (BDR — see `SCOPE_v2.md` §16.2). |
| FR-M09-04 | SHOULD | Downloadable analytics summary for a selected period, via the same print-stylesheet mechanism as M08. |
| FR-M09-05 | SHOULD | Queries execute against **indexed tables** (`SRS_v2.md` §7.4). Materialised views are not required at the expected data volume and SHALL NOT be introduced without a measured need. |
| FR-M09-06 | COULD | Feed the weekly figures used by M12's shift briefing. |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET | `/api/v1/analytics/heatmap?from=&to=&class=` | Heatmap data | COMMAND, SOCIETY_MANAGER |
| GET | `/api/v1/analytics/trends?period=&class=` | Trend chart data | COMMAND, SOCIETY_MANAGER |
| GET | `/api/v1/analytics/patrol-view` | Busiest hours and zones with counts | COMMAND, SOCIETY_MANAGER |

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `incidents` | ✓ | ✗ |
| `zones` | ✓ | ✗ |
| `incident_events` | ✓ | ✗ (phase durations) |

*(`area_risk_scores` and the two materialised views from v2.0 are removed.)*

### 6. Internal Classes / Services

```
app/analytics/
├── heatmap.py        HeatmapAggregator
├── trends.py         TrendAggregator
├── patrol_view.py    PatrolPlanningAggregator — counts and recency, no index  [replaces risk_scores.py]
└── router.py         FastAPI /analytics/* routes
```

### 7. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Analytics queries | ≤ 3 s against indexed tables at expected volume |
| Freshness | Computed on request; no scheduled refresh required |

### 8. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M09-R1 | Query latency grows with incident volume | Index plan (`SRS_v2.md` §7.4); introduce materialised views only if a measurement shows the need |
| M09-R2 | Sparse data makes trends look meaningful when they are not | Show absolute counts alongside every chart; suppress trend annotation below a minimum sample size |

### 9. Implementation Checklist

- [ ] Heatmap, trends and patrol-view endpoints
- [ ] Index verification against `SRS_v2.md` §7.4
- [ ] React/Recharts charts
- [ ] Leaflet heatmap layer
- [ ] Minimum-sample-size guard on trend annotations
- [ ] PyTest with synthetic incident fixtures

### 10. Owner / Reviewer

**Owner:** Hashir. **Reviewer:** Ali (chart components). **Estimated effort:** 14–18 hours.

---

## M10 — Model Performance, Evaluation & Active-Learning

### 1. Plain-English Summary

> *"M10 is the AI mirror, and it is deliberately unflattering. It reports per-class precision, recall and F1 against the 0.70 target on three different test sets — because a number from one dataset proves nothing. It shows the funnel chart proving fewer than 10 % of frames reach the heavy model. It reports how many false alarms an operator would actually receive per shift, which is the number that decides whether anyone keeps using the system. It publishes a control experiment showing whether the model is looking at people or at backgrounds. And it packages three kinds of operator feedback — dismissals, missed events, and what the guard found when they arrived — into the next training set."*

### 2. Boundary Contract

- **Owns:** Per-class P/R/F1 with Pass/Fail badges, confusion matrix, gatekeeper funnel chart, three-test-set evaluation under a defined event-matching rule, shadow-mode false-alarm measurement, scene-bias ablation reporting, active-learning export from three label sources, model version history.
- **Forbidden from:** Crime/incident analytics (that's M09), running training in production, admin user CRUD.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M10-01 | MUST | Display per-class **Precision / Recall / F1** for the active model with Pass/Fail badges (Pass if F1 ≥ 0.70). |
| FR-M10-02 | MUST | Render a **confusion matrix heatmap** over the 4 learned classes plus Normal. |
| FR-M10-03 | MUST | Display the **gatekeeper funnel chart** with live counters (target < 10 % reach Tier-2). |
| FR-M10-04 | MUST | Report **three-test-set evaluation** side by side per class: UCF-Crime test split, campus deployment proxy, own staged set. |
| FR-M10-05 | MUST | Compute every accuracy metric against the **event-level matching rule of `SRS_v2.md` Chapter 9**, and state the rule on the dashboard so the number is interpretable. |
| FR-M10-06 | MUST | Report the **false-alarm rate in alerts per camera per hour** on normal footage. |
| FR-M10-07 | MUST | Support **shadow mode**: the pipeline runs and logs every candidate alert **without creating incidents or notifying anyone**. This is how SC-9 is measured during the pilot dry-run week without recording additional footage. |
| FR-M10-08 | MUST | Report the **scene-bias ablation**: accuracy of a control model trained on frames with person regions masked, presented alongside the full model, for both the original single-frame and the corrected binary design. |
| FR-M10-09 | MUST | **Active-learning export** SHALL package **three label sources**: operator dismissals with reasons (negatives), operator-reported missed detections (positives), and guard on-scene outcomes (verification of both). Exporting dismissals alone is prohibited — it biases the resulting model toward precision and away from recall. |
| FR-M10-09a | MUST | The export SHALL use the **blurred public copies, never the retained originals** (FR-M05-04a). Faces are not the action classifier's signal, so blurring costs no training value; pulling originals would build an unexpiring unblurred archive that defeats their 30-day retention. |
| FR-M10-09b | MUST | The export directory SHALL have a **bounded 180-day retention** with automatic cleanup, and its size SHALL appear on the M13 status page. |
| FR-M10-10 | SHOULD | Track model version history and allow comparison of two evaluation runs. |
| FR-M10-11 | SHOULD | Display the **operator dismissal-rate trend**, annotating when the daily rate exceeds 30 %. |
| FR-M10-12 | SHOULD | Display **per-zone alert rate**, so a misconfigured zone flooding intrusion alerts is visible (M03-R6, M07-R5). |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET | `/api/v1/ml/metrics/classifier?dataset=` | Per-class P/R/F1 on a chosen test set | ADMIN |
| GET | `/api/v1/ml/metrics/gatekeeper` | Funnel counts | ADMIN |
| GET | `/api/v1/ml/metrics/confusion?dataset=` | Confusion matrix | ADMIN |
| GET | `/api/v1/ml/metrics/false-alarm-rate` | Alerts per camera-hour | ADMIN |
| GET | `/api/v1/ml/metrics/ablation` | Scene-bias control results | ADMIN |
| GET | `/api/v1/ml/versions` | Model version history | ADMIN |
| POST | `/api/v1/ml/shadow-mode` | Enable / disable shadow mode | ADMIN |
| POST | `/api/v1/ml/active-learning/export` | Trigger export bundle | ADMIN |

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `model_evaluations` | ✓ | ✓ (evaluation job inserts) |
| `gatekeeper_metrics` | ✓ | ✗ (M03 writes) |
| `incidents` | ✓ (dismissals, outcomes) | ✗ |
| `missed_detections` | ✓ | ✓ (marks exported) |

### 6. Internal Classes / Services

```
app/evaluation/
├── event_matcher.py           EventLevelMatcher — ±5 s, one-to-one greedy      [new]
├── eval_runner.py             Runs held-out splits, computes per-class metrics
├── three_set_reporter.py      Side-by-side across the three test sets          [new]
├── false_alarm_rate.py        Alerts per camera-hour from shadow logs          [new]
├── ablation_reporter.py       Scene-bias control comparison                    [new]
├── funnel_aggregator.py       Reads gatekeeper_metrics
├── active_learning/
│   ├── exporter.py            Packages all three label sources                 [revised]
│   ├── dismissals.py          Negatives
│   ├── missed.py              Positives                                        [new]
│   └── outcomes.py            Guard verification of both                       [new]
├── version_history.py
└── plotly_helpers.py          Confusion matrix + funnel figures
```

### 7. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Refresh interval | 60 s, with manual refresh |
| Access control | ADMIN only |
| **Metric definition** | **Every reported figure states the matching rule it was computed under** |
| **Reporting honesty** | **Results below target are displayed, not suppressed** |

### 8. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M10-R1 | Active-learning label drift from sloppy dismissal reasons | Bounded reasons in M07; admin review before retraining; three sources cross-check |
| M10-R2 | **Dismissal-only feedback biases the model away from recall** | Three-source export (FR-M10-09) — this is the mitigation |
| M10-R3 | **Metrics look good on one dataset and mislead** | Three-test-set reporting (FR-M10-04) + ablation control (FR-M10-08) |
| M10-R4 | Shadow mode accidentally left enabled in production | Shadow state shown in the system-status header and the admin health snapshot; disabled by default |

### 9. Implementation Checklist

- [ ] `model_evaluations`, `gatekeeper_metrics`, `missed_detections` tables + migrations
- [ ] **Event-level matcher implementing the Chapter 9 rule, with unit tests on edge cases**
- [ ] Evaluation runner across three held-out splits
- [ ] **Three-set side-by-side reporter**
- [ ] **Shadow-mode recorder and toggle**
- [ ] **False-alarm-rate calculator**
- [ ] **Ablation reporter**
- [ ] Funnel aggregator
- [ ] Confusion matrix figure
- [ ] **Three-source active-learning exporter with manifest JSON**
- [ ] React/Plotly dashboard pages
- [ ] PyTest with synthetic evaluation rows and matcher fixtures

### 10. Owner / Reviewer

**Owner:** Hashir. **Reviewer:** Sarwat (DB writes, shadow-mode toggle), Ali (dashboard UI). **Estimated effort:** 24–30 hours.

---

## M11 — Mobile Application for On-Site Security Guards

### 1. Plain-English Summary

> *"M11 is what the guard carries. It buzzes when an incident is dispatched to them and opens to a screen saying what happened, where, and what the suspect looks like, with large buttons for EN ROUTE, ON SCENE and RESOLVED — in Urdu if they prefer, which most of them do. They can decline an assignment if they are already handling something. When they resolve an incident, it asks what they actually found, which turns out to be the most valuable data the whole system collects. It has a panic button, and it works with no signal at all — everything queues locally and syncs when the phone reconnects, with the queue visible so the guard is never guessing."*

### 2. Boundary Contract

- **Owns:** React Native UI, Urdu strings + RTL layout, FCM push + deep-link, biometric login, embedded map, status buttons, assignment accept/reject, guard outcome capture, panic button with confirm window, offline-first local write log with client action IDs and visible queue state.
- **Forbidden from:** Server-side state-machine logic, running ML on device, operator-grade alert verification, admin functions.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M11-01 | MUST | Receive FCM push within **10 s** of `DISPATCHED`; deep-link to the incident detail. |
| FR-M11-02 | MUST | Login with email + password; **biometric** on subsequent sessions. Tokens in `expo-secure-store`. |
| FR-M11-03 | MUST | Home screen: **duty toggle** (On Duty / Off Duty / On Scene), active-assignment card, recent incidents, notification indicator. |
| FR-M11-04 | MUST | Incident detail: crime-type header, embedded map, suspect description, status actions EN ROUTE / ON SCENE / RESOLVED. |
| FR-M11-05 | MUST | **Accept or reject** an assignment; rejection captures a bounded reason and returns the incident for reassignment. A guard already handling an incident must be able to decline. |
| FR-M11-06 | MUST | On `RESOLVED`, prompt for the **on-scene outcome** (Real incident / Nothing found / Already resolved) and submit it with the transition. |
| FR-M11-07 | MUST | **Panic Button** with a short confirm-or-cancel window before firing, then write `panic_alerts` and broadcast a HIGH alert. The confirm window prevents accidental activation from a pocketed device. |
| FR-M11-07a | MUST | **Panic fan-out to other guards uses the LAN Socket.IO channel as primary** (BDR-009), exactly as dispatch does, with FCM secondary. |
| FR-M11-08 | MUST | **Offline-first**: write every transition to a local queue with a client-generated `client_action_id`, apply optimistically, reconcile within **30 s of reconnection**, idempotently. |
| FR-M11-09 | MUST | **Display queue state per action** — pending / syncing / confirmed / failed — so the guard sees whether an update reached the server rather than assuming it did. |
| FR-M11-10 | MUST | Provide the full interface in **English and Urdu with RTL layout**. |
| FR-M11-11 | MUST | Transmit GPS at maximum **30-s interval** while foregrounded with permission granted. |
| FR-M11-12 | SHOULD | Video evidence player with a bounded local cache (oldest-first eviction). |
| FR-M11-13 | SHOULD | Incident history with status filter tabs, search, pull-to-refresh, pagination. |

### 4. API Endpoints (consumed)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/auth/login` · `/auth/refresh` · `/auth/logout` · GET `/auth/me` | M01, bearer tokens kept in the secure store |
| GET | `/api/v1/guards/me/incidents?active_only=` | The guard's assignments with `allowed_transitions` and where to go (the camera's name, area and position) |
| GET/POST | `/api/v1/guards/me/duty` | The duty toggle |
| POST | `/api/v1/guards/me/location` | GPS ping, every 30 s on duty (refused off duty) |
| POST | `/api/v1/incidents/{id}/transitions` | Accept, decline with `rejection_reason`, on scene, resolve with `guard_outcome`; each with `client_action_id` |
| PUT | `/api/v1/guards/me/push-token` | The phone's FCM address; `null` on sign-out |
| POST | `/api/v1/guards/me/panic` | Panic alert |

**Socket.IO:** receives `notification` (a dispatch, in the guard's own room) and answers `notification:ack` with its `incident_id`, which marks the LAN notification delivered (FR-M06-09b); receives `incident:status_changed` for the guard's own incidents.

### 5. Internal Screens / Components

```
nigraan-mobile/
├── app/
│   ├── (auth)/login.tsx
│   └── (guard)/
│       ├── index.tsx              Home + duty toggle + active assignment
│       ├── incident/[id].tsx      Detail + accept/reject + status + outcome prompt
│       ├── panic.tsx              Confirm window before firing
│       ├── history.tsx
│       └── settings.tsx           Language switch (EN / UR)                [new]
├── components/
│   ├── DutyToggle.tsx, IncidentCard.tsx, IncidentMap.tsx
│   ├── PriorityBadge.tsx, StatusButton.tsx
│   ├── AssignmentActions.tsx      Accept / reject with reason              [new]
│   ├── OutcomePrompt.tsx          Resolve outcome capture                  [new]
│   └── QueueStateBadge.tsx        pending / syncing / confirmed / failed   [new]
└── lib/
    ├── store.ts, api.ts           RTK Query → FastAPI
    ├── socket.ts                  socket.io-client with JWT handshake
    ├── push.ts                    Expo Notifications (FCM)
    ├── biometric.ts
    ├── offlineQueue.ts            Local write log + idempotent replay      [revised]
    ├── secureStore.ts
    └── i18n/                      en.json · ur.json · RTL configuration    [new]
```

*(The Bluetooth panic-accessory hook from v2.0 is removed.)*

### 6. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Push latency | ≤ 10 s from dispatch |
| Offline reconciliation | ≤ 30 s after reconnection, **no duplicate transitions** |
| Battery impact | OS-batched location APIs |
| Platforms | Android 10+ · iOS 14+ |
| Touch targets | ≥ 44 × 44 px |
| **Localisation** | **Full UI in English and Urdu with correct RTL layout** |

### 7. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M11-R1 | iOS background restrictions break GPS pings | Foreground-only updates per requirement; limitation documented rather than hidden |
| M11-R2 | Refresh-token theft on a stolen device | Biometric login + remote logout via M13 |
| M11-R3 | **Offline replay duplicates transitions** | Client action IDs + server-side idempotency (M06 FR-M06-06) |
| M11-R4 | **Guard assumes an update synced when it did not** | Visible per-action queue state (FR-M11-09) |
| M11-R5 | **RTL layout breaks components built for LTR** | Test both directions from the first screen; use logical (start/end) rather than physical (left/right) styling |
| M11-R6 | Accidental panic activation | Confirm window (FR-M11-07) |

### 8. Implementation Checklist

- [x] Expo + TypeScript scaffold, Expo Router navigation
- [x] Login, guard home, incident detail, panic, history, settings screens
- [x] Redux Toolkit store + mock data layer
- [ ] Swap mocks for RTK Query against FastAPI
- [ ] `socket.io-client` with JWT handshake
- [ ] Biometric flow
- [ ] **Assignment accept / reject**
- [ ] **Resolve outcome prompt**
- [ ] **Panic confirm window**
- [ ] **Offline write log with client action IDs + idempotent replay**
- [ ] **Per-action queue-state badges**
- [ ] **Urdu strings + RTL layout + language switch**
- [ ] GPS ping task
- [ ] Push handler + deep-link
- [ ] Jest tests on the transition reducer and replay logic
- [ ] Manual test on Android and iOS via Expo Go, in both languages

### 9. Owner / Reviewer

**Owner:** Ali. **Reviewer:** Sarwat (API contracts, idempotency). **Estimated effort:** 30–36 hours.

---

## M12 — Security Intelligence Assistant

### 1. Plain-English Summary

> *"M12 answers the three things a security operation actually needs repeatedly: routine questions about the incident record, the morning shift briefing that somebody currently writes by hand every day, and the narrative paragraph for an incident report. It never writes SQL — it picks from a fixed set of pre-written queries and fills in the blanks, which removes an entire class of security problem rather than trying to filter for it. It answers in Urdu if asked. And when the internet is down it keeps working: the routine questions need no model at all, and briefings fall back to a small model running on the box itself."*

### 2. Boundary Contract

- **Owns:** Intent routing, parameterised query templates, incident narration from bounded payloads, scheduled shift briefings, on-device model fallback, Urdu output, request audit log, rate limiting.
- **Forbidden from:** Pre-built dashboards (that's M09), model-performance metrics (that's M10), any data modification, authenticating users, **composing SQL**.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M12-01 | MUST | Route each request to one of three skills via **intent classification**: templated query, narration, or briefing. Unrecognised intents return a capability summary with examples rather than attempting a free-form answer. |
| FR-M12-02 | MUST | **Templated query skill.** The model selects one of a fixed set of pre-written **parameterised SQL templates** and supplies slot values. **The model SHALL NOT compose, emit, or influence SQL syntax.** Slots SHALL be bound as query parameters, never string-interpolated. |
| FR-M12-03 | MUST | **Narration skill.** Generate incident narrative from a **bounded structured payload** assembled by the backend. The model receives no database access and no arbitrary retrieval. |
| FR-M12-04 | MUST | **Shift briefing skill.** Generate a scheduled daily briefing — overnight incidents by class and priority, dismissal rate, camera health, unresolved items, busiest zone, comparison to the trailing 7-day average — delivered to the dashboard and, where configured, by email or WhatsApp. |
| FR-M12-05 | MUST | **Partition behaviour.** When the link is unavailable: templated queries execute and return formatted results **with no model involvement at all**; narration and briefing fall back to the local quantised model. Because the local model competes for CPU with the pipeline, fallback generation is restricted to scheduled or explicitly-requested operations, displays an expected-duration indicator, and does not support interactive chat. This limitation SHALL be stated in the UI. |
| FR-M12-06 | MUST | Execute all queries through a PostgreSQL role holding **`GRANT SELECT` only**, as defence in depth. |
| FR-M12-07 | MUST | Log every request, resolved intent, template identifier, bound parameters, row count and engine used to `assistant_queries`. |
| FR-M12-08 | MUST | Enforce **30 requests per hour per user**. |
| FR-M12-09 | MUST | Answer in the user's selected language, **including Urdu**, across all three skills. |
| FR-M12-10 | SHOULD | Cite source incident IDs in narration and query responses. |
| FR-M12-11 | SHOULD | Display example query chips on first use. |
| FR-M12-12 | MUST | **Local model by default for phrasing, narration and briefing — in connected mode too.** Incident specifics SHALL NOT leave the premises by default; the data-sovereignty claim in `IDEA.md` §4 does not survive a foreign LLM seeing the incident log. |
| FR-M12-13 | MUST | Cloud generation is an **off-by-default admin setting**; when enabled, camera names, zone names and incident IDs are redacted, and the admin panel states plainly what is transmitted. Intent classification MAY use cloud regardless — it sees only the user's own question. |
| FR-M12-14 | MUST | Record the serving engine (`LOCAL` \| `CLOUD` \| `NONE`) on every `assistant_queries` row. |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| POST | `/api/v1/assistant/query` | `{question, language}` → `{answer, sources, engine}` | COMMAND, SOCIETY_MANAGER, ADMIN |
| POST | `/api/v1/assistant/narrate/{incident_id}` | Report narrative for an incident | COMMAND, ADMIN |
| GET | `/api/v1/assistant/briefing?date=` | Retrieve a generated briefing | COMMAND, SOCIETY_MANAGER, ADMIN |
| POST | `/api/v1/assistant/briefing/generate` | Force generation now | ADMIN |
| GET | `/api/v1/assistant/history` | Request history for the current user | (same as query) |

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| Whitelisted analytics tables (via read-only role) | ✓ | ✗ |
| `assistant_queries` | ✓ | ✓ (written via the app role, not the read-only role) |
| `shift_briefings` | ✓ | ✓ |

### 6. Internal Classes / Services

```
app/assistant/
├── intent_router.py       IntentRouter — classify into 3 skills + unsupported
├── templates/
│   ├── registry.py        QueryTemplateRegistry — ~15 parameterised statements
│   └── definitions.sql    The templates themselves, reviewed like any other code
├── slot_filler.py         SlotFiller — model output → validated bound parameters
├── narrator.py            IncidentNarrator — bounded structured payload → prose
├── briefing.py            ShiftBriefingGenerator (Celery Beat, daily)
├── engines/
│   ├── base.py            LLMEngine ABC
│   ├── cloud.py           CloudLLMEngine
│   └── local.py           LocalLLMEngine (llama.cpp, quantised)
├── readonly_db.py         SQLAlchemy session bound to the GRANT-SELECT-only role
├── rate_limit.py          Redis sliding window, 30/hr/user
├── i18n.py                Response language selection (EN / UR)
├── audit.py               AssistantRequestLogger
└── models.py              AssistantQuery, ShiftBriefing SQLAlchemy
```

*(`agent.py` — the LangChain SQL agent — and `safety.py` — the four-layer SQL validator — are both removed. There is no generated SQL left to validate.)*

### 7. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Response latency (connected) | ≤ 8 s for a templated query |
| Response latency (partitioned) | Templated query ≤ 1 s (no model); briefing generation may take minutes, with an indicator |
| **Safety guarantee** | **Zero model-composed SQL reaches the database — verified by a test asserting every executed statement matches a registered template** |
| Auditability | 100 % of requests logged with intent, template ID and bound parameters |
| Localisation | All three skills answer in Urdu when selected |

### 8. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M12-R1 | **Prompt injection** | Structurally eliminated for the query path: the model chooses a template ID and slot values, never SQL. Slot values are validated against expected types and bound as parameters |
| M12-R2 | Cloud LLM outage | Local engine fallback; templated queries unaffected |
| M12-R3 | **Local model starves the detection pipeline of CPU** | Fallback generation restricted to scheduled or explicit requests; no interactive chat while partitioned (FR-M12-05) |
| M12-R4 | Cost overrun on the cloud API | Rate limit + per-day cap configurable in M13 |
| M12-R5 | Narration hallucinates details not in the record | Bounded structured payload only; incident-ID citations; narration presented as a draft the user edits |

### 9. Implementation Checklist

- [ ] `assistant_queries`, `shift_briefings` tables + migrations
- [ ] Postgres role with `GRANT SELECT` only
- [ ] **Query template registry (~15 parameterised statements)**
- [ ] **Intent router**
- [ ] **Slot filler with type validation and parameter binding**
- [ ] **Narrator over bounded payloads**
- [ ] **Shift briefing generator + Celery Beat schedule**
- [ ] **Cloud engine + local `llama.cpp` engine behind a common interface**
- [ ] Rate limiter
- [ ] Urdu response support
- [ ] React chat UI + briefing view
- [ ] **Test asserting every executed statement matches a registered template**
- [ ] **Test asserting briefing generation succeeds with the network disabled**

### 10. Owner / Reviewer

**Owner:** Ali. **Reviewer:** Sarwat (read-only role, Beat schedule), Hashir (briefing metric definitions). **Estimated effort:** 20–26 hours.

---

## M13 — Admin Panel + Watchdog + Operational Tooling

### 1. Plain-English Summary

> *"M13 is the admin's command centre and the system's heart monitor. Admins create users, register cameras and zones, tune AI thresholds that apply without restarting anything, and browse the audit log. Docker already restarts crashed containers, so M13 does not reimplement that — it watches, and it sends an SMS if something stays down for a minute. It also owns the unglamorous things that decide whether this system survives contact with reality: nightly backups with a restore procedure someone has actually run, structured logs you can trace an incident through, a CI pipeline, and a status page a society manager can read without knowing what a container is."*

### 2. Boundary Contract

- **Owns:** User CRUD, camera and zone registry CRUD, hot-applied pipeline configuration, audit-log browser, system-health dashboard and non-technical status page, service health monitoring with admin SMS, nightly backup with tested restore, CI pipeline and structured logging configuration.
- **Forbidden from:** Authenticating user requests at runtime, running ML, serving evidence, operator workflows, field-guard workflows, **writing a bespoke process supervisor**.

### 3. Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-M13-01 | MUST | All `/admin/*` endpoints require `ADMIN`; non-admin → HTTP 403. |
| FR-M13-02 | MUST | Create, read and update **users**: role, lock and unlock, deactivate and reactivate, a new password; each write audited. **Deactivated, never deleted.** |
| FR-M13-02a | MUST | **Badge numbers are staff IDs**: assigned by the server at creation (`NG-0007`), in order, role-neutral, never reused or changed; the form shows the likely next one. |
| FR-M13-03 | MUST | CRUD for **cameras** (RTSP URL encrypted, GPS, sub-stream preference, installation date) with a **Test Connection** action verifying RTSP and fetching one frame before save. |
| FR-M13-04 | MUST | CRUD for **zones** — polygon, active schedule, default priority, guard-zone flag — propagated to M03 within 5 s. Polygon drawing happens in M07's editor; M13 owns the records. |
| FR-M13-05 | MUST | AI pipeline configuration: gatekeeper thresholds, Tier-1 confidence, aggregator K and N, frame-skip stride, weapon-detector rate, low-light toggle, Re-ID threshold and embedding rate. Applied **without restart within 5 s**. |
| FR-M13-06 | MUST | **Audit Log Browser** filterable by date range, action type and actor, with CSV export. |
| FR-M13-07 | MUST | **Service supervision** provided primarily by Docker restart policies and container health checks. M13 polls health, exposes `/admin/health` (CPU, RAM, queue depth, stream count, disk usage, shadow-mode state), and **sends SMS to all ADMIN numbers if a critical service is unhealthy for > 60 s**. A bespoke process supervisor SHALL NOT be written. |
| FR-M13-08 | MUST | **Nightly backup**: scheduled `pg_dump` plus configuration export to the secondary disk, retaining 7 daily and 4 weekly snapshots. **The restore procedure SHALL be documented and executed successfully at least once before pilot deployment** — an untested backup is not a backup. |
| FR-M13-08a | MUST | **Evidence is in the backup, or its exclusion is a stated decision.** `pg_dump` preserves incident records but not MinIO objects; a database-only restore yields records whose every clip is a broken link. |
| FR-M13-09 | MUST | **Non-technical status page** readable without the ADMIN role: cameras online, detection running, link state, storage used, in plain language. |
| FR-M13-10 | MUST | OpenAPI documentation endpoints **disabled or ADMIN-restricted** in production configuration. |
| FR-M13-11 | MUST | Emit **structured JSON logs** with a `correlation_id` propagated from frame batch through detection, incident, evidence and notification. |
| FR-M13-12 | MUST | Maintain a **CI pipeline** running tests, lint and type-check on every push, with status visible in the repository. |
| FR-M13-13 | MUST | Provide a **one-command bring-up** of the full stack with seed data covering all five roles. |
| FR-M13-14 | SHOULD | Manual "restart service" actions with confirmation. |
| FR-M13-15 | SHOULD | Integrate the UPS shutdown hook so the host powers down cleanly on sustained power loss. |
| FR-M13-16 | MUST | **What needs the administrator, on the tabs**: counts on the administration tabs (accounts locked or paused, cameras offline; a mark for the internet link down), their total on the header's Admin tab, and a role with no active account stated on the accounts screen. |

### 4. API Endpoints

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET/POST | `/api/v1/admin/users` | List accounts; create one with a first password the person replaces and the next badge number | ADMIN |
| GET | `/api/v1/admin/users/next-badge` | The badge number the next account will get, read without taking it (FR-M13-02a) | ADMIN |
| PATCH | `/api/v1/admin/users/{id}` | Name, role, language (the badge number never changes); a role change ends the person's sessions | ADMIN |
| POST | `/api/v1/admin/users/{id}/lock` · `/unlock` | Lock until an administrator unlocks; unlock also lifts a pause after wrong passwords | ADMIN |
| POST | `/api/v1/admin/users/{id}/deactivate` · `/reactivate` | Deactivate (never delete) and back | ADMIN |
| POST | `/api/v1/admin/users/{id}/password` | A new first password, replaced at the next sign-in; any emailed link stops working | ADMIN |
| POST | `/api/v1/admin/users/{id}/invitation` | Email an invitation again (3 days, replacing the last), until the person has signed in. `POST /admin/users` takes `invite: true` instead of a password, and its answer says whether the email went | ADMIN |
| GET | `/api/v1/admin/email` | How the server sends email (relay, sender, where links point); never the password | ADMIN |
| POST | `/api/v1/admin/email/test` | A test email to the administrator's own address, audited | ADMIN |
| POST | `/api/v1/admin/users/{id}/totp/reset` | Forget someone else's authenticator, for a lost phone; they set a new one up at their next sign-in (FR-M01-12) | ADMIN |
| — | `/api/v1/cameras` | The camera registry, written by ADMIN through M02's routes (listed under M02) | ADMIN |
| GET/POST/PATCH/DELETE | `/api/v1/zones` | Zones; drawn by the operator, command or administrator (FR-M07-09), removal keeps the row | OPERATOR, COMMAND, ADMIN |
| GET/PATCH | `/api/v1/admin/ai-config` | The AI configuration (FR-M13-05); the answer also says whether a pipeline is running and whether it has applied the stored version | ADMIN |
| GET | `/api/v1/admin/audit-logs` · `/actions` · `/export` | The log by date range, action and actor, a page at a time, newest first; its action names; the same as CSV, the export itself audited (FR-M13-06) | ADMIN |
| GET | `/api/v1/admin/health` | Each service's state from the signal it gives off, the detection queue, load, memory and disk (FR-M13-07); no Docker socket | ADMIN |
| POST | `/api/v1/admin/backup/run` · `/restore/verify` | Manual backup · restore drill | ADMIN |
| POST | `/api/v1/admin/services/{name}/restart` | Manual restart | ADMIN |

### 5. Database Tables Touched

| Table | Read | Write |
|---|---|---|
| `users` | ✓ | ✓ (via M01 password helpers) |
| `cameras` | ✓ | ✓ |
| `zones` | ✓ | ✓ |
| `pipeline_config` | ✓ | ✓ (M03 reads via config channel) |
| `audit_logs` | ✓ | ✓ (admin actions) |
| `service_health` | ✓ | ✓ (health snapshots) |

### 6. Internal Classes / Services

```
app/admin/
├── user_service.py        UserService (CRUD + role + lock)
├── camera_service.py      CameraService (CRUD + Fernet + RTSP test)
├── zone_service.py        ZoneService (CRUD + config publish)               [new]
├── config_service.py      PipelineConfigService (validate + publish)
├── audit_browser.py       AuditLogBrowser + CSV exporter
├── status_page.py         PlainLanguageStatus                               [new]
└── routers.py             FastAPI /admin/* routes (ADMIN-guarded)

app/ops/
├── health_monitor.py      HealthPoller — reads container health, no supervision  [revised]
├── admin_sms.py           AdminSMSDispatcher (Twilio, debounced 5 min)
├── backup.py              NightlyBackup (pg_dump + config export + rotation)     [new]
├── restore.py             RestoreProcedure + drill verification                  [new]
└── logging_config.py      Structured JSON logging + correlation-ID middleware    [new]

deploy/
├── docker-compose.yml     restart policies + healthchecks provide supervision
├── Makefile               `make up`, `make seed`, `make backup`, `make restore`  [new]
└── .github/workflows/ci.yml  tests + lint + typecheck on every push             [new]
```

*(`watchdog/monitor.py` with the Docker SDK and `restart_strategy.py` from v2.0 are removed — Docker restart policies replace them.)*

### 7. Module-Specific NFRs

| Quality | Requirement |
|---|---|
| Hot config apply | ≤ 5 s after PUT |
| Health detection | ≤ 60 s for any critical service down |
| SMS-on-down | ≤ 60 s after detection, debounced |
| **Backup** | **Runs nightly; restore executed successfully at least once before pilot** |
| **Observability** | **A single incident traceable end-to-end by correlation ID across all processes** |
| **CI** | **Every push runs tests, lint and type-check** |
| Auditability | Every admin write logged immutably |

### 8. Module-Specific Risks

| # | Risk | Mitigation |
|---|---|---|
| M13-R1 | Health poller itself dies | It is a container with `restart: unless-stopped` like everything else; its liveness is visible on the status page |
| M13-R2 | Hot config update breaks the pipeline | Validation on PUT; auto-revert if a health check fails within 30 s |
| M13-R3 | Container upgrade breaking change | Pinned image versions; staging-first upgrade; CI regression suite |
| M13-R4 | **Backup exists but has never been restored** | Restore drill is a checklist item and an endpoint (`/restore/verify`), not an intention |
| M13-R5 | **Disk fills and everything stops** | Disk usage on the health snapshot and status page; MinIO lifecycle policy; alarm threshold |
| M13-R6 | **API docs expose the surface on the LAN** | Gated in production config (FR-M13-10) |

### 9. Implementation Checklist

- [ ] `pipeline_config`, `service_health` tables + migrations
- [ ] User CRUD endpoints
- [ ] Camera CRUD with Fernet + RTSP test
- [ ] **Zone CRUD with config publish**
- [ ] Config service with validation + publish + auto-revert
- [ ] Audit-log browser + CSV export
- [ ] Health snapshot endpoint
- [ ] **Plain-language status page**
- [ ] Admin SMS dispatcher with debounce
- [ ] **Docker restart policies + health checks in compose**
- [ ] **Nightly backup job + rotation**
- [ ] **Restore procedure documented and drilled once**
- [ ] **Structured JSON logging + correlation-ID middleware**
- [ ] **CI workflow: tests, lint, typecheck**
- [ ] **Makefile one-command bring-up + seed**
- [ ] **RTSP simulator service in compose**
- [ ] UPS shutdown hook
- [ ] React Admin Panel pages
- [ ] PyTest covering hot config, auto-revert and backup rotation

### 10. Owner / Reviewer

**Owner:** Sarwat. **Reviewer:** Ali (admin UI, status page), Hashir (config schema for M03). **Estimated effort:** 30–36 hours.

---

# Cross-Cutting Contracts (apply to ALL modules)

## CC1 — Partition Behaviour Per Module

| Module | Connected Mode | Partitioned Mode (link down) |
|---|---|---|
| M01 | Full auth | Full auth — Postgres is local, no external IdP |
| M02 | Full ingestion | Full ingestion — RTSP is local LAN |
| M03 | Full pipeline | Full pipeline — models are local |
| M04 | Full Re-ID | Full Re-ID — index is local |
| M05 | Evidence + pre-signed URLs | Same — MinIO is local |
| M06 | Full fan-out | Outbound messages persist in the durable queue; **idempotent replay on reconnection** |
| M07 | Full dashboard | Full dashboard + **partition banner** + audible siren |
| M08 | Full dashboard | Full dashboard (map tiles cached) |
| M09 | Full analytics | Full analytics |
| M10 | Full evaluation | Full evaluation and shadow-mode logging |
| M11 | Push + live sync | **Offline-first**: local write log with visible queue state; idempotent reconciliation on reconnection |
| M12 | All three skills via cloud model | **Templated queries work with no model at all**; narration and briefing fall back to the on-device model; interactive chat unsupported |
| M13 | Full admin + SMS | Full admin; SMS queues until the link returns; backups continue (local disk) |

**Only one capability is reduced under partition — interactive conversational use of the assistant.** Everything else either works unchanged or works with deferred outbound delivery.

## CC2 — Audit-Logging Contract

Every state-changing operation in every module writes to `audit_logs` via M01's `audit_log()` helper. Read-only operations do not log **unless they expose sensitive data** — evidence unmask and assistant requests always log. The table is append-only: the application role holds no UPDATE or DELETE grant.

## CC3 — Error Handling Convention

| Error Type | HTTP Status | Behaviour |
|---|---|---|
| Authentication failure | 401 | Redirect to login |
| Role insufficient | 403 | "Permission denied" |
| Resource not found | 404 | Standard error response |
| Illegal state transition | 409 | User-friendly conflict message |
| **Idempotent replay of a completed action** | **200** | **Return the original result — not an error** |
| Validation failure | 422 | Field-level errors |
| Rate limit | 429 | Retry-after time shown |
| Server error | 500 | Generic message to the user; full detail in structured logs with correlation ID |
| Notification failed | 503 | Operator banner; incident flagged |

Every error response carries the request's `correlation_id` so a user-reported problem can be located in the logs.

## CC4 — Observability Contract

- Every service emits **structured JSON logs**: level, timestamp, service, `correlation_id`, message, context.
- A `correlation_id` is generated at the frame batch and propagates through detection → incident → evidence → notification. It appears in `incident_events`, in every log line, and in every error response.
- Pipeline counters are **persisted**, not only exposed live, so health can be inspected historically.
- No secret, credential, RTSP URL or personal identifier is ever written to a log.

## CC5 — Testing and CI Contract

| Surface | Tooling | Bar |
|---|---|---|
| Backend + AI | PyTest | ≥ 80 % coverage, **enforced by CI** |
| Frontend | Vitest + React Testing Library | Every alert-action flow covered (verify, dismiss, undo, missed-detection, dispatch) |
| Mobile | Jest | Transition reducer and offline replay logic |
| E2E | Playwright | Full alert lifecycle; dispatch flow |
| Load | Locust | Capacity measurement for SC-2 |

CI runs tests, lint and type-check on every push. **No module is complete until its tests run in CI.**

## CC6 — Naming Conventions

- Endpoints: `/api/v1/` prefix, kebab-case, plural nouns (`/api/v1/incidents/{id}/transitions`)
- DB tables: snake_case, plural (`incident_events`)
- Python modules: snake_case · React components: PascalCase · TypeScript types: PascalCase
- Socket.IO events: `colon:separated` (`incident:created`, `camera:health_changed`)
- Redis Streams: `detection` · Redis pub/sub channels: `config:pipeline`

---

# Total Effort Snapshot

| Owner | Modules | Estimated Hours (Phase 3) |
|---|---|---|
| **Hashir** (AI/ML + Evaluation) | M03 (55–65 h), M04 (18–22 h), M09 (14–18 h), M10 (24–30 h) | **111–135 hours** |
| **Sarwat** (Backend Platform + Reliability) | M01 (18–22 h), M02 (18–22 h), M06 (34–40 h), M13 (30–36 h) | **100–120 hours** |
| **Ali** (Frontend / Mobile / Assistant) | M05 (16–20 h), M07 (32–38 h), M08 (20–26 h), M11 (30–36 h), M12 (20–26 h) | **118–146 hours** |

**Cross-cutting (shared):** Docker Compose stack, RTSP simulator, integration testing, deployment, documentation, demo preparation — approximately 20–30 hours each.

**Total across Phases 3–5: ~390–470 hours** across three people.

> **Balance note:** Ali carries the highest module count and the highest estimate. If this proves uneven in practice, **M12 is the module designed to move** — it has the fewest dependencies on other frontend work and its backend surface (templates, read-only role, Beat schedule) is closer to Sarwat's track than to Ali's. This is a deliberate release valve, not an oversight.

---

# Revision History

| Version | Date | Change | Rationale |
|---|---|---|---|
| **2.0** | 2026-05-04 | Initial implementation-ready module specification; 13 modules with boundary contracts | Panel feedback on module overlap |
| **2.1** | 2026-08-04 | **M03 rewritten**: motion-stack builder, binary Tier-1, 4-class Tier-2, zone rule engine, weapon demoted to priority booster, zone/shift suppression replacing appearance whitelist, shadow mode; `ptz_decision.py` removed | BDR-002, BDR-003, BDR-006, BDR-007 |
| | | **M06 rewritten**: dedicated triage consumer on a durable stream, escalation timer, single transitions endpoint, idempotency registry, channel ABC with two live channels and two adapters, durable queue with idempotent replay, cloud metadata sync | BDR-004; pub/sub in-process would duplicate incidents and lose events |
| | | **M07 extended**: banner for HIGH with modal reserved for CRITICAL, concurrent-alert behaviour, symmetric verify/dismiss, undo window, missed-detection reporting, zone editor, keyboard shortcuts, partition banner, non-colour priority encoding | The prior design engineered the over-trust bias it identified as a risk and left multi-alert behaviour undefined |
| | | **M10 extended**: event-level matcher, three-test-set reporting, shadow mode, false-alarm rate, scene-bias ablation, three-source active-learning export | "Event-level F1" was undefined; dismissal-only feedback biases away from recall |
| | | **M11 extended**: accept/reject, outcome capture, panic confirm window, visible queue state, Urdu + RTL; Bluetooth accessory removed | Workflow assumed acceptance; guard outcome is the highest-quality label; field users prefer Urdu |
| | | **M12 rewritten** as the Security Intelligence Assistant — intent router, template registry, narrator, briefing generator, cloud and local engines; LangChain agent and four-layer SQL validator removed | BDR-005 — there is no generated SQL left to validate |
| | | **M13 extended** with zone CRUD, backup and restore, structured logging, CI, one-command bring-up, status page, doc gating; bespoke Docker-SDK supervisor removed | Docker restart policies already supervise; the operational layer was missing entirely |
| | | **M01 extended**: Socket.IO handshake authentication, CSRF, per-IP rate limiting before lockout, console recovery | Real-time delivery bypassed REST authorisation; lockout was a DoS vector |
| | | **M02 revised**: byte-budgeted buffer, sub-stream preference, credential log filter, PTZ as an uncalled hook | 60 s of decoded frames is ~1.24 GB per camera |
| | | **M04 revised**: IoU tracker + embedding rate limiter, MSMT17 and site-recorded benchmarks, manual unlink, orphan purge | Unbounded embedding extraction was the largest uncapped CPU cost |
| | | **M05 revised**: face-only blur, mandatory unmask reason, partial-evidence fallback | Plate blurring deferred; burst load should degrade, not fail |
| | | **M08 revised**: zone layer, nearest-guard default, print-stylesheet report replacing server-side PDF | Same artefact at a fraction of the effort |
| | | **M09 revised**: area risk score removed in favour of a patrol-planning view; materialised views removed | Invented weights cannot be defended; indexed queries suffice at this volume |
| | | **Ownership updated** (M09 → Hashir, M12 → Ali); **dependency map is now genuinely acyclic**; CC1 rewritten as partition behaviour; **CC4 observability and CC5 testing/CI contracts added**; endpoints versioned under `/api/v1/` | Platform bottleneck removed from the critical path; the DAG claim was previously false as drawn |
| **2.2** | 2026-09-05 | *(Backfilled — this row and 2.3 were never recorded at the time.)* **M06:** four requirements sharing two numbers, corrected | The version advanced twice with no history entry, so the document could not explain its own state |
| **2.3** | 2026-09-05 | *(Backfilled.)* Realignment to the SRS v2.4 chain | As above |
| **2.4** | 2026-09-05 | **Requirement-id audit against `SRS_v2.md`.** `FR-M07-11/12` and `FR-M12-09/10/11` were each defined twice, the newer requirements having been inserted at the top of a block over numbers already taken below; renumbered to **M07 16/17** and **M12 12/13/14**. `FR-M06-12a` was `FR-M06-09b` under a second name — the same 10-second transport acknowledgement — and is merged. `FR-M13-12` contradiction with the SRS resolved in this document's favour. Version removed from the H1, which said v2.1 while the version line said 2.3 | A duplicate id silently overwrites one of the two requirements in every reader's head, and the checklist that tracks it |
| **2.5** | 2026-10-16 | **M01's web session (F1, B1).** `/auth/session` added for the browser on `HttpOnly` cookies with a double-submit CSRF token; `/auth/csrf` folded into it; `/auth/refresh` now returns the rotated pair; the socket handshake accepts the session cookie | NFR-SEC-4 had been unimplemented (O-19); the auth flow was rewritten in the frontend restructure |
| **2.18** | 2026-10-22 | **The review as built (F6, B6, B9 in part).** M09 serves `/analytics/heatmap`, `/trends` and `/patrol` over incidents a person verified, in the estate's time, patrol planning by counts and recency only; M10 serves `/analytics/model-review` with shadow-mode false alarms per camera-hour, alerts per zone and the dismissal rate by day, and states SRS §9.1's rule and that no evaluation run exists; the society manager may read the gatekeeper funnel | The review had no data source, and the evaluation figures cannot exist before trained models are evaluated |
| **2.19** | 2026-10-18 | **FR-M13-16 revised (SRS v2.10):** M13's administrator overview gives way to counts on the administration tabs and the header's Admin tab; `/admin` opens the accounts screen. No route changes: the counts are read from `GET /admin/users`, `GET /cameras` and `GET /system/status` | The lead's review: the overview repeated the tabs |
| **2.17** | 2026-10-22 | **Investigation as built (F5, B7, B15).** `GET /incidents` takes `q`, matching an id from its start, a camera's name or area, or the class, across every incident; M12 answers in the reader's language (narration, briefing and query explanations in Urdu by rules), states its limitation with every narration, and reports usage at `GET /assistant/usage`; the narrator speaks the outcomes guards record | Search had covered only the loaded page (D58), the assistant answered only in English (O-6), and the narrator was keyed by outcomes the enum never had |
| **2.16** | 2026-10-22 | **Failing safely as built (F4, B27, B28).** M06's 90-second auto-assignment now notifies the assigned guard and emits the status change to their room; a guard's panic is a `PANIC` notification to every other guard on duty (FR-M11-07a), each carrying the camera's name and who pressed it; M07 holds a dismissal for its ten-second undo before sending it, and reopens a day's dismissals with a reason; M11 keeps every action in a local outbox with its state until the server has it; the coverage view reads `GET /coverage/gaps` from the status page | The auto-assigned guard was never told, a panic reached one colleague, and an undone dismissal would have been written as a training label before being reversed |
| **2.15** | 2026-10-22 | **The incident loop as built (F3, B14, B23 to B25).** M07's grid takes frames over the socket (`live:watch`, `live:frame`) and HLS only for the full-size camera, relayed at `/cameras/{id}/live/{file}`; M08 counts pins with `GET /incidents/by-camera` on self-hosted tiles and polls guard positions; M11's endpoints are the `/guards/me/…` routes as served, with `notification:ack` and `PUT /guards/me/push-token`; a notification fan-out starts a drain at once, the 30-second sweep remaining the replay | The tables named routes that never existed (`/guards/locations`, `/panic`), and a dispatch waited up to 30 s for the sweep against FR-M06-12's ten |
| **2.14** | 2026-10-22 | **Running the estate as built (F2, B4, B5).** The plain status lives on `GET /system/status` (the planned `GET /status` folded into it, as B5 said); `/admin/health` and `/admin/audit-logs` (with `/actions` and `/export`) as built. Restarting a service from the browser (FR-M13-14, SHOULD) is deferred: it needs the Docker socket, which is root on the host | The routes that exist; the restart decision was taken in the project lead's absence and is open to review |
| **2.13** | 2026-10-22 | **M13's endpoint table written as built (F2).** Cameras are written through M02's `/cameras`, zones through `/zones` (editable by operator and command as well), and the AI configuration is `GET/PATCH /admin/ai-config`, not `/admin/pipeline-config`; its answer reports `pipeline_running`, `pipeline_current` and `pipeline_applied_at`, from a version the pipeline records after each reload | The planned paths were never built; these are the ones that exist |
| **2.12** | 2026-10-22 | **The camera registry as built (F2, B3).** `POST`/`PATCH`/`DELETE /cameras`, Test Connection on a typed address or a saved camera (`/test-connection`, replacing the planned `/test`), and a sub-stream address beside the main one (migration 023), which the pipeline ingests when preferred; `GET /cameras` reports when the running pipeline last heard from each camera | The routes as they were built; the sub-stream address gives FR-M02-03's preference something to switch to |
| **2.11** | 2026-10-22 | **Signing in safely, as built (F2, B18–B20; SRS v2.9).** M01 gains the second-factor routes (`/auth/session/code`, `/enrol`, `/enrol/confirm`), `/auth/session/activity`, and sessions: a password sign-in starts one, every token carries its id, and the server refuses a request or refresh past twelve hours, or past fifteen idle minutes for a desk role; `/auth/login` takes `totp_code`. M13 gains `POST /admin/users/{id}/totp/reset` | The routes as they were built; the administrator reset is recorded in SRS v2.9 |
| **2.10** | 2026-10-22 | **Accounts revised on review (SRS v2.8).** M13 gains FR-M13-02a (badge numbers as staff IDs, with `GET /admin/users/next-badge`; the badge leaves the create and update bodies) and FR-M13-16 (the administrator's overview); M01 gains FR-M01-05a (the console password reset) and FR-M01-18 rules out composition rules | Asked for by the project lead on reviewing the accounts screen; the console reset closes the one account that had no recovery |
| **2.9** | 2026-10-22 | **The accounts screen's contract (F2, B2; SRS v2.7).** M13's user endpoints written as built: no `DELETE`, since accounts are deactivated, never deleted; lock, unlock, deactivate, reactivate and a new password as actions of their own, each audited. M01 gains FR-M01-19 and `POST /auth/session/password` | `DELETE` would have erased the person the audit log names; separate actions make each change its own audited event |
| **2.8** | 2026-10-22 | **M01 sign-in hardening (SRS v2.6).** FR-M01-11 and FR-M01-12 raised to MUST (an app lock on the guard app; a TOTP second factor for `ADMIN` and `SECURITY_COMMAND`); FR-M01-16 (12-hour sessions), FR-M01-17 (idle sign-out for desk roles, operators exempt) and FR-M01-18 (password rules) added | Decided with the project lead after a review of sign-in security in F2 |
| **2.7** | 2026-10-22 | **M01: a refresh inside the grace window gets the same successor (B17).** `/auth/session/refresh` and `/auth/refresh` resend an unspent successor to a token presented again within 20 s of its rotation, instead of refusing it | A refresh whose answer never reached the client signed that client out, though the server had already rotated the token |
| **2.6** | 2026-10-21 | **M06's partition signal and banner filters (F1, B12 and B13).** `GET /system/status` and the `system:uplink` event report the internet uplink, probed every 15 seconds; `GET /incidents` gains `notification_failed`, `unassignable` and `open`. M07 consumes both for its status header and persistent banners | The partition banner (FR-M07-11, NFR-PART-3) had no server-side signal, and the NOTIFICATION_FAILED and UNASSIGNABLE banners could only count the incidents on the latest page |
| **2.20** | 2026-10-30 | **M03's learned path wired and running on the trained models** (plan tasks 5.2–5.5). §7 tree updated to the files that exist; **§7a added** — the Tier-1 v3 and Tier-2 v4 bundles and exactly what the pipeline feeds each. §10 checklist brought up to date: eight items built in Phases 3–6 were still unticked, and the training items are now done. Status row in the module index corrected from "Bouncers 1–2 implemented" **Low-light enhancer, weapon branch and cross-source fold built** the same day — §7 tree, §5 tables (no `guard_shifts`: a guard zone's schedule is its shift, per WORKFLOW B3) and §10 updated | The models were trained on Kaggle with recipes of their own — time-based resampling, motion-only stacks, person crops, a merged class — and a model fed differently from how it was trained loads, runs and is wrong on every frame. The recipe is therefore read from each model's own config and proven against its reference script |
| **2.21** | 2026-11-27 | **Reached from outside, email and push (plan 3.92; SRS v2.12).** M01: `/auth/forgot-password` with a 30-minute single-use link (not 24 hours), `/auth/link`, and `/auth/reset-password` taking invitations as well. M13: invitations (`invite: true` on create, `POST /admin/users/{id}/invitation`) and `/admin/email`, `/admin/email/test`. M06: the email channel live over SMTP and push live through Expo to FCM, in §7's tree; verified CRITICAL incidents emailed to security command and the society manager. M12: the 06:00 briefing emailed to the same roles (FR-M12-04's "where configured, by email") | Built for the final demo on the project lead's plan; a reset link is a way into an account, so it lives half an hour, not a day |

---

*End of MODULES_v2.md — version 2.21, 2026-11-27. All 13 modules locked. No overlap, no cycles, panel-defensible.*
