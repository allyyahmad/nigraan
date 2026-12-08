# Nigraan — Software Requirements Specification

> **Project:** Nigraan — Edge-AI Surveillance for Bounded Premises
> **Institution:** COMSATS University Islamabad, Islamabad Campus
> **Programme:** Bachelor of Science in Data Science (2023–2027)
> **Document Version:** 2.12
> **Date:** 2026-11-27
> **Status:** CURRENT — supersedes SRS v2.0 (2026-05-04), `SRS.md` v1.0 and `SRS_MODULES.md` v1.0
> **Source-of-truth:** `IDEA.md` v1.3 (locked) + `SCOPE_v2.md` v2.3 (locked)
> **Rule:** No statement in this document may contradict IDEA.md or SCOPE_v2.md. If a contradiction is discovered, IDEA/SCOPE is updated first.
> **Revision rationale:** Appendix C.

---

## Team

| Name | Registration No. | Role |
|---|---|---|
| Muhammad Hashir | CIIT/SP23-BDS-034/ISB | AI / ML and Evaluation — M03, M04, M09, M10 |
| Sarwat Irum Irfani | CIIT/SP23-BDS-046/ISB | Backend Platform and Reliability — M01, M02, M06, M13 |
| Ali Ahmad | CIIT/SP23-BDS-006/ISB | Frontend / Mobile / Assistant — M05, M07, M08, M11, M12 |

**Supervisor:** Mam Nusrat Shaheen
**Project Sponsor:** COMSATS University Islamabad, Islamabad Campus

---

# Chapter 1 — Introduction

## 1.1 Purpose

This SRS specifies the complete software requirements for **Nigraan**, an edge-AI surveillance and dispatch system for bounded high-risk premises (gated housing societies, university campuses, industrial parks). It is the canonical functional and non-functional specification consumed by every downstream design, implementation, testing, and deployment artefact.

## 1.2 Document Conventions

| Convention | Meaning |
|---|---|
| **MUST** | Mandatory — system is non-compliant without it. |
| **SHOULD** | Strongly recommended — expected unless documented deferral. |
| **COULD** | Desirable if schedule and resources permit. |
| **FR-Mxx-yy** | Functional Requirement `yy` of Module `Mxx`. |
| **NFR-XXX-n** | Non-Functional Requirement `n` of category `XXX`. |
| **SC-n** | Success Criterion `n` (acceptance test). |
| **[Target]** | Number to be measured during development. |
| **[Literature]** | Number sourced from cited published work. |
| **[Demo]** | Number verifiable live in the panel demonstration. |

## 1.3 Intended Audience

- **Project team** (Hashir, Sarwat, Ali) — implementation reference.
- **Supervisor** (Mam Nusrat Shaheen) — review and progress assessment.
- **FYP Evaluation Panel** — defence baseline.
- **Pilot site stakeholders** (gated society security manager + IT admin) — operational specification.

## 1.4 Project Scope (Brief)

Nigraan ingests live RTSP video from IP cameras at a single bounded premises, runs a multi-stage AI pipeline on commodity CPU hardware to detect four learned crime classes (Fighting, Assault, Robbery, Shooting) and, by deterministic rule, Intrusion. Detections route through a confidence-tiered triage with human-in-the-loop verification, and verified incidents reach operators (web), security command (web + map), and on-site guards (mobile, Urdu, offline-first). When the internet link is up, alerts additionally fan out via WhatsApp / SMS / Email / FCM Push. **Core detection, recording, dashboards, and on-site mobile continue to function with the internet physically disconnected**, and queued outbound messages replay idempotently on reconnection.

Full scope, in/out boundaries, and competitive positioning are defined in `SCOPE_v2.md`.

## 1.5 References

| Ref | Document |
|---|---|
| R1 | `IDEA.md` v1.3 — Project Idea (locked) |
| R2 | `SCOPE_v2.md` v2.3 — Project Scope (current) |
| R3 | `MODULES_v2.md` — implementation-ready module specification |
| R4 | `WORKFLOW_v2.md` — sequence, activity and state workflows |
| R5 | `DATA_PLAN.md` — dataset roles, licences, access status, splitting discipline |
| R6 | `EVAL_PLAN.md` — measurement protocol for every success criterion |
| R7 | `SDS_v2.md` — Software Design Specification (edits pending realignment) |

Dataset and model citations are consolidated in `SCOPE_v2.md` §23 and `DATA_PLAN.md`.

---

# Chapter 2 — Overall Description

## 2.1 Product Perspective

Nigraan is a **standalone, self-contained product** deployed on a single edge-class server inside the customer's local network. It connects to the customer's existing IP cameras (RTSP) and serves three frontends (Operator Dashboard, Security Command Dashboard, Mobile App) over the LAN. External integrations (WhatsApp Business, Twilio SMS, SendGrid Email, Firebase FCM Push, a cloud LLM for the assistant, and an optional cloud metadata endpoint) are **connected-mode enhancements** — none are required for core function.

### 2.1.1 System context

```mermaid
flowchart LR
    subgraph Premises["Bounded Premises (LAN)"]
        Cameras[("IP Cameras (RTSP)<br/>sub-stream preferred")]
        EdgeSrv["Nigraan Edge Server<br/>(Mini-PC, CPU-only inference)"]
        LocalLLM["On-device model<br/>(assistant fallback)"]
        OpDash["Operator Dashboard<br/>+ Zone Editor (web)"]
        CmdDash["Security Command<br/>Dashboard (web)"]
        Mobile["Guard Mobile App<br/>(WiFi LAN, Urdu)"]
    end

    subgraph Internet["Internet (Optional — coordination only)"]
        WA[WhatsApp Business]
        SMS[Twilio SMS]
        Email[Email over SMTP]
        FCM[Push: Expo to FCM]
        LLM[Cloud LLM API]
        SYNC[Optional metadata sync<br/>endpoint]
    end

    Cameras -- RTSP --> EdgeSrv
    EdgeSrv -- HTTPS / WS --> OpDash
    EdgeSrv -- HTTPS / WS --> CmdDash
    EdgeSrv -- HTTPS / WS --> Mobile
    EdgeSrv --- LocalLLM
    EdgeSrv -. when connected .-> WA
    EdgeSrv -. when connected .-> SMS
    EdgeSrv -. when connected .-> Email
    EdgeSrv -. when connected .-> FCM
    EdgeSrv -. assistant only .-> LLM
    EdgeSrv -. metadata only, never video .-> SYNC
```

**No video ever crosses the Internet boundary in this diagram.** Only notification payloads, assistant prompts built from bounded structured records, and incident metadata.

## 2.2 Product Functions (Overview)

1. Live multi-camera RTSP ingestion (sub-stream preferred)
2. Two-tier cascade detection of 4 learned crime classes
3. **Rule-based Intrusion detection** via a zone-and-schedule engine, with an operator zone editor
4. Weapon sub-detection as a priority booster and evidence annotation
5. Low-light enhancement (CLAHE + gamma)
6. Confidence-tiered triage (HIGH / MEDIUM / LOW)
7. Cross-camera Person Re-ID (forward + backward suspect trail), rate-bounded
8. Mobile app for on-site guards — offline-first, Urdu, panic button, accept/reject
9. Store-and-forward multi-channel notifications with idempotent replay
10. Privacy-preserving evidence (face auto-blur, audit-logged unmask)
11. Analytical dashboards (heatmaps, trends, patrol planning)
12. **Security Intelligence Assistant** — templated queries, shift briefings, incident narration, offline fallback
13. **Closed active-learning loop** — dismissals + operator-reported missed detections + guard on-scene outcomes
14. **Evaluation harness** — event-level matching, three test sets, false-alarm rate, scene-bias ablation
15. Watchdog, admin panel, and operational tooling (CI, logging, backup)

## 2.3 User Classes and Characteristics

| Role | Characteristics | Primary Surface |
|---|---|---|
| **Surveillance Operator** | 1–3 control-room staff per shift. Continuous interaction. Low technical expertise. Verifies/dismisses AI alerts, configures zones. | Operator Dashboard + Zone Editor (M07) |
| **Security Command / Dispatcher** | Senior security manager, often off-site. Low–moderate technical expertise. Dispatches guards, produces incident reports. | Security Command Dashboard (M08) |
| **On-Site Security Guard / Responder** | Field guards. Minimal technical expertise, **often more comfortable in Urdu than English**. Receives push, updates status, panic button. Often offline. | Mobile App (M11) |
| **System Administrator** | Society IT staff. High technical expertise. Manages users, cameras, zones, AI thresholds, audit logs, backups. | Admin Panel (M13) |
| **Estate / Society Manager** | Buyer/owner stakeholder. Reviews monthly trends and the daily shift briefing. Moderate technical expertise. | Analytics + Assistant (M09 + M12) |

## 2.4 Operating Environment

### Edge server (per deployment)
- **Hardware:** 4–8 vCPU mini-PC, 16 GB RAM, 1 TB NVMe SSD + a separate backup disk. Optional Hailo-8 / Jetson Orin Nano accelerator for higher stream counts.
- **OS:** Ubuntu 22.04 LTS server.
- **Containerisation:** Docker + Docker Compose, with restart policies providing the supervision layer.
- **Backend platform:** FastAPI (Python) + Celery + Redis 7 (broker, pub/sub, **Streams**, cache; AOF persistence enabled) + PostgreSQL 15 + MinIO + Socket.IO.
- **AI runtime:** Python 3.10+, ONNX Runtime CPU EP (INT8 where applicable), OpenCV 4.x.
- **Assistant fallback runtime:** `llama.cpp` with a ~3B quantised instruct model (~2 GB), used only for scheduled or explicitly-requested generation.
- **Networking:** Gigabit LAN; cameras accessible via RTSP over the local subnet.

### Model training environment (off-site, not part of the deployed system)
- **Kaggle GPU** (30 h/week, P100 / T4×2), used for Tier-1, Tier-2, YOLO and Re-ID fine-tuning.
- **This is a development-time resource only.** No GPU exists at the deployment site and none is required. The train-on-GPU / infer-on-CPU boundary is a hard architectural commitment (BO-10).

### Web clients
- **Browsers:** Chrome / Firefox / Edge — latest two major versions. Minimum resolution 1280×720.

### Mobile clients
- **Platforms:** Android 10+ and iOS 14+. RAM ≥ 3 GB.
- **Connectivity:** WiFi (LAN) preferred; **fully functional offline**, reconciling on reconnection.
- **Languages:** English and Urdu, with right-to-left layout.

## 2.5 Design and Implementation Constraints

| Constraint | Rationale |
|---|---|
| CPU-only inference on site must remain viable | No GPU at the deployment site (BO-10). The gatekeeper cascade and two-tier design enable this. |
| Edge-primary operation; partition tolerance required | Cloud inference is infeasible at this bandwidth and price point; the link is unreliable. SC-7 demo. |
| No video leaves the premises | Data-sovereignty and cost. Only metadata is eligible for optional off-site sync. |
| No biometric / facial identification | Re-ID uses appearance embeddings only. Legal and ethical boundary. |
| No model-composed SQL | The assistant selects parameterised templates and fills slots. Eliminates the injection risk class. |
| No multi-tenant SaaS in v1 | Single-deployment, single-organisation prototype. |
| Open-source stack end-to-end | Cost target: per-site one-time PKR ≤ 250,000. |
| Pakistan-specific UX | WhatsApp as an outbound channel; **Urdu with RTL on the mobile surface and assistant output**; SIM-card SMS support. |

## 2.6 Assumptions and Dependencies

| ID | Assumption / Dependency |
|---|---|
| A1 | Customer's existing IP cameras are RTSP-capable (any vendor). |
| A2 | Customer LAN is reasonably stable (RTSP packet loss < 5 %). |
| A3 | Pilot site provides physical access for mini-PC installation and stable mains power. |
| A4 | **Kaggle GPU access (30 h/week) is available for model training.** Training is off-site and development-time only; inference is CPU-only at the edge. No paid cloud compute is required. |
| A5 | Public datasets listed in `DATA_PLAN.md` remain accessible under research-use terms. |
| A6 | FastAPI, Celery, Redis, PostgreSQL, and MinIO remain actively maintained open-source projects. |
| A7 | Twilio / SendGrid / Firebase / WhatsApp Business / cloud LLM APIs remain commercially available (connected-mode features only — no impact on core function if any becomes unavailable). |
| **A8** | **Dataset availability is verified, not assumed.** Access and licence for every dataset in `DATA_PLAN.md` is confirmed in week 1. Any dataset that cannot be obtained has a declared substitute; no single dataset is load-bearing (see R10). |
| **A9** | Cameras expose a low-resolution sub-stream profile. Where a camera does not, the main stream is downscaled at ingest, at additional CPU cost accounted for in the capacity budget. |

---

# Chapter 3 — System Architecture

## 3.1 High-level Architecture (Layered + Event-Driven + Edge-First)

```mermaid
flowchart TB
    subgraph Pres["Presentation Layer"]
        OP["Operator Dashboard + Zone Editor<br/>(React + Vite + shadcn)"]
        CMD["Security Command Dashboard<br/>(React + Leaflet)"]
        MOB["Mobile App<br/>(React Native + Expo, Urdu/RTL)"]
        ADM["Admin Panel<br/>(React)"]
    end

    subgraph Backend["Backend Layer"]
        API["FastAPI<br/>(REST + JWT auth + RBAC + CSRF)"]
        SIO["Socket.IO Server<br/>(authenticated handshake, role-gated rooms)"]
        CEL["Celery Workers<br/>(fan-out, evidence, exports)"]
        BEAT["Celery Beat<br/>(analytics, briefing, purge, backup)"]
    end

    subgraph Triage["Triage Consumer (own process)"]
        TRG["Triage Agent<br/>reads Redis Stream consumer group"]
    end

    subgraph AI["AI Processing Layer (Python workers)"]
        ING["Stream Ingestion (M02)"]
        GK["Gatekeeper<br/>(MOG2 → YOLOv8n → Optical Flow)"]
        ZONE["Zone + Schedule<br/>Rule Engine"]
        MS["Motion-Stack Builder"]
        T1["Tier-1 Binary Screener"]
        AGG["Sliding-Window Aggregator"]
        T2["Tier-2 Temporal Classifier"]
        WP["Weapon Sub-Detector<br/>(zone/shift suppression)"]
        REID["Re-ID Engine<br/>(OSNet, rate-bounded)"]
    end

    subgraph Data["Data Layer"]
        PG["PostgreSQL 15<br/>(incidents, cameras, zones, users, audit)"]
        REDIS["Redis 7 (AOF)<br/>(Streams, queues, embeddings, cache)"]
        S3["MinIO<br/>(evidence, thumbnails)"]
    end

    subgraph Notify["Outbound (Connected Mode Only)"]
        FCMCH[FCM Push]
        SMSCH[Twilio SMS]
        WACH[WhatsApp Business]
        EMCH[Email over SMTP]
        SYNC[Optional metadata sync]
    end

    subgraph Ops["Reliability & Ops Layer"]
        WD["Watchdog + Health (M13)"]
        BKP["Nightly backup + restore"]
        LOG["Structured logging<br/>(correlation IDs)"]
    end

    Pres -- HTTPS REST --> API
    Pres -- WebSocket --> SIO
    API --> Data
    CEL --> Data
    BEAT --> CEL
    SIO --> REDIS
    ING -- decoded frames --> GK
    GK --> MS --> T1 --> AGG --> T2
    GK --> ZONE
    GK --> WP
    GK --> REID
    T2 -- DetectionEvent --> REDIS
    ZONE -- ZoneEvent --> REDIS
    WP -- WeaponSignal --> REDIS
    REDIS -- Stream --> TRG
    TRG --> PG
    TRG --> SIO
    TRG -- enqueue --> CEL
    CEL -- fan-out --> Notify
    REID --> PG
    WD -. monitors .-> AI
    WD -. monitors .-> Backend
    LOG -. instruments .-> Backend
    LOG -. instruments .-> AI
```

**Two structural properties to note.** First, the **Triage Agent runs in its own process**, consuming a durable Redis Stream consumer group — not in-process behind the API on a fire-and-forget pub/sub channel. This is what makes detections survive an API restart and prevents duplicate incidents when more than one API worker is running. Second, **there is no arrow from the AI layer back to M02**: the PTZ control loop that previously created that cycle has been deferred, so the module graph is genuinely acyclic.

## 3.2 Detection Pipeline — Frame's Journey

```
 1. Camera (RTSP sub-stream)   → frame arrives at 30 fps
 2. Frame Skipper              → keep 1 in N (default N=3); 67% dropped
 3. Bouncer 1 — Motion (MOG2)  → drop if motion < 2% or > 60% of frame
 4. Bouncer 2 — Person (YOLO)  → drop if no person present
 5. Bouncer 3 — Chaos (OptFlow)→ drop if motion is calm/routine
 6. Tier-1 — Binary Screener   → EfficientNet-B0 on motion-stacked input.
                                 Normal or anomalous. NOT a class decision.
 7. Sliding-Window Aggregator  → escalate only if K of last N sampled frames agree
 8. Tier-2 — Temporal Classifier → VideoMAE on the 16-frame buffer; assigns one of
                                 4 classes + confidence (only ~1% reach here)
 9. Triage Agent               → HIGH (≥90%) / MEDIUM (60–89%) / LOW (<60%)
10. Action Layer               → operator queue + dashboards + notifications
```

**Parallel branches (not cascade stages):** the zone-and-schedule rule engine evaluates Bouncer 2's person detections and can raise an Intrusion alert directly; the weapon sub-detector runs at reduced rate on Bouncer-2-passing frames and elevates the priority of an existing alert; the Re-ID engine extracts one appearance embedding per tracked person per ~2 s.

### 3.2.1 Latency and CPU budget

Per [Target] in SC-2. Core estimates are for **8 concurrent cameras at 640×360, 30 fps input with N=3 frame skip** — approximately 80 frames/second entering Bouncer 1. All figures are to be measured and republished; this table is the budget, not the result.

| Stage | Latency if frame passes | % of input reaching it | Est. sustained cores @ 8 cameras |
|---|---|---|---|
| RTSP decode (sub-stream) | — | 100 % | 0.5 – 1.0 |
| Frame Skipper | 0 ms | 100 % in → 33 % out | ~0 |
| Bouncer 1 (MOG2) | ≤ 5 ms | 33 % | ~0.4 |
| Bouncer 2 (YOLOv8n) | ≤ 30 ms | 33 % → ~10 % out | ~0.8 |
| **Zone + schedule rule** | ≤ 1 ms | evaluated on B2 person detections | negligible |
| Bouncer 3 (Optical Flow) | ≤ 20 ms | ~10 % | ~0.2 |
| Motion-stack construction | ≤ 3 ms | ~5 % | ~0.02 |
| Tier-1 (EfficientNet-B0, ONNX INT8) | ≤ 80 ms | ~3 % | ~0.25 |
| Aggregator (Redis lookup) | ≤ 10 ms | ~3 % | negligible |
| **Weapon sub-detector (YOLO, 1 in 3 B2 passes)** | ≤ 30 ms | ~3 % | ~0.3 |
| **Re-ID (OSNet, 1 crop per track per 2 s)** | ≤ 50 ms | rate-bounded | ~0.3 |
| Tier-2 (VideoMAE, ONNX INT8) | ≤ 1500 ms | ~0.5 % | burst only |
| Triage + Socket.IO push | ≤ 200 ms | per incident | negligible |
| Platform (FastAPI, Celery, Postgres, Redis, MinIO) | — | — | ~0.5 |
| **Total sustained** | | | **≈ 3.3 – 3.8 cores** |
| **End-to-end (worst case real crime)** | **≤ 3 s** | — | — |

> **Why this table matters:** version 2.0's budget accounted only for the action cascade and omitted the weapon detector and Re-ID, which together are a comparable load. A budget that ignores two of the three concurrent model families is not a budget. The revised total is what justifies the honest capacity claim of 8–12 cameras rather than 30.

## 3.3 End-to-End Sequence — Verified Crime Alert

```mermaid
sequenceDiagram
    participant CAM as IP Camera
    participant ING as M02 Ingestion
    participant GK as M03 Gatekeeper
    participant T1 as Tier-1 Screener
    participant AGG as Aggregator
    participant T2 as Tier-2 Classifier
    participant STR as Redis Stream
    participant TR as Triage Agent (own process)
    participant DB as PostgreSQL
    participant EVT as Socket.IO
    participant OP as Operator Dashboard
    participant EVID as M05 Evidence Worker
    participant FAN as M06 Fan-Out Worker
    participant MOB as Mobile App

    CAM->>ING: RTSP frames (sub-stream, 30 fps)
    ING->>GK: decoded frame (1 in N)
    GK->>T1: passed frame (~3% of input)
    T1->>AGG: binary anomaly score
    AGG->>T2: escalate after K of N agree
    T2->>STR: DetectionEvent (class, confidence)
    STR->>TR: consumer-group read (acknowledged)
    TR->>DB: INSERT incident (status=PENDING_VERIFICATION)
    TR->>EVT: emit incident:created
    EVT->>OP: alert appears in queue
    Note over OP: unattended > threshold → M06 escalation timer fires
    OP->>DB: POST /transitions {to: VERIFIED}
    DB->>EVID: trigger evidence capture (Celery)
    EVID->>EVID: extract clip, blur faces
    EVID->>DB: attach evidence URL
    DB->>FAN: enqueue fan-out
    FAN-->>MOB: FCM push
    FAN-->>FAN: SMS / WhatsApp / Email (or durable queue if partitioned)
    EVT->>MOB: incident:status_changed
```

## 3.4 Backend Architecture — FastAPI Combo

> **Architectural decision (BDR-001, locked 2026-05-04):** the backend is FastAPI + Celery + Redis + PostgreSQL + MinIO + Socket.IO, running as Python containers in the same Docker Compose stack as the AI workers. Full rationale and rejected alternatives in **Appendix A**.

### The stack

| Concern | Component | Notes |
|---|---|---|
| Web framework | **FastAPI (Python 3.10+)** | Async-first; auto OpenAPI docs; same language as AI workers. |
| Auth | **`fastapi-users` + JWT (RS256)** | 15-min access token, 7-day refresh token (HttpOnly cookies on web; `expo-secure-store` on mobile). Bcrypt cost ≥ 12. CSRF protection on state-changing routes. |
| RBAC | **FastAPI dependency-injected role guard** | Five roles enforced per endpoint **and on the Socket.IO handshake**. Postgres RLS as defence-in-depth. |
| Async tasks | **Celery + Redis broker** | Notification fan-out, evidence extraction, scheduled analytics, briefing generation, active-learning export, backup. |
| Scheduled jobs | **Celery Beat** | Daily analytics refresh, morning shift briefing, embedding purge, nightly `pg_dump`. |
| **Event transport** | **Redis Streams with consumer groups** | Durable and acknowledged. Detection events survive a restart and are delivered exactly once to the triage consumer group. **Replaces the pub/sub design of v2.0.** |
| Real-time push | **Socket.IO** (`python-socketio`) backed by Redis pub/sub | Authenticated handshake; rooms assigned from the JWT role claim; auto-reconnect. |
| Object storage | **MinIO** (S3-compatible) | Evidence clips, keyframes, trail thumbnails. Pre-signed URLs (1-hour expiry). |
| Primary database | **PostgreSQL 15** | All structured data. Alembic migrations, SQLAlchemy 2.x ORM, explicit index plan (§7.4). |
| Cache + queues + index | **Redis 7 with AOF persistence** | Celery broker, Socket.IO pub/sub, embedding index, aggregator state, **durable offline notification queue**, rate-limit counters. AOF is mandatory: without it the offline queue is lost on power failure, which would defeat SC-7. |

### Process topology

| Process | Responsibility |
|---|---|
| `api` | FastAPI — REST + Socket.IO server. May run multiple workers. |
| **`triage`** | **Dedicated consumer of the `detection` Redis Stream.** Creates incidents, emits Socket.IO events, enqueues Celery tasks. **Single logical consumer group** — so multiple API workers cannot each create the same incident. |
| `worker` | Celery workers — fan-out, evidence, exports, briefing. |
| `beat` | Celery Beat scheduler. |
| `ingest` | M02 — RTSP connections and frame buffers. |
| `pipeline` | M03/M04 — gatekeeper, zone rules, Tier-1/Tier-2, weapon, Re-ID. |

### Data ownership contract

To resolve an ambiguity present in v2.0, write access is stated explicitly:

| Table group | Written by | Never written by |
|---|---|---|
| `incidents`, `incident_events`, `notifications` | **M06 only** (triage process and lifecycle endpoints) | AI workers, M05, M07/M08/M11 directly |
| `person_sightings`, `persons` | M04 | M06, M03 |
| `gatekeeper_metrics` | M03 (batched) | Anyone else |
| `evidence_records` | M05 | M06 |
| `audit_logs` | M01's audit helper, called by any module | Direct inserts |
| `cameras`, `zones`, `users`, `pipeline_config` | M13 | Runtime modules (read-only) |

AI workers therefore **do not write incident rows**. They publish events to a durable stream; M06 owns the incident lifecycle. This matches the M03 boundary contract in `SCOPE_v2.md` §9.1.

### Migration status — Supabase removal

The operator dashboard was scaffolded by Lovable, which inserted `@supabase/supabase-js` and a Supabase client for authentication and a notifications table. This was a tooling side effect, not an architectural choice, and it is being removed. Migration steps and effort are in **Appendix A §A.4**; completion is tracked as an open item in §12.2.

## 3.5 Operating Modes

```mermaid
flowchart LR
    subgraph Connected["Connected Mode"]
        O1[Detection ✓]
        O2[Operator Dashboard ✓]
        O3[Command Dashboard ✓]
        O4[Mobile on LAN ✓]
        O5[Mobile off-site ✓]
        O6[FCM / SMS / WhatsApp / Email ✓]
        O7[Assistant: richer phrasing if cloud is enabled ✓]
        O8[Optional metadata sync ✓]
    end

    subgraph Partitioned["Partitioned Mode (link down)"]
        L1[Detection ✓]
        L2[Operator Dashboard ✓]
        L3[Command Dashboard ✓]
        L4[Mobile on LAN ✓]
        L5[Audible siren ✓]
        L6[Durable outbound queue]
        L7[Assistant via on-device model ✓]
        L8[Templated queries — no model needed ✓]
    end

    Connected -. link drops .-> Partitioned
    Partitioned -. link returns .-> O6
    L6 -. idempotent replay .-> O6
```

---

# Chapter 4 — External Interface Requirements

## 4.1 User Interfaces

| Interface | Surface | Primary Users |
|---|---|---|
| Operator Dashboard + Zone Editor | Web (React) | Surveillance Operator |
| Security Command Dashboard | Web (React + Leaflet) | Security Command, Estate Manager |
| Mobile App | React Native (Expo) — Android + iOS, English + Urdu | On-Site Guard / Responder |
| Admin Panel | Web (React) | System Administrator |

UI conventions (UI-1 .. UI-8): dark-themed; status colour-coded **with a secondary non-colour encoding** (icon or text) so priority is legible to colour-blind users; modern typography; minimum 44 × 44 px touch targets on mobile; persistent system-status header; keyboard-navigable alert actions on the operator surface; RTL layout on Urdu.

## 4.2 Hardware Interfaces

| ID | Requirement |
|---|---|
| HW-1 | System SHALL connect to any IP camera broadcasting **RTSP over local network**, preferring the camera's low-resolution sub-stream profile. No proprietary hardware modifications required. |
| HW-2 | Edge server runs on **4–8 vCPU mini-PC, 16 GB RAM, 1 TB SSD**, plus a **separate backup disk**. Optional Hailo-8 / Jetson Orin Nano accelerator. |
| HW-3 | Mobile app runs on smartphones with **≥ 3 GB RAM**, Android 10+ or iOS 14+. |
| HW-4 | The UPS SHALL be integrated via a shutdown hook so the host powers down cleanly on sustained power loss rather than risking database corruption. |
| HW-5 | ONVIF PTZ transport is retained as an interface for future use; **no v1 component issues PTZ commands** (see `SCOPE_v2.md` §6.3). |

## 4.3 Software Interfaces

| ID | Requirement |
|---|---|
| SW-1 | Frontend ↔ Backend via **HTTPS REST (FastAPI)** and **WebSocket (Socket.IO backed by Redis pub/sub)**, both authenticated. |
| SW-2 | RTSP ingestion via **OpenCV `cv2.VideoCapture`** with **FFmpeg fallback**. |
| SW-3 | Model inference via **ONNX Runtime CPU EP**, INT8 where quantisation preserves accuracy within tolerance. |
| SW-4 | Mobile push via **Firebase Cloud Messaging** (Expo Push as dev fallback). |
| SW-5 | Push to the guard app through **Expo's push service**, which delivers to **FCM** on Android with the credentials held by the Expo project (the server holds no Firebase key); Email over **plain SMTP** to any provider (Brevo for the pilot, Mailpit in development); SMS via **Twilio Python SDK**; WhatsApp via **WhatsApp Business Cloud API**. Push and Email ship live; SMS and WhatsApp are adapters against the same channel interface until a provider is contracted (`IMPLEMENTATION_PLAN.md` D74). *(Revised in v2.12.)* |
| SW-6 | Assistant generation via **`llama.cpp` with a local quantised model by default, connected or not**; a cloud LLM API is an **off-by-default, admin-enabled** option with camera names, zone names and incident IDs redacted (FR-M12-09/10). Database access is exclusively through pre-written parameterised query templates executed by a **read-only PostgreSQL role**. |
| SW-7 | Re-ID via **TorchReID OSNet-x0.25** for embedding extraction; cosine similarity over a Redis-backed embedding store. |
| SW-8 | Evidence files in **MinIO** with **pre-signed URLs (1-hour expiry)** generated via boto3. |
| SW-9 | Zone geometry evaluated via point-in-polygon (Shapely or equivalent) against `zones.polygon`, combined with a schedule check. |
| SW-10 | **Development fixture:** an RTSP simulator (MediaMTX / FFmpeg) SHALL serve looped video files as RTSP endpoints, so all surfaces can be developed and integration-tested without physical camera access. |

## 4.4 Communications Interfaces

| ID | Requirement |
|---|---|
| CI-1 | All client ↔ backend traffic uses **HTTPS / TLS 1.3**. On an isolated LAN, certificates are issued from an internal CA installed on client machines; browser trust warnings SHALL NOT be part of normal operation. |
| CI-2 | Real-time alerts use **Socket.IO** with an **authenticated handshake** and role-derived room membership; clients auto-reconnect with exponential back-off and re-authenticate. |
| CI-3 | RTSP streams over local subnet; per-camera health evaluated every **30 seconds**. |
| CI-4 | Inter-service communication uses the Docker network / localhost. |
| CI-5 | All API keys and secrets stored in **Docker secrets** or `.env`, never hardcoded, never logged. |
| CI-6 | Partition handling: Socket.IO clients auto-reconnect; the mobile app queues transitions locally with client action IDs; RTSP reconnects every **5 seconds** with exponential back-off (max 30 s); outbound notifications persist in a durable Redis queue and replay idempotently. |
| CI-7 | The optional cloud metadata sync endpoint SHALL transmit incident metadata only. **Transmission of video, keyframes or evidence files over this interface is prohibited.** |

---

# Chapter 5 — Functional Requirements (per Module)

> **Module index** (boundary contract in `SCOPE_v2.md` §9.1):
>
> M01 Auth · M02 Ingestion · M03 AI Pipeline + Zone Rules · M04 Re-ID · M05 Evidence + Privacy Blur · M06 Incident Lifecycle + Partition-Tolerant Dispatch · M07 Operator Dashboard + Zone Editor · M08 Security Command Dashboard · M09 Crime Analytics · M10 Model Performance + Evaluation + Active-Learning · M11 Mobile App · M12 Security Intelligence Assistant · M13 Admin Panel + Watchdog + Ops

## M01 — User Authentication & Access Control

**Owner:** Sarwat. **Priority:** CRITICAL. **Stack:** FastAPI · `fastapi-users` · PostgreSQL `users`, `audit_logs` · bcrypt · PyJWT (RS256) · Redis (blacklist, rate-limit counters) · Postgres RLS as defence-in-depth.

### Description
M01 is the single trust boundary. Every API call and **every Socket.IO connection** passes through it.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M01-01** | MUST | Authenticate users with email + password and return a signed JWT access token (15-min TTL) and an HttpOnly refresh token (7-day TTL). |
| **FR-M01-02** | MUST | Enforce **5 roles** via JWT `role` claim and Postgres RLS: `OPERATOR`, `SECURITY_COMMAND`, `FIELD_GUARD`, `ADMIN`, `SOCIETY_MANAGER`. |
| **FR-M01-03** | MUST | Write an immutable audit-log entry for every login, logout, refresh, and permission denial — capturing `timestamp`, `user_id`, `ip_address`, `action`, `result`. |
| **FR-M01-04** | MUST | Apply **per-IP rate limiting on all `/auth/*` endpoints before any per-account lockout is considered**, and use progressive delay rather than immediate hard lockout for the `OPERATOR` role. Hard lockout after 5 consecutive failed logins within a 10-minute window applies to all other roles. |
| **FR-M01-05** | MUST | Provide an **administrator unlock path that does not itself require a working login** (local console command), so a locked-out control room can be recovered. |
| **FR-M01-05a** | MUST | **Console password reset.** The same local console SHALL set a temporary password for an account without a working login, which the person replaces at their next sign-in (FR-M01-19); it SHALL lift any lock or pause and end the account's sessions. *(Added in v2.8: the accounts screen cannot reset an administrator's own password, so without this an estate's only administrator could not recover a forgotten one.)* |
| **FR-M01-06** | MUST | Passwords SHALL be stored as **bcrypt hashes with cost factor ≥ 12**. Plaintext storage prohibited at every layer. |
| **FR-M01-07** | MUST | Rotate the refresh token on every refresh; add the superseded token to a Redis blacklist. |
| **FR-M01-08** | MUST | **Authenticate the Socket.IO handshake** by validating a JWT presented at connect time, and assign room membership from the token's role claim. A client SHALL NOT receive events outside its role's rooms; a `FIELD_GUARD` SHALL receive incident events only for incidents assigned to that guard. Connections SHALL be re-validated on reconnect and closed on token expiry. |
| **FR-M01-09** | MUST | Protect all state-changing HTTP routes against **CSRF** via `SameSite=Strict` cookies plus a double-submit token, since authentication uses cookies on the web surface. |
| **FR-M01-10** | MUST | Apply the role guard as a **FastAPI dependency at router level** for the `/admin/*`, `/operator/*`, `/command/*` and `/mobile/*` route groups. |
| **FR-M01-13** | MUST | **Immediate revocation.** When an account is **deactivated, locked, deleted, or has its role changed**, the system SHALL (a) add all of that user's outstanding access and refresh tokens to the Redis blacklist, and (b) **force-disconnect every open Socket.IO connection for that user**. Revocation SHALL take effect within **5 seconds**, not at token expiry. Without this, disabling an account leaves up to 15 minutes of valid API access and an indefinitely long real-time connection — a dismissed guard would keep receiving live incident traffic. |
| **FR-M01-14** | MUST | **Re-authorise long-lived connections.** Socket.IO sessions SHALL revalidate the bearer token and re-derive room membership at least every **5 minutes**, and immediately on any role change. Room membership assigned once at handshake becomes stale the moment a role is edited: a user demoted from `SECURITY_COMMAND` would otherwise keep receiving command-tier events until they happened to reconnect. |
| **FR-M01-15** | MUST | Every revocation event SHALL be written to `audit_logs` as `SESSION_REVOKED` with `(target_user_id, actor_id, reason, connections_closed)`. "We revoked their access" SHALL be a verifiable claim. |
| **FR-M01-11** | MUST | **Biometric re-login and an app lock on mobile.** After the initial password sign-in, the guard app SHALL accept the phone's own biometric unlock (Face ID / fingerprint) to sign in again, and SHALL **lock itself after 5 minutes** in the background or without interaction, unlocking only by that biometric or the password. The check is the phone operating system's: the system receives and stores no biometric data, consistent with `SCOPE_v2.md`'s no-biometrics position, which concerns identifying people. *(Raised from SHOULD in v2.6: a guard's phone leaves the estate.)* |
| **FR-M01-12** | MUST | **A second factor for the two most powerful roles.** `ADMIN` and `SECURITY_COMMAND` accounts SHALL complete a **time-based one-time password** (TOTP, RFC 6238, as authenticator apps produce) at every password sign-in. It is enrolled at the account's first sign-in, issues single-use **recovery codes**, works with the internet link down, and can be reset by **another administrator** from the accounts screen or by a **local console command that does not itself require a working login** (as FR-M01-05). A code SHALL be accepted only once, and an account SHALL be refused further codes for a period after five wrong ones. Other roles MAY enrol. *(Raised from COULD in v2.6: these roles configure the estate and can unmask faces. Administrator reset, single use and the wrong-code limit added in v2.9.)* |
| **FR-M01-16** | MUST | **Sessions end with the shift.** Every session SHALL end no later than **12 hours** (configurable) after the password sign-in that began it, however active it is; refreshing SHALL NOT extend it, whatever the refresh token's storage lifetime in FR-M01-01. The user SHALL be warned at least **5 minutes** before. |
| **FR-M01-17** | MUST | **Idle sign-out for desk roles.** A web session of `ADMIN`, `SECURITY_COMMAND` or `SOCIETY_MANAGER` SHALL end after **15 minutes** (configurable) without user interaction, after a warning **one minute** before that the user can dismiss to stay. **`OPERATOR` consoles are exempt**: an operator watches without touching, and signing a quiet console out would silence its alerts; FR-M01-16 bounds them instead. The server SHALL enforce the limit, not only the page. |
| **FR-M01-19** | MUST | **A password an administrator set is replaced at the next sign-in.** When an administrator creates an account or sets a new password for one, the person SHALL choose their own at their next sign-in, and until they do the server SHALL refuse every request but restoring the session, signing out and changing the password, the live socket included. Changing a password SHALL end the person's other sessions. *(Added in v2.7: an administrator who set a password knows it.)* |
| **FR-M01-18** | MUST | **Password rules.** A password set by an administrator or by its user SHALL be at least **12 characters** and at most **72 bytes** (bcrypt's limit, FR-M01-06), and SHALL NOT be one of a list of commonly used passwords. Enforced on the server, with the reason for a refusal stated. **Composition rules (a required digit, capital letter or symbol) SHALL NOT be imposed**: people meet them with predictable patterns that guessing tries first (NIST SP 800-63B), so length and the list do the work. A password the system generates for hand-over is 16 characters with at least one digit. *(Clarified in v2.8.)* |

### Auth Session State Machine

```mermaid
stateDiagram-v2
    [*] --> Anonymous
    Anonymous --> RateLimited: per-IP threshold exceeded
    Anonymous --> Authenticating: submit credentials
    Authenticating --> Authenticated: valid + not locked
    Authenticating --> Delayed: failed attempt (progressive back-off)
    Authenticating --> Locked: 5 failed attempts (non-operator roles)
    Delayed --> Authenticating: back-off elapsed
    Authenticating --> Anonymous: invalid credentials
    Locked --> Anonymous: 30-min cooldown OR admin unlock (console)
    RateLimited --> Anonymous: window elapsed
    Authenticated --> Authenticated: refresh token (every 15 min)
    Authenticated --> Anonymous: logout OR refresh expired (7 days)
    Authenticated --> Locked: admin force-lock (M13)
```

---

## M02 — Video Ingestion & Stream Management

**Owner:** Sarwat. **Priority:** CRITICAL. **Stack:** Python · OpenCV · FFmpeg · asyncio · PostgreSQL `cameras` · AES-256 (Fernet).

### Description
M02 lives at the network boundary. It maintains persistent RTSP connections, decodes frames, holds a **bounded** rolling per-camera buffer, and exposes stream-health metadata. **Contains no machine learning.**

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M02-01** | MUST | Maintain a persistent RTSP connection to each registered camera, automatically reconnecting within **5 seconds** of stream drop with exponential back-off (max 30 s). |
| **FR-M02-02** | MUST | Maintain a rolling pre-incident buffer per camera **with an explicit memory budget of ≤ 150 MB per camera**, implemented either as a ring of **encoded H.264 packets** or as decoded frames at reduced rate and resolution (e.g. 5 fps at 320×180). Storing 60 s of full-rate decoded frames is prohibited: at 640×360×3 bytes and 30 fps that is ~1.24 GB per camera, which would exhaust the edge server at fewer than a dozen cameras. Total buffer allocation across all cameras SHALL be bounded and reported at start-up. |
| **FR-M02-02a** | MUST | **Guaranteed pre-roll.** Within that budget the buffer SHALL retain **at least 30 seconds** of pre-incident footage per camera. The memory cap is a ceiling; this is the floor. Encoding parameters SHALL be chosen to satisfy both, and the **actual retained duration per camera SHALL be reported at start-up alongside the byte budget**. A buffer sized only by bytes can silently yield a two-second pre-roll and useless evidence. |
| **FR-M02-03** | MUST | Prefer each camera's **low-resolution sub-stream profile** where available; where unavailable, downscale at ingest and account for the additional CPU cost in the capacity budget. |
| **FR-M02-04** | MUST | Classify each stream as **HEALTHY / DEGRADED (frame rate < 80 % of nominal) / OFFLINE** and expose the status via API and Socket.IO event (evaluated every 30 s). |
| **FR-M02-04a** | MUST | **Camera loss is a security event, not only a UI state.** When a camera enters OFFLINE, the system SHALL raise a `CAMERA_OFFLINE` incident at MEDIUM priority (HIGH if the camera covers a zone that is currently active), notify Security Command through the standard fan-out, and record a **coverage-gap record** with `camera_id`, `gap_start` and `gap_end`. A camera going dark is either a fault or tampering, and in a security system both warrant a response — a red tile that nobody is looking at, at 03:00, is not a response. |
| **FR-M02-04b** | MUST | **Coverage gaps SHALL be queryable and visible.** The operator and command dashboards SHALL be able to show, for any time range, which cameras were not recording. The system SHALL be able to answer *"were we blind here?"* — a question that will be asked after any incident the system failed to catch, and one it currently cannot answer. |
| **FR-M02-05** | MUST | Store RTSP URLs **AES-256 encrypted** at rest; plaintext URLs SHALL NOT appear in logs, API responses, or error messages. A centralised log filter SHALL strip any `rtsp://user:pass@` pattern. |
| **FR-M02-06** | MUST | Operate fully without internet — RTSP is local LAN; reconnect logic SHALL NOT depend on any external service. |
| **FR-M02-07** | SHOULD | Sustain simultaneous ingestion of **at least 12 RTSP sub-streams on a 4-vCPU server** without dropping frames. The measured value SHALL be published (SC-2). |
| **FR-M02-08** | SHOULD | On stream disconnection, flush the rolling buffer to temporary disk to preserve evidence. |
| **FR-M02-09** | MUST | Provide a thread-safe per-camera buffer accessor consumable by M03 and M05. |
| **FR-M02-10** | COULD | Expose an ONVIF PTZ transport function `send_ptz(...)` as an interface for future use. **No v1 component calls it.** |

### Camera Stream Health State Machine

```mermaid
stateDiagram-v2
    [*] --> Initializing
    Initializing --> Healthy: connection OK, frame rate ≥ 80%
    Initializing --> Offline: connection failed
    Healthy --> Degraded: frame rate < 80% nominal
    Degraded --> Healthy: frame rate recovers
    Degraded --> Offline: no frames for 30 s
    Offline --> Reconnecting: auto-reconnect (5 s)
    Reconnecting --> Healthy: connection restored
    Reconnecting --> Offline: reconnect failed (back-off)
```

---

## M03 — AI Video Processing Pipeline + Zone Rules

**Owner:** Hashir. **Priority:** CRITICAL. **Stack:** Python · OpenCV (CLAHE, MOG2, Farneback) · YOLOv8n · ONNX Runtime CPU · EfficientNet-B0 · VideoMAE · Shapely.

### Description
M03 is the AI core. It consumes decoded frames from M02, applies low-light enhancement and the three-stage gatekeeper, evaluates zone rules in parallel, runs the **Tier-1 binary screener** and the sliding-window aggregator, and escalates to the **Tier-2 temporal classifier** only on confirmed windows. A **parallel weapon sub-detector** elevates priority without raising alerts alone.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M03-01** | MUST | Apply CLAHE (clipLimit 2.0, tileGridSize 8×8) + gamma correction (1.5–2.0) to frames whose mean Y-channel luminance falls below a configurable threshold, **before** motion detection, so enhancement does not amplify sensor noise into false motion downstream. |
| **FR-M03-02** | MUST | Implement the three-stage gatekeeper: **MOG2** (motion ratio 2 %–60 %) → **YOLOv8n** (person presence, conf ≥ 0.25) → **optical flow** (Farneback chaos score threshold). Frames failing any stage SHALL NOT proceed to Tier-1. |
| **FR-M03-03** | MUST | Construct a **motion-stacked input** for Tier-1: a three-channel composite of the current frame and two temporal difference maps (e.g. `[frame_t, ¦frame_t − frame_{t−5}¦, ¦frame_t − frame_{t−10}¦]`). Tier-1 SHALL NOT receive a raw single RGB frame. |
| **FR-M03-04** | MUST | Run the **Tier-1 binary screener (EfficientNet-B0, ONNX)** on every gatekeeper-passing motion stack, producing a **binary** `normal` / `anomalous` score. **Tier-1 SHALL NOT assign a crime class.** |
| **FR-M03-05** | MUST | Maintain a **15-second sliding window per camera in Redis** of recent Tier-1 scores; escalate to Tier-2 only when **K of the last N sampled frames** are classified anomalous. K and N SHALL be runtime-configurable via M13 without restart (defaults K=8, N=10). |
| **FR-M03-05a** | MUST | On escalation, the aggregator SHALL record `event_onset_time` — **the timestamp of the first anomalous sample in the run that triggered escalation** — and publish it on the `DetectionEvent`. This is the system's best estimate of when the event actually began, and it is what evidence extraction (FR-M05-01a) and the operator timeline anchor to. Without it, every downstream consumer is forced to use incident-creation time, which lags onset by the aggregation window plus Tier-2 inference. |
| **FR-M03-06** | MUST | Run the **Tier-2 temporal classifier (VideoMAE, fine-tuned)** on the 16-frame buffer surrounding the trigger, producing the final `(class, confidence)` tuple over **4 classes**: Fighting, Assault, Robbery, Shooting. |
| **FR-M03-07** | MUST | Publish a `DetectionEvent` containing `(camera_id, timestamp, crime_class, confidence, bbox, modality, correlation_id)` to the **durable `detection` Redis Stream** within **2 seconds** of Tier-2 completion. Publication SHALL be to a stream, not a fire-and-forget pub/sub channel, so no detection is lost to a consumer restart. |
| **FR-M03-08** | MUST | **Evaluate zone-and-schedule rules** on every Bouncer-2 person detection: if the detection's ground point falls inside an active `zone` polygon during that zone's configured active hours, publish a `ZoneEvent` to the same stream with `crime_class = Intrusion`, **without any model involvement**. Evaluation SHALL complete within 1 ms per detection. |
| **FR-M03-09** | MUST | Run a **parallel weapon sub-detector** (YOLO-based) on Bouncer-2-passing frames at a configurable reduced rate (default: 1 in 3). |
| **FR-M03-10** | MUST | **Suppress weapon signals** when the carrier is inside a registered guard zone during a registered guard shift. Appearance-signature matching SHALL NOT be used for suppression. |
| **FR-M03-11** | MUST | A non-suppressed weapon signal SHALL **elevate the priority of an existing action or zone alert by one level and annotate the stored evidence**. It SHALL NOT create an alert on its own, and SHALL NOT set priority to CRITICAL in the absence of a corroborating detection. |
| **FR-M03-12** | MUST | Every dropped frame SHALL be logged with the dropping stage and reason; counts SHALL be batched to `gatekeeper_metrics` and exposed to M10's funnel chart. |
| **FR-M03-13** | MUST | Every gate threshold SHALL be tuned for **high recall** (target recall ≥ 0.95 per stage), accepting lower precision, since downstream stages exist to remove false positives and no downstream stage can recover a frame an earlier gate discarded. |
| **FR-M03-14** | SHOULD | Achieve **event-level weighted-average F1 ≥ 0.70** across the 4 learned classes on the campus deployment-proxy test set, measured per the protocol in `EVAL_PLAN.md`. |
| **FR-M03-15** | SHOULD | The gatekeeper SHALL filter **≥ 90 % of frames** before Tier-1 and **≥ 99 % before Tier-2**. |
| **FR-M03-16** | MUST | Consume hot-configuration updates from M13 (gatekeeper thresholds, K/N, confidence cutoffs, frame-skip stride, weapon-detector rate) and apply them **within 5 seconds without restarting the pipeline**. |
| **FR-M03-17** | MUST | **Tier-2 unavailable or timed out.** If Tier-2 exceeds its budget (default 1.5 s), errors, or has no loaded model, M03 SHALL publish a `DetectionEvent` with `crime_class = UNCLASSIFIED` and `source = MODEL`, carrying the aggregator's anomaly confidence. It SHALL NOT invent a class. Tier-1 is a binary screener and **cannot** name a crime, so the previous "fall back to Tier-1" behaviour was not implementable. Where Tier-2 **could not classify** (it ran out of time, was busy with another camera, had an incomplete clip, failed, or has no model), the `UNCLASSIFIED` incident is routed at **MEDIUM** priority and displayed to the operator as *"Unclassified anomaly — review footage"*. Where Tier-2 classified and **no class was clearly ahead**, the incident is recorded at LOW and not shown. Where Tier-2 answers **Normal** (a fourth output, D61), no incident is written; the answer is counted in the gatekeeper funnel. The budget is configurable: on a CPU-only deployment Tier-2 takes several seconds and the deployed budget is 15 s (`IMPLEMENTATION_PLAN.md` D62). |
| **FR-M03-18** | MUST | **Cross-source duplicate suppression.** Before publishing, M03 SHALL suppress an event that duplicates one already published for the **same camera within a configurable correlation window (default 30 s)** where the detections overlap spatially. Where a zone rule and the classifier both fire for one real occurrence, a **single** incident SHALL be raised, retaining the higher priority and recording both contributing sources in `incident.contributing_sources`. One event in the world SHALL produce one incident on the operator's screen. |

### Detection Pipeline Flow

```mermaid
flowchart TD
    F[RTSP Frame] --> SK{Frame skipper<br/>1 of N}
    SK -->|drop 67%| X1[/Logged drop/]
    SK -->|keep| LL{Low-light?}
    LL -->|yes| ENH[CLAHE + gamma]
    LL -->|no| B1
    ENH --> B1
    B1{Bouncer 1<br/>MOG2 motion}
    B1 -->|drop| X2[/Logged drop/]
    B1 -->|pass| B2
    B2{Bouncer 2<br/>YOLOv8n person}
    B2 -->|drop| X3[/Logged drop/]
    B2 -->|pass| B3
    B2 --> ZR{Zone rule:<br/>in active zone?}
    ZR -->|yes| ZEV[ZoneEvent: Intrusion]
    ZR -->|no| ZN[No zone alert]
    B2 --> WP{Weapon detector<br/>1 in 3}
    WP --> WL{Guard zone<br/>+ shift?}
    WL -->|yes| LOG[Suppress, log only]
    WL -->|no| BOOST[Priority booster<br/>+ evidence annotation]
    B3{Bouncer 3<br/>Optical flow chaos}
    B3 -->|drop| X4[/Logged drop/]
    B3 -->|pass| MS[Build motion stack]
    MS --> T1[Tier-1 binary screener<br/>normal / anomalous]
    T1 --> AGG{K of N<br/>anomalous?}
    AGG -->|no| WAIT[Wait]
    AGG -->|yes| T2[Tier-2 classifier<br/>4 classes]
    T2 --> DEV[DetectionEvent]
    DEV --> STR[(Redis Stream)]
    ZEV --> STR
    BOOST -.priority.-> STR
    STR --> TR[Triage Agent M06]
```

---

## M04 — Person Re-Identification & Tracking

**Owner:** Hashir. **Priority:** HIGH. **Stack:** Python · OSNet-x0.25 (TorchReID) · Redis embedding store · cosine similarity · PostgreSQL `person_sightings`.

### Description
M04 extracts appearance embeddings and constructs **chronological cross-camera trails**, forward and backward in time. Explicitly non-biometric.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M04-01** | MUST | Extract a **128-dimensional appearance embedding** (OSNet) from person crops produced by M03 Bouncer 2. |
| **FR-M04-02** | MUST | **Bound embedding extraction cost**: maintain a lightweight IoU tracker per camera and extract at most **one embedding per tracked person per 2 seconds** (configurable). Extracting an embedding from every crop of every frame is prohibited — it is the largest uncapped CPU cost in the system. |
| **FR-M04-03** | MUST | Store embeddings in a Redis-backed index keyed by `{camera_id, timestamp, person_uuid}` with cosine-similarity search. A dedicated vector-database module is NOT required at this data volume. **The index SHALL have a bounded retention (default 60 minutes) with automatic eviction**, so passive indexing cannot grow without limit. |
| **FR-M04-04** | MUST | On **CRITICAL or HIGH** alert, query the index for the **last 30 minutes across all cameras** with a configurable cosine-similarity threshold (default ≥ 0.75), producing a chronological backward and forward trail. |
| **FR-M04-04a** | MUST | **The subject of a trail SHALL be chosen explicitly.** A detection frame typically contains several people — a fight has at least two — so "the suspect's embedding" is not well defined. The evidence panel SHALL present the person crops detected in the triggering frame and the operator SHALL select which to trail; a trail SHALL NOT be built from an arbitrary detection. Where exactly one person is present the system MAY pre-select them, still showing the choice. Selecting the wrong person produces a confidently wrong trail, which is worse than no trail. |
| **FR-M04-05** | MUST | Persist a `person_sightings` row for every matched or new person, including `bbox`, `cosine_score`, `is_new_identity`, and `incident_id` where linked. |
| **FR-M04-06** | MUST | Annotate trails with **blind-spot markers** where the gap between consecutive sightings exceeds 2 minutes. |
| **FR-M04-07** | MUST | Re-ID SHALL NOT use any facial features. Embeddings encode clothing, body shape and gait only. **Audit: zero face vectors stored**, verifiable by code review. |
| **FR-M04-08** | SHOULD | Report Rank-1 accuracy on **MSMT17** (multi-camera, multi-time including night) **and on a set of ≥ 50 cross-camera person pairs recorded at the pilot site**. Market-1501 is daytime and high-resolution and SHALL NOT be the headline benchmark. |
| **FR-M04-09** | SHOULD | Purge embeddings older than **90 days** unless linked to an unresolved incident. `persons` rows with no sightings inside the retention window SHALL be purged by the same job. |
| **FR-M04-10** | SHOULD | Provide a manual **unlink** action (from M07) when two people are incorrectly merged into one identity. |

---

## M05 — Evidence Capture, Storage & Privacy Blurring

**Owner:** Ali. **Priority:** HIGH. **Stack:** Python · OpenCV · FFmpeg · MediaPipe (face detection) · MinIO · Celery worker.

### Description
M05 captures pre-incident evidence and applies **face** privacy blurring before storage. **Audit-logged unmask** is the only path to the unblurred original.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M05-01** | MUST | On HIGH, MEDIUM or CRITICAL incident creation, asynchronously extract a clip from M02's rolling buffer spanning **`event_onset − 20 s` to `event_onset + 20 s`** and encode H.264 MP4. |
| **FR-M05-01a** | MUST | **Anchor the evidence window to event onset, not to incident creation.** The `DetectionEvent` SHALL carry `event_onset_time` — the timestamp of the **first anomalous sample in the run that caused the aggregator to escalate** (FR-M03-05a). Detection lags onset by the aggregation window plus Tier-2 inference, typically **5–7 seconds**. Anchoring on incident-creation time would place a "30-second pre-incident clip" almost entirely *before* the event began. |
| **FR-M05-01b** | MUST | Extraction SHALL be **deferred by a post-roll delay (default 20 s)** after incident creation so the buffer contains footage of the event itself. Incident creation, alerting and dispatch SHALL NOT wait for evidence — the operator sees a live camera tile immediately and the clip attaches when ready. An evidence clip that ends moments after the incident began shows the operator the approach and not the act. |
| **FR-M05-02** | MUST | Extract **3 keyframe JPEG snapshots** at `onset − 10 s`, `onset` and `onset + 10 s` with bounding-box overlay — approach, act, aftermath. |
| **FR-M05-03** | MUST | **Auto-blur all detected bystander faces** (Gaussian blur σ ≥ 30) on both the clip and the keyframes before the **public** copy is written, using a conservative threshold that prefers over-blurring. **Licence-plate blurring is deferred** (`SCOPE_v2.md` §6.3). |
| **FR-M05-04** | MUST | Upload blurred evidence to MinIO; expose only via **pre-signed URL with 1-hour expiry**. |
| **FR-M05-04a** | MUST | **Retain the unblurred original.** The pre-blur clip and keyframes SHALL be written to a **separate restricted MinIO prefix** (`/evidence/{incident_id}/original/`) recorded on `evidence_records.original_clip_url`, with **no pre-signed URL issued by default** and bucket policy denying anonymous access. Without this, FR-M05-05 has nothing to return: v2.1 stored only the blurred copy while promising an audited unmask of an original that was never kept. |
| **FR-M05-04b** | MUST | Originals SHALL follow a **shorter retention than blurred evidence** (default 30 days versus 90) and their deletion SHALL be logged. Holding unblurred footage indefinitely is the larger privacy liability, not the smaller one. Being a verified case does not lengthen an original's retention. Only an administrator's **legal hold**, with a stated reason recorded in the audit log, keeps an incident's originals (and its case evidence) past their retention, until the hold is released. |
| **FR-M05-05** | MUST | Provide an **unmask endpoint** returning the unblurred original from FR-M05-04a. It SHALL require `SECURITY_COMMAND` or `ADMIN` role, SHALL require a stated reason, and SHALL write an `UNMASK_REQUESTED` audit-log entry with `(user_id, ip, ts, incident_id, reason_text)` **before** the URL is generated. If the original has passed its retention window the endpoint SHALL return **410 Gone** with the deletion timestamp, not a generic error. |
| **FR-M05-06** | MUST | Complete evidence extraction, blurring and upload within **10 seconds of the post-roll delay elapsing**, without blocking incident creation. |
| **FR-M05-07** | MUST | Degrade gracefully under burst load: if clip extraction exceeds its time budget, produce keyframes only and mark the evidence record partial, rather than failing the incident. |
| **FR-M05-08** | SHOULD | Retain evidence for **90 days** via a bucket lifecycle policy. PostgreSQL incident metadata is retained indefinitely. A **verified** incident's blurred evidence is kept in a case folder for **one year** from verification and then deleted, each deletion audited; an administrator may release a case earlier, and a case dismissed after verification returns to the 90-day policy. |

---

## M06 — Incident Lifecycle & Partition-Tolerant Dispatch

**Owner:** Sarwat. **Priority:** CRITICAL. **Stack:** FastAPI endpoints · Triage Agent (dedicated consumer process) · Celery workers · Redis Streams + durable queue · Socket.IO · PostgreSQL state machine · Twilio · FCM (+ WhatsApp, SendGrid adapters).

### Description
M06 owns the incident state machine and outbound delivery. It is the single source of truth for incident status.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M06-01** | MUST | The Triage Agent SHALL run as a **dedicated consumer process** reading the `detection` Redis Stream via a **consumer group with acknowledgement**. It SHALL NOT run in-process inside the FastAPI application, so that (a) a restart cannot lose events published during the restart, and (b) multiple API workers cannot each create a duplicate incident from the same event. |
| **FR-M06-02** | MUST | Create an `Incident` record within **1 second** of consuming a `DetectionEvent` or `ZoneEvent`, assigning priority from `(crime_class, confidence, weapon_signal)`. Mapping, on the classifier's own confidence scale (D66): confidence ≥ 85 % → HIGH; 65–84 % → MEDIUM; < 65 % → LOW (silent log). Two crime answers at MEDIUM or above on one camera within 30 s are HIGH (sustained), and a stronger answer raises that camera's open alert instead of opening a second one (D67). These thresholds were set on the demo clips and SHALL be confirmed on the SC-1 test sets. A weapon signal elevates the assigned priority by one level. Zone events are assigned HIGH by default, configurable per zone. A **corroborated weapon signal on a HIGH detection yields CRITICAL**. |
| **FR-M06-02a** | MUST | **Priority-tiered routing (BDR-008).** Priority SHALL determine the routing path, not merely the display order: <br>• **CRITICAL** — created directly in `VERIFIED` with `auto_verified = true`, dispatched immediately to the nearest on-duty guard, and announced to the operator **and** Security Command simultaneously. Human review happens *after* dispatch, not before. <br>• **HIGH** — placed in the operator queue **and** the Security Command queue at the same moment; **either** role may verify or dismiss it. <br>• **MEDIUM** — operator queue only. <br>• **LOW** — silent log, no surface. |
| **FR-M06-02b** | MUST | **Recall of an auto-verified incident.** Any OPERATOR or SECURITY_COMMAND user SHALL be able to recall a CRITICAL auto-dispatched incident, transitioning it to `DISMISSED` with a bounded reason and sending a stand-down notification to the assigned guard. Auto-dispatch SHALL be reversible by a human within one action, and the recall SHALL be recorded in `incident_events`. |
| **FR-M06-03** | MUST | Enforce a strict state machine: `DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED → ACKNOWLEDGED → ON_SCENE → RESOLVED`, with `DISMISSED` reachable from `PENDING_VERIFICATION`, `VERIFIED` and `DISPATCHED`. CRITICAL incidents enter at `VERIFIED` per FR-M06-02a. Illegal transitions SHALL return HTTP 409. |
| **FR-M06-03a** | MUST | **Dispatch authority.** `VERIFIED → DISPATCHED` SHALL be permitted to **both OPERATOR and SECURITY_COMMAND**. The operator is on-site continuously, holds the video context, and has just made the verification judgement; requiring a frequently off-site second party to relay that judgement adds latency without adding information. Security Command retains dispatch, reassignment and override. |
| **FR-M06-04** | MUST | **Escalate unattended alerts.** If an incident remains in `PENDING_VERIFICATION` beyond a configurable threshold (default 60 s), the system SHALL trigger the operator siren, notify Security Command, and record a `TIMEOUT_ESCALATED` event. A system whose premise is that humans miss things SHALL NOT rely solely on a human noticing. |
| **FR-M06-04a** | MUST | **Escalate undispatched incidents.** If an incident remains in `VERIFIED` beyond a configurable threshold (default 90 s), the system SHALL **auto-assign the nearest on-duty guard**, notify both the operator and Security Command, and record a `DISPATCH_TIMEOUT_ESCALATED` event. A verified real incident SHALL NOT be able to wait indefinitely because no dispatcher is available. The same rule applies after a guard declines and returns the incident to `VERIFIED`. |
| **FR-M06-04b** | MUST | **No on-duty guard available.** If auto-assignment finds no on-duty guard, the incident SHALL be flagged `UNASSIGNABLE`, a persistent banner SHALL appear on the operator and command dashboards, and the escalation notification SHALL go to all ADMIN and SECURITY_COMMAND contacts. The condition SHALL be visible rather than silent. |
| **FR-M06-05** | MUST | Expose transitions through a **single endpoint** `POST /api/v1/incidents/{id}/transitions` with body `{to, reason?, client_action_id?}`, role-guarded per target state, so the state machine is enforced at exactly one point in the code. |
| **FR-M06-06** | MUST | **Idempotent transitions.** When `client_action_id` is supplied, a repeated request with the same `(incident_id, to, client_action_id)` SHALL return the original result rather than erroring or duplicating. This is required for the mobile offline replay path (FR-M11-08). |
| **FR-M06-07** | MUST | Emit Socket.IO event `incident:created` to authorised subscribers within **500 ms** of incident creation, respecting the role-gated rooms established in FR-M01-08. |
| **FR-M06-08** | MUST | Record every state transition in `incident_events` with `actor_id`, `actor_role`, `prev_status`, `new_status`, `timestamp`, `correlation_id`, optional `notes`. Append-only. |
| **FR-M06-09** | MUST | On `VERIFIED`, fan out notifications in parallel via Celery. **FCM Push and SMS ship as live channels**; WhatsApp and Email are implemented as adapters against the same channel interface and may be stubbed. Each channel SHALL retry **3 times with 10-second back-off**. |
| **FR-M06-09a** | MUST | **LAN-primary guard dispatch (BDR-009).** Dispatch to a guard SHALL be delivered over the **authenticated Socket.IO connection between the mobile app and the edge server on the local network** as the primary channel. FCM is a **redundant secondary** channel for devices that are off the local network. Delivery SHALL NOT depend on internet reachability for a guard who is physically on site. |
| **FR-M06-09b** | MUST | **Dispatch delivery acknowledgement.** The mobile app SHALL acknowledge receipt of a dispatch on the transport layer within **10 seconds**. If no transport acknowledgement arrives over either channel, M06 SHALL mark the dispatch `UNDELIVERED`, raise it on the operator and command dashboards, and apply FR-M06-04a. A dispatch nobody received SHALL NOT be indistinguishable from one that was received and ignored. |
| **FR-M06-10** | MUST | When the link is unavailable, ALL outbound notifications SHALL **persist to a durable Redis queue** (AOF enabled) with `(channel, payload, target, attempt_count, idempotency_key)` and SHALL replay **automatically within 60 seconds of reconnection**. Replay SHALL be idempotent: a message already delivered SHALL NOT be delivered twice. |
| **FR-M06-11** | MUST | If all channels fail after retries, flag the incident `NOTIFICATION_FAILED` and emit a persistent banner to the operator and command dashboards. |
| **FR-M06-12** | MUST | On `DISPATCHED`, delivery to the assigned guard SHALL arrive within **10 seconds** — over LAN Socket.IO on site (FR-M06-09a), or FCM when the device is off the local network. |
| **FR-M06-13** | MUST | **Reopening a dismissal.** A `DISMISSED` incident SHALL be reopenable to `PENDING_VERIFICATION` by an OPERATOR, SECURITY_COMMAND or ADMIN user for **24 hours**, with a mandatory reason and an `INCIDENT_REOPENED` event. Beyond the 10-second undo, v2.1 treated dismissal as irreversible; a mis-click on a real crime SHALL be recoverable, and the reopen record is itself a valuable active-learning label. |
| **FR-M06-14** | MUST | **Stale-event handling.** If the Triage Consumer processes an event whose detection timestamp is older than a configurable staleness threshold (default 120 s) — as occurs when the consumer restarts after downtime — the resulting incident SHALL be flagged `STALE`, display its **detection** time rather than its creation time, and be excluded from response-time analytics. A backlog arriving at once SHALL NOT appear to be live events. |
| **FR-M06-16** | MUST | Accept a **guard outcome** on the `RESOLVED` transition — one of `REAL_INCIDENT`, `NOTHING_FOUND`, `ALREADY_RESOLVED` — and persist it on the incident. This is the highest-quality label available in the system, because a human physically attended. |
| **FR-M06-17** | MUST | Support **assignment rejection**: an assigned guard may decline with a bounded reason, returning the incident to `VERIFIED` for reassignment and recording the rejection in `incident_events`. |
| **FR-M06-15** | COULD | When enabled by feature flag and the link is available, push **incident metadata only** to a configured cloud endpoint. Video, keyframes and evidence files SHALL NOT be transmitted (CI-7). |

### Incident Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> DETECTED: DetectionEvent / ZoneEvent
    DETECTED --> VERIFIED: CRITICAL — auto-verified<br/>(FR-M06-02a, fast path)
    DETECTED --> PENDING_VERIFICATION: HIGH / MEDIUM — priority assigned
    PENDING_VERIFICATION --> PENDING_VERIFICATION: timeout escalation 60 s<br/>(siren + command notified)
    PENDING_VERIFICATION --> VERIFIED: operator OR command VERIFY
    PENDING_VERIFICATION --> DISMISSED: operator OR command DISMISS<br/>(bounded reason, 10 s undo)
    VERIFIED --> VERIFIED: dispatch timeout 90 s<br/>→ auto-assign nearest guard
    VERIFIED --> DISPATCHED: operator OR command assigns guard
    VERIFIED --> DISMISSED: recall / stand-down
    DISPATCHED --> VERIFIED: guard REJECTS<br/>(reason recorded)
    DISPATCHED --> DISMISSED: recall of auto-dispatch<br/>(FR-M06-02b)
    DISPATCHED --> ACKNOWLEDGED: guard acknowledges
    ACKNOWLEDGED --> ON_SCENE: guard on scene
    ON_SCENE --> RESOLVED: guard resolves<br/>(+ outcome captured)
    DISMISSED --> PENDING_VERIFICATION: reopened within 24 h<br/>(FR-M06-13)
    DISMISSED --> [*]
    RESOLVED --> [*]

    note right of VERIFIED: no incident may wait here indefinitely
    note left of DETECTED: CRITICAL = high-confidence class<br/>+ corroborating weapon, or panic
```

---

## M07 — Operator Surveillance Dashboard + Zone Editor

**Owner:** Ali. **Priority:** HIGH. **Stack:** React 18 · Vite · TypeScript · shadcn/ui · Tailwind · Redux Toolkit + RTK Query · `socket.io-client` · Recharts · HLS.js.

### Description
Real-time control-room surface. Camera grid, alert queue, evidence viewer, suspect-trail timeline, verification actions, missed-detection reporting, and the zone/tripwire editor.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M07-01** | MUST | Display a live camera grid at minimum **5 FPS per tile**, with switchable layouts (2×2, 3×3, 4×4, fullscreen). Off-screen tiles SHALL pause via IntersectionObserver. |
| **FR-M07-02** | MUST | Show new alerts in the queue panel within **1 second** of broadcast, with priority badge, crime class, confidence, camera name and elapsed time. Priority SHALL be encoded by **icon or text in addition to colour**. |
| **FR-M07-03** | MUST | Reserve the **blocking modal for CRITICAL alerts only**. HIGH alerts SHALL present a prominent non-blocking pop-up with an audible chime, repeated for at most ten seconds until the operator answers it, and SHALL show the alert's camera full size (D65). The siren is reserved for CRITICAL. A modal on every HIGH alert would obstruct the remaining camera views during precisely the periods when the operator most needs them. |
| **FR-M07-04** | MUST | Define behaviour for **concurrent alerts**: simultaneous alerts queue in priority order with a visible pending count; a newly arriving higher-priority alert does not discard the alert currently being reviewed. |
| **FR-M07-05** | MUST | Verify and Dismiss SHALL each be reachable in **≤ 2 clicks** from the main view **and SHALL cost the same number of interactions**. An asymmetry that makes verification cheaper than dismissal would engineer the operator over-trust failure mode identified in R6. |
| **FR-M07-06** | MUST | Operator dismissal SHALL capture a bounded reason from a fixed set (Friends/playful, Camera artefact, Animal/vehicle, Low video quality, Other). Free text SHALL NOT be permitted. |
| **FR-M07-07** | MUST | Provide a **10-second undo window** on dismissal. Because dismissals feed the retraining dataset, an accidental dismissal otherwise introduces a permanent mislabel. |
| **FR-M07-08** | MUST | Provide **missed-detection reporting**: an action allowing the operator to record that a real event occurred which the system did not alert on, capturing camera, approximate time (defaulting to now) and class. The system SHALL extract the corresponding clip from M02's buffer and file it as a positive example for M10. Without this, the active-learning loop observes only false positives and biases the model away from recall. |
| **FR-M07-09** | MUST | Provide a **zone / tripwire editor**: draw, edit and delete polygons over a still frame from the selected camera; set active hours and days; set the zone's default alert priority; mark a zone as a guard zone. Changes SHALL take effect in M03 within 5 seconds without restart. |
| **FR-M07-10** | MUST | The evidence panel SHALL play the pre-incident clip with controls (play/pause/scrub/frame-step/fullscreen), display keyframes with bounding boxes, and show the suspect-trail timeline with blind-spot markers. |
| **FR-M07-11** | MUST | Display a system-status header: connection state, **partition banner when the link is down**, current operator, pending-alert count, current timestamp. |
| **FR-M07-12** | SHOULD | Indicate a **verification-in-progress state** on the relevant camera tile while Tier-2 is running, so the ~1.5 s gap is visible rather than silent. |
| **FR-M07-13** | SHOULD | Provide **keyboard shortcuts** for the alert workflow (verify, dismiss, next/previous alert). Trained operators work faster by keyboard than by mouse, which is why control-room software is conventionally keyboard-driven. |
| **FR-M07-14** | SHOULD | Provide a **manual person-unlink** action on the suspect trail for incorrectly merged identities (FR-M04-10). |
| **FR-M07-15** | COULD | Operator settings: alert sound on/off, auto-expand behaviour, show LOW alerts. |
| **FR-M07-16** | MUST | **Dispatch from the operator surface** (BDR-008). After verifying, the operator SHALL be able to assign a guard without leaving M07, using the same nearest-on-duty pre-selection as M08 (FR-M08-04). The operator holds the video context and made the verification call; requiring them to hand off to a frequently off-site dispatcher adds latency without adding information. |
| **FR-M07-17** | MUST | **Recall an auto-dispatched CRITICAL** in one action (FR-M06-02b), and **reopen a dismissal** within the 24-hour window (FR-M06-13). A CRITICAL incident that arrived already dispatched SHALL be visually distinct from one the operator verified. |

---

## M08 — Security Command Dashboard

**Owner:** Ali. **Priority:** HIGH. **Stack:** React 18 · Leaflet.js · Recharts · Redux Toolkit + RTK Query · `socket.io-client`.

### Description
Map-centric command surface. Colour-coded incident pins, suspect-trail polylines, guard location badges, dispatch controls, incident reports.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M08-01** | MUST | Display an interactive **Leaflet map** with OSM tiles, camera icons, zone polygons, and incident pins colour-coded by status with a secondary shape or icon encoding. |
| **FR-M08-02** | MUST | Show on-duty guard location badges updated every **30 seconds** from M11 GPS pings. |
| **FR-M08-03** | MUST | Allow assignment of a guard to a verified incident; the transition triggers `DISPATCHED` in M06 plus FCM push. |
| **FR-M08-04** | MUST | Pre-select the **nearest on-duty guard** as the default assignment, computed from the most recent GPS pings. The operator may override. |
| **FR-M08-05** | MUST | Display per-incident detail tabs: **Evidence** (clip + keyframes), **Suspect Trail** (timeline + map polyline), **Response Log** (event timestamps + phase durations). |
| **FR-M08-06** | MUST | Produce a downloadable **incident report** containing summary, keyframes, suspect trail, response timeline and system metadata, rendered via a **print stylesheet and the browser's print-to-PDF**. A server-side layout engine SHALL NOT be required. Available to `SECURITY_COMMAND` and `ADMIN` only. |
| **FR-M08-07** | SHOULD | Heatmap toggle overlaying historical incident density. |
| **FR-M08-08** | SHOULD | Map search by incident ID, location, or crime type. |

---

## M09 — Crime Analytics & Reporting

**Owner:** Hashir. **Priority:** MEDIUM. **Stack:** PostgreSQL (indexed queries) · React + Recharts · Leaflet heatmap plugin.

### Description
Spatial and temporal analytics for command and society manager.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M09-01** | MUST | Render a crime heatmap from verified incident locations, filterable by date range (7/30/90 days, custom) and crime type (multi-select). |
| **FR-M09-02** | MUST | Display temporal trend charts (hour-of-day, day-of-week, month) with peak-time annotation. |
| **FR-M09-03** | MUST | Provide a **patrol-planning view** presenting busiest hours and busiest zones **derived directly from incident counts and recency**. The system SHALL NOT publish a composite "risk score" combining weighted factors, because such weights cannot be validated against ground truth at this data volume and would present an unjustifiable number as an authoritative one. |
| **FR-M09-04** | SHOULD | Provide a downloadable analytics summary for a selected period, via the same print-stylesheet mechanism as FR-M08-06. |
| **FR-M09-06** | COULD | Feed the weekly figures used by M12's shift briefing. |
| **FR-M09-05** | SHOULD | Analytics queries SHALL execute against **indexed tables** (§7.4). Materialised views are not required at the expected data volume and SHALL NOT be introduced without a measured need. |

---

## M10 — Model Performance, Evaluation & Active-Learning

**Owner:** Hashir. **Priority:** MEDIUM. **Stack:** React + Plotly · PostgreSQL `model_evaluations` · scheduled evaluation job · active-learning exporter.

### Description
The evaluation surface and the active-learning pipeline. This module owns the measurement protocol as well as its presentation.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M10-01** | MUST | Display per-class **Precision / Recall / F1** for the active model with Pass/Fail badges (Pass if F1 ≥ 0.70). |
| **FR-M10-02** | MUST | Render a **confusion matrix heatmap** over the 4 learned classes plus Normal. |
| **FR-M10-03** | MUST | Display the **gatekeeper funnel chart**: percentage of frames passing each stage, with live counters (target: < 10 % reach Tier-2). |
| **FR-M10-04** | MUST | Report **three-test-set evaluation** side by side per class: UCF-Crime test split, campus deployment proxy, and the team's own staged set. |
| **FR-M10-05** | MUST | Compute every accuracy metric against the **event-level matching rule defined in Chapter 9** — not a frame-level accuracy — and state the rule on the dashboard so the number is interpretable. |
| **FR-M10-06** | MUST | Report the **false-alarm rate in alerts per camera per hour** on normal footage, measured in shadow mode (FR-M10-07) and on a public labelled-normal split. |
| **FR-M10-07** | MUST | Support a **shadow mode** in which the pipeline runs and logs every candidate alert to `gatekeeper_metrics` and a shadow-alert table **without creating incidents or notifying anyone**. This is how SC-9 is measured during the pilot dry-run week without requiring additional footage to be recorded. |
| **FR-M10-08** | MUST | Report the **scene-bias ablation**: accuracy of a control model trained on frames with person regions masked out, presented alongside the full model, for both the original single-frame design and the corrected binary design. A background-only control that scores well demonstrates the model is not using the people. |
| **FR-M10-09** | MUST | **Active-learning export** SHALL package **three label sources** into a retraining-ready structure: operator dismissals with reasons (negatives), operator-reported missed detections (positives), and guard on-scene outcomes (verification of both). Exporting dismissals alone is prohibited, as it biases the resulting model toward precision and away from recall. |
| **FR-M10-09a** | MUST | **The export SHALL use the blurred public copies**, never the retained unblurred originals (FR-M05-04a). Faces are not the signal the action classifier learns from, so blurring costs nothing in training value. A nightly job pulling originals would build an indefinitely-retained unblurred archive that silently defeats the 30-day retention policy on originals — the export would become the largest privacy exposure in the system, created by a background task nobody watches. |
| **FR-M10-09b** | MUST | The export directory SHALL have a **bounded retention (default 180 days)** with automatic cleanup, and its total size SHALL be reported in the M13 status page. An unbounded nightly writer on the same disk as the database is a slow-motion outage. |
| **FR-M10-10** | SHOULD | Track model version history and allow comparison of two evaluation runs. |
| **FR-M10-12** | SHOULD | Display the **per-zone alert rate**, so a misconfigured zone flooding intrusion alerts is visible (M03-R6). |
| **FR-M10-11** | SHOULD | Display the **operator dismissal-rate trend** as a false-positive proxy, annotating when the daily rate exceeds 30 %. |

---

## M11 — Mobile Application for On-Site Security Guards

**Owner:** Ali. **Priority:** HIGH. **Stack:** React Native + Expo · TypeScript · Redux Toolkit + RTK Query · `socket.io-client-react-native` · Expo Notifications · AsyncStorage · `expo-secure-store` · `react-native-maps` · `i18n-js`.

### Description
Field surface for on-site guards. Real-time push, evidence viewing, status updates, panic button, **Urdu interface**, offline-first operation.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M11-01** | MUST | Receive push notifications via **FCM** within **10 seconds** of the `DISPATCHED` transition, with a deep link to the incident detail. |
| **FR-M11-02** | MUST | Login screen supports email + password, and **biometric login** on subsequent sessions. Tokens stored in `expo-secure-store`. |
| **FR-M11-03** | MUST | Home screen displays: **duty toggle** (On Duty / Off Duty / On Scene), active-assignment card, recent incidents list, notification indicator. |
| **FR-M11-04** | MUST | Incident detail screen displays: crime type header, embedded map, suspect description, and status actions (EN ROUTE, ON SCENE, RESOLVED). |
| **FR-M11-05** | MUST | Allow the guard to **accept or reject** an assignment. Rejection captures a bounded reason and returns the incident for reassignment (FR-M06-17). A guard already handling an incident must be able to decline. |
| **FR-M11-06** | MUST | On `RESOLVED`, prompt for the **on-scene outcome** (Real incident / Nothing found / Already resolved) and submit it with the transition (FR-M06-13). |
| **FR-M11-07** | MUST | **Panic Button**: full-screen action which, after a short confirm-or-cancel window, writes a `panic_alerts` row with `(user_id, timestamp, gps)` and raises a **CRITICAL** incident, already `VERIFIED`, on all dashboards. The confirm window prevents accidental activation from a pocketed device. |
| **FR-M11-07a** | MUST | **Panic fan-out to other guards SHALL use the LAN Socket.IO channel as primary**, exactly as dispatch does (BDR-009), with FCM secondary for off-site devices. A guard pressing panic during a partition SHALL still reach every other on-duty guard on site. This is the highest-stakes path in the system and SHALL NOT be the one that depends on the internet. |
| **FR-M11-08** | MUST | **Offline-first operation.** All status transitions SHALL be written to a local queue with a client-generated `client_action_id`, applied optimistically in the UI, and reconciled with the server within **30 seconds of reconnection**. Replay SHALL be idempotent (FR-M06-06). |
| **FR-M11-09** | MUST | **Display queue state** per action — pending, syncing, confirmed, failed — so the guard can see whether an update has reached the server rather than assuming it has. |
| **FR-M11-10** | MUST | Provide the full interface in **English and Urdu**, including **right-to-left layout** when Urdu is selected. The field users this app serves are frequently more comfortable in Urdu than in English. |
| **FR-M11-11** | MUST | Transmit GPS coordinates at a maximum **30-second interval** while the app is in the foreground and location permission is granted. |
| **FR-M11-12** | SHOULD | Video evidence player with a bounded local cache (oldest-first eviction). |
| **FR-M11-13** | SHOULD | Incident history with status filter tabs, search, pull-to-refresh and pagination. |

---

## M12 — Security Intelligence Assistant

**Owner:** Ali. **Priority:** MEDIUM. **Stack:** Python intent router · parameterised query templates · cloud LLM API (connected) · `llama.cpp` + quantised local model (partitioned) · Postgres read-only role · `assistant_queries` audit table · React chat UI.

### Description
The assistant serves the three tasks that actually recur in a security operation: answering routine questions about the incident record, producing the morning shift briefing, and drafting incident report narrative. It is **not** an open natural-language-to-SQL interface.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M12-01** | MUST | Route each request to one of three skills via **intent classification**: templated analytics query, incident narration, or shift briefing. Unrecognised intents SHALL return a capability summary with example prompts rather than attempting a free-form answer. |
| **FR-M12-02** | MUST | **Templated query skill.** The model SHALL select one of a fixed set of pre-written **parameterised SQL templates** and supply slot values (date range, crime class, camera, zone, status). **The model SHALL NOT compose, emit, or influence SQL syntax.** Slot values SHALL be bound as query parameters, never string-interpolated. |
| **FR-M12-03** | MUST | **Narration skill.** Generate plain-English incident narrative from a **bounded structured payload** assembled by the backend (incident record, event log, trail summary, guard outcome). The model SHALL NOT receive database access, arbitrary rows, or free-form retrieval. |
| **FR-M12-04** | MUST | **Shift briefing skill.** Generate a scheduled daily briefing summarising overnight incidents by class and priority, dismissal rate, camera health, unresolved items and busiest zone, with comparison to the trailing 7-day average. Delivered to the dashboard and, where configured, by email or WhatsApp. |
| **FR-M12-05** | MUST | **Partition behaviour.** When the link is unavailable: templated queries SHALL execute and return formatted results **with no model involvement at all**; narration and briefing SHALL fall back to the local quantised model. Because the local model competes for CPU with the detection pipeline, fallback generation is restricted to scheduled or explicitly-requested operations and SHALL display an expected-duration indicator. Interactive conversational use is not supported in fallback mode, and this limitation SHALL be stated in the UI. |
| **FR-M12-06** | MUST | Execute all queries through a PostgreSQL role holding **`GRANT SELECT` only**, as defence in depth. |
| **FR-M12-07** | MUST | Log every request, resolved intent, template identifier, bound parameters, row count and response to `assistant_queries`. |
| **FR-M12-08** | MUST | Enforce a rate limit of **30 requests per hour per user**. |
| **FR-M12-09** | MUST | Answer in the user's selected language, **including Urdu**, for all three skills. |
| **FR-M12-10** | SHOULD | Cite source incident IDs in narration and query responses. |
| **FR-M12-11** | SHOULD | Display example query chips on first use. |
| **FR-M12-12** | MUST | **Incident specifics SHALL NOT leave the premises by default.** Result phrasing, narration and briefing generation SHALL use the **local model by default**, in connected mode as well as partitioned. The project's stated position is that resident data does not leave the site (`IDEA.md` §4); sending *"three robberies at the Block-C gate last Tuesday at 02:00"* to a foreign LLM on every query contradicts that, even though no video is involved. |
| **FR-M12-13** | MUST | Cloud generation MAY be enabled as an explicit, admin-controlled, **off-by-default** setting. When enabled, the admin panel SHALL state in plain language exactly what is transmitted, and the system SHALL redact camera names, zone names and incident identifiers from any cloud-bound payload, sending counts and classes only. Intent classification and slot extraction — which see only the user's own question — MAY use the cloud model regardless of this setting. |
| **FR-M12-14** | MUST | Every assistant request SHALL record which engine served it (`LOCAL` \| `CLOUD` \| `NONE`) in `assistant_queries`, so the proportion of requests that involved an external service is auditable rather than assumed. |

### Assistant Request State Machine

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> RateLimitCheck: user submits request
    RateLimitCheck --> RateLimited: > 30/hr
    RateLimitCheck --> Routing: under limit
    Routing --> Unsupported: no intent matched
    Routing --> TemplateQuery: analytics intent
    Routing --> Narration: narration intent
    Routing --> Briefing: briefing intent
    TemplateQuery --> Executing: template + bound params
    Executing --> Formatting: rows returned
    Narration --> Generating: bounded payload assembled
    Briefing --> Generating: period payload assembled
    Generating --> Formatting: text produced<br/>(cloud or local model)
    Formatting --> Idle: response delivered + audited
    Unsupported --> Idle: capability summary shown
    RateLimited --> Idle: wait notice shown
```

---

## M13 — Admin Panel + Watchdog + Operational Tooling

**Owner:** Sarwat. **Priority:** HIGH. **Stack:** React Admin Panel · FastAPI `/admin/*` routes · PostgreSQL `admin_audit` · Docker health checks and restart policies · Twilio (admin SMS) · `pg_dump`.

### Description
The administrative surface plus the operational layer that makes an unattended edge deployment maintainable.

### Functional Requirements

| ID | Priority | Requirement |
|---|---|---|
| **FR-M13-01** | MUST | All `/admin/*` endpoints SHALL require `ADMIN` role; non-admin requests receive HTTP 403. |
| **FR-M13-02** | MUST | Provide creation, reading and updating of **users**: role assignment, lock and unlock, deactivation and reactivation, and setting a new password, each write producing an audit-log entry. **Accounts SHALL be deactivated, never deleted**, so the audit log always names a person. *(Amended in v2.7 from "CRUD".)* |
| **FR-M13-02a** | MUST | **Badge numbers are staff IDs.** Every account SHALL carry a badge number the server assigns when the account is created: in order, role-neutral (`NG-0007`), unique, never reused and never changed, so it identifies the person across the system whatever their role becomes. The creation form SHALL show the number the account will most likely receive. *(Added in v2.8.)* |
| **FR-M13-03** | MUST | Provide CRUD for **cameras** (RTSP URL encrypted at rest, GPS, sub-stream preference, installation date) and a **Test Connection** action verifying RTSP and fetching one frame before save. |
| **FR-M13-04** | MUST | Provide CRUD for **zones** — polygon, active schedule, default priority, guard-zone flag — with changes propagated to M03 within 5 seconds. Polygon drawing itself is performed in M07's editor; M13 owns the records. |
| **FR-M13-05** | MUST | Provide AI pipeline configuration: gatekeeper thresholds, Tier-1 confidence, aggregator K and N, frame-skip stride, weapon-detector rate, low-light toggle, Re-ID similarity threshold and embedding rate. Changes SHALL apply **without service restart within 5 seconds**. |
| **FR-M13-06** | MUST | Provide an **Audit Log Browser** filterable by date range, action type and actor, with CSV export. |
| **FR-M13-07** | MUST | **Service supervision** SHALL be provided primarily by Docker restart policies and container health checks. M13 SHALL additionally poll service health, expose a snapshot at `/admin/health` (CPU, RAM, queue depth, stream count, disk usage), and **send an SMS to all ADMIN-role numbers if any critical service is unhealthy for > 60 seconds**. A bespoke process supervisor SHALL NOT be written. |
| **FR-M13-08** | MUST | **Nightly backup**: scheduled `pg_dump` plus configuration export to the secondary disk, with retention of the last 7 daily and 4 weekly snapshots. **The restore procedure SHALL be documented and executed successfully at least once before the pilot deployment**; an untested backup is not a backup. |
| **FR-M13-08a** | MUST | **Evidence is included in the backup, or its exclusion is a stated decision.** `pg_dump` preserves incident *records*; it does not preserve the MinIO objects those records point at. A restore from database-only backup yields a complete incident history in which **every clip is a broken link** — and for a security system the evidence is the product. M13 SHALL either mirror the evidence bucket to the secondary disk on the same nightly schedule, or record in the runbook that evidence is explicitly out of scope for backup, with the storage figure that justifies it. The restore drill (FR-M13-08) SHALL verify that a restored incident can still play its clip. |
| **FR-M13-09** | MUST | Provide a **non-technical status page** showing camera count online, detection running, link state and storage used, in plain language. It SHALL be readable by **any authenticated user** — it exists so the society manager need not hold ADMIN — but SHALL NOT be reachable anonymously: camera counts and link state are reconnaissance for anyone who reaches the LAN. |
| **FR-M13-10** | MUST | The OpenAPI documentation endpoints (`/docs`, `/redoc`) SHALL be **disabled or restricted to `ADMIN`** when running in production configuration. |
| **FR-M13-11** | MUST | Emit **structured JSON logs** with a `correlation_id` propagated from frame batch through detection, incident, evidence and notification, so a single event can be traced end to end across processes. |
| **FR-M13-12** | MUST | Maintain a **CI pipeline** running tests, lint and type-check on every push, with status visible on the repository. Regressions in a system nobody watches continuously have to be caught by the pipeline or not at all. |
| **FR-M13-13** | MUST | Provide a **one-command bring-up** of the full stack with seed data covering all five roles, so the system can be demonstrated or recovered without a runbook. |
| **FR-M13-14** | SHOULD | Provide manual "restart service" actions with confirmation for each container. |
| **FR-M13-15** | SHOULD | Integrate the **UPS shutdown hook** so the host powers down cleanly on sustained power loss, rather than losing the database to an abrupt cut. |
| **FR-M13-16** | MUST | **What needs the administrator, on their screens' tabs.** Each administration screen's tab SHALL carry a count of what there needs the administrator's attention (an account locked or paused, a camera offline), or a mark for a state that does (the internet link down), which clears when the cause is fixed, not when the tab is opened; the header's Admin tab SHALL carry the total, so it is seen from every screen. A role with no active account SHALL be stated on the accounts screen, where the administrator's screens open. *(Added in v2.8 as an overview page; revised in v2.10.)* |

---

# Chapter 6 — Non-Functional Requirements

## 6.1 Performance and Capacity

| ID | Requirement |
|---|---|
| **NFR-PER-1** | End-to-end detection latency (frame arrival → operator alert delivery) **< 3 s** under **8+ concurrent RTSP streams** on a 4–8 vCPU CPU. |
| **NFR-PER-2** | The gatekeeper SHALL reduce frames reaching Tier-2 to **< 10 %** of input under typical busy-scene conditions. |
| **NFR-PER-3** | YOLOv8n Bouncer 2 SHALL sustain the throughput required by the frame budget in §3.2.1 at 640×360 on the reference CPU. **The measured frames-per-second SHALL be published rather than asserted.** |
| **NFR-PER-4** | ONNX Runtime SHALL achieve a measured speedup over raw PyTorch for Tier-1 and Tier-2; INT8 quantisation SHALL be applied where it preserves F1 within 0.02 of the FP32 baseline. |
| **NFR-PER-5** | **Capacity: 8–12 cameras on the reference mini-PC**, with the per-model CPU budget of §3.2.1 measured and published. Claims beyond the measured figure SHALL NOT be made. |
| **NFR-PER-6** | Operator and Command Dashboards SHALL load within **2 seconds** for authenticated users. |
| **NFR-PER-7** | Mobile FCM push SHALL be delivered within **10 seconds** of operator verification (connected mode). |
| **NFR-PER-8** | Total rolling-buffer memory across all cameras SHALL be bounded and reported at start-up (FR-M02-02). |

## 6.2 Accuracy

| ID | Requirement |
|---|---|
| **NFR-ACC-1** | Event-level weighted-average F1 **≥ 0.70** across the 4 learned classes on the campus deployment-proxy split, measured per the Chapter 9 protocol. |
| **NFR-ACC-2** | Per-class P/R/F1 SHALL be reported on **all three** test sets, transparently, including results below target. |
| **NFR-ACC-3** | Person Re-ID SHALL report Rank-1 on **MSMT17** and on **≥ 50 site-recorded cross-camera pairs**. |
| **NFR-ACC-4** | Low-light enhancement SHALL improve F1 on genuinely dark real footage by **≥ 40 %** versus the unenhanced baseline. |
| **NFR-ACC-5** | **False-alarm rate ≤ 2 unverified alerts per camera per 8-hour shift** on normal footage, measured in shadow mode. |
| **NFR-ACC-6** | A **scene-bias control** SHALL be trained and reported for every Tier-1 model version. |

## 6.3 Reliability

| ID | Requirement |
|---|---|
| **NFR-REL-1** | Stream health SHALL detect a dropped RTSP connection within **30 seconds** and notify operators. |
| **NFR-REL-2** | The rolling buffer SHALL be flushed to disk on stream disconnection to preserve evidence. |
| **NFR-REL-3** | Notification tasks SHALL retry **3 times with 10-second back-off**. |
| **NFR-REL-4** | If all channels fail after retries, the incident SHALL be flagged `NOTIFICATION_FAILED` with a persistent UI banner. |
| **NFR-REL-5** | Service supervision SHALL recover crashed containers within **30 seconds** via restart policies. |
| **NFR-REL-6** | **Nightly backup SHALL run automatically, and the restore procedure SHALL have been executed successfully at least once** before pilot deployment. |
| **NFR-REL-7** | **Detection events SHALL NOT be lost across a consumer restart** — the durable stream and consumer-group acknowledgement in FR-M06-01 is the mechanism. |
| **NFR-REL-8** | Redis SHALL run with **AOF persistence enabled**, so the outbound notification queue survives power loss. |

## 6.4 Security & Privacy

| ID | Requirement |
|---|---|
| **NFR-SEC-1** | Passwords stored as **bcrypt hashes (cost ≥ 12)**. |
| **NFR-SEC-2** | All evidence served via **pre-signed URLs (1-hour expiry)**. No public object-storage URLs. |
| **NFR-SEC-3** | The assistant SHALL access the database exclusively through parameterised templates executed by a `GRANT SELECT`-only role. **No model-composed SQL SHALL reach the database.** |
| **NFR-SEC-4** | JWTs stored in **HttpOnly, `SameSite=Strict` cookies** (web) or `expo-secure-store` (mobile), with **CSRF double-submit tokens** on state-changing routes. |
| **NFR-SEC-5** | **Socket.IO connections SHALL be authenticated and room membership role-gated** (FR-M01-08). Real-time delivery SHALL NOT bypass the REST authorisation model. |
| **NFR-SEC-6** | Per-IP rate limiting SHALL apply to all authentication endpoints, and an administrator recovery path SHALL exist that does not require a working login. |
| **NFR-SEC-7** | Inter-service and client traffic over **HTTPS / TLS 1.3**, using an internal CA on isolated LANs so trust warnings are not normalised. |
| **NFR-SEC-8** | RTSP camera URLs encrypted **AES-256 (Fernet)** at rest and never logged. |
| **NFR-SEC-9** | Re-ID embeddings SHALL contain no facial features. |
| **NFR-SEC-10** | Face auto-blur SHALL be applied to all evidence shown or exported, with audit-logged unmask requiring a stated reason. |
| **NFR-SEC-11** | Audit-log entries SHALL be append-only (no UPDATE/DELETE grants), retained ≥ 90 days. |
| **NFR-SEC-12** | **No video, keyframe or evidence file SHALL be transmitted outside the premises** by any interface, including the optional metadata sync. |
| **NFR-SEC-13** | API documentation endpoints SHALL be gated in production configuration. |

## 6.5 Observability

| ID | Requirement |
|---|---|
| **NFR-OBS-1** | All services SHALL emit **structured JSON logs** with level, timestamp, service, and `correlation_id`. |
| **NFR-OBS-2** | A `correlation_id` SHALL be traceable from the originating frame batch through detection, incident creation, evidence capture and notification delivery. |
| **NFR-OBS-3** | Gatekeeper and pipeline counters SHALL be **persisted** so pipeline health can be inspected over time, not only in the current moment. |

## 6.6 Usability and Accessibility

| ID | Requirement |
|---|---|
| **NFR-USA-1** | New alerts SHALL appear within **5 seconds** of triage without page refresh. |
| **NFR-USA-2** | Critical actions SHALL require ≤ **2 clicks** from the main view, **at symmetric interaction cost** for verify and dismiss. |
| **NFR-USA-3** | The mobile app SHALL be glanceable: crime type, location and suspect description visible without scrolling on a 5.5" device. |
| **NFR-USA-4** | Mobile touch targets ≥ **44 × 44 px** with high-contrast text for outdoor readability. |
| **NFR-USA-5** | The mobile app and assistant output SHALL support **Urdu with right-to-left layout**. Web dashboards remain English, as operators are trained staff. |
| **NFR-USA-6** | Status and priority SHALL NOT be conveyed **by colour alone**; an icon or text label SHALL accompany every colour-coded state. |
| **NFR-USA-7** | The operator alert workflow SHALL be operable by keyboard, and modal dialogs SHALL trap focus and announce via `aria-live`. |

## 6.7 Maintainability

| ID | Requirement |
|---|---|
| **NFR-MAI-1** | All backend endpoints SHALL be documented via FastAPI's auto-generated OpenAPI specification (gated in production per NFR-SEC-13). |
| **NFR-MAI-2** | The detection model SHALL be **independently replaceable** without modifying pipeline code (ONNX abstraction). |
| **NFR-MAI-3** | Minimum **80 % PyTest coverage** across backend and AI worker modules, **enforced by CI on every push** rather than asserted. |
| **NFR-MAI-4** | Frontend tests SHALL cover every alert-action flow (verify, dismiss, undo, missed-detection report, dispatch). |
| **NFR-MAI-5** | A **CI pipeline** SHALL run tests, lint and type-check on every push, with status visible in the repository. |
| **NFR-MAI-6** | The full stack SHALL start from a clean checkout with a **single command**, with seed data available for all five roles. |
| **NFR-MAI-7** | An **RTSP simulator** SHALL be available as a development fixture so no surface requires physical camera access to build or test. |
| **NFR-MAI-8** | A **runbook** SHALL document restart, restore, camera-health check and log inspection procedures for a non-author operator. |

## 6.8 Portability

| ID | Requirement |
|---|---|
| **NFR-POR-1** | Backend fully containerised (Docker Compose), deployable on any **Ubuntu 22.04** host with Docker. |
| **NFR-POR-2** | React dashboards function on Chrome / Firefox / Edge at minimum **1280×720**. |
| **NFR-POR-3** | React Native app targets **Android 10+ and iOS 14+**. |

## 6.9 Scalability

| ID | Requirement |
|---|---|
| **NFR-SCA-1** | AI worker pool SHALL support **horizontal scaling** by adding worker containers without code changes. |
| **NFR-SCA-2** | Docker Compose deployment SHALL be **upgradeable to Kubernetes** without architectural change to application code. |
| **NFR-SCA-3** | Stream capacity beyond the measured reference figure SHALL be achieved by adding worker replicas or an edge accelerator. **No capacity claim SHALL be published that has not been measured.** |

## 6.10 Partition Tolerance

| ID | Requirement |
|---|---|
| **NFR-PART-1** | Detection, operator dashboard, command dashboard, mobile app on LAN, and evidence recording SHALL continue functioning with the internet physically disconnected. |
| **NFR-PART-2** | All outbound notifications SHALL persist in a durable queue when the link is down and SHALL replay **idempotently** within **60 seconds** of reconnection, without duplicate delivery. |
| **NFR-PART-3** | A persistent UI banner SHALL indicate the partitioned state on the operator and command dashboards and on mobile. |
| **NFR-PART-4** | An audible siren SHALL fire on the Operator Dashboard for HIGH alerts as the redundant alert channel. |
| **NFR-PART-5** | The assistant SHALL remain able to execute templated queries and generate briefings while partitioned (FR-M12-05). |

---

# Chapter 7 — Data Design

## 7.1 Entity-Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ INCIDENT_EVENT : "actor of"
    USER ||--o{ AUDIT_LOG : "produces"
    USER ||--o{ ASSISTANT_QUERY : "issues"
    USER ||--o{ PANIC_ALERT : "triggers"
    USER ||--o{ MISSED_DETECTION : "reports"
    CAMERA ||--o{ INCIDENT : "hosts"
    CAMERA ||--o{ PERSON_SIGHTING : "captures"
    CAMERA ||--o{ MISSED_DETECTION : "referenced by"
    CAMERA ||--o{ GATEKEEPER_METRIC : "produces"
    INCIDENT ||--o{ INCIDENT_EVENT : "has lifecycle"
    INCIDENT ||--o{ EVIDENCE_RECORD : "has"
    INCIDENT ||--o{ NOTIFICATION : "triggers"
    INCIDENT }|..|| PERSON : "may link"
    PERSON ||--o{ PERSON_SIGHTING : "appears as"
    ZONE ||--o{ CAMERA : "contains"
    ZONE ||--o{ INCIDENT : "raised in"
    MODEL_EVALUATION }o--o{ INCIDENT : "evaluated against"

    USER {
        uuid user_id PK
        string email UK
        string password_hash
        enum role "OPERATOR|SECURITY_COMMAND|FIELD_GUARD|ADMIN|SOCIETY_MANAGER"
        string fcm_token
        enum language "EN|UR"
        bool is_active
        int failed_attempts
        timestamp locked_until
        timestamp last_login
    }
    CAMERA {
        uuid camera_id PK
        string name
        string rtsp_url_encrypted
        bool prefer_substream
        float gps_lat
        float gps_lng
        uuid zone_id FK
        int frame_skip
        enum status "HEALTHY|DEGRADED|OFFLINE"
        timestamp last_heartbeat
    }
    ZONE {
        uuid zone_id PK
        string name
        json polygon
        json active_schedule "days + time windows"
        enum default_priority "CRITICAL|HIGH|MEDIUM|LOW"
        bool is_guard_zone
        bool is_active
    }
    INCIDENT {
        uuid incident_id PK
        enum crime_class "Fighting|Assault|Robbery|Shooting|Intrusion|UNCLASSIFIED|CAMERA_OFFLINE"
        enum source "MODEL|ZONE_RULE|PANIC|SYSTEM"
        json contributing_sources "when several branches fired for one event"
        float confidence
        bool weapon_signal
        uuid camera_id FK
        uuid zone_id FK "nullable"
        uuid person_id FK "nullable, operator-selected trail subject"
        timestamp detection_time
        timestamp event_onset_time "first anomalous sample, FR-M03-05a"
        enum priority "CRITICAL|HIGH|MEDIUM|LOW"
        enum status "DETECTED|PENDING_VERIFICATION|VERIFIED|DISPATCHED|ACKNOWLEDGED|ON_SCENE|RESOLVED|DISMISSED"
        bool auto_verified "CRITICAL fast path, FR-M06-02a"
        bool is_stale "backlog replay, FR-M06-14"
        bool unassignable "no on-duty guard, FR-M06-04b"
        enum guard_outcome "REAL_INCIDENT|NOTHING_FOUND|ALREADY_RESOLVED|null"
        enum dismissal_reason "nullable, bounded set"
        timestamp reopened_at "nullable, FR-M06-13"
        bool notification_failed
        string correlation_id
        uuid operator_id FK "nullable"
        uuid guard_id FK "nullable"
    }
    COVERAGE_GAP {
        uuid gap_id PK
        uuid camera_id FK
        timestamp gap_start
        timestamp gap_end "nullable while ongoing"
        enum cause "OFFLINE|DEGRADED|DISABLED"
    }
    INCIDENT_EVENT {
        uuid event_id PK
        uuid incident_id FK
        enum event_type
        uuid actor_id FK
        enum actor_role
        timestamp ts
        enum prev_status
        enum new_status
        string client_action_id "idempotency key, nullable"
        string correlation_id
        string notes
    }
    EVIDENCE_RECORD {
        uuid evidence_id PK
        uuid incident_id FK
        string clip_url "blurred, public-facing"
        string keyframe_urls "array, blurred"
        string original_clip_url "restricted prefix, no default presign"
        timestamp original_expires_at "shorter retention than blurred"
        timestamp event_onset_time "what the window is anchored to"
        bool is_blurred
        bool is_partial
        timestamp uploaded_at
    }
    NOTIFICATION {
        uuid notif_id PK
        uuid incident_id FK
        enum channel "FCM|SMS|WHATSAPP|EMAIL"
        string recipient
        string idempotency_key UK
        timestamp queued_at
        timestamp sent_at
        timestamp delivered_at
        enum status
        int retry_count
    }
    MISSED_DETECTION {
        uuid missed_id PK
        uuid user_id FK
        uuid camera_id FK
        timestamp event_ts
        enum crime_class
        string clip_url "extracted from buffer"
        bool exported
    }
    PERSON {
        uuid person_id PK
        timestamp first_seen
        timestamp last_seen
    }
    PERSON_SIGHTING {
        uuid sighting_id PK
        uuid person_id FK
        uuid camera_id FK
        timestamp ts
        string snapshot_url
        json bbox
        float cosine_score
        bool is_new_identity
        uuid incident_id FK "nullable"
    }
    GATEKEEPER_METRIC {
        uuid metric_id PK
        uuid camera_id FK
        timestamp bucket_start
        enum stage
        int frames_in
        int frames_passed
        bool shadow_mode
    }
    MODEL_EVALUATION {
        uuid eval_id PK
        timestamp run_date
        string model_version
        enum dataset "UCF_CRIME|CAMPUS_PROXY|OWN_STAGED|ABLATION_CONTROL"
        enum crime_class
        float precision
        float recall
        float f1
        float alerts_per_camera_hour "nullable"
    }
    AUDIT_LOG {
        uuid log_id PK
        uuid user_id FK
        string action
        string ip_address
        timestamp ts
        json details
    }
    ASSISTANT_QUERY {
        uuid query_id PK
        uuid user_id FK
        string question_text
        enum resolved_intent "TEMPLATE_QUERY|NARRATION|BRIEFING|UNSUPPORTED"
        string template_id "nullable"
        json bound_params "nullable"
        int result_rows
        enum engine "CLOUD|LOCAL|NONE"
        timestamp ts
    }
    PANIC_ALERT {
        uuid panic_id PK
        uuid user_id FK
        timestamp ts
        float gps_lat
        float gps_lng
    }
```

> **Note on `ASSISTANT_QUERY`:** it records the resolved intent, the template identifier and the bound parameters — not a generated SQL string, because no SQL is generated. The absence of a `generated_sql` column is itself a statement of the security model.

## 7.2 Storage Layout

| Storage | Holds |
|---|---|
| **PostgreSQL 15** | All relational entities above. RLS as defence-in-depth. |
| **Redis 7 (AOF)** | Detection event stream, person-embedding index, sliding-window aggregator state, **durable outbound notification queue**, rate-limit counters, token blacklist, hot cache. |
| **MinIO** | Pre-incident clips, keyframes, trail thumbnails, missed-detection clips, active-learning export bundles. |
| **Secondary disk** | Nightly `pg_dump` snapshots and configuration exports. |

## 7.3 Data Retention

| Data | Retention | Mechanism |
|---|---|---|
| Incident metadata | Indefinite | PostgreSQL |
| Evidence files | 90 days | MinIO lifecycle policy |
| Case evidence (a verified incident's blurred clip and stills) | 1 year from verification, or until an administrator releases the case; a case dismissed after verification returns to 90 days | Retention sweep, each deletion audited (FR-M05-08) |
| Any evidence under a legal hold | Until the hold is released | Retention sweep skips it; hold and release audited (FR-M05-04b) |
| Re-ID embeddings and `persons` | 90 days, or until a linked incident resolves | Scheduled purge (FR-M04-09) |
| Audit logs | ≥ 90 days | PostgreSQL |
| Assistant queries | 90 days | PostgreSQL |
| Gatekeeper metrics | 180 days (aggregated beyond) | Scheduled rollup |
| Backups | 7 daily + 4 weekly | Rotation on the secondary disk |

## 7.4 Index Plan

Analytics, trail lookups and the alert queue all degrade quickly without these. Indexes are part of the specification, not an implementation detail.

| Table | Index |
|---|---|
| `incidents` | `(detection_time DESC)`; `(status, priority)`; `(camera_id, detection_time DESC)`; `(zone_id, detection_time DESC)` |
| `incident_events` | `(incident_id, ts)`; unique `(incident_id, client_action_id)` where not null |
| `person_sightings` | `(person_id, ts)`; `(camera_id, ts DESC)` |
| `notifications` | `(incident_id)`; unique `(idempotency_key)` |
| `audit_logs` | `(user_id, ts DESC)`; `(action, ts DESC)` |
| `gatekeeper_metrics` | `(camera_id, bucket_start DESC)` |
| `assistant_queries` | `(user_id, ts DESC)` |
| `missed_detections` | `(exported, event_ts)` |

---

# Chapter 8 — Datasets and ML Strategy

Full dataset roles, licences, access status, splitting discipline and the self-collection protocol are specified in **`DATA_PLAN.md`**. Summarised here for SRS completeness:

- **Tier-1 (binary screener)** trains **only on frame-level-annotated sources**. Video-level-labelled corpora such as UCF-Crime are excluded from frame-level training, because propagating a single video label to every extracted frame mislabels the overwhelming majority of positive examples and causes the model to learn scene context rather than behaviour.
- **Tier-2 (temporal classifier)** trains on **trimmed clips**, including UCF-Crime segments cut using the published temporal annotations for its test videos.
- **All splits are scene-aware.** Frames or clips from the same source video — and where identifiable, the same physical scene — never appear in both training and test.
- **Three held-out test sets** are reported per class: UCF-Crime test split, a campus deployment proxy, and the team's own staged set.
- **Two validating studies** accompany the accuracy numbers: a scene-bias ablation (background-only control) and a cross-dataset transfer comparison between video-level and frame-level training sources.

## 8.1 Cascade Trade-off Acknowledgement

The cascade trades per-frame recall for a substantially lower false-positive rate. We accept this because:

(a) crimes are temporal events spanning hundreds of frames, so **event-level** recall materially exceeds frame-level recall;

(b) the weapon detector, the zone rules and Re-ID run as **parallel branches**, not cascade stages, so their recall does not multiply with the cascade's;

(c) every gate is tuned for high recall at the cost of precision (FR-M03-13), since a discarded frame cannot be recovered downstream;

(d) operator trust — destroyed by false-positive flooding — dominates real-world deployed recall. A trusted system whose alerts are acted upon outperforms a higher-recall system whose alerts have been learned to be ignored. This is why SC-9 measures alerts per camera-hour and not only F1.

---

# Chapter 9 — Success Criteria & Measurement Protocol

## 9.1 Event-level matching rule

Every accuracy figure in this project is computed at **event level**, using the following rule. It is stated here so that every number reported is falsifiable.

> A predicted event is a **true positive** if its time interval overlaps a ground-truth event of the same class within a **±5-second tolerance**, matched **one-to-one**, greedily by start time. A ground-truth event may be matched by at most one prediction, and a prediction may match at most one ground-truth event. Unmatched predictions are **false positives**; unmatched ground-truth events are **false negatives**. Precision, recall and F1 are computed per class and reported weighted by ground-truth event count.

Frame-level accuracy MAY be reported as supplementary information but SHALL NOT be presented as the headline metric.

## 9.2 Success criteria

| ID | Criterion | Tag |
|---|---|---|
| **SC-1** | Event-level weighted-average F1 ≥ 0.70 across the 4 learned classes, reported per class on **three** held-out sets. | [Target] |
| **SC-2** | End-to-end detection latency < 3 s on 8+ concurrent RTSP streams (CPU-only), with the per-model CPU budget of §3.2.1 measured and published. | [Target] |
| **SC-3** | < 10 % of frames reach Tier-2 under typical busy scenes. | [Target] |
| **SC-4** | Low-light enhancement lifts F1 on genuinely dark real footage by ≥ 40 %. | [Target] |
| **SC-5** | Operator can verify or dismiss in ≤ 2 clicks, at symmetric interaction cost. | [Demo] |
| **SC-6** | Mobile push delivery ≤ 10 s of operator verification (connected mode). | [Target] |
| **SC-7** | System continues detecting, alerting, recording and tracking with the internet physically disconnected; queued notifications replay without duplicates; the assistant generates a briefing offline. | [Demo] |
| **SC-8** | Per-site one-time cost ≤ PKR 250,000. | [Literature + BOM] |
| **SC-9** | ≤ 2 unverified alerts per camera per 8-hour shift on normal footage, measured in shadow mode across the pilot dry-run week. | [Target] |
| **SC-10** | Scene-bias ablation reported — background-only control accuracy published alongside the full model. | [Target] |

Full measurement procedures, including shadow-mode configuration and ablation design, are specified in **`EVAL_PLAN.md`**.

---

# Chapter 10 — Risks & Mitigations

| # | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R1 | **Label noise** — video-level labels used for frame-level training produce a model that learns scene context rather than behaviour | H | **H** | Tier-1 trained only on frame-level-annotated sources · binary target · motion-stacked input · scene-bias ablation as a standing control (SC-10) · scene-aware splitting |
| R2 | Residual class imbalance hurts minority-class F1 (Shooting, Robbery) | H | M | Focal loss + weighted sampling + balanced-corpus oversampling + weapon signal as a priority cue for Shooting |
| R3 | RTSP stream instability / codec mismatch at pilot | M | H | OpenCV + FFmpeg fallback · 5 s reconnect with exponential back-off · health monitoring |
| R4 | Tier-2 latency exceeds its 1.5 s budget on the chosen mini-PC | M | H | Reduce VideoMAE input frames 16 → 8 · INT8 quantisation budgeted upfront · fallback: Tier-1 + temporal voting only |
| R5 | **Aggregate CPU demand exceeds the edge box** once all models run concurrently | M | H | Sub-stream ingestion · Re-ID rate-bounded per track (FR-M04-02) · weapon detector at reduced rate (FR-M03-09) · full per-model budget published (§3.2.1) · capacity claim limited to the measured figure |
| R6 | Operator over-trust → blind verification of every alert | M | M | Bounded dismissal reason · **symmetric interaction cost** (FR-M07-05) · 10-second undo · dismissal-rate warning above 30 % |
| R7 | Pilot-site unavailability on demo day | M | H | RTSP simulator as a first-class development fixture (NFR-MAI-7), so the fallback path is exercised daily rather than untested |
| R8 | Active-learning label drift | L | M | Bounded reason set · admin review before retraining · three independent label sources cross-check each other (FR-M10-09) |
| R9 | Assistant prompt injection / SQL escape | L | **L** *(reduced from H)* | **Templated parameterised queries — the model never composes SQL** (FR-M12-02), so the escape class does not exist. Retained defence-in-depth: read-only role, audit log, rate limit |
| R10 | A planned dataset proves inaccessible | M | L *(reduced from H)* | Every dataset has a declared substitute; no single corpus is load-bearing (A8). Access verified week 1 |
| R11 | Cascade multiplicatively reduces recall if any stage is precision-tuned | M | H | Recall-biased thresholds at every gate (FR-M03-13) · weapon, zone and Re-ID as parallel branches · per-stage drop logging · **missed-detection reporting measures real-world recall directly** (FR-M07-08) |
| R12 | Privacy concern about CCTV AI in a housing society | M | M | Face auto-blur · no biometrics · **no video leaves the premises** (NFR-SEC-12) · audit log of every evidence access and unmask |
| R13 | Container or dependency upgrade introduces a breaking change | L | M | Pinned image versions · staging-first upgrade workflow · **CI regression suite on every push** (NFR-MAI-5) |
| R14 | **Detection events lost or duplicated at the pipeline/backend boundary** | M | H | Durable Redis Stream with consumer-group acknowledgement and a dedicated triage process (FR-M06-01, NFR-REL-7) |
| R15 | **Local assistant model competes with the detection pipeline for CPU** | M | L | Fallback generation restricted to scheduled or explicitly-requested operations with an expected-duration indicator; interactive chat unsupported while partitioned (FR-M12-05) |

---

# Chapter 11 — Glossary

| Term | Definition |
|---|---|
| **Bouncer** | Lightweight gatekeeper stage that drops frames cheaply before any classifier runs. |
| **CLAHE** | Contrast-Limited Adaptive Histogram Equalisation — local contrast enhancement for low-light frames. |
| **Correlation ID** | Identifier propagated from frame batch through detection, incident, evidence and notification, enabling end-to-end tracing. |
| **Detection Event** | Tuple `(camera_id, ts, crime_class, confidence, bbox, modality, correlation_id)` published by M03 to the durable stream. |
| **Edge AI** | Inference executed on hardware co-located with the sensors rather than in a datacentre. |
| **Event-level recall** | Recall measured against multi-frame crime *events* under the §9.1 matching rule, rather than against individual frames. |
| **Eventual consistency** | Off-site observers may briefly lag on-site state during a partition, converging once the link returns. |
| **Gatekeeper** | The three-stage filter (MOG2 → YOLO → optical flow) preceding Tier-1. |
| **Guard zone** | A registered area where an authorised armed guard's weapon signal is suppressed during a registered shift. |
| **Idempotent replay** | Re-delivering a queued action produces no additional effect, enforced via client action IDs and idempotency keys. |
| **Motion stack** | Three-channel Tier-1 input composed of the current frame and two temporal difference maps. |
| **Partition tolerance** | Continued operation of on-site functions when the network link to external services is unavailable. |
| **Redis Stream / consumer group** | Durable, acknowledged message log used for detection events, replacing fire-and-forget pub/sub. |
| **Re-ID** | Person Re-Identification — appearance-based cross-camera association, non-biometric. |
| **Scene bias** | A model's reliance on background context correlated with the label rather than on the behaviour being classified. |
| **Shadow mode** | Pipeline execution that logs candidate alerts without creating incidents or notifying anyone, used to measure false-alarm rate. |
| **Store-and-forward** | Outbound messages persisted locally during a partition and delivered on reconnection. |
| **Templated query** | A pre-written parameterised SQL statement selected by intent and filled with bound parameters; the model never composes SQL. |
| **Tier-1** | Binary anomaly screener over motion-stacked input, running on every gatekeeper-passing frame. |
| **Tier-2** | Temporal classifier (VideoMAE) assigning one of four crime classes, running only on aggregator-confirmed escalations. |
| **Triage Agent** | Dedicated consumer process that reads the detection stream, creates incidents and assigns priority. |
| **Zone rule** | Deterministic predicate over `(person, zone polygon, active schedule)` producing Intrusion alerts without model involvement. |

---

# Chapter 12 — Document Lineage and Open Items

## 12.1 Document Chain

```mermaid
flowchart LR
    IDEA[IDEA.md v1.1<br/>SOURCE OF TRUTH] --> SCOPE[SCOPE_v2.md v2.1<br/>CURRENT]
    SCOPE --> SRS[SRS_v2.md v2.1<br/>THIS DOC]
    SRS --> MODULES[MODULES_v2.md<br/>realignment pending]
    SRS --> WORKFLOW[WORKFLOW_v2.md<br/>realignment pending]
    SRS --> SDS[SDS<br/>realignment pending]
    SRS --> DATA[DATA_PLAN.md<br/>to be written]
    SRS --> EVAL[EVAL_PLAN.md<br/>to be written]
    SRS --> PILOT[PILOT_PLAN.md<br/>to be written]
```

**Rule:** No document below this one may contradict it. If a contradiction is discovered, `IDEA.md` and `SCOPE_v2.md` are updated first, then this SRS, then everything downstream.

## 12.2 Open Items

- [ ] Specific pilot society confirmed
- [ ] Camera vendor, RTSP URL format and **sub-stream availability** at pilot site
- [ ] On-site mini-PC install vs remote install
- [ ] NOC / consent letter signed
- [ ] Edge mini-PC SKU finalised
- [ ] **Dataset access verified and licences recorded** *(week 1, blocking — A8)*
- [ ] Own staged dataset recorded
- [ ] **Supabase removal from the operator dashboard completed and verified** (Appendix A §A.4)
- [ ] Pilot deployment date locked
- [ ] Society-side technical contact identified

## 12.3 Implementation Status Snapshot (as of 2026-08-04)

| Module | Status |
|---|---|
| M01 Auth | Backend scaffolded (`app/auth/`); dashboard still carries the Lovable Supabase client. Replacement with FastAPI JWT auth outstanding. |
| M02 Ingestion | Not yet implemented. Buffer design revised this version (FR-M02-02). |
| M03 Pipeline | **Bouncer 1 (MOG2) implemented and productionised** (`nigraan-ai/training/run_two_stage_gatekeeper.py`); Bouncer 2 (YOLOv8n) implemented in the same runner. Bouncer 3, motion stack, Tier-1, Tier-2, zone rules and weapon detector pending. |
| M04 Re-ID | Not yet implemented |
| M05 Evidence | Not yet implemented |
| M06 Lifecycle | State machine scaffolded (`app/incidents/state_machine.py`); triage consumer, durable stream and fan-out pending |
| M07 Operator Dashboard | Substantially built (~113 source files); zone editor, missed-detection reporting, symmetric actions and undo pending |
| M08 Command Dashboard | Not yet implemented |
| M09 Analytics | Not yet implemented |
| M10 Model Performance | Funnel chart prototype in the AI notebooks; evaluation harness, shadow mode and ablation pending |
| M11 Mobile App | **Scaffolded and navigating** — auth, guard home, incident detail, panic, history, settings screens present with mock data; Urdu, accept/reject, outcome capture and real offline queue pending |
| M12 Assistant | Not yet implemented (redesigned this version) |
| M13 Admin + Ops | Not yet implemented; CI, logging, backup and simulator are new scope this version |

---

# Appendix A — Backend Decision Record (BDR-001)

> **Decision ID:** BDR-001 · **Status:** ACCEPTED — locked 2026-05-04
> **Supersedes:** the implicit Supabase choice introduced via the Lovable dashboard scaffold

## A.1 Context

The original team plan specified a custom Python backend: FastAPI + Celery + Redis + PostgreSQL + MinIO + Socket.IO. During dashboard scaffolding the team used **Lovable**, an AI-assisted React app builder, which automatically inserted `@supabase/supabase-js` and a Supabase client into the operator dashboard for authentication and a notifications table. **This was a tooling side effect, not a deliberate architectural choice.** The drift was discovered during SRS v2 review and prompted an explicit decision.

## A.2 Options Considered

**Option A — Supabase Self-Hosted.** Auth, REST, realtime, storage and RLS bundled; faster CRUD shipping; already present via Lovable. Against: two-language stack (Python AI workers + Deno Edge Functions); 8–10 containers versus 5–6; Self-Hosted is the second-class Supabase distribution; logs spread across many services; lower educational value for an FYP defence.

**Option B — FastAPI Combo — CHOSEN.** Single Python language end-to-end; shared SQLAlchemy models and Pydantic contracts between API and AI workers; mature components; PyTest covers everything in one runner; lower container count and RAM footprint on the edge mini-PC; full control over auth and triage logic. Against: roughly one week of additional scaffolding; Supabase's realtime convenience must be replicated with Socket.IO + Redis.

**Option C — Hybrid.** Combines realtime and RLS convenience with Python AI flexibility, at the cost of operating both stacks and risking data-model drift.

## A.3 Decision

**Option B.** Single-language alignment with the AI workers, lower operational footprint, mature components and stronger defence value collectively outweigh the additional scaffolding work.

## A.4 Migration Plan (Lovable Scaffold → FastAPI Combo)

The dashboard uses Supabase only minimally: auth (`signInWithPassword`, `signUp`, `signOut`, `getSession`, `onAuthStateChange`), two tables (`profiles`, `notifications`), one realtime channel, and the auto-generated `src/integrations/supabase/` directory.

| # | Task | Owner | Effort |
|---|---|---|---|
| 1 | FastAPI backend skeleton — SQLAlchemy 2.x, Alembic, Pydantic schemas, JWT auth via `fastapi-users` | Sarwat | 6–8 h |
| 2 | `/auth/{login,refresh,logout,me}` endpoints against the Postgres `users` table | Sarwat | 4–6 h |
| 3 | `/users/me` and `/notifications/*` REST endpoints | Sarwat | 3–4 h |
| 4 | Socket.IO server backed by Redis pub/sub, **with the authenticated handshake required by FR-M01-08** | Sarwat | 5 h |
| 5 | Replace `@supabase/supabase-js` calls with RTK Query endpoints; replace the realtime subscription with `socket.io-client` | Ali | 6–8 h |
| 6 | Generate TypeScript types from the FastAPI OpenAPI schema via `openapi-typescript`; delete `src/integrations/supabase/types.ts` | Ali | 1 h |
| 7 | Remove `@supabase/supabase-js` from `package.json`; delete `src/integrations/supabase/` | Ali | 0.25 h |
| 8 | Mirror the auth flow in the mobile app | Ali | 2 h |
| 9 | Regression-test all auth and notification flows on both surfaces | All | 3 h |

**Total: ~31 hours.** **Completion criterion:** `git grep -i supabase` returns matches only in this decision record. Tracked as an open item in §12.2; the original target date has passed and the task is now scheduled explicitly rather than carried as an intention.

## A.5 Consequences

**Positive:** single-language stack; end-to-end type safety; every backend component is something the team built and can explain; lower RAM footprint leaves headroom for inference; one process tree to observe.
**Negative:** roughly one week of scaffolding Supabase would have skipped; realtime push requires explicit broadcast code; auth must be implemented carefully (mitigated by `fastapi-users`).

## A.6 Reversibility

Should realtime broadcasting become a bottleneck, Option C remains available at roughly one week's cost, since Postgres can serve both stacks.

---

# Appendix B — Subsequent Decision Records

## BDR-002 — Tier-1 restructured to a binary screener over motion-stacked input

**Status:** ACCEPTED (2026-08-03). **Supersedes** the single-frame six-class Tier-1 of SRS v2.0.

**Context.** Tier-1 was specified as EfficientNet-B0 classifying six classes from one RGB frame, trained on frame extracts from UCF-Crime.

**Problem.** Two independent defects. First, UCF-Crime carries **one label per video**; propagating it to every extracted frame mislabels the overwhelming majority of positive frames, leaving background as the only consistent signal — so the model learns the scene, scores well on the same corpus, and collapses elsewhere. No amount of class rebalancing addresses a label-structure problem. Second, single frames do not carry the information required: Fighting and Assault differ by reciprocity over time; Robbery by coercion rather than appearance; a handgun at CCTV distance is a handful of pixels. A third, consequential defect followed: requiring K of N frames to agree on *the same one of five confusable classes* would rarely fire, silently destroying recall.

**Decision.** Tier-1 answers a **binary** question (normal / anomalous) over a **motion-stacked** three-channel input, trained **only on frame-level-annotated sources**. All class assignment moves to Tier-2. K-of-N operates over the binary output, where it behaves as designed.

**Consequences.** Tier-1 solves a tractable problem; the aggregator functions; the cascade's compute profile is unchanged (same model, same ~80 ms budget, same ONNX path). Requires the corrected dataset stack in `DATA_PLAN.md`. Evidence is reported as SC-10 and the transfer study.

## BDR-003 — Intrusion implemented as a deterministic rule, not a learned class

**Status:** ACCEPTED (2026-08-03).

**Context.** Intrusion was one of six learned classes, mapped from UCF-Crime's Burglary.

**Problem.** Intrusion is a predicate over `(person, place, time)`. There is no appearance signature for trespass; asking a classifier to learn one is a category error that also degrades the classes around it. Meanwhile "geofenced virtual tripwires" sat in future scope — the inverse of the correct arrangement.

**Decision.** Intrusion is detected by a **zone-and-schedule rule** evaluated on Bouncer 2's person detections (FR-M03-08), configured through an operator zone editor (FR-M07-09).

**Consequences.** More accurate, near-zero cost, explainable to a panel and to a society committee, deterministic in a live demo, and the learned task drops from five classes to four. Tripwires move out of future scope; loitering remains deferred as the same predicate plus a dwell threshold.

## BDR-004 — Durable Redis Streams replace pub/sub; the Triage Agent moves to its own process

**Status:** ACCEPTED (2026-08-03).

**Problem.** SRS v2.0 placed the Triage Agent in-process inside FastAPI, consuming a Redis **pub/sub** channel. With multiple uvicorn workers every worker would receive every message and create a duplicate incident; with one worker a slow request would delay detection processing; and because pub/sub is fire-and-forget, any detection published during an API restart would be lost silently — contradicting the reliability requirements.

**Decision.** Detection, zone and weapon events publish to **Redis Streams**; the Triage Agent runs as a **dedicated consumer process** using a consumer group with acknowledgement (FR-M06-01). Redis runs with **AOF persistence**, which the durable outbound queue also requires.

**Consequences.** Events survive restarts and are processed exactly once. One additional container. A half-day change at this stage; a multi-day rewrite plus intermittent duplicate-incident bugs if deferred.

## BDR-005 — The assistant selects parameterised templates instead of composing SQL

**Status:** ACCEPTED (2026-08-03). **Supersedes** the LangChain SQL agent of SRS v2.0.

**Context.** M12 was specified as natural-language-to-SQL over the incident database, guarded by four layers of validation.

**Problem.** Open NL→SQL answers a question a manager asks once, while carrying the project's largest security surface and contradicting the partition-tolerance thesis by requiring a cloud model for the system's headline "intelligence" feature. The recurring, genuinely painful tasks are the morning handover, incident report writing, and finding a specific past event.

**Decision.** Three skills behind an intent router: templated parameterised queries (the model never composes SQL), incident narration from bounded structured payloads, and scheduled shift briefings. A local quantised model provides the partitioned fallback; templated queries need no model at all when offline.

**Consequences.** R9 drops from High to Low impact — the escape class is eliminated rather than filtered. The module becomes daily-use rather than demonstrative. Adds a ~2 GB local model whose CPU contention is bounded by restricting fallback generation to scheduled or explicit requests.

## BDR-006 — PTZ auto-tracking deferred on technical grounds

**Status:** ACCEPTED (2026-08-03).

**Problem.** Panning a camera invalidates the fixed-view assumption MOG2 depends on: the entire frame registers as motion, so Bouncer 1 is blinded on that camera for the duration of the incident it is tracking. It also breaks the fixed geometry the Re-ID trail and map pins rely on, and requires PTZ hardware absent from the pilot.

**Decision.** Defer PTZ auto-tracking to future scope. Retain the ONVIF `send_ptz()` transport as an interface with no v1 caller (FR-M02-10).

**Consequences.** Removes the only cycle from the module dependency graph, so the acyclic claim becomes true. The tracking control loop is the only deferred part; the wire-level integration remains available.

## BDR-007 — Weapon detection demoted to a priority signal

**Status:** ACCEPTED (2026-08-03).

**Problem.** SRS v2.0 auto-promoted any non-suppressed weapon detection to CRITICAL. Weapon detection at CCTV resolution has limited precision, and the available training corpora skew toward close-range, high-resolution imagery — so auto-escalation would produce the highest-visibility false alerts in the system, manufacturing the operator-distrust failure mode identified in R6. Separately, the appearance-signature guard whitelist stacked a fragile matching problem on a fragile detector and could be defeated by anyone wearing a guard uniform.

**Decision.** A weapon signal elevates the priority of an existing action or zone alert by one level and annotates the evidence; it never raises an alert alone (FR-M03-11). Suppression uses the deterministic zone-and-shift rule only (FR-M03-10).

**Consequences.** The capability and its demo value are retained; the false-alert exposure and the uniform-spoofing hole are removed.

---

## BDR-008 — Priority-tiered routing, and the operator may dispatch

**Status:** Accepted · **Date:** 2026-08-06 · **Supersedes:** the uniform routing implied by SRS v2.1 FR-M06-03

**Problem.** Two defects, one root cause.

First, a **documented contradiction**. `SCOPE_v2.md` §4.5 promised *"high-confidence events go straight to command; medium-confidence events go to an operator for one-click verification."* No such path existed. FR-M06-03 routed every incident identically: operator verifies, then Security Command dispatches. A CRITICAL armed-robbery alert and a MEDIUM ambiguous-scuffle alert followed the same queue through the same two people. Priority was computed carefully by FR-M06-02 and then used only for the siren and the sort order.

Second, **two mandatory humans in series on the critical path**. The worked example in workflow C2 shows `VERIFIED` at +13 s and `DISPATCHED` at +21 s — with both people attentive. Worse, `SECURITY_COMMAND` is characterised in §2.3 as *"senior security manager, often off-site"*, yet was the **only** role permitted to dispatch. At 03:00 an operator could verify a real robbery in thirteen seconds and then wait on an off-site manager to wake up. FR-M06-04 escalated an unattended `PENDING_VERIFICATION`, but nothing escalated an undispatched `VERIFIED`: the design closed the operator-inattention hole and left the dispatcher-inattention hole open.

**Decision.**

1. **Priority determines routing** (FR-M06-02a). CRITICAL is created `VERIFIED`, auto-dispatched to the nearest on-duty guard, and announced to operator and command together — human review moves *after* dispatch. HIGH lands in both queues simultaneously and either role may act. MEDIUM keeps the operator-only flow. LOW is logged silently.
2. **Both OPERATOR and SECURITY_COMMAND may dispatch** (FR-M06-03a).
3. **Undispatched incidents escalate** after 90 s by auto-assigning the nearest on-duty guard (FR-M06-04a), with an explicit `UNASSIGNABLE` state when there is nobody to assign (FR-M06-04b).
4. **Auto-dispatch is reversible** by any operator or command user in one action (FR-M06-02b).

**Why this does not abandon human-in-the-loop.** The human-in-the-loop argument exists to suppress false alarms on *ambiguous* evidence. CRITICAL requires a high-confidence classification **plus** a corroborating weapon signal, or a panic press. Those are the cases where the evidence is least ambiguous and the cost of a minute's delay is highest. Human judgement is retained exactly where it adds information — MEDIUM — and removed where it only adds latency. The precedent already existed in this system: the panic button has always created an auto-verified CRITICAL incident. BDR-008 applies the same reasoning to detections that are equally unambiguous.

**Consequences.** Response time on the most severe class drops by the full human round-trip. Security Command becomes a coordination and oversight role rather than a serial gate — which is both more useful and more honest about someone who is often off-site. The cost is that a false CRITICAL now dispatches a guard before a human sees it; FR-M06-02b bounds that cost to one recall action, and CRITICAL's compound trigger makes it rare.

---

## BDR-009 — Guard dispatch is LAN-primary, not FCM-primary

**Status:** Accepted · **Date:** 2026-08-06 · **Supersedes:** SRS v2.1 FR-M06-12

**Problem.** This one would have failed the project's flagship demo.

The system's headline architectural claim is partition tolerance: *"core functions continue with the internet physically disconnected."* Workflow E2 asserts that during a partition *"guards on WiFi keep receiving pushes over the LAN."*

**No mechanism existed for that.** Workflow C3's dispatch sequence has exactly one delivery path — `API ->> FCM: push → guard's device` — and FCM is Google's cloud service. It requires internet. So on a partition: detection continues, dashboards continue, the operator verifies, command dispatches, and **the guard is never told.** The incident sits in `DISPATCHED` with a guard assigned who has no idea. E2's own fallback sentence gives the game away — *"the sound in the control room is what reaches the on-site guard"* — the contingency was shouting.

The actor least dependent on the internet, standing inside the perimeter, was the single actor whose notification path ran through a cloud service.

**Decision.** The mobile app maintains an **authenticated Socket.IO connection to the edge server over the local network** as the primary dispatch channel; FCM becomes the redundant secondary for devices off-site (FR-M06-09a). Dispatch requires a **transport-level acknowledgement within 10 seconds**; without one the dispatch is marked `UNDELIVERED`, surfaced on both dashboards, and escalated (FR-M06-09b).

**Consequences.** Partition tolerance becomes true end to end instead of true up to the last hop. The mobile app needs to discover the edge server on the LAN (mDNS or configured host) and hold a foreground connection — real work in M11, and the reason this is recorded as a decision rather than a patch. It also improves the connected path: LAN delivery is faster and more reliable than a round trip through Google.

---

# Appendix C — Revision History

| Version | Date | Change | Rationale |
|---|---|---|---|
| **2.0** | 2026-05-04 | Rewritten from SRS v1.0 and SRS_MODULES v1.0; FastAPI Combo locked (BDR-001) | Architecture drift correction and panel feedback |
| **2.1** | 2026-08-04 | **Tier-1 restructured** to a binary screener over motion-stacked input; class assignment moved to Tier-2; K/N made configurable (FR-M03-03..06, BDR-002) | Video-level labels cannot support frame-level training; single frames do not carry the required information |
| | | **Intrusion implemented as a zone-and-schedule rule** (FR-M03-08) with an operator zone editor (FR-M07-09) and zone records in M13 (FR-M13-04) (BDR-003) | Intrusion is a predicate, not a visual class |
| | | **Triage Agent moved to a dedicated consumer process on durable Redis Streams**; AOF persistence mandated (FR-M06-01, NFR-REL-7/8, BDR-004) | Pub/sub in-process would duplicate incidents across workers and lose events across restarts |
| | | **Frame buffer bounded with an explicit byte budget**; sub-stream ingestion added (FR-M02-02/03) | 60 s of full-rate decoded frames is ~1.24 GB per camera and would exhaust the edge server |
| | | **Socket.IO handshake authentication and role-gated rooms** (FR-M01-08); **CSRF protection** (FR-M01-09); per-IP rate limiting before lockout plus a console recovery path (FR-M01-04/05) | Real-time delivery bypassed the REST authorisation model; cookie auth without CSRF is exposed; hard lockout was a denial-of-service vector against the control room |
| | | **Idempotent transitions** via `client_action_id`; single transitions endpoint (FR-M06-05/06); mobile offline queue state made visible (FR-M11-09) | Offline replay over a lossy link duplicates or 409s without an idempotency key |
| | | **Unattended-alert escalation** added (FR-M06-04) | An eight-state machine with no timer cannot serve a system premised on humans missing things |
| | | **Assistant redesigned** as templated queries, narration and scheduled briefings with an offline fallback (M12, BDR-005) | Eliminates the SQL-escape risk class and makes the module daily-use; R9 drops to Low |
| | | **PTZ auto-tracking, licence-plate blurring, Bluetooth accessory, weapon auto-CRITICAL, appearance-based whitelist, area risk score, server-side PDF and config rollback removed** (BDR-006, BDR-007) | Cost and risk disproportionate to value; PTZ additionally blinds MOG2 on the affected camera |
| | | **Evaluation formalised**: event-level matching rule written (Ch. 9); three test sets; shadow mode (FR-M10-07); false-alarm rate (SC-9); scene-bias ablation (SC-10); three-source active-learning export (FR-M10-09) | "Event-level F1" was previously undefined and therefore unfalsifiable; dismissals alone bias the model away from recall |
| | | **Operational requirements added**: CI, structured logging with correlation IDs, nightly backup with tested restore, RTSP simulator, one-command deployment, non-technical status page, production doc gating (M13, NFR-OBS, NFR-MAI) | Converts maintainability claims from assertion to evidence |
| | | **UX corrections**: modal restricted to CRITICAL; concurrent-alert behaviour defined; symmetric verify/dismiss cost; dismissal undo; missed-detection reporting; keyboard operation; non-colour status encoding (M07, NFR-USA) | The prior design engineered the over-trust bias it identified as a risk, and left multi-alert behaviour undefined |
| | | **Latency table extended** to cover the weapon detector, Re-ID, decode and platform overhead, with core estimates and a total (§3.2.1); capacity revised to a measured 8–12 cameras | A budget omitting two of three concurrent model families is not a budget |
| | | **ERD extended** with zones, missed detections, guard outcomes, correlation and idempotency keys, shadow-mode metrics; **index plan added** (§7.4); data-ownership contract stated (§3.4) | Missing indexes would degrade analytics within a month; write ownership was ambiguous between §3.4 and the M03 boundary contract |
| | | **A4 replaced** with confirmed Kaggle GPU access; **A8/A9 added** (dataset verification, sub-stream availability) | Training constraint resolved; dataset access is verified rather than assumed |
| **2.2** | 2026-08-06 | **Priority-tiered routing implemented** (FR-M06-02a/02b); **dispatch authority extended to OPERATOR** (FR-M06-03a); **undispatched-incident escalation** and the `UNASSIGNABLE` state added (FR-M06-04a/04b) — **BDR-008** | SCOPE §4.5 promised a fast path for high-confidence events that the state machine never implemented; two mandatory humans in series, one of them often off-site, sat on the critical path with no timer on `VERIFIED` |
| | | **Guard dispatch made LAN-primary** over authenticated Socket.IO, FCM demoted to secondary; transport acknowledgement required (FR-M06-09a/09b) — **BDR-009** | FCM was the only dispatch path and requires internet, so during a partition the guard — the one actor inside the perimeter — was never told they had been dispatched. The headline partition-tolerance claim failed at its last hop |
| | | **Tier-2 failure path corrected** to publish `UNCLASSIFIED` (FR-M03-17) | The documented "fall back to Tier-1" was not implementable: Tier-1 is binary and cannot name a class, so the fallback could not write a valid incident row |
| | | **Cross-source duplicate suppression** added (FR-M03-18) | A fight inside an active zone fired both a `ZoneEvent` and a `DetectionEvent`, producing two incidents, two dispatches and polluted dismissal metrics for one real occurrence |
| | | **Camera loss promoted to a security event** with queryable coverage gaps (FR-M02-04a/04b, `COVERAGE_GAP`) | A camera going dark is a fault or tampering; a red tile nobody is watching at 03:00 is not a response, and the system could not answer "were we blind here?" |
| | | **Guaranteed 30 s pre-roll** added alongside the byte budget (FR-M02-02a) | The buffer had a memory ceiling but no duration floor, so a conforming implementation could yield a two-second pre-roll and useless evidence |
| | | **Dismissal reopenable for 24 h** (FR-M06-13); **stale backlog flagged** (FR-M06-14) | Dismissal was terminal after a 10 s undo, so a mis-click on a real crime was unrecoverable; a restarted consumer replayed a backlog that looked live |
| **2.3** | 2026-08-06 | **Evidence window re-anchored to `event_onset_time`** with a 20 s post-roll (FR-M03-05a, FR-M05-01/01a/01b/02) | Detection lags onset by 5–7 s, so a "30-second pre-incident clip" taken at creation time placed two of three keyframes *before the event began* — the operator's visual story was an empty scene, an empty scene, and a fight already under way |
| | | **Unblurred original retained** in a restricted prefix with shorter retention and a 410 on expiry (FR-M05-04a/04b, FR-M05-05) | D1 stored only the blurred copy while the unmask endpoint promised "the unblurred original". The audited-unmask privacy story — the thing to point at when a committee asks who can see what — could not have worked |
| | | **Re-ID trail subject selected explicitly** by the operator; index retention bounded (FR-M04-03, FR-M04-04a) | A triggering frame holds several people, so "the suspect's embedding" was undefined; picking the wrong one yields a confident, plausible, wrong trail |
| | | **Panic fan-out moved to LAN-primary** (FR-M11-07a) | BDR-009 fixed dispatch but left the panic all-hands on FCM, so a guard pressing panic during a partition reached the control room but no colleague on site |
| | | **M07 dispatch, recall and reopen surfaced** (FR-M07-16/17); M08 dispatch note corrected | BDR-008 gave the operator dispatch authority but no M07 requirement expressed it |
| **2.4** | 2026-08-06 | **Immediate session revocation** on deactivate / lock / delete / role change, reaching open Socket.IO connections; 5-minute socket re-authorisation; `SESSION_REVOKED` audit (FR-M01-13/14/15) | Disabling an account left ~15 minutes of valid API access and a real-time connection that could stay open for hours. A demoted user kept their old room membership until they happened to reconnect. "We revoked their access" was not a true statement |
| | | **Assistant generation moved local-first**, cloud made off-by-default and redacted; serving engine recorded (FR-M12-12/13/14, SW-6) | Generation ran on a cloud LLM whenever the link was up, so incident specifics — *"three robberies at the Block-C gate at 02:00"* — left the premises on every query. No video was involved, but the data-sovereignty claim in IDEA §4 does not survive a foreign model reading the incident log |
| | | **Active-learning export restricted to blurred copies** with bounded 180-day retention (FR-M10-09a/09b) | The nightly exporter was unspecified as to which copy it took. Pulling originals would have built an unexpiring unblurred archive that silently defeated their 30-day retention — the system's largest privacy exposure, created by a background job |
| | | **Evidence backup addressed**; status page restricted to authenticated users (FR-M13-08a, FR-M13-09) | `pg_dump` preserves incident records but not the MinIO objects they point at, so a restore produced a complete history in which every clip was a broken link; and an anonymous status page publishes camera counts and link state to anyone on the LAN |
| | | Ownership updated (M09 → Hashir, M12 → Ali); status snapshot refreshed; Supabase migration rescheduled explicitly | Platform bottleneck removed from the critical path; the prior migration date had passed |
| **2.5** | 2026-09-05 | **Requirement-id audit against `MODULES_v2.md`.** `FR-M12-09/10/11` were each defined twice; the newer three renumbered to **12/13/14**. **`FR-M13-12` meant "manual restart service" here and "CI pipeline" in MODULES** — a direct contradiction between two documents that both claimed authority; MODULES' numbering adopted (12 = CI, 13 = one-command bring-up, 14 = restart, 15 = UPS). **`FR-M07-16/17` added** — this document's own revision history claimed dispatch, recall and reopen had been surfaced, and they had not been. Version removed from the H1, which said v2.1 while the version line said 2.4 | Two documents defining different requirements under one id is the failure mode that produces code satisfying neither. SRS and MODULES now define an identical **183**-requirement set (functional requirements including letter-suffixed variants) with zero dangling references |
| **2.6** | 2026-10-22 | **Sign-in hardening**, decided with the project lead during the frontend restructure (F2): FR-M01-12's second factor raised from COULD to MUST for `ADMIN` and `SECURITY_COMMAND`, with recovery codes and a console reset; FR-M01-11's biometric re-login raised to MUST and given an app lock; new **FR-M01-16** (sessions end 12 hours after sign-in), **FR-M01-17** (desk roles signed out after 15 idle minutes, operators exempt) and **FR-M01-18** (password rules) | A review of sign-in security found an open page renewed itself indefinitely, a closed browser could resume for 7 days without a password, the two most powerful roles signed in with a password alone, and nothing set a password's length. The operator console is exempt from idle sign-out because a quiet console signed out stops delivering alerts; the 12-hour limit bounds it instead. Encryption on the LAN is already NFR-SEC-7, open as O-20(c) for the pilot |
| **2.7** | 2026-10-22 | **Account administration**, decided with the project lead as the accounts screen was built (F2): new **FR-M01-19** (a password an administrator set is replaced at the next sign-in, and the server refuses everything else until it is); **FR-M13-02** amended so accounts are deactivated, never deleted | An administrator who sets a password knows it, so it cannot stay the person's password; and a deleted account would leave the audit log naming nobody, which is the record FR-M01-03 exists to keep |
| **2.8** | 2026-10-22 | **Accounts, revised on the project lead's review** (F2): new **FR-M13-02a** (badge numbers assigned by the server as permanent, role-neutral staff IDs), **FR-M13-16** (the administrator's overview) and **FR-M01-05a** (a console password reset); **FR-M01-18** clarified to rule out composition rules | The lead asked for badge numbers to serve as IDs, for a home page that shows the administrator the whole estate, and whether passwords should need a digit, a capital and a symbol; the last was weighed against NIST SP 800-63B and declined with the lead's agreement, and the review found that a forgotten password on the only administrator account had no recovery |
| **2.9** | 2026-10-22 | **FR-M01-12 completed as built (F2):** another administrator may reset an authenticator from the accounts screen, beside the console reset; a code is accepted once (RFC 6238 §5.2); five wrong codes refuse further codes for ten minutes | Decided while the project lead was away and recorded for review: a lost phone is an everyday event that should not need shell access, and the other two close a replay and a guessing gap the requirement left open |
| **2.10** | 2026-10-18 | **FR-M13-16 revised on the project lead's review:** the administrator's overview page gives way to counts on the administration tabs (accounts locked or paused, cameras offline, a mark when the internet link is down) and their total on the header's Admin tab; a role nobody holds is stated on the accounts screen, which is where the administrator's screens now open | The overview repeated what the tabs could say themselves, and a count on the tab is seen without opening a page; the lead asked for it |
| **2.11** | 2026-11-27 | **The trained models, as reviewed before the merge of the model work:** FR-M06-02's thresholds move to the classifier's own scale (HIGH from 0.85, MEDIUM from 0.65) with the sustained and raise rules; FR-M03-17 separates a Tier-2 that could not classify (MEDIUM, shown) from one that looked and was unsure (LOW) or said Normal (not written), and its budget is configurable; FR-M07-03 gives HIGH a repeated chime and the camera full size, the siren staying CRITICAL's; FR-M05-04b and FR-M05-08 add the case folder (a year for a verified incident's blurred evidence) and the audited legal hold, originals keeping their 30 days | Decided with the project lead on the review of the model work (`IMPLEMENTATION_PLAN.md` 3.91, D62, D65, D66, D67, D72); the thresholds still to be confirmed on SC-1 |
| **2.12** | 2026-11-27 | **The outside world, for the final demo:** SW-5 names how notifications travel as built: push through Expo's push service to FCM, email over plain SMTP to any provider (SendGrid was never integrated), both live; SMS and WhatsApp remain adapters (D74 records FR-M06-09's "SMS ships live" as open). Remote access through a Cloudflare Tunnel, email invitations and password resets are recorded in `MODULES_v2.md` v2.21 and `deploy/README.md` | Decided with the project lead for the final demo (`IMPLEMENTATION_PLAN.md` 3.92): a free SMTP provider any team member can set up, and push that needs no Firebase key on the server |

---

*End of SRS_v2.md — version 2.12, 2026-11-27. Backend decision (BDR-001) locked: FastAPI Combo. Subsequent decisions BDR-002 … BDR-009 recorded in Appendix B.*
