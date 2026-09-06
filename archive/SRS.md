# Nigraan — Software Requirements Specification (SRS)

> ## ⛔ SUPERSEDED — DO NOT USE AS A SOURCE OF TRUTH
>
> This is the original SRS (unversioned), kept only as a historical record.
> **The current document is `docs/SRS_v2.md` — always read the version in the repository.**
>
> Rewritten for the FastAPI stack (BDR-001) and corrected by decisions BDR-002 … BDR-009. **It also states the programme years as 2022–2027; every current document says 2023–2027.**
>
> Nothing in `archive/` is maintained. Where it disagrees with `docs/`,
> `docs/` is correct and this file is simply out of date. See the root
> `README.md` for the current document chain.

**Project:** Nigraan — AI-Assisted Surveillance System for Crime Detection and Decision Support
**Institution:** COMSATS University Islamabad, Pakistan
**Programme:** Bachelor of Science in Data Science (2022–2027)

## Team

| Name | Registration No. |
|---|---|
| Ali Ahmad | CIIT/SP23-BDS-006/ISB |
| Muhammad Hashir | CIIT/SP23-BDS-034/ISB |
| Sarwat Irum Irfani | CIIT/SP23-BDS-046/ISB |

**Supervisor:** Ms. Nusrat Shaheen

---

# Chapter 1 — Introduction and Problem Definition

This chapter provides an overview of the Nigraan project, covering the motivation behind its development, the vision it strives to achieve, the specific problem it addresses, and the solution it proposes. It also outlines the system's scope, objectives, modules, a comparative analysis of existing related systems, the tools and technologies employed, and the academic relevance of the project.

## 1.1 Overview of the Project

Nigraan is an AI-assisted surveillance system designed to transform passive CCTV monitoring into an active, intelligent security mechanism. Cities rely heavily on CCTV infrastructure, yet the volume of footage far exceeds what human operators can meaningfully review. Operators on extended shifts experience attention fatigue, leading to missed incidents and delayed responses, particularly under poor lighting conditions.

The system ingests live RTSP video streams and processes them through a multi-stage AI pipeline capable of detecting **five crime categories** in real time: **Fighting, Robbery, Assault, Shooting, and Intrusion**. High-confidence detections are escalated immediately, while medium-confidence alerts are routed to a human operator for verification — significantly reducing false alarms without compromising response speed.

The platform serves three user groups:
- **Surveillance Operators** via a web dashboard.
- **Police Dispatch Officers** via a dedicated Command Dashboard with interactive mapping and PDF report generation.
- **Field Officers** via a React Native mobile application supporting offline operation.

An **AI chatbot** allows station commanders to query incident history in natural language.

## 1.2 Vision Statement

For urban law enforcement agencies, surveillance control room operators, and police dispatch units who are overwhelmed by the continuous manual monitoring of large CCTV networks and are unable to respond proactively to crimes due to human fatigue, poor night-time visibility, and fragmented communication channels between operators and field units, **The Nigraan platform Is** an AI-assisted, real-time crime detection and decision support system, **That** automatically detects criminal activity from live CCTV feeds using deep learning models, prioritises alerts through an intelligent triage mechanism, delivers verified incidents to law enforcement dashboards within seconds, tracks suspect movements across cameras using person re-identification, and provides data-driven analytical insights including crime heatmaps, temporal trends, and area-wise risk scores to support strategic patrol planning. **Unlike** conventional CCTV monitoring systems that rely entirely on human vigilance, and existing commercial video analytics platforms such as BriefCam and Milestone XProtect that function primarily as post-incident investigation tools without seamless police integration, real-time low-light enhancement, or natural language crime intelligence querying, **Our product (Nigraan)** bridges the gap between passive surveillance and active crime prevention by combining computer vision, controlled human oversight, mobile field coordination, and AI-powered analytics in a single, deployable platform — without requiring expensive dedicated hardware.

## 1.3 Problem Statement

Urban CCTV networks generate more footage than human operators can meaningfully monitor. Sustained attention deteriorates sharply within twenty minutes, meaning most footage serves only as a post-incident archive rather than a preventive tool. Night-time conditions worsen this further: poor lighting degrades both camera quality and AI detection accuracy, while basic motion detectors produce excessive false alarms that erode operator trust.

Even when incidents are identified, alerting police is slow and manual — relayed by phone or radio with no attached evidence and no direct dispatch link. Commercial solutions like Milestone XProtect and BriefCam address pieces of this but remain either passive recording tools or expensive post-event platforms. None offer integrated mobile field coordination, low-light enhancement tuned for action recognition, or natural language querying. **Nigraan exists to fill that gap.**

## 1.4 Problem Solution

Nigraan connects the camera network to law enforcement through a sequence of automated and human-assisted stages:

- **Three-stage gatekeeper pipeline** — MOG2 motion detection, YOLOv8n person presence confirmation, and optical flow chaos scoring — filters out the vast majority of frames before the heavy temporal action recognition model is invoked, making real-time multi-camera processing viable on standard CPU hardware **without a GPU**.
- **Low-light frames** are automatically detected and enhanced using gamma correction and CLAHE, improving F1-scores on dark footage by **over 40%**.
- **Confidence-based triage** routes detections:
  - ≥ 90% → **escalated immediately**
  - 60–89% → **operator review queue**
  - < 60% → **silently logged**
- Verified alerts simultaneously reach the **Police Command Dashboard** via WebSocket, **SMS, email**, and **mobile push notification**.
- The **mobile app** queues status updates offline and syncs on reconnection.
- An **AI chatbot** with read-only SQL enforcement allows plain-English incident queries.

## 1.5 Objectives of the Proposed System

| ID | Objective |
|---|---|
| **BO-1** | Develop a deep learning–based crime detection model achieving a minimum **F1-score of 0.70** across five crime classes (Fighting, Robbery, Assault, Shooting, Intrusion) on a held-out test split of UCF-Crime. |
| **BO-2** | Implement a low-light image enhancement module that improves model detection accuracy on dark frames by **≥ 40%** relative to the unenhanced baseline, using gamma correction and CLAHE. |
| **BO-3** | Design and implement a **three-stage AI-assisted auto-triage** mechanism categorising detected incidents into High, Medium, and Low confidence queues. |
| **BO-4** | Develop a real-time alerting system delivering verified or high-priority incidents to the Police Command Dashboard, SMS, email, and field officer mobile app **within 10 seconds** of operator verification. |
| **BO-5** | Ensure real-time processing efficiency on standard CPU hardware via frame skipping, resolution downscaling, and ONNX Runtime model serving — sustaining end-to-end detection latency **< 3 seconds for up to 16 concurrent RTSP streams**. |
| **BO-6** | Build a **React Native mobile application** for field officers supporting push notifications, real-time status updates, video evidence viewing, and **offline status queuing** with automatic synchronisation. |
| **BO-7** | Implement an **AI chatbot** using LangChain and the Gemini API allowing authenticated users to query the incident database in natural language with SQL injection prevention, query whitelisting, and rate limiting. |
| **BO-8** | Provide analytical dashboards visualising **crime heatmaps, temporal trends, area-wise risk scores, and model performance metrics** to support data-driven patrol planning. |

## 1.6 Scope

Nigraan covers a complete crime detection and response pipeline:

- Ingests live **RTSP** streams from existing cameras.
- Classifies five crime types — **Fighting, Robbery, Assault, Shooting, Intrusion** — using a model trained on the **UCF-Crime** dataset augmented with **ExDark** low-light data.
- Maintains real-time performance on standard hardware via **frame skipping**, **resolution downscaling to 640×360**, and **ONNX Runtime** serving.

The system spans **three frontends**:
- **React.js Operator Dashboard** for alert management and evidence review.
- **Police Command Dashboard** with incident mapping, officer dispatch tracking, analytics, and PDF report generation.
- **React Native mobile app** for field officers with offline resilience.

**Backend:** FastAPI, Celery, PostgreSQL, Redis, S3-compatible storage. **Alerts** delivered via WebSocket, SMS, email, and FCM. **Containerised** with Docker.

**Important:** The platform is a **functional prototype**. Crime classifications are advisory and subject to operator verification. **Biometric identification is explicitly out of scope** — the Re-ID module assigns appearance-based tracking identifiers only.

### 1.6.1 Limitations / Constraints

| ID | Limitation |
|---|---|
| **LI-1** | Detection accuracy may be significantly reduced when criminal actions are substantially occluded by parked vehicles, structural pillars, dense crowds, or walls. |
| **LI-2** | Low-light enhancement notwithstanding, performance is severely degraded in absolute zero-light conditions where cameras lack infrared capability. |
| **LI-3** | Footage from very low-resolution or outdated analogue cameras (below ~480p) may not provide sufficient spatial detail for accurate classification. |
| **LI-4** | High latency, packet loss, or bandwidth saturation may introduce minor delays; frame skipping and processing optimisations minimise but cannot eliminate them. |
| **LI-5** | The AI chatbot is restricted to **read-only SELECT** queries over the incident database — no operational control, no data modification, no PII access. |
| **LI-6** | Mobile app GPS-based officer location tracking depends on permissions and operates at **30-second update intervals** — not real-time-precise. |

## 1.7 Modules

Nigraan is structured across **fifteen modules** in three functional categories: Core Infrastructure, AI Engine and Automation, and Frontend and Analytics.

### 1.7.1 Module 1 — User Authentication
- **FE-1:** Secure login for Surveillance Operators, Police Officers, Field Officers, Administrators using email + password.
- **FE-2:** **Role-based access control** routing users to their respective interface.
- **FE-3:** **JWT** token management with **HTTP-only cookie** storage and **8-hour** automatic expiry.
- **FE-4:** Account lockout after **5 consecutive failed attempts**, with **15-minute** lockout and admin override.
- **FE-5:** Comprehensive audit logging of all authentication events.

### 1.7.2 Module 2 — Video Ingestion and Stream Management
- **FE-1:** Concurrent RTSP-based CCTV stream connections via **OpenCV VideoCapture** with **FFmpeg fallback**.
- **FE-2:** Persistent camera metadata in PostgreSQL: Camera ID, GPS coordinates, zone/sector name, installation date.
- **FE-3:** Stream health monitoring via asyncio task pinging each camera **every 30 seconds**, with WebSocket notification to the Operator Dashboard on disconnection.
- **FE-4:** **60-second circular frame buffer** in memory per camera for pre-incident clip extraction.

### 1.7.3 Module 3 — Preprocessing and Low-Light Enhancement
- **FE-1:** Automatic low-brightness detection via **mean luminance of the Y-channel in YCrCb** colour space; configurable threshold.
- **FE-2:** **Gamma correction** via lookup table, gamma 1.5–2.0, lifting dark regions non-linearly while preserving bright areas.
- **FE-3:** **CLAHE** on luminance channel, **clipLimit 2.0**, **tileGridSize 8×8**, for localised contrast without over-amplifying noise.
- **FE-4:** Enhanced frame forwarded with `is_enhanced` metadata flag for downstream evaluation.

### 1.7.4 Module 4 — AI-Based Crime Detection Engine
- **FE-1:** **Three-stage gatekeeper architecture** — MOG2 motion detection, YOLOv8n person presence confirmation, optical flow chaos scoring — filtering > 90% of frames before the heavy model.
- **FE-2:** **Temporal action recognition** via **C3D or SlowFast** exported to **ONNX**; accepts 16-frame buffer; outputs softmax probabilities over **6 classes**.
- **FE-3:** Candidate alert when top class is not Normal and confidence > 40%.
- **FE-4:** Training data: **UCF-Crime** + synthetically darkened clips + **ExDark** imagery.

### 1.7.5 Module 5 — Real-Time Processing Optimisation
- **FE-1:** Configurable **frame skipping** (default N=3).
- **FE-2:** **Resolution downscaling to 640×360** using INTER_AREA — ~9× compute reduction.
- **FE-3:** **ONNX Runtime** deployment delivering 2–3× CPU speedup vs. raw PyTorch.

### 1.7.6 Module 6 — AI-Assisted Auto-Triage Agent
- **FE-1:** Three-tier classification — **High (≥ 90%)**, **Medium (60–89%)**, **Low (< 60%)**.
- **FE-2:** **Temporal consistency check** via **Redis sliding window of 15 seconds** per camera to suppress duplicate alerts.
- **FE-3:** Operator confirmation required for **High** alerts before forwarding to Police Dashboard.
- **FE-4:** **Dismissal reason capture** (e.g., playful behaviour, camera artefact) for retraining and false-positive analysis.

### 1.7.7 Module 7 — Operator Surveillance Dashboard
- **FE-1:** Configurable camera grid (**2×2, 3×3, 4×4, fullscreen**) with live MJPEG/HLS and tile status indicators.
- **FE-2:** Real-time **Alert Queue Panel** updated via Socket.IO WebSocket — priority badges, crime type, confidence, camera name, elapsed time.
- **FE-3:** Evidence panel — 30-second pre-incident clip, keyframe strip with bounding boxes, full metadata, action buttons.
- **FE-4:** **Person Re-ID trail view** showing chronological suspect sightings with blind-spot gap annotations.

### 1.7.8 Module 8 — Evidence Capture and Storage
- **FE-1:** Asynchronous **Celery** task extracting **30-second pre-incident clip** from rolling buffer when High/Medium alert generated.
- **FE-2:** Trigger-frame snapshot saved with bounding-box overlay.
- **FE-3:** Evidence files stored in **MinIO (dev)** / **AWS S3 (prod)**; paths recorded in PostgreSQL incident record.
- **FE-4:** Evidence served exclusively via **pre-signed URLs with 1-hour expiry**.

### 1.7.9 Module 9 — Incident Reporting and Database Management
- **FE-1:** PostgreSQL schema storing incident metadata: ID, crime type, confidence, camera ID + GPS, timestamp, operator ID, lifecycle status.
- **FE-2:** Incident **state machine**: Pending → Verified / False Positive → Dispatched → En Route → On Scene → Resolved; transitions logged in `incident_events`.
- **FE-3:** **Celery Beat** daily batch — recalculates area risk scores, refreshes materialised views, emails PDF summary reports to station commanders.

### 1.7.10 Module 10 — Police Dispatch Dashboard
- **FE-1:** Interactive **Leaflet.js** map with colour-coded incident pins, camera icons, suspect trail polylines (Re-ID), field officer location badges (every 30s).
- **FE-2:** Active Incidents panel — Critical / High / Medium cards supporting full lifecycle.
- **FE-3:** Officer Dispatch Tracking panel — on-duty officers with status colour coding, current assignment, direct dispatch via FCM push.
- **FE-4:** **PDF Incident Report** generated server-side via **ReportLab / WeasyPrint** within **5 seconds** — incident summary, keyframes, suspect trail timeline, response log; suitable for records and court.
- **FE-5:** Tabbed Incident Detail — Evidence / Suspect Trail / Response Log with phase duration analytics.

### 1.7.11 Module 11 — Crime Trends Visualisation and Reporting
- **FE-1:** Crime heatmap on interactive map using verified historical GPS — colour-coded density gradient.
- **FE-2:** Temporal trend charts — by hour-of-day, day-of-week, month — with peak activity insight cards.
- **FE-3:** Crime type breakdown — donut + bar charts with case counts, percentages, zone drill-down.
- **FE-4:** Area risk score map — zone polygons colour-coded by risk; detail card with score components and weekly trend.

### 1.7.12 Module 12 — Model Evaluation and Risk Estimation
- **FE-1:** Per-class metrics (Precision / Recall / F1) for all six crime classes with **Pass/Fail badges against the 0.70 F1 target**.
- **FE-2:** **Plotly confusion matrix heatmap** with hover frequency counts.
- **FE-3:** Gatekeeper efficiency funnel — % filtered per stage; target **< 10% reaching heavy model**.
- **FE-4:** Experimental area-wise risk score — daily — formula: **Incident Count (40%) + Crime Severity (35%) + Recency (25%)**.

### 1.7.13 Module 13 — AI Chatbot for Crime Intelligence
- **FE-1:** **LangChain SQL agent** powered by **Gemini API** accepting NL queries from Police Officers, Dispatch Officers, Station Commanders.
- **FE-2:** Multi-layer SQL safety: non-SELECT blocking at FastAPI, table whitelisting, injection pattern scanning, **read-only DB user with GRANT SELECT only**.
- **FE-3:** Conversational UI with scrollable history, example query chips, numeric formatting.
- **FE-4:** **30 queries / hour / user** rate limit; all queries + responses logged to audit table.

### 1.7.14 Module 14 — Mobile Application for Field Officers
- **FE-1:** **Firebase Cloud Messaging** push delivery within 10 seconds of dispatch with deep linking to incident detail.
- **FE-2:** **Biometric authentication** (fingerprint / Face ID) on subsequent logins after initial password login.
- **FE-3:** Incident detail screen — embedded map, AI-generated suspect description, prominent **EN ROUTE / ON SCENE / RESOLVED** status buttons designed for field use.
- **FE-4:** **Offline resilience** via React Native **AsyncStorage** queue; auto-sync on reconnect.
- **FE-5:** Incident history list with status filter tabs, search, pull-to-refresh.

### 1.7.15 Module 15 — System Testing and Quality Assurance
- **FE-1:** **PyTest** unit tests covering API endpoints, preprocessing, triage rules, chatbot handling, evidence capture — minimum **80% coverage**.
- **FE-2:** Model evaluation on held-out UCF-Crime test split — Precision / Recall / F1 / Confusion Matrix per class; separate evaluation on dark vs CLAHE-enhanced frames.
- **FE-3:** Integration testing via RTSP stream simulator — end-to-end with alert delivery latency SLA verification.
- **FE-4:** **Locust** load + stress testing — 4–6 concurrent RTSP streams + 50 concurrent API users; CPU / RAM / latency degradation measured.
- **FE-5:** UAT structured test cases covering all dashboard functions per role with explicit pass/fail criteria.

## 1.8 Related System Analysis / Literature Review

### 1.8.1 Literature Review

- **Sultani et al. (2018)** — UCF-Crime — established that DL can detect anomalies in surveillance footage but limited to pre-recorded video, no live processing, no low-light handling, no human verification.
- **C3D (Tran et al., 2015)** and **SlowFast (Feichtenhofer et al., 2019)** — temporal action recognition models effective at classifying criminal actions but too computationally heavy for naive multi-camera deployment without Nigraan's gatekeeper filtering.
- **Retinex decomposition (Wei et al., 2018)** and **Zero-DCE (Guo et al., 2020)** — strong low-light visual results but too costly for real-time integration; classical CLAHE + gamma correction chosen as a more practical pipeline with comparable classification accuracy gains.
- **OSNet (Zhou et al., 2019)** — appearance-based person re-identification, enabling cross-camera tracking without facial recognition (avoiding biometric legal concerns).
- **Ratcliffe (2016)** — crime hotspot research underpinning Nigraan's area risk scoring (incident frequency + severity + recency).

### 1.8.2 Related System Analysis

#### Table 1.1 — Related System Analysis with Proposed Project Solution

| Application | Weakness | Nigraan's Solution |
|---|---|---|
| **Milestone XProtect** | Recording / playback only; entirely human-dependent. No real-time AI, no low-light enhancement, no police dispatch integration. | AI-assisted detection, automated triage, direct police dashboard integration — eliminates uninterrupted-attention dependency. |
| **BriefCam** | Powerful post-event analytics for investigation; expensive licensing — inaccessible for most government deployments in developing countries. | Real-time alert generation with operator verification + immediate police notification; significantly lower cost via open-source frameworks and commodity hardware. |
| **Standard Motion Detection** | Triggers on any motion (animals, wind, shadows) — unacceptable false-alarm rates → operators disable / ignore alerts. | Behaviour-based temporal action recognition distinguishes crime gestures from environmental motion — substantially lower FP rate. |
| **Conventional CCTV Monitoring** | Sustained human attention across feeds; missed incidents during long shifts; degraded night-time performance. | Three-stage gatekeeper + low-light enhancement maintain detection across all lighting; operators focus on verification, not continuous watching. |
| **Existing AI Surveillance Research Systems** | Academic prototypes (e.g., UCF-Crime baseline) work on pre-recorded video; no real-time stream, no operator UI, no LE integration. | Production-ready deployment — live RTSP ingestion, multi-channel alert delivery, complete operator + police dashboards, mobile field app. |

## 1.9 Tools and Technologies

### Table 1.2 — Tools and Technologies

| Category | Tool / Tech | Purpose | Rationale |
|---|---|---|---|
| **AI / ML** | **PyTorch** | DL model training | De-facto research standard for temporal video models; dynamic graph simplifies 3D-CNN debugging; direct ONNX export. |
| AI / ML | **YOLOv8n** | Gatekeeper person detection | > 100 FPS on CPU; proven accuracy for surveillance person detection. |
| AI / ML | **OSNet Re-ID** | Multi-camera tracking | Lightweight appearance-based ID without biometrics; ONNX Runtime compatible. |
| AI / ML | **ONNX Runtime** | Production model serving | 2–3× CPU speedup over raw PyTorch; decouples deployment from training framework. |
| AI / ML | **OpenCV** | Video / enhancement | Mature lib for RTSP, frame manipulation, CLAHE, gamma, MOG2. |
| **Backend** | **FastAPI (Python)** | REST + WebSocket server | Async-first; auto OpenAPI docs; same language as AI pipeline. |
| Backend | **Celery + Redis** | Async task queue | Decouples evidence capture and notification from main request cycle; Redis = fast in-memory broker + temporal-consistency window. |
| Backend | **PostgreSQL 15** | Primary RDBMS | ACID storage, audit logs, materialised views; efficient time-series queries. |
| **Frontend** | **React.js 18** | Operator + Police dashboards | Component-based real-time UI; rich ecosystem (maps, charts, WebSockets). |
| Frontend | **React Native** | Field officer mobile app | Single codebase for Android 10+ / iOS 14+; native FCM + biometric APIs. |
| Frontend | **Leaflet.js** | Interactive map | Lightweight OSS; heatmap plugin; no API key cost. |
| Frontend | **Socket.IO** | Real-time updates | Reliable WebSocket with auto-reconnect; sub-second alert delivery. |
| **Notifications** | **Firebase FCM** | Mobile push | Cross-platform delivery + deep linking; native React Native integration. |
| Notifications | **Twilio SMS / SendGrid** | SMS + email | Reliable multi-channel delivery; redundant pathways. |
| **Deployment** | **Docker + Compose** | Containerisation | Reproducible cross-environment deployment; all services in single docker-compose. |
| Deployment | **AWS EC2 / S3** | Cloud hosting + evidence storage | EC2 t3.xlarge (4 vCPU, 16 GB RAM) sufficient for AI pipeline; S3 = durable scalable object storage. |
| **Chatbot** | **LangChain + Gemini API** | NL crime queries | LangChain SQL agent abstracts query generation; Gemini = strong instruction-following for SQL generation. |
| **Testing** | **PyTest + Locust** | Unit + load testing | PyTest + pytest-cov for coverage; Locust for Python-scripted RTSP / API load. |
| **Design** | **Figma** | UI/UX mockups | Collaborative web-based design; mockups drive functional requirement derivation. |
| Design | **Draw.io** | System diagrams | Free + version-controllable; for architecture, use case, DFD. |

## 1.10 Project Contribution

Nigraan introduces several distinct technical and conceptual contributions:

- **Three-Stage Gatekeeper Architecture** — MOG2 + YOLOv8n + optical flow chaos scoring reduces heavy-model invocations to **< 10%** of frames on CPU. Makes real-time multi-camera AI surveillance economically viable **without GPU infrastructure** — a major adoption barrier in developing-country LE contexts.
- **Integrated Low-Light Enhancement Pipeline** — auto low-brightness detection + gamma correction + CLAHE optimised specifically for temporal action recognition input. **> 40% F1 improvement on dark frames**, extending operational window to night-time.
- **Controlled Automation with Human-in-the-Loop Verification** — three-tier confidence triage retains operator judgement for borderline cases while ensuring clear events reach police without delay. Practical middle ground respecting LE workflows.
- **End-to-End Operational Integration** — first system in the team's academic context delivering full pipeline (RTSP → mobile field officer notification) in a single integrated deployment. AI pipeline + Police Command Dashboard + officer dispatch + mobile app + automated PDF reports.
- **Natural Language Crime Intelligence Querying** — LangChain SQL agent with multi-layer safety enforcement — novel for surveillance domain, enabling non-technical commanders to query incident data while maintaining strict read-only controls.
- **Offline-Resilient Mobile Field Coordination** — AsyncStorage queuing + auto-sync addresses real operational challenge in areas with intermittent mobile coverage.

**Contribution Impact:** By combining AI-driven detection, controlled human oversight, multi-channel alert delivery, mobile field coordination, NL intelligence querying, and comprehensive analytics in a single containerised deployment, Nigraan transforms a passive CCTV installation into an **active decision support system**.

## 1.11 Relevance to Course Modules

- **Machine Learning and Deep Learning** — CNNs (C3D, SlowFast, YOLOv8n) trained on UCF-Crime; weakly supervised training; data augmentation for low-light; temporal sequence modelling with 3D conv; evaluation with Precision / Recall / F1 / Confusion Matrix.
- **Computer Vision** — preprocessing, low-light enhancement (CLAHE + gamma), background subtraction (MOG2), optical flow, bounding-box detection + overlay (YOLOv8n), person re-identification (OSNet).
- **Software Engineering** — structured SDLC (mockup-based requirements, system design with use-case + architectural diagrams, iterative dev, unit + integration + load + UAT), modular architecture, Docker deployment.
- **Database Systems** — PostgreSQL with normalised schema, materialised views for analytics, incident state machine; Redis for fast key-value caching + task brokering.
- **Data Analytics and Visualisation** — heatmap, temporal trend charts, crime type breakdown, area risk score calculation, model evaluation dashboard.
- **Web Technologies and API Development** — FastAPI backend, React.js dashboards, REST + OpenAPI docs, WebSocket real-time, JWT auth + RBAC.
- **Mobile Application Development** — React Native (Android + iOS), FCM, device biometrics, embedded maps, AsyncStorage offline persistence.
- **Cybersecurity** — JWT in HTTP-only cookies, bcrypt password hashing, pre-signed URL evidence, SQL injection prevention, RBAC, audit logging, **TLS 1.3** inter-service.

---

# Chapter 2 — Requirement Analysis

This chapter provides a detailed analysis of the functional and non-functional requirements of the Nigraan system, outlining user needs, system objectives, and technical constraints identified during problem understanding and scope definition. The analysis ensures every component aligns with the goal of transforming passive CCTV monitoring into an active, intelligent, data-driven security mechanism.

## 2.1 User Classes and Characteristics

### Table 2.1 — User Classes

| User Class | Description |
|---|---|
| **Surveillance Operator** | Trained security personnel using the Operator Dashboard to monitor live feeds. Reviews AI-generated High and Medium alerts, watches pre-incident video evidence, and makes final human verification decision (VERIFY / DISMISS). Verified incidents forward to Police Dashboard. Also views per-camera status, manages alert queue, adds incident notes. **Low technical expertise, continuous interaction during shift.** |
| **Police / Dispatch Officer** | Uses Police Command Dashboard to receive verified alerts in real time. Views incidents on interactive map with suspect trails, watches video evidence, dispatches field units, tracks response (Acknowledged → Dispatched → En Route → On Scene → Resolved). Generates PDF incident reports. Queries crime data via AI chatbot. **Low-to-moderate technical knowledge.** |
| **Field Officer (Mobile App)** | LE personnel deployed in field; receives push notifications via mobile app on incident dispatch. Views incident details, video evidence, suspect location on smartphone. Updates status (EN ROUTE, ON SCENE, RESOLVED). App operates with offline resilience. **Minimal technical expertise.** |
| **System Administrator** | Manages technical configuration — camera registrations, user accounts + roles, AI thresholds + gatekeeper params, system health + stream monitoring, audit logs. **High technical knowledge required** (DB access, server management, monitoring). |
| **Crime Analyst / Station Commander** | Reviews crime heatmaps, temporal trends, area-wise risk scores, model performance metrics. Accesses automated PDF reports. Uses AI chatbot for plain-English historical queries. **Moderate technical knowledge.** |

### 2.1.1 Use Case Diagrams

- **Figure 1** — Use Case Diagram: Surveillance Operator
- **Figure 2** — Use Case Diagram: Police Dispatch Officer
- **Figure 3** — Use Case Diagram: Field Officer
- **Figure 4** — Use Case Diagram: System Administrator

### 2.1.2 Requirement Identification Technique

The **Mockup-Based Requirement Analysis** technique was used to identify and document functional requirements. This user-centred design approach allows early visualisation of system features through interface prototypes. Each mockup represents a real user interaction from which functional requirements are derived.

**Steps Followed:**
- Key features identified and divided into specific mockup screens (e.g., M1 Login, M2 Operator Dashboard).
- Each screen designed in **Figma**.
- Every interactive element (buttons, forms, panels, maps) analysed to derive expected system behaviour.
- Each derived behaviour documented as a Functional Requirement (FR-ID).
- Business rules added where applicable for validation, access, or system constraints.

**Backend Process Requirements:** While mockups represent frontend behaviour, the system also includes backend processes (AI pipeline, triage logic, evidence capture). To represent these non-UI interactions, an **Event–Response Table** (Table 2.2 below) is used.

### Table 2.2 — Event–Response Table

| Event | System State | Response |
|---|---|---|
| **RTSP stream connects** from a camera | Video Ingestion module active | OpenCV opens persistent connection to stream URL; tags each frame with `camera_id` + timestamp; pushes frames into 60-second rolling deque buffer. |
| **Frame arrives** in processing pipeline | Gatekeeper system running | Bouncer 1: motion ratio (MOG2). If 2–60% → Bouncer 2: YOLOv8n person presence. If person → Bouncer 3: optical flow chaos. If above threshold → frame added to 16-frame buffer. |
| **16-frame buffer filled** | Heavy model (C3D / SlowFast) loaded | Tensor (1, 3, 16, 224, 224) constructed + normalised → ONNX Runtime model. Output: softmax over 6 crime classes. If top-class confidence > 40% and not Normal → candidate alert. |
| **Candidate alert created** | Triage Agent active | Confidence evaluated: HIGH (≥ 90%) → immediate operator notification with red badge; MEDIUM (60–89%) → operator review queue; LOW (< 60%) → silently logged. Temporal consistency check in Redis (15-second window). |
| **HIGH or MEDIUM alert created** | Evidence capture worker active | Celery extracts last 30 seconds from rolling buffer → pre-incident clip. Trigger-frame snapshot saved. Both uploaded to MinIO/S3. Paths written back to incident record. |
| **Operator clicks VERIFY** | Operator dashboard active, incident PENDING | Status → VERIFIED in PostgreSQL. WebSocket push to Police Dashboard. Celery parallel tasks: SMS (Twilio), Email (SendGrid), Push (FCM). All outcomes logged. |
| **Operator clicks DISMISS** | Incident PENDING | Status → FALSE_POSITIVE. Operator ID + timestamp logged. Dismissal recorded for retraining feedback. |
| **Police officer updates incident status** | Incident active on Police Dashboard | FastAPI PATCH receives new status. PostgreSQL `incident_events` records `event_type`, timestamp, `actor_id`. WebSocket broadcasts to all dashboard sessions. Response time metrics updated. |
| **Field officer sends status from mobile (offline)** | Mobile app no network | Status update stored in React Native AsyncStorage queue. On reconnect, queued updates sent to FastAPI in order. Police Dashboard reflects updates after sync. |
| **Crime analytics daily batch** | Celery Beat active | Area-wise risk scores recalculated using rolling 30-day data. Materialised views refreshed. Automated PDF report generated (ReportLab) + emailed via SendGrid. |
| **User submits NL query to chatbot** | LangChain agent active, user authenticated | Query → LangChain SQL agent + Gemini API. Generated SQL validated (SELECT-only, whitelist, injection scan). If safe → executed on read-only PostgreSQL connection. Results formatted as plain English. Query + response logged to audit. |

---

## 2.2 Functional Requirements

The following sections outline functional requirements derived from each mockup. Each mockup corresponds to a key screen / workflow. Requirements are structured with FR-IDs and associated Business Rules.

### 2.2.1 Mockup M1 — Login Screen

| Feature | FR | Business Rule |
|---|---|---|
| Email Input Field | **FR-1.1:** System shall provide an email input field for users to enter their registered email. | Required. Standard email format (user@domain.com). Placeholder: *Enter your email*. |
| Password Input Field | **FR-1.2:** System shall provide a password input field with show/hide eye icon toggle. | Required. Hidden by default. Eye icon toggles. Placeholder: *Enter your password*. |
| Login Button | **FR-1.3:** System shall provide a Login button that authenticates and redirects to role-specific dashboard. | Disabled until both fields non-empty. JWT in HTTP-only cookie. Redirects: Operator → Operator Dashboard; Police → Police Dashboard; Admin → Admin Panel; Field Officer → Mobile Home. |
| Forgot Password Link | **FR-1.4:** System shall provide a Forgot Password link navigating to password recovery. | Below Login button. Navigates to M2. No data lost. |
| Account Lockout Notice | **FR-1.5:** System shall display lockout message after 5 consecutive failed attempts. | *"Your account has been temporarily locked. Please try again in 15 minutes."* Admin can unlock manually. |
| Error Messages | **FR-1.6:** System shall display inline error messages for all login failure scenarios. | Invalid creds: *Incorrect email or password*. Locked: *Account temporarily locked*. Network: *Unable to connect. Check your connection*. |

### 2.2.2 Mockup M2 — Forgot Password Screen

| Feature | FR | Business Rule |
|---|---|---|
| Back Navigation | **FR-2.1:** System shall provide back arrow returning user to Login screen. | Top-left corner. Returns to M1. No data saved. |
| Email Input Field | **FR-2.2:** System shall provide an email input field for the registered email. | Required. Must be valid registered email. Placeholder: *Enter your registered email*. |
| Send Reset Link Button | **FR-2.3:** System shall provide a Send Reset Link button dispatching reset email. | Disabled until valid email entered. Loading spinner during submission. |
| Reset Link Email | **FR-2.4:** System shall generate a secure time-limited reset link sent to registered email. | **Valid 24 hours.** Signed token. Email sent only if email exists; success message shown regardless (security best practice). |
| Return to Login Link | **FR-2.5:** System shall provide *Remember your password? Login* link. | Below Send Reset Link. Navigates to M1. |
| Error Handling | **FR-2.6:** System shall handle errors gracefully with specific inline messages. | Network: *Something went wrong. Please try again*. Format: *Please enter a valid email address*. |

### 2.2.3 Mockup M3 — Password Reset Success Screen

| Feature | FR | Business Rule |
|---|---|---|
| Success Message | **FR-3.1:** System shall display confirmation after reset link sent. | *Reset link sent! Check your inbox.* Green checkmark. |
| Instructions Text | **FR-3.2:** System shall display clear reset instructions. | *A reset link has been sent to [email]. Open the link within 24 hours. Check your spam folder if not received.* |
| Resend Link Button | **FR-3.3:** System shall provide Resend Link button. | **60-second cooldown** between resends. Counter: *Resend in 45s*. |
| Return to Login Button | **FR-3.4:** System shall provide Return to Login as primary action. | Primary colour. Navigates to M1. |

### 2.2.4 Mockup M4 — Operator Dashboard: Camera Grid

| Feature | FR | Business Rule |
|---|---|---|
| Live Camera Grid | **FR-4.1:** System shall display live CCTV feeds in responsive configurable grid. | Default **4×4**. Switchable: 2×2, 3×3, fullscreen. **MJPEG (dev) / HLS via FFmpeg (prod)**. Off-screen tiles paused via IntersectionObserver (~70% bandwidth saved). |
| Camera Tile Status | **FR-4.2:** System shall show status dot per tile. | Green = online; Red = offline / dropped; Yellow = degraded (packet loss). Camera name label per tile. |
| Active Alert Badge | **FR-4.3:** System shall display active alert badge on tiles where detection in progress. | Crime type + confidence (e.g., *FIGHTING 87%*). Red pulsing border. |
| Grid View Selector | **FR-4.4:** System shall provide grid-layout toggle buttons (2×2, 3×3, 4×4, fullscreen). | Top-right of grid area. Active highlighted. Layout switch does not interrupt streams. |
| System Status Bar | **FR-4.5:** System shall display persistent bottom status bar. | Shows: *LIVE MONITORING*, Active Cameras X/Y, Pending Alerts Z, current timestamp, operator name. |
| Dismiss / Verify Buttons | **FR-4.6:** System shall display Dismiss and Verify action buttons in the status bar when alert active. | Dismiss = grey; Verify & Report = teal/green. Visible only when ≥ 1 pending alert exists. |

### 2.2.5 Mockup M5 — Operator Dashboard: Alert Queue Panel

| Feature | FR | Business Rule |
|---|---|---|
| Alert Queue Panel | **FR-5.1:** System shall display real-time Alert Queue Panel on right side. | Sorted by priority desc. Updated via Socket.IO push (no refresh). Counter badge shows total. |
| Alert Card Layout | **FR-5.2:** System shall display each alert as card with priority badge, crime type, confidence, camera name, elapsed time. | Red badge = HIGH (≥ 90%); Yellow = MEDIUM (60–89%). Bold crime type. Confidence %. Camera + elapsed time (e.g., *2 min ago*). |
| Alert Card Actions | **FR-5.3:** System shall provide VERIFY, DISMISS, VIEW EVIDENCE buttons on each card. | VERIFY → forward to police + trigger notifications. DISMISS → mark FP. VIEW EVIDENCE → opens M7. Single click required. |
| Alert Priority Sorting | **FR-5.4:** System shall sort HIGH at top, MEDIUM below; timestamp within each group. | Re-sorts when new alerts arrive. **MEDIUM promoted if same crime type re-detected within 15 seconds on same camera.** |
| Empty State | **FR-5.5:** System shall show empty state when no active alerts. | *No active alerts. System is monitoring.* Green checkmark. |

### 2.2.6 Mockup M6 — Operator Dashboard: Alert Popup (HIGH Priority)

| Feature | FR | Business Rule |
|---|---|---|
| Alert Popup Trigger | **FR-6.1:** System shall display full-screen overlay popup when HIGH alert (≥ 90%) detected. | Overlays camera grid. Red border + pulsing animation. **Audible alert tone.** Cannot be accidentally closed by clicking outside. |
| Crime Type / Confidence | **FR-6.2:** System shall display detected crime type in large bold text and confidence prominently. | E.g., *FIGHTING* large uppercase red. Confidence pill (e.g., *87%*). Label: *AI Detected*. |
| Camera / Location Info | **FR-6.3:** System shall display camera ID, name, location zone in popup. | E.g., *Camera 02, Lobby Area, Zone G-9*. Direct link to fullscreen view. |
| Trigger Frame Thumbnail | **FR-6.4:** System shall show key frame thumbnail with bounding box overlay. | Clickable to expand. Bounding box + crime type label + confidence on frame. |
| Popup Action Buttons | **FR-6.5:** System shall provide VERIFY / DISMISS in popup. | VERIFY = green primary; DISMISS = grey secondary. Both close popup. **Confirm dialog before Verify.** |
| Popup Timestamp | **FR-6.6:** System shall display exact timestamp + elapsed time. | Format HH:MM:SS (e.g., 14:32:15). Plus *34 seconds ago*. |

### 2.2.7 Mockup M7 — Operator Dashboard: Alert Detail and Evidence Panel

| Feature | FR | Business Rule |
|---|---|---|
| Pre-Incident Video Player | **FR-7.1:** System shall provide video player showing 30-second pre-incident clip from rolling buffer. | Controls: Play, Pause, Scrub, Frame-by-frame, Fullscreen, Download. Served from MinIO/S3 via pre-signed URL. Incident ID (e.g., *INC-2024-00847*). |
| Key Frame Strip | **FR-7.2:** System shall display strip of key frames with detection bounding boxes below player. | 5–8 key frames at equal intervals. Bounding boxes + label + confidence. Click any frame to seek video. |
| Incident Metadata Panel | **FR-7.3:** System shall display full metadata alongside evidence. | Fields: Incident ID, Crime Type, Confidence, Camera Location, Timestamp, Status, Assigned Operator. |
| Evidence Action Buttons | **FR-7.4:** System shall provide evidence management actions. | Buttons: Download Evidence Report (PDF), Export Video Clip, Share with Officials, Mark as Reviewed, Flag for Priority Review. |
| AI Analysis Status | **FR-7.5:** System shall display AI analysis completion status in panel header. | Header: *SYSTEM ONLINE*, *AI ANALYSIS COMPLETE*. Real-time updates. |
| Back Navigation | **FR-7.6:** System shall provide back arrow to return to main dashboard. | Top-left. Returns to M4 without losing alert queue state. |

### 2.2.8 Mockup M8 — Operator Dashboard: Person Trail View

| Feature | FR | Business Rule |
|---|---|---|
| Trail Thumbnail Timeline | **FR-8.1:** System shall display chronological timeline of suspect sightings across cameras from Re-ID. | Each sighting card: camera, timestamp, thumbnail with bounding box. Time gap shown. **Flag icon if gap > 2 minutes (blind spot).** |
| Thumbnail Playback | **FR-8.2:** System shall allow click-to-play camera footage at sighting timestamp. | Side panel video player at exact timestamp. |
| Trail Summary | **FR-8.3:** System shall display suspect movement route summary at top. | Total cameras tracked, total time first-to-last sighting, blind-spot gap count. |
| Person ID Display | **FR-8.4:** System shall display Re-ID Person ID. | Format *PERSON-0047*. Label: *AI-Assigned ID*. **Note: appearance-based tracking ID, not biometric identification.** |
| No Trail State | **FR-8.5:** System shall display message when no trail data available. | *No multi-camera trail available for this incident. This may occur if the suspect was only visible on one camera.* |

### 2.2.9 Mockup M9 — Operator Dashboard: Focused Camera View

| Feature | FR | Business Rule |
|---|---|---|
| High-Resolution Stream | **FR-9.1:** System shall upgrade quality to **1280×720 @ 20fps** when single camera selected. | Quality via URL query string. Smooth transition. |
| Fullscreen Toggle | **FR-9.2:** System shall provide fullscreen toggle upgrading to **1080p @ 30fps**. | Top-right of tile. Esc exits. |
| Camera Metadata Overlay | **FR-9.3:** System shall display camera metadata as overlay. | Camera ID, Location, GPS Zone, current date/time, REC indicator. |
| Return to Grid Button | **FR-9.4:** System shall provide Return to Grid button. | Top-left. Returns to previously selected layout. |
| Active Alert Overlay | **FR-9.5:** System shall display detection overlays (bounding boxes + labels) in real time on focused view. | Updates every processed frame. |

### 2.2.10 Mockup M10 — Verify Confirmation Dialog

| Feature | FR | Business Rule |
|---|---|---|
| Confirmation Dialog | **FR-10.1:** System shall display confirmation when operator clicks VERIFY. | Title: *Confirm Alert Verification*. Message: *Are you sure you want to verify this alert and notify police? This action cannot be undone.* |
| Incident Summary in Dialog | **FR-10.2:** System shall display brief incident summary. | Crime Type, Camera Location, Confidence, Timestamp. |
| Confirm Button | **FR-10.3:** System shall provide *Yes, Verify and Notify Police* primary action. | Green primary. Triggers verification workflow immediately. |
| Cancel Button | **FR-10.4:** System shall provide Cancel button. | Grey secondary. Closes without changes. |
| Loading State | **FR-10.5:** System shall display loading indicator while processing. | Spinner on Confirm button. Buttons disabled. Toast on completion. |

### 2.2.11 Mockup M11 — Dismiss Confirmation Dialog

| Feature | FR | Business Rule |
|---|---|---|
| Dismiss Confirmation Dialog | **FR-11.1:** System shall display confirmation when operator clicks DISMISS. | Title: *Dismiss Alert*. Message: *Mark this alert as a false positive? This will be logged for model improvement.* |
| Dismiss Reason Dropdown | **FR-11.2:** System shall provide optional reason dropdown. | Options: Friends/playful behaviour, Camera artefact, Animal/vehicle motion, Low video quality, Other. Optional but encouraged. |
| Confirm Dismiss Button | **FR-11.3:** System shall provide Confirm Dismiss marking alert as FP. | Red secondary. *Yes, Dismiss as False Positive*. Logs operator ID, timestamp, reason. |
| Cancel Button | **FR-11.4:** System shall provide Cancel button. | Grey. Returns without changes. |

### 2.2.12 Mockup M12 — Operator Dashboard: System Status Screen

| Feature | FR | Business Rule |
|---|---|---|
| Camera Status Overview | **FR-12.1:** System shall display health view of all registered cameras. | Table: Camera ID, Location, Status (Online/Offline/Degraded), Last Frame Received, Stream FPS. |
| Offline Camera Alert | **FR-12.2:** System shall highlight offline cameras and show time since last contact. | Red row. *Offline for X minutes*. Quick reconnect button. |
| Stream Health Metrics | **FR-12.3:** System shall display stream health metrics — frame rate, packet loss estimates. | Current FPS, Dropped frames %, Buffer health (Full / Partial / Empty). |
| Manual Reconnect | **FR-12.4:** System shall allow manual reconnect attempt for offline streams. | Per-camera button. *Connecting…* spinner. Updates on success/failure. |
| System Online/Offline Indicator | **FR-12.5:** System shall display global SYSTEM ONLINE / OFFLINE indicator. | Top header bar. Green dot + ONLINE when healthy. Red + OFFLINE when API/AI down. |

### 2.2.13 Mockup M13 — Operator Settings and Profile

| Feature | FR | Business Rule |
|---|---|---|
| Profile Information | **FR-13.1:** System shall display operator profile info. | Profile picture, Full name, Email, Role (Surveillance Operator), Last login timestamp. |
| Notification Preferences | **FR-13.2:** System shall allow alert notification preference configuration. | Alert sound On/Off, Alert popup On/Off, Browser notifications On/Off. Per-user account. |
| Change Password | **FR-13.3:** System shall provide Change Password option. | Current + new + confirm new. Password requirements enforced. |
| Alert Queue Configuration | **FR-13.4:** System shall allow alert queue display preferences. | Sort by Priority/Time, Show LOW alerts Yes/No, Auto-expand HIGH alerts Yes/No. |
| Logout | **FR-13.5:** System shall provide Logout securely ending session. | Clears JWT cookie. Redirects to M1. Single-click logout. |

### 2.2.14 Mockup M14 — Police Command Dashboard: Main Map View

| Feature | FR | Business Rule |
|---|---|---|
| Interactive Leaflet Map | **FR-14.1:** System shall display interactive Leaflet.js map as primary view. | Centred on monitored area. **OpenStreetMap** tiles. Zoom, pan, click-to-select. |
| Camera Position Icons | **FR-14.2:** System shall display camera positions as blue icons with ID labels. | Tooltip on click: ID, Location, Status. |
| Incident Pins | **FR-14.3:** System shall display colour-coded pins for active and historical incidents. | **Red pulsing = active; Orange = dispatched; Green = resolved.** Pin click opens quick-view popup. |
| Suspect Trail Polyline | **FR-14.4:** System shall draw dotted polyline connecting cameras suspect tracked through. | Built from `person_sightings` GPS. Hover shows camera + timestamp. Displayed when incident selected. |
| Officer Location Badges | **FR-14.5:** System shall display field officer location badges when mobile app active. | Badge = officer badge number. Blue = available; Orange = en route; Red = on scene. |
| Crime Heatmap Toggle | **FR-14.6:** System shall provide heatmap overlay toggle. | Historical verified GPS. Gradient: green (low) → red (critical). |
| Map Search | **FR-14.7:** System shall provide search bar for incidents / units by ID / location / crime type. | Placeholder: *Search units, incidents…* Dropdown results. Click highlights on map or opens detail. |

### 2.2.15 Mockup M15 — Police Command Dashboard: Active Incidents Panel

| Feature | FR | Business Rule |
|---|---|---|
| Incident Cards List | **FR-15.1:** System shall display active verified incidents as list of cards. | Card: Crime type, Location, Suspect description, Time elapsed, Status badge. |
| Incident Priority Badges | **FR-15.2:** System shall display CRITICAL / HIGH / MEDIUM badges. | CRITICAL = red (imminent threat or weapon); HIGH = orange; MEDIUM = yellow. Determined by AI confidence + crime type. |
| Incident Lifecycle Action Buttons | **FR-15.3:** System shall provide action buttons across full response lifecycle. | Sequence: ACKNOWLEDGE → DISPATCH UNIT → [field updates: EN ROUTE, ON SCENE] → RESOLVED. Each timestamped in `incident_events`. |
| Active Incidents Counter | **FR-15.4:** System shall display total active incidents and available units at panel bottom. | *X Active Incidents, Y Available Units*. Real-time. |
| Incident Quick Summary | **FR-15.5:** System shall display brief AI-derived suspect description per card. | Generated from crime type + confidence + Re-ID. E.g., *Male suspect, dark clothing, last seen Lobby Area at 14:32*. |

### 2.2.16 Mockup M16 — Police Dashboard: Incident Detail — Evidence Tab

| Feature | FR | Business Rule |
|---|---|---|
| Evidence Video Player | **FR-16.1:** System shall provide HTML5 video player for pre-incident and post-incident clips. | Controls: Play, Pause, Scrub, Frame-by-frame, Fullscreen, Download. Served from S3 via pre-signed URL. Overlay: incident ID + timestamp. |
| Key Frame Strip | **FR-16.2:** System shall display key frame strip with AI-detected moment markers. | 5–8 frames, bounding boxes, timestamp, confidence. Click to seek video. |
| Evidence Download Actions | **FR-16.3:** System shall provide download / export actions. | Download Evidence Report (PDF), Export Video Clip, Share with Officials. All actions audit-logged. |
| Incident Metadata Display | **FR-16.4:** System shall display full metadata in Evidence tab. | Incident ID, Confidence (e.g., 92%), Camera Location, Timestamp, Status (Verified), Assigned Operator. |
| Keyframe Snapshots Section | **FR-16.5:** System shall display Keyframe Snapshots with AI-detected key moments + confidence. | Each snapshot: Timestamp, Motion label (e.g., *Motion Detected — Entry Zone*), Confidence (e.g., 94%). Count badge. |

### 2.2.17 Mockup M17 — Police Dashboard: Incident Detail — Suspect Trail Tab

| Feature | FR | Business Rule |
|---|---|---|
| Suspect Trail Timeline | **FR-17.1:** System shall display chronological visual timeline of every camera sighting. | Cards: Camera name, timestamp, thumbnail. Arrow connectors. Time elapsed shown. |
| Blind Spot Flags | **FR-17.2:** System shall flag time gaps > 2 minutes as blind spots. | Label: *Possible blind spot — X minutes untracked*. |
| Clickable Thumbnails | **FR-17.3:** System shall allow click-to-view footage at exact timestamp. | Mini player in side drawer; pre-seeked. |
| Trail Map Link | **FR-17.4:** System shall provide button to view trail polyline on map. | *View on Map* → switches to M14 with trail highlighted + zoomed. |
| No Trail State | **FR-17.5:** System shall display informative message when no Re-ID data. | *No multi-camera trail available. Suspect was only detected on one camera, or Re-ID tracking was not active at the time of the incident.* |

### 2.2.18 Mockup M18 — Police Dashboard: Incident Detail — Response Log Tab

| Feature | FR | Business Rule |
|---|---|---|
| Event Log Timeline | **FR-18.1:** System shall display chronological event log of every action on incident. | Events: AI Detection, Operator Verification, Police Notified, Unit Acknowledged, Unit Dispatched, Officer En Route, Officer On Scene, Incident Resolved. |
| Event Timestamps | **FR-18.2:** System shall display exact timestamp per event. | Format: DD/MM/YYYY HH:MM:SS UTC. Each event shows actor (e.g., *Operator 01, Officer Badge#7, System*). |
| Response Time Metric | **FR-18.3:** System shall calculate and display total response time. | *Time from AI detection to officer on scene*. Format: *Total Response Time: X min Y sec*. **Green < 5 min, Yellow 5–10 min, Red > 10 min.** |
| Phase Durations | **FR-18.4:** System shall display duration per response phase. | Phases: Detection→Verification, Verification→Dispatch, Dispatch→On Scene. Identifies bottlenecks. |

### 2.2.19 Mockup M19 — Police Dashboard: Officer Dispatch Tracking Panel

| Feature | FR | Business Rule |
|---|---|---|
| Active Units List | **FR-19.1:** System shall display live list of on-duty field officers with status + assignment. | Header: *Active Units X/Y*. Row: Badge#, Name, Status (Available/En Route/On Scene), Assigned incident. |
| Assign Officer to Incident | **FR-19.2:** System shall allow dispatchers to assign officer from panel. | Per-officer Assign button. Dropdown of active incidents. Triggers FCM push. |
| Officer Status Colour Coding | **FR-19.3:** System shall colour-code officer status. | Green = Available; Orange = En Route; Red = On Scene; Grey = Off Duty. Real-time from mobile app. |
| Officer Location Badge on Map | **FR-19.4:** System shall display location badges on Police Dashboard map when sharing active. | Badge format: officer badge number. Colour matches status. **Updates every 30 seconds** from mobile GPS. |
| Unit Search | **FR-19.5:** System shall provide search/filter within Officer Panel. | Search by badge#, name, status. Filters instantly. |

### 2.2.20 Mockup M20 — Police Dashboard: Crime Heatmap View

| Feature | FR | Business Rule |
|---|---|---|
| Heatmap Overlay | **FR-20.1:** System shall display crime density heatmap from verified historical GPS data. | Leaflet.js heatmap plugin. Gradient: green → yellow → orange → red. Real-time as incidents resolved. |
| Heatmap Date Range Filter | **FR-20.2:** System shall allow heatmap filter by date range. | Date picker From — To. Presets: Last 7/30/90 days, Custom. |
| Heatmap Crime Type Filter | **FR-20.3:** System shall allow filter by crime type. | Multi-select: Fighting, Robbery, Assault, Shooting, Intrusion, All. |
| Hotspot Labels | **FR-20.4:** System shall auto-label top 3 highest-density hotspots. | E.g., *Hotspot 1: G-9 Bazaar (47 incidents)*. Labels at cluster centroid. |

### 2.2.21 Mockup M21 — Police Dashboard: Crime Temporal Trends

| Feature | FR | Business Rule |
|---|---|---|
| Hourly Trend Bar Chart | **FR-21.1:** System shall display bar chart by hour of day (0–23). | Chart.js bar. Colour: blue (low), yellow (moderate), red (high). Peak time label (e.g., *Peak Time: 20:00*). |
| Day-of-Week Trend Chart | **FR-21.2:** System shall display chart by day of week. | Seven-bar Mon–Sun. |
| Monthly Trend Chart | **FR-21.3:** System shall display monthly line chart. | Line chart with month labels + 30-day rolling average overlay. |
| Date Range and Zone Filters | **FR-21.4:** System shall provide filters applicable to all charts simultaneously. | Date range, Crime type multi-select, Zone dropdown. All charts update together. |
| Peak Time Insight | **FR-21.5:** System shall auto-highlight peak hour with summary insight. | *Peak Activity: 20:00 — 22:00. Consider increased patrol during this window.* Updates dynamically. |

### 2.2.22 Mockup M22 — Police Dashboard: Crime Type Breakdown Chart

| Feature | FR | Business Rule |
|---|---|---|
| Crime Distribution Donut Chart | **FR-22.1:** System shall display donut chart of percentage distribution per crime type. | Chart.js donut. Centre label = highlighted type + %. Legend with case counts below. |
| Crime Type Legend Table | **FR-22.2:** System shall display legend table with crime type + case count + percentage. | Columns: Colour dot, Crime Type, Count, %. Example rows: Robbery (35%), Assault (28%), Fighting (22%), Theft (10%), Other (5%). |
| Zone Drill-Down | **FR-22.3:** System shall allow zone click on map to filter chart. | Click zone → all charts filter to that zone. Active filter label above chart. Click again to clear. |
| Time Period Selector | **FR-22.4:** System shall provide time period selector. | Today, This Week, This Month, Last 30 Days, Custom. **Default: Last 30 Days.** |

### 2.2.23 Mockup M23 — Police Dashboard: Area Risk Score View

| Feature | FR | Business Rule |
|---|---|---|
| Risk Score Zone Overlay | **FR-23.1:** System shall display area risk scores as coloured zone overlays. | Polygons. Green = Low; Yellow = Medium; Red = High; Purple = Critical. **40% opacity.** |
| Risk Score Card | **FR-23.2:** System shall display risk score detail card on zone select. | Zone Name, Risk Label, Score (0–100), 30-day Incident Count, Dominant Crime Type, Score Trend (up/down vs previous week). |
| Risk Score Calculation Display | **FR-23.3:** System shall display breakdown of score calculation. | **Incident Count (40%) + Crime Severity (35%) + Recency (25%).** Bar chart per component. |
| Last Updated Timestamp | **FR-23.4:** System shall display when scores last recalculated. | *Risk scores updated: [date]*. **Daily at 02:00** by Celery Beat. Manual recalculate button for admins. |

### 2.2.24 Mockup M24 — Police Dashboard: AI Chatbot Interface

| Feature | FR | Business Rule |
|---|---|---|
| Chat Input and Send Button | **FR-24.1:** System shall provide persistent chat input bar at bottom for NL queries. | Placeholder: *Ask about incidents, trends, or response times…* Send button + Enter both submit. Input cleared after send. |
| Chat Message History | **FR-24.2:** System shall display scrollable history showing queries + responses. | User messages right-aligned, navy bg. AI responses left-aligned, grey bg. Timestamps each message. Auto-scroll to latest. |
| Example Query Suggestions | **FR-24.3:** System shall display example query chips for new users. | When chat empty: e.g., *How many robberies in G-9 this month? / Which camera has the most false positives? / What is the average response time?* Click populates input. |
| Response with Data Formatting | **FR-24.4:** System shall format responses with numerical data / lists clearly. | Numbers bolded; lists with line breaks. Zero results: *No incidents found matching your query*. |
| Blocked Query Response | **FR-24.5:** System shall display clear non-technical message when query blocked. | *I can only answer questions about existing incident data. I cannot perform modifications. Please rephrase your question.* |
| Query Rate Limit Notice | **FR-24.6:** System shall display rate limit notice when user exceeds **30 queries / hour**. | *You have reached the query limit for this hour. Please try again in X minutes.* |

### 2.2.25 Mockup M25 — Mobile App: Push Notification Preview

| Feature | FR | Business Rule |
|---|---|---|
| Push Notification Delivery | **FR-25.1:** System shall deliver pushes via FCM when incident dispatched to officer. | **Within 10 seconds.** Audible alert. Vibration (3 short bursts). |
| Notification Content | **FR-25.2:** System shall include crime type + location + incident ID in payload. | Title: *Crime Alert — [Crime Type]*. Body: *[Location], [Time]*. (e.g., *Crime Alert — Fighting. G-9 Bazaar, 23:41*). |
| Deep Link Navigation | **FR-25.3:** System shall include deep link opening app to incident detail. | Tap → M28 for that incident ID. App launches if closed. |
| Notification Badge | **FR-25.4:** System shall display badge count on app icon for unacknowledged. | Increments per notification. Clears when all opened. Managed via FCM channels. |

### 2.2.26 Mockup M26 — Mobile App: Login Screen

| Feature | FR | Business Rule |
|---|---|---|
| Email and Password Fields | **FR-26.1:** System shall provide email + password fields on mobile login. | Native keyboard types: email keyboard, secure text entry. Show/hide on password. |
| Login Button | **FR-26.2:** System shall provide Login authenticating + navigating to Mobile Home. | Full-width primary. Loading spinner. Error toast on failure. |
| Biometric Login Option | **FR-26.3:** System shall support biometric auth (fingerprint / Face ID) on subsequent logins. | Available after first password login. Device biometric APIs. Biometric token mapped to JWT. Disable in settings. |
| Remember Me | **FR-26.4:** System shall provide Remember Me toggle. | Session persists until manual logout / token expiry. Saved in AsyncStorage. |
| Offline Notice | **FR-26.5:** System shall display notice when device offline on login. | Banner: *No internet connection. Login requires network access.* Offline mode after first login. |

### 2.2.27 Mockup M27 — Mobile App: Home Screen

| Feature | FR | Business Rule |
|---|---|---|
| Duty Status Display and Toggle | **FR-27.1:** System shall display duty status with toggle. | On Duty (green) / Off Duty (grey) / On Scene (red). Toggle syncs to Police Dashboard immediately. |
| Active Incident Card | **FR-27.2:** System shall display card for currently assigned active incident. | Shows: crime type, location, time assigned, current status. Tap → M28. Only when active assignment exists. |
| Recent Incidents List | **FR-27.3:** System shall display list of recent incidents. | Last 5 resolved + active. Row: incident ID, crime type, location, date. |
| Notification Bell | **FR-27.4:** System shall display notification bell with unread badge count. | Tap opens notification list. Bell red when new notifications present. |
| Quick Status Update Buttons | **FR-27.5:** System shall display quick status update buttons for current assignment. | EN ROUTE / ON SCENE / RESOLVED as large tappable cards. One-tap updates with confirmation. |

### 2.2.28 Mockup M28 — Mobile App: Incident Detail Screen

| Feature | FR | Business Rule |
|---|---|---|
| Incident Summary Header | **FR-28.1:** System shall display incident type + location + priority in prominent header. | Large bold crime type label (e.g., *FIGHTING*). Location below. Priority badge. Timestamp. |
| Embedded Incident Map | **FR-28.2:** System shall display embedded map showing incident location. | `react-native-maps`. Incident pin at GPS. Officer pin (if location granted). Navigation shortcut to device maps app. |
| Suspect Description | **FR-28.3:** System shall display AI-derived suspect description. | E.g., *Male suspect, dark clothing, approximately 5'10". Last seen at Camera 02 — Lobby Area at 14:32.* **Note: AI-assisted, not confirmed identity.** |
| Status Update Buttons | **FR-28.4:** System shall display prominent status update action buttons. | EN ROUTE (blue), ON SCENE (orange), RESOLVED (green). Sequential based on current status. Large size for field. |
| Evidence Access Button | **FR-28.5:** System shall provide View Evidence button opening video player. | Tap → M29. Thumbnail preview of trigger frame on button. |
| Offline Indicator | **FR-28.6:** System shall display offline mode indicator with queued updates count. | Banner: *Offline — X status updates queued. Syncing when connectivity resumes.* |

### 2.2.29 Mockup M29 — Mobile App: Video Evidence Player Screen

| Feature | FR | Business Rule |
|---|---|---|
| Full-Screen Video Player | **FR-29.1:** System shall provide full-screen video player for pre-incident clips. | `react-native-video`. Full-screen by default. Controls: Play, Pause, Scrub, Mute. |
| Video Caching | **FR-29.2:** System shall cache evidence clips on device after first load. | **Cache limit 500 MB.** Cached videos accessible offline. **Eviction: oldest first.** |
| Loading State | **FR-29.3:** System shall display loading indicator while fetching from S3. | Spinner: *Loading evidence…* On fail: *Error loading video. Tap to retry*. |
| Incident Info Overlay | **FR-29.4:** System shall display metadata as collapsible overlay. | Incident ID, Crime Type, Camera Location, Timestamp, AI Confidence. Tap to collapse / expand. |
| Back Navigation | **FR-29.5:** System shall provide back button to Incident Detail Screen. | Top-left. Stops video and returns to M28. Position not saved between views. |

### 2.2.30 Mockup M30 — Mobile App: Status Update Screen

| Feature | FR | Business Rule |
|---|---|---|
| Status Update Buttons | **FR-30.1:** System shall display large clearly labelled status update buttons for current lifecycle stage. | Full-width: EN ROUTE (blue), ON SCENE (orange), RESOLVED (green). Only next logical status shown (sequential). |
| Confirmation Toast | **FR-30.2:** System shall display confirmation toast after submission. | *Status updated: En Route*. Auto-dismiss 3 seconds. Green checkmark. |
| Offline Queue Indicator | **FR-30.3:** System shall indicate when status update queued locally due to no network. | Toast: *No connection — update queued. Will sync when online*. Orange warning. Queue count on home badge. |
| Timestamp Display | **FR-30.4:** System shall display timestamp of last status update. | *Last update: EN ROUTE at 14:35:22*. |

### 2.2.31 Mockup M31 — Mobile App: Incident History List Screen

| Feature | FR | Business Rule |
|---|---|---|
| Incident History List | **FR-31.1:** System shall display paginated list of officer's past incidents. | Row: Incident ID, Crime Type icon, Location, Date, Final Status badge. Sorted by date desc. **20 per page.** |
| Status Filter Tabs | **FR-31.2:** System shall provide filter tabs by status. | All, Resolved, Active, Dismissed. Active highlighted. Instant update on tap. |
| Incident Row Tap | **FR-31.3:** System shall allow tap to view full detail. | Navigates to **read-only M28**. Status update buttons hidden for resolved. |
| Search Bar | **FR-31.4:** System shall provide search bar to find incidents by ID / location / crime type. | Real-time filter. Placeholder: *Search incidents…* Clear button when text entered. |
| Pull-to-Refresh | **FR-31.5:** System shall support pull-to-refresh. | Pull-down triggers reload. Spinner during fetch. Last updated timestamp at top. |

### 2.2.32 Mockup M32 — Mobile App: Duty Status Toggle Screen

| Feature | FR | Business Rule |
|---|---|---|
| Duty Status Toggle | **FR-32.1:** System shall allow officers to set duty status from a dedicated screen. | Large toggle. Green = On Duty; Grey = Off Duty. Synced to Police Dashboard on change. |
| Status Confirmation | **FR-32.2:** System shall display confirmation when duty status changed. | *You are going Off Duty. Any active assignments will be reassigned.* Confirm / Cancel. |
| Last Status Change Timestamp | **FR-32.3:** System shall display when officer last changed status. | *On Duty since 08:30*. |
| Active Incident Warning | **FR-32.4:** System shall warn if officer attempts Off Duty with active assignment. | *You have an active assignment (INC-00847). Going off duty will reassign this incident.* |

### 2.2.33 Mockup M33 — Mobile App: Offline Sync Status Screen

| Feature | FR | Business Rule |
|---|---|---|
| Queued Updates List | **FR-33.1:** System shall display list of locally queued status updates. | Row: Incident ID, Queued Status (e.g., ON SCENE), Queued At timestamp. Per-row Retry button. |
| Sync Status Banner | **FR-33.2:** System shall display prominent banner indicating sync state. | Offline: *Offline — X updates pending*. Syncing: *Syncing updates…* with spinner. Online: *All updates synced.* ✓ |
| Manual Sync Button | **FR-33.3:** System shall provide Sync Now button. | Active only when network available. Progress: *Syncing 1/3… 2/3… Synced*. |
| Sync Error Handling | **FR-33.4:** System shall handle individual sync failures without losing queued updates. | Failed updates: *Sync failed — tap to retry*. Others continue normally. |

### 2.2.34 Mockup M34 — Admin Panel: Camera Registration and Management

| Feature | FR | Business Rule |
|---|---|---|
| Camera List Table | **FR-34.1:** System shall display table of all registered cameras with metadata + actions. | Columns: Camera ID, Location, GPS Zone, RTSP URL (masked), Status, Last Seen, Actions. **20/page**. Searchable + sortable. |
| Register New Camera Form | **FR-34.2:** System shall provide form to register new CCTV camera. | Fields: Camera ID (unique), RTSP URL, GPS Lat, GPS Long, Zone/Sector, Location Description, Installation Date. All required. RTSP format validated. |
| Edit Camera | **FR-34.3:** System shall allow administrators to edit existing camera metadata. | Edit icon. Pre-populated form. Change audit-logged. |
| Deactivate / Delete Camera | **FR-34.4:** System shall allow administrators to deactivate or permanently delete cameras. | Deactivate: stops processing, retains metadata. Delete: removes records. Both require confirmation. Deletion audit-logged. |
| Camera Health Test | **FR-34.5:** System shall provide Test Connection button verifying RTSP URL before saving. | Attempts connection + fetches one frame. *Connection successful — stream active* / *Connection failed: [error]*. |

### 2.2.35 Mockup M35 — Admin Panel: User Account Management

| Feature | FR | Business Rule |
|---|---|---|
| User List Table | **FR-35.1:** System shall display table of all user accounts with role + status + last login. | Columns: User ID, Full Name, Email, Role, Status (Active/Locked), Last Login, Actions. Searchable + filterable. |
| Create User Form | **FR-35.2:** System shall provide form to create new user accounts. | Fields: Full Name, Email, Role (Operator / Police / Field Officer / Admin), Temporary Password. System sends welcome email. All required. |
| Role Assignment | **FR-35.3:** System shall allow administrators to change user role. | Role dropdown per row. Change audit-logged. **Session invalidated on role change** (next login uses new role). |
| Account Lock / Unlock | **FR-35.4:** System shall allow administrators to manually lock / unlock accounts. | Lock blocks login. Unlock restores. Both audit-logged with admin ID + timestamp. |
| Password Reset | **FR-35.5:** System shall allow administrators to trigger password reset email for any user. | Reset button. Sends reset link to registered email. Confirmation toast. |
| User Activity Log | **FR-35.6:** System shall provide view of recent activity per user account. | Drawer with last 20 audit log entries: action type, timestamp, IP. |

### 2.2.36 Mockup M36 — Admin Panel: System Health and Stream Monitor

| Feature | FR | Business Rule |
|---|---|---|
| Service Health Cards | **FR-36.1:** System shall display health status cards per major service. | Cards: FastAPI Backend, AI Pipeline, Celery Workers, PostgreSQL, Redis, MinIO/S3. Each: Status (Online/Offline/Degraded), Uptime %, Last Check timestamp. |
| Camera Stream Health Table | **FR-36.2:** System shall display table of all camera streams with real-time health metrics. | Columns: Camera ID, Location, Status, FPS, Frame Drop %, Buffer Health, Last Frame. Colour-coded. |
| AI Pipeline Performance | **FR-36.3:** System shall display AI pipeline performance metrics. | Gatekeeper pass rate (% reaching heavy model), Average inference time (ms), Alerts generated today, False positive rate. |
| Error Log Viewer | **FR-36.4:** System shall display real-time system error log. | Last 50 entries: timestamp, service, error type, message. Colour-coded severity. Refresh button. |
| Manual Service Restart | **FR-36.5:** System shall provide restart buttons per service (with confirmation). | *Are you sure? This will briefly interrupt [service]*. Restart audit-logged. |

### 2.2.37 Mockup M37 — Admin Panel: AI Threshold Configuration

| Feature | FR | Business Rule |
|---|---|---|
| Confidence Threshold Sliders | **FR-37.1:** System shall provide sliders for HIGH / MEDIUM / LOW thresholds. | HIGH default 90%, MEDIUM default 60%, LOW default 40%. Live update. Save button commits. Audit-logged. |
| Gatekeeper Parameter Configuration | **FR-37.2:** System shall provide input fields for three Gatekeeper bouncer thresholds. | Bouncer 1 — Min Motion Ratio (default **2%**), Max Motion Ratio (default **60%**); Bouncer 3 — Chaos Score Threshold (default **2.8**). Validation. |
| Frame Skip Configuration | **FR-37.3:** System shall allow administrators to configure frame skip interval globally / per camera. | Global: process every Nth frame (default **N=3**). Per-camera override. Higher N = faster but less sensitive. **Warning if N > 5.** |
| Low-Light Enhancement Toggle | **FR-37.4:** System shall provide toggle to enable / disable low-light enhancement globally. | Default On. When Off, frames bypass CLAHE + gamma. Audit-logged. |
| Configuration History | **FR-37.5:** System shall maintain history of all threshold changes with rollback. | Table: Change timestamp, Admin user, Parameter, Old value, New value. **Rollback button per entry.** |

### 2.2.38 Mockup M38 — Admin Panel: Audit Log Viewer

| Feature | FR | Business Rule |
|---|---|---|
| Audit Log Table | **FR-38.1:** System shall display searchable, filterable audit log table of all system actions. | Columns: Timestamp, Actor (User ID + Name), Action Type, Target (Incident/Camera/User ID), IP, Result (Success/Fail). Sorted desc. |
| Action Type Filter | **FR-38.2:** System shall provide filter by action type. | Multi-select: Login, Alert Verify, Alert Dismiss, Status Update, Config Change, User Created, Camera Registered, Chatbot Query, PDF Generated, Admin Override. |
| Date Range Filter | **FR-38.3:** System shall provide date range filter. | Picker From — To. Presets: Today, Last 7 / 30 Days. **Logs retained 90 days per NFR-SEC-4.** |
| Export Audit Log | **FR-38.4:** System shall allow CSV export of filtered audit logs. | File: `nigraan_audit_[date_range].csv`. |
| Individual Log Entry Detail | **FR-38.5:** System shall allow click on any entry for full detail. | Expands detail panel: full request payload (sanitised), session ID, user agent, complete metadata. |

### 2.2.39 Mockup M39 — Model Performance and Evaluation Dashboard

| Feature | FR | Business Rule |
|---|---|---|
| Per-Class F1 Metrics Table | **FR-39.1:** System shall display Precision / Recall / F1 per crime class from latest evaluation. | Columns: Crime Class, Precision, Recall, F1, Support (clips). Rows: Fighting, Robbery, Assault, Shooting, Intrusion, Normal. **Pass/Fail badge (F1 > 0.70 = Pass).** |
| Confusion Matrix Heatmap | **FR-39.2:** System shall display Plotly confusion matrix heatmap. | **6×6 matrix.** Cell intensity = prediction frequency. Off-diagonals highlighted. Hover shows count + %. |
| Gatekeeper Efficiency Chart | **FR-39.3:** System shall display funnel chart of % filtered per Gatekeeper stage. | Stages: All Frames (100%) → Passed Bouncer 1 → Passed Bouncer 2 → Passed Bouncer 3 → Reached Heavy Model. **Target: heavy model < 10%.** |
| False Positive Rate Trend | **FR-39.4:** System shall display time-series of operator dismiss rate (proxy for AI false positive rate). | Daily dismiss rate over last 30 days. Trend line. Annotation if rate > 30% threshold. |
| Low-Light Performance Comparison | **FR-39.5:** System shall display side-by-side F1 on dark vs enhanced frames. | Two-bar chart per crime class: raw dark F1 vs CLAHE-enhanced F1. % improvement label per pair. |

### 2.2.40 Mockup M40 — Police Dashboard: PDF Incident Report Preview

| Feature | FR | Business Rule |
|---|---|---|
| Report Preview | **FR-40.1:** System shall display preview of generated PDF before download. | Full-page modal / side panel preview. Formatted as official police document for records + court. |
| Report Content | **FR-40.2:** System shall include all required sections in PDF. | Sections: **Incident Summary** (ID, type, date, location, confidence); **Evidence Snapshots** (2–3 key frames + bounding boxes); **Suspect Trail** (timeline + thumbnails + GPS); **Response Timeline** (events + timestamps + actors); **System Metadata** (model version, operator ID, verification timestamp). |
| Download Button | **FR-40.3:** System shall provide Download PDF saving report to device. | Button: *Download Evidence Report (PDF)*. File: `INC-[ID]_Nigraan_Report_[date].pdf`. **Available within 5 seconds.** |
| Report Generation Trigger | **FR-40.4:** System shall generate PDFs on demand from Incident Detail with single button. | Generate button on M16 (Evidence) and M18 (Response Log). Server-side via **ReportLab / WeasyPrint**. Progress indicator during generation. |
| Report Security | **FR-40.5:** System shall ensure PDFs accessible only to authenticated police users. | FastAPI endpoint with JWT validation. Pre-signed S3 URL with **1-hour expiry**. Generation audit-logged. |

---

## 2.3 Non-Functional Requirements

### 2.3.1 Performance

| ID | Requirement |
|---|---|
| **PER-1** | End-to-end detection latency (frame capture → operator alert delivery) < **3 seconds** under load of **16 concurrent RTSP streams**. |
| **PER-2** | Three-stage Gatekeeper shall reduce heavy AI model invocations to **< 10%** of incoming frames during typical busy-scene surveillance. |
| **PER-3** | YOLOv8n Bouncer 2 shall sustain minimum **100 FPS on CPU**. |
| **PER-4** | ONNX Runtime shall achieve **2–3× inference speedup** vs raw PyTorch for the C3D / SlowFast model. |
| **PER-5** | Police Dashboard and analytics views shall load within **2 seconds** for authenticated users. |
| **PER-6** | Push notifications to mobile app shall be delivered within **10 seconds** of operator verification. |

### 2.3.2 Accuracy

| ID | Requirement |
|---|---|
| **ACE-1** | Crime detection model shall achieve minimum **F1 0.70** for Fighting, Robbery, and Assault classes on held-out UCF-Crime test split. |
| **ACE-2** | Person Re-ID shall achieve minimum **75% trail construction accuracy** on controlled multi-camera test scenarios. |
| **ACE-3** | Low-light enhancement shall improve model F1 on dark frames by minimum **40%** vs unenhanced baseline. |

### 2.3.3 Usability

| ID | Requirement |
|---|---|
| **USA-1** | Operator Dashboard shall display new alerts within **5 seconds** of triage classification without page refresh. |
| **USA-2** | Critical actions (verify alert, dispatch unit) shall require no more than **2 clicks** from main dashboard view. |
| **USA-3** | Mobile App shall be designed for **glanceability**: crime type, location, suspect description visible without scrolling on standard smartphone screen. |
| **USA-4** | PDF incident reports shall be available for download within **5 seconds** of clicking Generate. |

### 2.3.4 Reliability

| ID | Requirement |
|---|---|
| **REL-1** | Stream health monitoring shall detect and notify operators of dropped RTSP streams within **30 seconds** of disconnection. |
| **REL-2** | Rolling 60-second frame buffer shall be **written to temp disk storage immediately upon stream disconnection** to preserve pre-incident evidence. |
| **REL-3** | Celery notification tasks (SMS, Email, FCM) shall retry **minimum 3 times with 10-second delays** before logging permanent failure. |
| **REL-4** | If all notification channels fail after retries, incident shall be flagged `NOTIFICATION_FAILED` with persistent warning banner on Operator Dashboard. |

### 2.3.5 Security and Privacy

| ID | Requirement |
|---|---|
| **SEC-1** | All user passwords shall be stored as **bcrypt hashes with minimum cost factor 12**. Plaintext storage prohibited. |
| **SEC-2** | All video evidence shall be served via **pre-signed URLs with maximum 1-hour expiry**. No public object storage URLs. |
| **SEC-3** | AI chatbot shall block all **non-SELECT SQL queries** at the FastAPI validation layer before any DB execution. |
| **SEC-4** | JWT tokens shall be stored in **HTTP-only cookies** to prevent XSS-based theft. |
| **SEC-5** | All inter-service communication shall use **HTTPS with TLS 1.3** in production. |
| **SEC-6** | Chatbot PostgreSQL connection shall use a DB user with **GRANT SELECT only**, preventing writes even if validation bypassed. |

### 2.3.6 Portability

| ID | Requirement |
|---|---|
| **POR-1** | Backend shall be fully containerised via Docker and deployable via Docker Compose on any **Ubuntu 22.04** server with Docker installed. |
| **POR-2** | React.js dashboards shall function on **Chrome, Firefox, Edge** at minimum resolution **1280×720**. |
| **POR-3** | React Native mobile app shall target **Android 10+ and iOS 14+**. |

### 2.3.7 Maintainability

| ID | Requirement |
|---|---|
| **MAI-1** | All backend API endpoints shall be documented via FastAPI's auto-generated **OpenAPI specification (Swagger UI) at `/docs`**. |
| **MAI-2** | AI detection model shall be **independently replaceable** without modifying streaming pipeline code, achieved through ONNX Runtime endpoint abstraction. |
| **MAI-3** | Minimum **80% PyTest code coverage** maintained across all backend modules. |

### 2.3.8 Scalability

| ID | Requirement |
|---|---|
| **SCA-1** | Celery worker pool shall support **horizontal scaling** for increased notification + evidence load. |
| **SCA-2** | Docker Compose deployment shall be **upgradeable to AWS ECS or Kubernetes** without architectural changes to application code. |

---

## 2.4 External Interface Requirements

### 2.4.1 User Interface Requirements

| ID | Requirement |
|---|---|
| **UI-1** | Operator Dashboard shall use **dark-themed design** with coloured status indicators: green (online/safe), yellow (medium priority), red (high priority / offline) — consistent with surveillance control room conventions. |
| **UI-2** | Bottom navigation bar on Police Dashboard shall provide quick access to: **Map View, Active Incidents, Analytics, Chatbot, Settings**. |
| **UI-3** | All screens shall maintain consistent header showing system status (SYSTEM ONLINE / OFFLINE), current timestamp, and user identity. |
| **UI-4** | Interface shall use modern readable typography (**Inter or Roboto** family) with adaptive sizing for clarity across resolutions. |
| **UI-5** | All alert + status indicators shall use colour-coded feedback: green (resolved/safe), orange (dispatched), red (active/critical). |
| **UI-6** | Mobile App shall use **large touch targets (min 44×44 px)** and high-contrast text for outdoor readability under direct sunlight. |
| **UI-7** | System shall display persistent connection frequency indicator (e.g., **FREQ: 154.600 MHz**) on Police Dashboard to confirm system is live. |

### 2.4.2 Software Interfaces

| ID | Requirement |
|---|---|
| **SW-1** | React.js dashboards shall communicate with FastAPI backend through **RESTful APIs and WebSocket connections** using JSON. |
| **SW-2** | AI pipeline shall ingest RTSP via **OpenCV `cv2.VideoCapture()`** with FFmpeg fallback for unstable streams. |
| **SW-3** | Crime detection model shall be served via **ONNX Runtime** through dedicated FastAPI endpoint, accepting frame batches and returning confidence scores. |
| **SW-4** | System shall integrate **Firebase Cloud Messaging (FCM) via Firebase Admin SDK** for push notification to React Native mobile app. |
| **SW-5** | System shall integrate **Twilio Python SDK** for SMS dispatch and **SendGrid Python SDK** for email with snapshot attachments. |
| **SW-6** | AI chatbot shall use **LangChain with Google Gemini API** for NL-to-SQL generation, connected to a read-only PostgreSQL user. |
| **SW-7** | Person Re-ID shall use **TorchReID OSNet-x0.25** for appearance embedding extraction and **scipy cosine similarity** for matching. |
| **SW-8** | All evidence files (clips + snapshots) shall be stored in **MinIO (dev) / AWS S3 (prod)** and accessed via pre-signed URLs. |

### 2.4.3 Hardware Interfaces

| ID | Requirement |
|---|---|
| **HW-1** | System shall connect to **any IP camera broadcasting RTSP** on local network. **No proprietary hardware modifications required.** |
| **HW-2** | AI inference server shall require minimum **8 GB RAM and an NVIDIA GPU (T4 or equivalent)** for real-time inference in production. |
| **HW-3** | Mobile app shall run on Android + iOS smartphones with minimum **3 GB RAM** and network (WiFi or 4G/LTE). |
| **HW-4** | System shall leverage device **GPS** for field officer location tracking when mobile app active and location permission granted. |

### 2.4.4 Communications Interfaces

| ID | Requirement |
|---|---|
| **CI-1** | All communication between frontend clients (web + mobile) and FastAPI backend shall use **HTTPS with TLS 1.3**. |
| **CI-2** | Real-time alert delivery between backend and web dashboards shall use **WebSocket via Socket.IO** with auto-reconnection on drop. |
| **CI-3** | RTSP streams from cameras shall be received over local network. **Stream health monitored every 30 seconds** via background asyncio task. |
| **CI-4** | Inter-service communication between AI pipeline container and API container shall use **localhost HTTP** for minimal latency. |
| **CI-5** | All API keys + sensitive credentials shall be stored in **environment variables or Docker secrets**. **No credentials hardcoded.** |
| **CI-6** | System shall gracefully handle network failures: WebSocket auto-reconnects, mobile app queues updates in AsyncStorage, **stream reconnect loop retries every 3 seconds**. |

---

## Appendix — Use Case Diagram References

| Figure | Description |
|---|---|
| Figure 1 | Use Case Diagram — Surveillance Operator |
| Figure 2 | Use Case Diagram — Police Dispatch Officer |
| Figure 3 | Use Case Diagram — Field Officer |
| Figure 4 | Use Case Diagram — System Administrator |
| Figures 5–44 | Mockups M1–M40 (referenced inline above per section) |
