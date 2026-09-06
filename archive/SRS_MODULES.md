# Nigraan — SRS Module Specifications (M01–M13)

> ## ⛔ SUPERSEDED — DO NOT USE AS A SOURCE OF TRUTH
>
> This is SRS_MODULES v1.0, kept only as a historical record.
> **The current document is `docs/MODULES_v2.md` — always read the version in the repository.**
>
> Its own header says "Baselined", which was true when written and is not now.
>
> Nothing in `archive/` is maintained. Where it disagrees with `docs/`,
> `docs/` is correct and this file is simply out of date. See the root
> `README.md` for the current document chain.

**Project:** Nigraan — AI-Powered Surveillance & Crime Detection System
**Document Type:** Software Requirements Specification (SRS)
**Section:** Module Specifications (M01 – M13)
**Version:** 1.0 — Baselined
**Classification:** Academic / Internal
**Total Modules:** 13 (M01 – M13)

---

## 1. Scope of This Document

This document specifies the functional and non-functional requirements for all **thirteen modules** comprising the Nigraan platform. Each module section provides:

- A structured overview table.
- A plain-English module description.
- A responsibilities list.
- A full interface and API endpoint inventory.
- A Functional Requirements Specification (FRS) table with **MoSCoW priority classification**.
- A Non-Functional Requirements table covering performance, security, availability, and other quality attributes.

> **Note:** This is the **updated module structure** following teacher feedback. The earlier 15-module breakdown in `SRS.md` (M1–M15) has been consolidated and restructured into 13 baselined modules below.

---

## 2. Module Index

| ID | Module Name | Priority | Status | Technology |
|---|---|---|---|---|
| **M01** | User Authentication & Access Control | CRITICAL | Baselined | FastAPI `/auth/*` routes |
| **M02** | Video Ingestion & Stream Management | CRITICAL | Baselined | Python |
| **M03** | AI Video Processing Pipeline | CRITICAL | Baselined | Python |
| **M04** | Person Re-Identification & Tracking | HIGH | Baselined | Python |
| **M05** | Evidence Capture & Storage | HIGH | Baselined | Python |
| **M06** | Incident Lifecycle & Dispatch | CRITICAL | Baselined | FastAPI |
| **M07** | Operator Surveillance Dashboard | HIGH | Baselined | React.js |
| **M08** | Police Command Dashboard | HIGH | Baselined | React.js |
| **M09** | Crime Analytics & Reporting | MEDIUM | Baselined | React.js |
| **M10** | AI Model Performance Dashboard | MEDIUM | Baselined | React.js |
| **M11** | Mobile Application for Field Officers | HIGH | Baselined | React Native |
| **M12** | AI Chatbot for Crime Intelligence | MEDIUM | Baselined | LangChain |
| **M13** | Admin Panel | HIGH | Baselined | React.js Admin Panel |

### Priority Legend
- **CRITICAL** — Core system function; failure renders the platform non-operational.
- **HIGH** — Major feature; significantly impacts operator or officer workflow.
- **MEDIUM** — Valuable enhancement; system functional without it.

### Requirement Classification (MoSCoW)
- **MUST** — Mandatory requirement; the system is non-compliant without it.
- **SHOULD** — Strongly recommended; expected absent a documented reason for deferral.
- **COULD** — Desirable if schedule and resources permit.

---

## 3. Module Specifications

---

## M01 — User Authentication & Access Control

| Field | Value |
|---|---|
| **Module ID** | M01 |
| **Module Name** | User Authentication & Access Control |
| **Priority** | CRITICAL |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | FastAPI `/auth/*` routes · PostgreSQL (`users`, `refresh_tokens`, `audit_log` tables) · bcrypt · PyJWT (RS256) · Redis (token blacklist) |

### Module Overview
M01 governs all authentication and authorisation operations across the Nigraan platform. It is the **single trust boundary** through which every operator, police officer, administrator, and AI service must pass before accessing any protected resource.

### Responsibilities
- Issue and validate signed JWT access tokens (**15-minute expiry**) and HttpOnly refresh tokens (**7-day expiry**).
- Enforce role-based access control (RBAC) with four roles: **OPERATOR, POLICE_OFFICER, ADMIN, AI_SERVICE**.
- Log every authentication event, token refresh, permission check failure, and logout to the immutable AuditLog table.
- Lock accounts after **five consecutive failed login attempts** and notify administrators.
- Support future MFA integration via TOTP without requiring schema changes.

### Interfaces & API Endpoints
- `POST /auth/login` — accepts credentials, returns token pair.
- `POST /auth/refresh` — validates refresh token, issues new access token.
- `POST /auth/logout` — revokes refresh token.
- `GET  /auth/me` — returns current user profile and role.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M01-01** | MUST | The system SHALL authenticate users with a username/email and password, returning a signed JWT access token and an HttpOnly refresh token upon success. |
| **FR-M01-02** | MUST | The system SHALL enforce role-based route guards, rejecting requests from users whose role does not match the required permission with HTTP 403. |
| **FR-M01-03** | MUST | The system SHALL write an immutable AuditLog entry for every login, logout, token refresh, and permission denial, capturing timestamp, user ID, IP address, and action. |
| **FR-M01-04** | MUST | The system SHALL lock a user account for 30 minutes after five consecutive failed login attempts within a 10-minute sliding window. |
| **FR-M01-05** | SHOULD | The system SHOULD support TOTP-based multi-factor authentication as an optional enhancement without requiring database schema migration. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Security** | All passwords stored as bcrypt hashes (cost factor ≥ 12). Tokens signed with RS256. Refresh tokens stored as SHA-256 hashes only. |
| **Performance** | Token validation latency **< 5 ms at p99** on production hardware. |
| **Availability** | Authentication service availability **≥ 99.9%** (monthly). |
| **Auditability** | AuditLog entries are append-only; no UPDATE or DELETE permitted on the table. |

---

## M02 — Video Ingestion & Stream Management

| Field | Value |
|---|---|
| **Module ID** | M02 |
| **Module Name** | Video Ingestion & Stream Management |
| **Priority** | CRITICAL |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | Python · OpenCV VideoCapture · asyncio · PostgreSQL (`cameras` table) · AES-256 (Fernet) · Redis Pub/Sub (health events) |

### Module Overview
M02 establishes and maintains live RTSP connections to all registered CCTV cameras, manages camera metadata, monitors stream health in real time, and supplies decoded frame buffers to the AI pipeline (M03). It is the **entry point** for all video data in Nigraan.

### Responsibilities
- Connect to camera RTSP URLs (stored AES-256 encrypted) via OpenCV VideoCapture.
- Maintain a configurable rolling frame buffer per camera (**default 500 frames at native FPS**).
- Expose a stream-health heartbeat: mark cameras **HEALTHY, DEGRADED, or OFFLINE** based on frame arrival rate.
- Persist camera metadata (name, location, GPS coordinates, FOV, owner zone) in the `Camera` table.
- Provide admin endpoints to register, update, deactivate, and delete cameras.

### Interfaces & API Endpoints
- **Internal:** `frame_buffer[camera_id]` — thread-safe deque consumed by M03.
- `GET  /cameras` — list all cameras with health status.
- `POST /cameras` — register a new camera (ADMIN only).
- `PUT  /cameras/{id}` — update camera metadata.
- `DELETE /cameras/{id}` — deactivate camera.
- `GET  /cameras/{id}/health` — real-time health snapshot.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M02-01** | MUST | The system SHALL maintain a persistent RTSP connection to each registered camera, automatically reconnecting within **5 seconds** of a stream drop. |
| **FR-M02-02** | MUST | The system SHALL maintain a rolling frame buffer of **at least 500 frames per camera** to support pre-incident clip extraction by M05. |
| **FR-M02-03** | MUST | The system SHALL classify each camera stream as **HEALTHY, DEGRADED (frame rate < 80% of nominal), or OFFLINE** and expose this status via API. |
| **FR-M02-04** | MUST | The system SHALL store RTSP URLs encrypted with AES-256 at rest; plaintext URLs SHALL NOT appear in logs, API responses, or error messages. |
| **FR-M02-05** | SHOULD | The system SHOULD support simultaneous ingestion of **at least 16 camera streams on a 4-core CPU server** without dropping frames. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Performance** | Frame buffer write latency **< 2 ms per frame**. Reconnection time **< 5 s**. |
| **Scalability** | Architecture must support horizontal scaling to **64+ concurrent streams** via additional ingestion workers. |
| **Security** | RTSP URLs encrypted AES-256; decrypted only in-process memory. |
| **Reliability** | Automatic reconnection with **exponential back-off (max 30 s)** on stream failure. |

---

## M03 — AI Video Processing Pipeline

| Field | Value |
|---|---|
| **Module ID** | M03 |
| **Module Name** | AI Video Processing Pipeline |
| **Priority** | CRITICAL |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | Python · OpenCV (CLAHE, MOG2, Farneback optical flow) · YOLOv8n (Ultralytics) · PyTorch (C3D / SlowFast) · Celery workers · Redis event bus |

### Module Overview
M03 is the **computational core** of Nigraan. It receives raw frames from M02, applies low-light enhancement, filters frames through a **three-stage gatekeeper** to discard non-actionable content, assembles temporal clip windows, and runs the crime detection model. Detections above the confidence threshold are forwarded to M06 for incident creation.

### Responsibilities
- Apply CLAHE low-light enhancement to frames from dark or poorly-lit cameras.
- **Stage 1 gatekeeper** — MOG2 background subtraction; reject frames below the foreground pixel threshold.
- **Stage 2 gatekeeper** — YOLOv8n person-presence check; reject frames containing no persons.
- **Stage 3 gatekeeper** — optical flow chaos scoring; reject frames with insufficient motion complexity.
- Assemble **16-frame temporal windows** from passing frames and run the C3D/SlowFast crime classifier.
- Publish detection events (crime class, confidence, camera ID, timestamp, keyframe) to M06 via internal event bus.

### Interfaces & API Endpoints
- **Input:** `frame_buffer[camera_id]` from M02.
- **Output:** `DetectionEvent` → M06 event bus.
- `GET /pipeline/status` — current per-camera gatekeeper statistics.
- `GET /pipeline/metrics` — precision, recall, F1, gatekeeper pass rates (consumed by M10).

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M03-01** | MUST | The system SHALL apply CLAHE low-light enhancement to all frames before gatekeeper evaluation. |
| **FR-M03-02** | MUST | The system SHALL implement a three-stage gatekeeper (MOG2 → YOLOv8n → optical flow) and SHALL NOT pass a frame to the crime classifier unless it passes all three stages. |
| **FR-M03-03** | MUST | The system SHALL classify crime events into **seven categories: Abuse, Assault, Burglary, Fighting, Robbery, Shooting, and Normal**, using a temporal deep learning model operating on 16-frame windows. |
| **FR-M03-04** | MUST | The system SHALL publish a DetectionEvent to M06 within **2 seconds** of the final frame in a detected window being processed. |
| **FR-M03-05** | SHOULD | The system SHOULD achieve **≥ 85% precision and ≥ 80% recall** on the UCF-Crime test split under standard lighting conditions. |
| **FR-M03-06** | SHOULD | The gatekeeper SHOULD filter **≥ 70% of incoming frames** before they reach the crime classifier, reducing GPU utilisation by a proportional factor. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Latency** | End-to-end pipeline latency (frame arrival to DetectionEvent) **< 3 s at 4 simultaneous streams**. |
| **Accuracy** | Crime classifier precision **≥ 85%**, recall **≥ 80%** on UCF-Crime test set. |
| **Efficiency** | Gatekeeper must reduce frames reaching classifier by **≥ 70%**. |
| **Observability** | Per-stage pass/reject counts exposed on `/pipeline/metrics` for M10. |

---

## M04 — Person Re-Identification & Tracking

| Field | Value |
|---|---|
| **Module ID** | M04 |
| **Module Name** | Person Re-Identification & Tracking |
| **Priority** | HIGH |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | Python · OSNet (torchreid) · scikit-learn (cosine similarity) · PostgreSQL (`suspects`, `suspect_trails` tables) · MinIO object storage |

### Module Overview
M04 extracts appearance embeddings from person bounding-box crops detected across all cameras, matches them using cosine similarity against an embedding gallery, and constructs **chronological suspect trails**. These trails are consumed by M07 for operator review.

### Responsibilities
- Accept person crops from YOLOv8 detections triggered by M03 detection events.
- Extract **512-dimensional appearance embeddings** using a lightweight Re-ID model (OSNet or similar).
- Match embeddings against the gallery using cosine similarity with a configurable threshold (**default 0.75**).
- Build and persist chronological `SuspectTrail` records (suspect_id, camera_id, timestamp, bounding_box, thumbnail_url).
- Expose suspect trail queries by suspect ID and time range.

### Interfaces & API Endpoints
- **Input:** person crop images from M03 DetectionEvents.
- `GET /suspects/{id}/trail` — full chronological trail for a suspect.
- `GET /suspects/{id}/thumbnail` — latest appearance thumbnail.
- `GET /suspects` — list active suspects with last-seen time.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M04-01** | MUST | The system SHALL extract a 512-dimensional appearance embedding from every person crop associated with a DetectionEvent. |
| **FR-M04-02** | MUST | The system SHALL match each new embedding against the gallery and assign the crop to an existing suspect identity if cosine similarity exceeds the configured threshold, otherwise creating a new suspect record. |
| **FR-M04-03** | MUST | The system SHALL persist a timestamped SuspectTrail entry (camera, bounding box, thumbnail URL) for every matched or new suspect crop. |
| **FR-M04-04** | SHOULD | The system SHOULD achieve a **Rank-1 re-identification accuracy of ≥ 80%** on the Market-1501 benchmark under controlled lighting. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Latency** | Embedding extraction and gallery match **< 100 ms per crop** at batch size 1. |
| **Accuracy** | Rank-1 accuracy **≥ 80%** on Market-1501 benchmark. |
| **Storage** | Thumbnails stored in object storage (S3/MinIO); only URLs persisted in PostgreSQL. |
| **Privacy** | Embeddings and thumbnails associated only with incident-linked suspects; **purged after 90 days** per data-retention policy. |

---

## M05 — Evidence Capture & Storage

| Field | Value |
|---|---|
| **Module ID** | M05 |
| **Module Name** | Evidence Capture & Storage |
| **Priority** | HIGH |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | Python · OpenCV (frame extraction) · FFmpeg (H.264 encoding) · Celery (async tasks) · MinIO / AWS S3 · PostgreSQL (`evidence_records` table) |

### Module Overview
M05 asynchronously extracts pre-incident video clips (**30 s before detection**) and keyframe snapshots from the rolling frame buffer maintained by M02, encodes them, and persists them to object storage. Evidence URLs are attached to the incident record managed by M06.

### Responsibilities
- On DetectionEvent receipt, immediately snapshot **30 seconds of pre-incident frames** from the M02 buffer.
- Encode the clip to **H.264 MP4** at native resolution.
- Extract **three keyframes** (at T-30 s, T-15 s, T=detection) as JPEG snapshots.
- Upload clip and snapshots to MinIO/S3 and return presigned URLs.
- Attach evidence URLs to the corresponding Incident record via M06.

### Interfaces & API Endpoints
- **Input:** DetectionEvent from M06.
- **Output:** `EvidenceRecord` (clip_url, keyframe_urls[]) → M06.
- `GET /evidence/{incident_id}` — retrieve evidence URLs for an incident.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M05-01** | MUST | The system SHALL extract and encode a minimum **30-second pre-incident video clip in H.264 MP4 format** for every confirmed detection. |
| **FR-M05-02** | MUST | The system SHALL extract **at least three keyframe JPEG snapshots** per incident and store them in object storage. |
| **FR-M05-03** | MUST | The system SHALL complete evidence upload and attach URLs to the incident record within **10 seconds** of receiving the DetectionEvent. |
| **FR-M05-04** | SHOULD | The system SHOULD retain evidence for a minimum of **90 days** and enforce automated deletion thereafter in compliance with data-retention policy. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Latency** | Evidence upload complete within **10 s** of DetectionEvent. |
| **Durability** | Object storage configured with **3× replication**; evidence durability **≥ 99.999%**. |
| **Async** | All encoding and upload operations executed asynchronously via Celery; SHALL NOT block M06 incident creation. |
| **Retention** | Automated **90-day lifecycle policy** enforced at the storage bucket level. |

---

## M06 — Incident Lifecycle & Dispatch

| Field | Value |
|---|---|
| **Module ID** | M06 |
| **Module Name** | Incident Lifecycle & Dispatch |
| **Priority** | CRITICAL |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | FastAPI · PostgreSQL (`incidents`, `incident_logs` tables) · WebSocket (FastAPI native) · Firebase Cloud Messaging (push) · Celery |

### Module Overview
M06 is the **state machine** governing the full lifecycle of every crime incident, from initial AI detection through operator verification, police dispatch, field officer acknowledgement, and final resolution or dismissal. It coordinates between all other modules and is the **single source of truth** for incident status.

### Responsibilities
- Create Incident records from DetectionEvents, assigning priority (HIGH/MEDIUM/LOW) based on crime class.
- Manage the state machine: **DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED → ACKNOWLEDGED → RESOLVED / DISMISSED**.
- Push real-time alert notifications to the operator dashboard (M07) via WebSocket.
- Trigger police dispatch notifications to M08 upon operator verification.
- Record all state transitions with actor, timestamp, and notes in the IncidentLog.
- Expose paginated incident list and detail APIs for consumption by M07, M08, M09, and M10.

### Interfaces & API Endpoints
- `POST /incidents` — create incident from DetectionEvent (internal, AI_SERVICE role).
- `GET  /incidents` — paginated list with filters (date, class, status, camera).
- `GET  /incidents/{id}` — full incident detail with evidence and trail.
- `POST /incidents/{id}/verify` — operator verification action.
- `POST /incidents/{id}/dismiss` — operator dismissal action.
- `POST /incidents/{id}/dispatch` — trigger police dispatch.
- `POST /incidents/{id}/resolve` — field officer resolution.
- `WS   /ws/alerts` — real-time alert stream to M07 operator dashboard.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M06-01** | MUST | The system SHALL create an Incident record within **1 second** of receiving a DetectionEvent, assigning priority based on crime class mapping. |
| **FR-M06-02** | MUST | The system SHALL enforce the state machine and reject any state transition that does not follow the defined sequence, returning HTTP 409. |
| **FR-M06-03** | MUST | The system SHALL push a WebSocket alert message to all connected operator dashboard clients within **500 ms** of incident creation. |
| **FR-M06-04** | MUST | The system SHALL record every state transition in IncidentLog with actor ID, timestamp, old state, new state, and optional notes. |
| **FR-M06-05** | MUST | The system SHALL trigger a push notification to relevant field officer mobile devices via M11 within **2 seconds** of the DISPATCHED state being entered. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Latency** | Incident creation **< 1 s**. WebSocket push **< 500 ms**. Dispatch notification **< 2 s**. |
| **Consistency** | State machine transitions are serialised per incident using database row-level locking. |
| **Auditability** | Full IncidentLog immutable; every transition recorded. |
| **Availability** | Incident API availability **≥ 99.9%** (monthly). |

---

## M07 — Operator Surveillance Dashboard

| Field | Value |
|---|---|
| **Module ID** | M07 |
| **Module Name** | Operator Surveillance Dashboard |
| **Priority** | HIGH |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | React.js · Tailwind CSS · WebSocket client · Video.js (clip playback) · FastAPI REST (M06, M04, M02) |

### Module Overview
M07 is the **primary interface for surveillance operators**. It provides a real-time camera grid, an alert verification queue, an evidence review panel, and suspect trail visualisation. All operator actions (verify, dismiss) are executed via the M06 API and reflected immediately in the UI.

### Responsibilities
- Display up to **16 live camera feeds** in a configurable grid layout.
- Subscribe to the M06 WebSocket alert stream and surface new alerts with audio/visual notification.
- Present the alert verification queue with sortable priority and timestamp columns.
- Render the evidence review panel: pre-incident clip playback and keyframe gallery.
- Visualise suspect trails on a timeline with cross-camera thumbnails.
- Execute verify, dismiss, and dispatch actions via M06 REST API.

### Interfaces & API Endpoints
- **Consumes:** `GET /incidents`, `GET /incidents/{id}`, `WS /ws/alerts` (M06).
- **Consumes:** `GET /suspects/{id}/trail` (M04).
- **Consumes:** `GET /cameras` (M02).
- **Produces:** `POST /incidents/{id}/verify | /dismiss` (M06).

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M07-01** | MUST | The system SHALL display a real-time camera grid of up to 16 feeds, updating at a minimum of **5 FPS per camera**. |
| **FR-M07-02** | MUST | The system SHALL display a new alert notification (audio chime + on-screen badge) within **1 second** of receiving a WebSocket alert message. |
| **FR-M07-03** | MUST | The system SHALL allow the operator to verify or dismiss an alert and display confirmation that the M06 state transition succeeded. |
| **FR-M07-04** | MUST | The system SHALL display the pre-incident video clip and keyframe snapshots for any selected incident. |
| **FR-M07-05** | SHOULD | The system SHOULD visualise the suspect trail as a horizontal timeline with camera-labelled thumbnail nodes. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Responsiveness** | Alert notification within **1 s** of WebSocket receipt. UI interactions **< 200 ms**. |
| **Compatibility** | Fully functional on **Chrome and Firefox** (latest two major versions) at **1920×1080**. |
| **Accessibility** | Colour-blind-safe priority palette; ARIA labels on all interactive controls. |

---

## M08 — Police Command Dashboard

| Field | Value |
|---|---|
| **Module ID** | M08 |
| **Module Name** | Police Command Dashboard |
| **Priority** | HIGH |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | React.js · Leaflet.js · ReportLab / WeasyPrint (PDF) · FastAPI `/police/*` routes · PostgreSQL |

### Module Overview
M08 provides dispatch officers with an **interactive incident map**, live officer location tracking, dispatch controls, and automated PDF incident report generation. Access is restricted to users with the **POLICE_OFFICER or ADMIN** role.

### Responsibilities
- Display active incidents as map pins with priority-colour coding on a Leaflet.js map.
- Show live field officer locations updated via M11 GPS pings.
- Enable dispatch of the nearest available officer to a verified incident.
- Generate a structured PDF incident report on demand.
- Display the full incident timeline including evidence links and state history.

### Interfaces & API Endpoints
- **Consumes:** `GET /incidents` (M06) — active verified incidents.
- **Consumes:** `GET /officers/locations` (M11) — live officer GPS.
- **Produces:** `POST /incidents/{id}/dispatch` (M06).
- **Produces:** `GET /incidents/{id}/report.pdf` — PDF generation.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M08-01** | MUST | The system SHALL display all active verified incidents as map markers, colour-coded by priority (**red=HIGH, amber=MEDIUM, green=LOW**). |
| **FR-M08-02** | MUST | The system SHALL show live field officer GPS positions updated at a maximum interval of **10 seconds**. |
| **FR-M08-03** | MUST | The system SHALL allow a dispatch officer to assign a field officer to an incident, triggering a DISPATCHED state transition in M06. |
| **FR-M08-04** | SHOULD | The system SHOULD generate a downloadable PDF incident report containing incident metadata, evidence thumbnails, and the state-transition log. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Map Performance** | Map renders up to **200 concurrent incident pins** without perceptible lag. |
| **Access Control** | All M08 routes guarded by POLICE_OFFICER or ADMIN JWT role check. |
| **PDF Generation** | PDF report generation completes within **5 seconds** for incidents with up to 10 evidence items. |

---

## M09 — Crime Analytics & Reporting

| Field | Value |
|---|---|
| **Module ID** | M09 |
| **Module Name** | Crime Analytics & Reporting |
| **Priority** | MEDIUM |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | React.js · Recharts · Leaflet.js · FastAPI `/analytics/*` routes · PostgreSQL (materialised views) · ReportLab (PDF) |

### Module Overview
M09 delivers spatial and temporal crime analytics to operators and administrators. It renders crime heatmaps, frequency trend charts, area risk scores, and provides automated PDF summary reports for configurable date ranges.

### Responsibilities
- Aggregate incident data by crime class, camera zone, and time period.
- Render an interactive choropleth crime heatmap on a Leaflet.js base map.
- Plot temporal trend charts (daily, weekly, monthly) using Recharts.
- Compute area risk scores from incident frequency and recency.
- Export analytics summaries as downloadable PDF reports.

### Interfaces & API Endpoints
- `GET /analytics/heatmap?from=&to=` — aggregated spatial data.
- `GET /analytics/trends?class=&period=` — temporal trend data.
- `GET /analytics/risk-scores` — per-zone risk scores.
- `GET /analytics/report.pdf?from=&to=` — downloadable PDF report.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M09-01** | MUST | The system SHALL provide a filterable crime heatmap showing incident density by geographic zone for any user-selected date range. |
| **FR-M09-02** | MUST | The system SHALL display temporal trend charts with **daily, weekly, and monthly** granularity, filterable by crime class. |
| **FR-M09-03** | SHOULD | The system SHOULD compute and display a **risk score (0–100)** for each camera zone, updated daily from the incident database. |
| **FR-M09-04** | SHOULD | The system SHOULD generate a downloadable PDF analytics report summarising incident counts, top crime classes, and heatmap snapshot for a selected period. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Query Performance** | Analytics queries on up to **1M incident records** complete within **3 seconds** using materialised views. |
| **Data Freshness** | Heatmap and trend data refreshed at maximum **15-minute intervals** via scheduled aggregation job. |

---

## M10 — AI Model Performance Dashboard

| Field | Value |
|---|---|
| **Module ID** | M10 |
| **Module Name** | AI Model Performance Dashboard |
| **Priority** | MEDIUM |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | React.js · Recharts · FastAPI `/ml/*` routes · PostgreSQL (`model_evaluations`, `gatekeeper_metrics` tables) |

### Module Overview
M10 provides administrators and AI engineers with **live visibility into the crime classifier's statistical performance** and the gatekeeper pipeline's efficiency. It surfaces per-class precision, recall, F1, confusion matrices, and gatekeeper pass/reject ratios.

### Responsibilities
- Consume `/pipeline/metrics` from M03 to display gatekeeper efficiency per camera and per stage.
- Display per-class precision, recall, and F1 scores from the latest model evaluation run.
- Render an interactive confusion matrix heatmap.
- Track model version history and allow comparison of two evaluation runs.
- Surface alerts when any per-class F1 score drops below a configurable threshold.

### Interfaces & API Endpoints
- `GET /ml/metrics/classifier` — latest per-class precision, recall, F1.
- `GET /ml/metrics/gatekeeper` — per-stage, per-camera pass/reject counts.
- `GET /ml/metrics/confusion` — confusion matrix data.
- `GET /ml/versions` — model version history.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M10-01** | MUST | The system SHALL display per-class precision, recall, and F1 score for the active crime classifier model. |
| **FR-M10-02** | MUST | The system SHALL display gatekeeper pass and reject counts per stage (**MOG2, YOLOv8n, optical flow**) and per camera. |
| **FR-M10-03** | MUST | The system SHALL render an interactive confusion matrix allowing the user to hover over cells to see absolute counts. |
| **FR-M10-04** | SHOULD | The system SHOULD surface a visual alert when any per-class F1 score drops below the administrator-configured threshold (**default 0.75**). |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Refresh Rate** | Metrics refreshed every **60 seconds**; on-demand refresh available. |
| **Access Control** | M10 routes restricted to **ADMIN role only**. |

---

## M11 — Mobile Application for Field Officers

| Field | Value |
|---|---|
| **Module ID** | M11 |
| **Module Name** | Mobile Application for Field Officers |
| **Priority** | HIGH |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | React Native · Expo · Firebase Cloud Messaging · SQLite (offline queue) · FastAPI `/mobile/*` routes |

### Module Overview
M11 delivers a **React Native mobile application** to field police officers. It receives real-time push notifications for dispatched incidents, displays incident detail and video evidence, transmits officer GPS location to M08, and supports offline-resilient status updates.

### Responsibilities
- Receive Firebase Cloud Messaging push notifications for DISPATCHED incidents.
- Display incident detail: crime class, priority, location, evidence thumbnails, and pre-incident clip.
- Transmit officer GPS coordinates to the back-end at a configurable interval (**default 10 s**).
- Allow field officers to acknowledge dispatch, update status, and mark incidents resolved.
- Queue status updates locally when offline and sync on reconnection.

### Interfaces & API Endpoints
- **Consumes:** FCM push payload from M06.
- **Consumes:** `GET /incidents/{id}` (M06).
- **Produces:** `POST /incidents/{id}/acknowledge | /resolve` (M06).
- **Produces:** `POST /officers/location` — GPS coordinate update.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M11-01** | MUST | The system SHALL deliver a push notification to the assigned field officer's device within **3 seconds** of the DISPATCHED state being entered in M06. |
| **FR-M11-02** | MUST | The system SHALL display full incident details and allow the officer to acknowledge, update status, and resolve the incident. |
| **FR-M11-03** | MUST | The system SHALL transmit the officer's GPS coordinates to the server at a maximum interval of **10 seconds** while the app is in the foreground. |
| **FR-M11-04** | MUST | The system SHALL queue status update actions locally when no network connectivity is available and automatically sync within **30 seconds** of reconnection. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Offline Resilience** | Status updates queued locally; sync within **30 s** of reconnection. |
| **Push Latency** | Notification delivered within **3 s** of dispatch event. |
| **Battery** | GPS polling implemented using OS-native batched location APIs to minimise battery drain. |
| **Platform** | Supports **iOS 15+ and Android 10+** (React Native). |

---

## M12 — AI Chatbot for Crime Intelligence

| Field | Value |
|---|---|
| **Module ID** | M12 |
| **Module Name** | AI Chatbot for Crime Intelligence |
| **Priority** | MEDIUM |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | LangChain · Gemini (Google AI) · FastAPI `/chatbot/*` routes · PostgreSQL (read-only role) · React.js chat UI |

### Module Overview
M12 provides a **natural language interface** allowing authorised operators and administrators to query the incident database using plain English. It uses LangChain with Gemini as the reasoning model and enforces strict **read-only database access** to prevent any data modification via the chatbot.

### Responsibilities
- Accept natural language queries from authenticated operators and administrators.
- Use LangChain SQL Agent with Gemini to translate queries to read-only SQL.
- Enforce a database user with **SELECT-only privileges**; no INSERT, UPDATE, or DELETE permitted.
- Return structured answers with source-incident references.
- Log every query and generated SQL to the AuditLog for review.

### Interfaces & API Endpoints
- `POST /chatbot/query` — `{ question: string }` → `{ answer: string, sources: IncidentRef[] }`.
- `GET  /chatbot/history` — paginated query history for the current user.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M12-01** | MUST | The system SHALL accept natural language questions and return answers derived exclusively from the Nigraan incident database. |
| **FR-M12-02** | MUST | The system SHALL enforce read-only database access for all chatbot-generated queries; any generated SQL containing **INSERT, UPDATE, DELETE, or DROP** SHALL be rejected before execution. |
| **FR-M12-03** | MUST | The system SHALL log every user query, the generated SQL, and the response to the AuditLog table. |
| **FR-M12-04** | SHOULD | The system SHOULD return relevant incident IDs or camera references as **source citations** alongside each answer. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Safety** | Database connection string for chatbot uses a **read-only PostgreSQL role**; enforced at the infrastructure level. |
| **Latency** | Chatbot response returned within **8 seconds** for standard queries. |
| **Auditability** | **100% of chatbot queries logged** with generated SQL visible to ADMIN users. |

---

## M13 — Admin Panel

| Field | Value |
|---|---|
| **Module ID** | M13 |
| **Module Name** | Admin Panel |
| **Priority** | HIGH |
| **Version** | 1.0 |
| **Status** | Baselined |
| **Technology Stack** | React.js Admin Panel · FastAPI `/admin/*` routes · AdminService · PostgreSQL · AES-256 (Fernet) · Redis (config pub/sub) |

### Module Overview
M13 is the **web-based administration interface** providing system administrators with unified control over user accounts, camera registry, AI pipeline configuration, audit log review, and system health monitoring. All administrative actions are protected by the ADMIN JWT role and written to the AuditLog.

### Responsibilities
- **User management:** create, update, deactivate, and assign roles to all system users.
- **Camera registry:** register, update, and deactivate cameras; configure RTSP URLs (AES-256 encrypted).
- **AI pipeline configuration:** adjust gatekeeper thresholds, model confidence cutoffs, and frame-sampling stride.
- **Audit log review:** searchable, filterable read-only view of all AuditLog entries.
- **System health monitoring:** display service uptime, database connection pool, and stream ingestion statistics.

### Interfaces & API Endpoints
- `GET/POST/PUT/DELETE /admin/users` — user lifecycle management.
- `GET/POST/PUT/DELETE /admin/cameras` — camera registry management.
- `GET/PUT             /admin/pipeline/config` — AI pipeline configuration.
- `GET                 /admin/audit-logs` — read-only audit log browser.
- `GET                 /admin/health` — system health snapshot.

### Functional Requirements (FRS)

| Req. ID | Priority | Requirement Statement |
|---|---|---|
| **FR-M13-01** | MUST | The system SHALL restrict all `/admin/*` routes to users holding the ADMIN role; any request from a non-ADMIN JWT SHALL be rejected with HTTP 403. |
| **FR-M13-02** | MUST | The system SHALL write an AuditLog entry for every administrative write operation (user create/update/delete, camera create/update/delete, config change), capturing the administrator ID, timestamp, and changed values. |
| **FR-M13-03** | MUST | The system SHALL allow administrators to create, update, deactivate, and permanently delete user accounts and assign or change their roles. |
| **FR-M13-04** | MUST | The system SHALL allow administrators to adjust AI pipeline configuration parameters (gatekeeper thresholds, model confidence, stride) and apply changes **without restarting the pipeline service**. |
| **FR-M13-05** | SHOULD | The system SHOULD display a system health dashboard showing CPU/memory usage, PostgreSQL connection pool occupancy, active camera stream count, and Celery worker queue depth. |

### Non-Functional Requirements

| Quality Attribute | Requirement |
|---|---|
| **Security** | ADMIN role enforced at JWT middleware level on every request. AES-256 for RTSP URLs. |
| **Auditability** | Every admin write logged; AuditLog entries immutable. |
| **Hot Config** | Pipeline config changes applied **without service restart within 5 seconds**. |
