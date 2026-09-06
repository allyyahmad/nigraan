# Nigraan — Software Design Specification (SDS)

> ## ⛔ SUPERSEDED — DO NOT USE AS A SOURCE OF TRUTH
>
> This is the extracted Chapter 3 of `Nigraan_SDS_v2_M13.docx`, kept only as a historical record.
> **The current document is `docs/SDS_UPDATE_PLAN.md` — always read the version in the repository.**
>
> This is the **source** the Word SDS deliverable is being rewritten *from*, not a description of the current design. `SDS_UPDATE_PLAN.md` lists every change needed to produce v3.
>
> Nothing in `archive/` is maintained. Where it disagrees with `docs/`,
> `docs/` is correct and this file is simply out of date. See the root
> `README.md` for the current document chain.

> **Document:** Software Design Specification
> **Version:** 2.0
> **Source:** `Nigraan_SDS_v2_M13.docx` (extracted 2026-05-04)
> **Scope:** Chapter 3 — Design and Architecture
> **Purpose:** Compact markdown source for Nigraan's design and architecture, suitable for downstream context-window-efficient referencing in subsequent FYP documents (SRS_MODULES_v2, WORKFLOW_v2, EVAL_PLAN, PILOT_PLAN).

---

# Chapter 3: Design And Architecture

This chapter presents the high-level architectural design of the Nigraan AI-Assisted Surveillance System. It integrates the conceptual system architecture, architectural design patterns, and design models to provide a comprehensive understanding of how the system is structured and implemented. It also includes data design and a data dictionary for full system clarity.

## 3.1 System Architecture Overview

The system architecture of Nigraan provides a macro-level view of how the platform functions as an integrated AI-assisted crime detection and police decision support system. It outlines all major components involved — Video Ingestion Workers, AI Crime Detection Pipeline, Person Re-Identification Engine, Triage Agent, Evidence Storage, Incident Lifecycle Manager, Operator Surveillance Dashboard, Police Command Dashboard, Field Officer Mobile App, Analytics Engine, AI Chatbot, and System Administration Panel — working together to detect crimes in real time and coordinate law enforcement response.

The architecture emphasizes:

- Clear separation of responsibilities across the AI processing layer, FastAPI backend, React.js dashboards, and React Native mobile app.
- Reliable real-time communication through WebSocket (Socket.IO) and REST APIs over HTTPS.
- Efficient AI inference for real-time CCTV crime detection using ONNX Runtime on GPU.
- Secure handling of sensitive law enforcement data and evidence with role-based access control.
- Scalability and modular growth, allowing new cameras, crime classes, or analytics modules to be added without restructuring the core pipeline.

Because Nigraan integrates multiple intelligent features — AI-assisted crime detection, Person Re-Identification, suspect trail construction, real-time dispatch coordination, crime analytics, and a natural language chatbot — the architecture combines React.js browser dashboards, a React Native mobile app, a FastAPI backend, GPU-accelerated AI workers, and cloud object storage to ensure consistent availability, accurate detections, and smooth multi-user operation across operators, police officers, and field personnel.

### 3.1.1 Purpose

The purpose of this architectural overview is to provide a high-level understanding of how Nigraan is structured and how its major components interact as a unified crime detection and law enforcement decision support system.

This includes:

- Showing where each module (Video Ingestion, AI Detection Pipeline, Person Re-ID, Evidence Capture, Incident Lifecycle, Operator Dashboard, Police Dashboard, Analytics, Chatbot, Mobile App, System Administration) resides within the system.
- Identifying the technologies used at each layer, including the React.js client, FastAPI backend, AI/ML processing workers, PostgreSQL database, Redis, and MinIO/S3 object storage.
- Explaining how data flows between the live RTSP camera feeds, AI gatekeeper, ONNX inference model, triage agent, dashboards, and field officer mobile app.
- Clarifying how the crime detection model, person Re-ID engine, and AI chatbot work together to generate actionable law enforcement intelligence.
- Highlighting security practices such as JWT authentication, role-based access control, encrypted RTSP URLs, pre-signed evidence URLs, and immutable audit logging.

This conceptual view enables stakeholders — students, supervisors, evaluators, and developers — to clearly understand Nigraan's overall structure, interactions, and technology organization before examining detailed design models in later sections.

## 3.2 Conceptual Architecture Diagram

Figure 3.1 presents the eight-layer conceptual architecture of Nigraan. Each layer is described with its key components and responsibilities. Data and control flow downward from cameras through AI layers to clients, while real-time events propagate upward via WebSocket and Redis Pub/Sub.

**Figure 3.1: Nigraan Conceptual Architecture Diagram (Eight-Layer Stack)**

**Table 3.1: System Architecture Component Description**

| Component | Description | Technology Used | Security Mechanism |
|---|---|---|---|
| Frontend Dashboards | Web-based interfaces for surveillance operators and police dispatch officers to view alerts, evidence, suspect trails, analytics, and manage dispatch. | React.js, Leaflet.js, HLS.js, Socket.IO, Chart.js | TLS 1.3, JWT Auth Guard, Role-based UI rendering |
| Mobile App (Field Officers) | React Native mobile application delivering real-time push notifications, incident details, video evidence, and offline-resilient status updates to field personnel. | React Native, Firebase FCM, AsyncStorage | HTTPS, JWT, FCM token validation |
| Backend API | FastAPI application handling all business logic including authentication, triage routing, notification dispatch, chatbot processing, analytics queries, and PDF report generation. | FastAPI (Python), Socket.IO, Uvicorn, Celery | JWT authentication, Rate limiting, Input validation |
| AI Video Processing Pipeline | Continuously processes RTSP frames through low-light enhancement, three-stage gatekeeper filtering, and C3D/SlowFast ONNX model inference for crime detection. | OpenCV, YOLOv8n, PyTorch, ONNX Runtime, FFmpeg | Internal container network, no external exposure |
| Person Re-ID Engine | Extracts 512-dimensional appearance embeddings from person crops using OSNet-x0.25 and builds chronological suspect trails across all cameras. | OSNet-x0.25 (TorchReID), scipy, PostGIS | Appearance embeddings only — no biometric storage |
| Task Queue | Celery workers handle asynchronous evidence extraction, multi-channel notification dispatch, scheduled analytics, and PDF report generation. | Celery, Redis Pub/Sub, Beat Scheduler | Internal network only, Redis AUTH password |
| Primary Database | Stores all incidents, cameras, users, person sightings, incident events, notifications, and audit logs with full referential integrity. | PostgreSQL 15 + PostGIS extension | RBAC, AES-256 encryption at rest (AWS RDS) |
| Cache / Message Queue | Manages priority alert queues, person registry hot cache, WebSocket pub/sub channels, and rate-limit counters. | Redis 7 | Redis AUTH password, ElastiCache in production |
| Object Storage | Stores all video evidence clips, keyframe snapshots, suspect trail thumbnails, and PDF incident reports with secure access. | MinIO (dev) / AWS S3 (production) | Private bucket, pre-signed URLs (1-hour expiry), 90-day lifecycle |
| Notification Services | Dispatches SMS alerts to duty stations, email notifications with evidence snapshots, and FCM push notifications to field officer devices. | Twilio SMS, SendGrid Email, Firebase FCM | API key encryption, delivery audit logging |
| AI Chatbot | Enables natural language querying of the incident database using LangChain SQL agent and Google Gemini with strict read-only SQL enforcement. | LangChain, Google Gemini API, PostgreSQL read-only conn | Read-only connection, query whitelisting, rate limiting |
| Deployment Infrastructure | Containerised production platform with GPU support for AI workers and CDN for static assets. | Docker Compose, AWS EC2/RDS/S3/CloudFront | Isolated containers, AWS VPC, HTTPS-only endpoints |
| Admin Panel (M13) | Web-based administration interface providing system administrators with unified control over user accounts, camera registry, AI pipeline configuration, audit log review, and system health monitoring. | React.js Admin Panel, FastAPI /admin/* routes, AdminService | role=ADMIN JWT guard on all routes, AuditLog on every write, AES-256 for RTSP URLs |

## 3.3 Architecture Style / Pattern

The Nigraan system adopts a Layered (N-Tier) Architecture at the macro level, combined with a Client-Server pattern for frontend-to-backend communication and an Event-Driven approach for real-time alert propagation. This architectural style is chosen to ensure clear separation of responsibilities, enhance maintainability, scalability, and security, and to align perfectly with the system components: the browser dashboards, mobile app, FastAPI backend, AI processing workers, task queue, and data storage layers.

### 3.3.1 Justification for Choosing Layered Architecture with Event-Driven Communication

- Clear Separation of Concerns

The client layer (React.js dashboards, React Native app) handles user interface, interaction, and presentation logic, while the server (FastAPI backend) is responsible for business logic, AI triage, community management, and data management. This separation simplifies development and allows independent evolution of client and server components.

- Layered Backend Structure

Internally, the backend follows a layered architecture comprising the API layer, business logic/service layer (including AI triage, notification dispatcher, and analytics engine), data access layer, and infrastructure layer. This modularisation improves maintainability by isolating changes within each layer without impacting others.

- Scalability

The architecture enables horizontal scaling of specific backend layers such as AI inference workers or the Celery task queue independently of the FastAPI API server or React.js frontends. New cameras or AI model updates can be deployed by scaling worker containers without touching the web layer.

- Event-Driven Real-Time Communication

Redis Pub/Sub and Socket.IO provide the real-time event backbone. When the AI pipeline produces a verified incident, the event propagates from the Triage Agent through Redis to Socket.IO, broadcasting simultaneously to Operator and Police dashboards without point-to-point coupling.

- Security

Centralizing critical business logic and data access within the FastAPI backend allows consistent enforcement of JWT authentication, role-based route guards, and secure API communication. Sensitive evidence files are stored in private S3 buckets accessible only via pre-signed URLs, reducing the attack surface.

- Integration with AI Pipeline

The AI processing layer manages RTSP stream ingestion, frame preprocessing, gatekeeper filtering, ONNX model inference, and Re-ID tracking in isolated Celery workers, abstracting these details away from the API layer and ensuring unified alert creation and evidence capture.

### 3.3.2 Layer Description and Component Mapping

**Table 3.2: Layer Description — Nigraan Layered Architecture**

| Layer / Component | Description | Technologies Used | Role / Responsibilities |
|---|---|---|---|
| Presentation Layer | User-facing browser and mobile interfaces | React.js (Operator & Police Dashboards), React Native (Mobile App), HLS.js, Leaflet.js | Displays live feeds, alert queues, incident maps, evidence panels, suspect trails, analytics charts, and mobile push notifications. |
| API Gateway Layer | Public interface through which all clients communicate with the server | FastAPI (REST + WebSocket via Socket.IO) | Receives requests, validates JWTs, enforces role-based route guards, routes to correct service layer, returns structured JSON responses. |
| Business Logic / Service Layer | Core workflows and system orchestration | FastAPI Services, Triage Agent, NotificationService, AnalyticsEngine, ChatbotService, PDFBuilder | Handles authentication, alert triage, evidence dispatch, notification delivery, chatbot processing, analytics computation, and PDF generation. |
| AI / ML Processing Layer | Machine learning inference and frame analysis | OpenCV, YOLOv8n, PyTorch, ONNX Runtime (C3D/SlowFast), OSNet-x0.25 (Re-ID) | Ingests RTSP frames, runs gatekeeper pipeline, performs temporal crime detection inference, extracts Re-ID embeddings, builds suspect trails. |
| Async Task Queue Layer | Background and scheduled task execution | Celery, Redis Pub/Sub, Celery Beat | Executes evidence clip extraction, multi-channel notification dispatch, risk score refresh, and scheduled PDF report generation asynchronously. |
| Data Access Layer | Persistent structured and unstructured data storage | SQLAlchemy ORM, Redis Client, MinIO/S3 Client, PostGIS spatial queries | Stores incidents, persons, cameras, audit logs, evidence files, analytics data, and person embedding registry. |
| Security Layer | Authentication, authorisation, and safe data handling | JWT (HS256), bcrypt, HTTPS/TLS 1.3, Redis token blacklist | Performs secure login, token generation, account lockout, role enforcement, immutable audit logging, and encrypted RTSP URL storage. |
| Deployment & Infrastructure Layer | Hosting and runtime environment | Docker Compose (dev), AWS EC2 t3.large (API), AWS EC2 g4dn.xlarge (GPU/AI), AWS RDS, CloudFront CDN | Manages container isolation, GPU inference scaling, load balancing, CI/CD deployment, and CDN for static dashboard assets. |

### 3.3.3 Architecture Diagram

Figure 3.2 illustrates the complete Nigraan layered architecture from the CCTV camera layer at the bottom through the AI processing stack, FastAPI backend, task queues, and data stores, up to the client dashboards and mobile app at the top.

**Figure 3.2: Nigraan Layered Architecture Diagram**

### 3.3.4 Component Interaction

The layered architecture supports a structured dependency flow where higher-level interfaces rely on lower-level abstractions:

- User Interaction (Presentation Layer)

Client inputs are captured in the React.js dashboards and React Native mobile app through components such as the AlertQueuePanel, IncidentMapView, and EvidencePlayer, which delegate complex operations to FastAPI REST endpoints and WebSocket handlers. The Admin Panel (M13) provides administrators with CRUD forms for user management, camera registry, and AI configuration, all communicating exclusively with the FastAPI /admin/* route group.

- Business Logic (Service Layer)

The FastAPI service layer manages application state and processing, utilizing the TriageAgent, AuthService, NotificationService, and AnalyticsEngine to handle incident workflows, user authentication, alert dispatch, and data aggregation.

- AI Processing (AI/ML Layer)

The GatekeeperPipeline and CrimeDetectionModel classes process frames asynchronously in Celery workers, feeding inference results back to the TriageAgent via Redis priority queues. The ReIDEngine runs in parallel, continuously building suspect trails.

- Data & Infrastructure (Data Layer)

Foundational data resides in PostgreSQL 15 (incidents, persons, cameras, audit logs), Redis 7 (queues, hot registry, pub/sub), and MinIO/AWS S3 (video clips, snapshots, PDFs). External integrations include Firebase FCM for push notifications, Twilio for SMS, SendGrid for email, and Google Gemini API for chatbot responses.

## 3.4 Design Models

This section presents the design models for the Nigraan system. These models illustrate the structure, behavior, and interactions of the system using an Object-Oriented Development (OOD) approach. The focus is on core workflows and critical processes, rather than trivial operations such as Login, Logout, or Profile edits. Each diagram includes a description of its purpose, key elements, and contribution to the overall system.

### 3.4.1 Class Diagrams

**Purpose**

The class diagram represents the static structure of the Nigraan system. It illustrates the main classes, their attributes, methods, and relationships including composition and associations. This diagram provides a blueprint for the system's object-oriented design and serves as a reference for developers and evaluators, ensuring modularity, maintainability, and scalability across all 13 modules.

**Key Classes**

The class diagrams of Nigraan identify core classes grouped into two categories: Core Domain Entity Classes (database-mapped) and Service/Controller Classes (business logic). Each class encapsulates data, behavior, and inter-module interactions.

- Core Domain Entity Classes

**Figure 3.3a: Class Diagram — Incident (Core Entity, M06)**

**Figure 3.3b: Class Diagram — Camera (Core Entity, M02)**

**Figure 3.3c: Class Diagram — User (Core Entity, M01)**

**Figure 3.3d: Class Diagram — PersonSighting (Core Entity, M04)**

- Service / Controller Classes

**Figure 3.3e: Class Diagram — GatekeeperPipeline (Service, M03)**

**Figure 3.3f: Class Diagram — CrimeDetectionModel (Service, M03)**

**Figure 3.3g: Class Diagram — ReIDEngine (Service, M04)**

**Figure 3.3h: Class Diagram — AnalyticsEngine (Service, M09)**

**Figure 3.3i: Class Diagram — ChatbotService (Service, M12)**

**Figure 3.3j: Class Diagram — AdminService (Service, M13)**

Contribution: The class diagrams ensure all entities and their relationships are well-defined, supporting a modular and extensible design. They clearly show inheritance hierarchies, compositions, and associations, helping developers implement system logic consistently while maintaining high cohesion and low coupling across all 13 Nigraan modules.

### 3.4.2 Activity Diagrams

**Purpose**

The purpose of activity diagrams in the Nigraan system is to illustrate the dynamic workflow of key processes such as AI crime detection, operator alert verification, police dispatch coordination, person re-identification trail construction, and chatbot query processing. These diagrams visualize the flow of actions between cameras, AI workers, FastAPI backend, operator and police dashboards, and field officer mobile apps. Activity diagrams clearly demonstrate the sequence of steps, decisions, validations, and automated system responses involved in each Nigraan module.

**Contribution**

Activity diagrams significantly contribute to Nigraan's system design by modelling the procedural flow of major operations, such as:

- Processing live RTSP frames through the multi-stage AI gatekeeper and ONNX crime detection model.
- Routing candidate alerts through the triage agent to the operator verification queue.
- Coordinating police dispatch and field officer response via WebSocket, FCM, and REST status updates.
- Building chronological suspect trails from parallel Re-ID detections across all cameras.
- Processing natural language crime intelligence queries through LangChain and Google Gemini.

**Activity Diagram 1 — AI Crime Detection Pipeline (M03)**

Purpose: This activity diagram outlines the complete multi-stage AI processing pipeline from RTSP frame ingestion through three-stage gatekeeper filtering, ONNX model inference, triage classification, and evidence capture dispatch.

**Figure 3.4: Activity Diagram — AI Crime Detection Pipeline**

**Activity Diagram 2 — Operator Alert Verification (M07)**

Purpose: This flowchart captures the human-in-the-loop verification step where the surveillance operator reviews AI-generated alerts, examines pre-incident video evidence, inspects the suspect trail, and makes the VERIFY or DISMISS decision.

**Figure 3.5: Activity Diagram — Operator Alert Verification**

**Activity Diagram 3 — Police Dispatch and Field Officer Coordination (M08, M11)**

Purpose: This diagram describes the complete response lifecycle from the moment a verified incident appears on the Police Command Dashboard through police dispatch, field officer mobile app notification, on-scene status updates, and final incident resolution with PDF report generation.

**Figure 3.6: Activity Diagram — Police Dispatch & Field Officer Coordination**

**Activity Diagram 4 — Person Re-Identification and Trail Construction (M04)**

Purpose: This diagram covers the 24/7 parallel Re-ID tracking workflow operating independently of crime detection, building suspect trail records retrieved when any incident fires.

**Figure 3.7: Activity Diagram — Person Re-ID & Suspect Trail Construction**

**Activity Diagram 5 — Admin User and Camera Management (M13)**

Purpose: This diagram describes the two most critical administrative workflows in M13 — creating a new user account and registering a new camera — showing how the Admin Panel orchestrates CRUD operations, input validation, encryption, and audit logging.

**Figure 3.8: Activity Diagram — Admin User & Camera Management**

**Activity Diagram 6 — Admin AI Configuration and Audit Log Review (M13)**

Purpose: This diagram covers two more M13 workflows — updating AI pipeline runtime configuration parameters and reviewing/exporting the system audit log.

**Figure 3.9: Activity Diagram — Admin AI Config & Audit Log Review**

### 3.4.3 Sequence Diagrams

**Purpose**

The purpose of sequence diagrams in the Nigraan system is to illustrate how different system components interact over time to complete major workflows. These diagrams show the flow of messages and interactions between cameras, AI workers, the FastAPI backend, Redis, PostgreSQL, object storage, dashboards, and the field officer mobile app.

**Contribution**

Sequence diagrams contribute to the Nigraan system design by:

- Demonstrating the order of interactions between RTSP cameras, AI processing workers, backend services, data stores, and client dashboards.
- Clarifying the responsibilities of each component during multi-step workflows such as crime detection, evidence capture, and dispatch coordination.
- Helping developers understand request propagation — how a camera frame becomes a verified police dispatch event.
- Providing a clear reference for mapping AI detections through triage, operator verification, police dispatch, and field officer resolution.

**Sequence Diagram 1 — User Authentication and Role-Based Routing (M01)**

Purpose: Traces the complete login flow from form submission through JWT issuance and role validation to redirection to the correct role-specific dashboard, including the failed-login account lockout mechanism.

**Figure 3.8: Sequence Diagram 1 — User Authentication and Role-Based Routing**

**Sequence Diagram 2 — End-to-End AI Incident Alert Creation (M02, M03, M05, M06, M07)**

Purpose: Core AI pipeline sequence tracing a crime detection event from RTSP frame arrival through gatekeeper filtering, ONNX inference, triage, evidence capture, and real-time alert delivery to the Operator Dashboard.

**Figure 3.9: Sequence Diagram 2 — End-to-End AI Incident Alert Creation**

**Sequence Diagram 3 — Operator Evidence Review and Alert Verification (M07, M06, M04)**

Purpose: Traces the human-in-the-loop verification step from when the operator opens an alert through video evidence and suspect trail review to the VERIFY or DISMISS decision.

**Figure 3.10: Sequence Diagram 3 — Operator Evidence Review and Verification**

**Sequence Diagram 4 — Police Dispatch and Field Officer Response (M08, M11, M06)**

Purpose: Traces the complete police response lifecycle from a verified incident appearing on the Police Command Dashboard through dispatch, field officer mobile notification, field status updates, and PDF report generation.

**Figure 3.11: Sequence Diagram 4 — Police Dispatch and Field Officer Response**

**Sequence Diagram 5 — Person Re-Identification and Suspect Trail (M04)**

Purpose: Shows the 24/7 continuous parallel Re-ID workflow that operates independently across all cameras, building suspect trail records retrieved when incidents fire.

**Figure 3.12: Sequence Diagram 5 — Person Re-ID and Suspect Trail Construction**

**Sequence Diagram 6 — AI Chatbot Natural Language Query (M12)**

Purpose: Traces a chatbot query from natural language input through LangChain SQL generation, read-only PostgreSQL execution, Gemini formatting, rate limiting, and audit logging.

**Figure 3.13: Sequence Diagram 6 — AI Chatbot Crime Intelligence Query**

**Sequence Diagram 7 — Admin Creates User and Registers Camera (M13)**

Purpose: Traces the two primary M13 admin workflows end-to-end — creating a new user account with role assignment and registering a new CCTV camera in the system — showing all validation, encryption, database writes, and audit logging steps.

**Figure 3.14: Sequence Diagram 7 — Admin User Creation & Camera Registration (M13)**

**Sequence Diagram 8 — Admin Reviews Audit Logs and Updates AI Config (M13)**

Purpose: Traces the admin audit log review and export workflow, and the AI pipeline runtime configuration update sequence showing Redis config propagation to active Celery workers.

**Figure 3.15: Sequence Diagram 8 — Admin Audit Log Review & AI Config Update (M13)**

### 3.4.4 State Transition Diagrams

**Purpose**

The purpose of state transition diagrams in the Nigraan system is to represent how each module behaves as it moves through different states based on AI detections, operator actions, police decisions, and field officer updates. These diagrams visually capture the lifecycle of core features such as the incident response workflow, camera stream health, and chatbot query session.

**Contribution**

State transition diagrams contribute to the design and understanding of Nigraan by:

- Visualizing module lifecycles: They outline all states — Pending, Verified, Dismissed, Dispatched, En Route, On Scene, Resolved — and transitions between them.
- Clarifying event-driven behavior: They show which triggers (operator VERIFY, police DISPATCH, field officer ON SCENE) cause transitions.
- Ensuring predictable behavior: They verify that the incident state machine behaves consistently for all user roles across all scenarios.
- Supporting synchronization: They ensure smooth coordination between the Operator Dashboard (M07), Police Dashboard (M08), Mobile App (M11), and the Incident Lifecycle manager (M06).

**State Transition Diagram 1 — Incident Lifecycle (M06)**

Purpose: Illustrates the complete end-to-end lifecycle of a Nigraan incident from AI detection through operator verification, police dispatch, field officer response, and final resolution. The state machine enforces role-based guards at each transition.

**Figure 3.14: State Transition Diagram — Incident Lifecycle (M06)**

The state machine enforces business rules with role-based guards: only Surveillance Operators (M07) can transition PENDING → VERIFIED or DISMISSED; only Police Dispatch Officers (M08) can issue DISPATCHED transitions; only Field Officers authenticated via the mobile app (M11) can set EN_ROUTE, ON_SCENE, or RESOLVED. All transitions produce an incident_events audit row with actor_id and timestamp, powering the automatic SLA calculation displayed in the Police Dashboard Response Log Tab.

**State Transition Diagram 2 — Camera Stream Health (M02)**

Purpose: Illustrates how a CCTV camera stream transitions between health states, including the automated reconnection workflow and alert generation on prolonged outage.

**Figure 3.15: State Transition Diagram — Camera Stream Health (M02)**

**State Transition Diagram 3 — User Authentication Session (M01)**

Purpose: Illustrates the user authentication session lifecycle, including JWT token states, failed-login lockout mechanism, and forced session termination.

**Figure 3.16: State Transition Diagram — User Authentication Session (M01)**

**State Transition Diagram 4 — AI Chatbot Query Session (M12)**

Purpose: Illustrates the state lifecycle of a single chatbot query request, including rate limit checking, SQL validation, and error recovery.

**Figure 3.17: State Transition Diagram — AI Chatbot Query Session (M12)**

**State Transition Diagram 5 — Admin User Account Lifecycle (M13)**

Purpose: Illustrates the lifecycle of a user account managed through the M13 Admin Panel, covering account creation, activation, lockout, admin unlock, deactivation, and reactivation states.

**Figure 3.21: State Transition Diagram — Admin User Account Lifecycle (M13)**

**State Transition Diagram 6 — Admin Camera Registry Lifecycle (M13)**

Purpose: Illustrates the lifecycle of a camera registered through the M13 Admin Panel, including initial registration, stream connection states, degraded performance, admin deactivation, and reactivation.

**Figure 3.22: State Transition Diagram — Admin Camera Registry Lifecycle (M13)**

## 3.5 Data Design

The Nigraan system transforms its law enforcement information domain into structured and unstructured data entities to ensure efficient storage, retrieval, and processing. The data design focuses on modelling core entities, defining their attributes, organizing them into optimal storage locations, and supporting the system's AI-driven crime detection, real-time alert management, evidence preservation, analytics, and chatbot intelligence.

- Data Storage and Organization

Nigraan uses a combination of relational databases, cloud object storage, and in-memory services to manage both structured and unstructured data:

- Relational Database (PostgreSQL 15 + PostGIS)
- Stores all structured data including incidents, cameras, users, person sightings, incident events, notifications, area risk scores, model evaluations, audit logs, and chatbot queries.
- PostGIS extension enables geospatial queries — GPS-based camera queries, haversine distance calculations for Re-ID feasibility checks, and crime heatmap grid aggregations.
- Normalised to Third Normal Form (3NF) ensuring data consistency, efficient queries, and referential integrity across all 10 primary tables.
- Object Storage (MinIO / AWS S3)
- Stores unstructured and large binary files: 30-second pre-incident video clips, keyframe snapshots, suspect trail thumbnails, PDF incident reports, and scheduled summary reports.
- All URLs served to clients are pre-signed with 1-hour expiry, ensuring evidence files are never publicly accessible without authentication.
- 90-day S3 lifecycle policy automatically purges video clips while PostgreSQL incident metadata is retained indefinitely for analytics.
- In-Memory Storage (Redis 7)
- Manages live priority alert queues (Redis Sorted Set by confidence score), person registry hot cache (Redis Hash), WebSocket pub/sub channels, and per-user chatbot rate-limit counters.
- Ensures sub-millisecond lookup for Re-ID embedding matching and O(1) alert priority retrieval without PostgreSQL round-trips.

- Major Data Entities

**Table 3.3: Major Data Entities**

| Entity | Attributes / Fields | Storage Location | Description |
|---|---|---|---|
| Incident | incident_id, crime_type, confidence, camera_id, person_id, detection_time, priority, status, pre_clip_path, snapshot_path, operator_id, field_officer_id, verified_at, resolved_at | PostgreSQL (incidents table) | Central fact table — one row per AI-detected or manually reported crime event with full lifecycle tracking. |
| Camera | camera_id, name, rtsp_url (encrypted), gps_lat, gps_lng, zone, frame_rate, skip_interval, status, last_heartbeat, installation_date | PostgreSQL (cameras table) | Registry of all CCTV cameras with stream metadata, GPS coordinates, and health status. |
| User | user_id, full_name, email, password_hash, role, badge_number, station, is_active, fcm_token, failed_attempts, locked_until, last_login | PostgreSQL (users table) | All system accounts across Operator, Police, Field Officer, and Admin roles with security metadata. |
| PersonSighting | sighting_id, person_id, camera_id, timestamp, snapshot_path, embedding_path, bbox_x/y/w/h, cosine_score, is_new_identity, incident_id | PostgreSQL (person_sightings) | Every Re-ID detection event — builds chronological suspect trails across camera network. |
| IncidentEvent | event_id, incident_id, event_type, actor_id, actor_role, timestamp, notes, prev_status, new_status, ip_address | PostgreSQL (incident_events) | Immutable append-only audit trail of all incident status transitions with actor attribution. |
| Notification | notif_id, incident_id, channel, recipient, template_id, sent_at, delivered_at, status, retry_count, error_code, provider_ref | PostgreSQL (notifications) | Log of all outbound alerts (SMS, email, FCM) with delivery status and provider references. |
| AreaRiskScore | zone, score_date, incident_count, severity_weight, risk_level, updated_at | PostgreSQL (area_risk_scores) | Daily-refreshed risk scores per monitored zone computed by AnalyticsEngine. |
| ModelEvaluation | eval_id, run_date, crime_class, precision, recall, f1_score, support, confusion_matrix_path | PostgreSQL (model_evaluations) | Batch evaluation metrics per crime class stored after each model test run for M10 dashboard. |
| AuditLog | log_id, user_id, action, ip_address, timestamp, details (JSONB) | PostgreSQL (audit_logs) | Immutable log of all authentication events and administrative actions. |
| ChatbotQuery | query_id, user_id, question_text, generated_sql, result_rows, timestamp, is_blocked | PostgreSQL (chatbot_queries) | Audit trail of all chatbot interactions for rate limiting enforcement and security review. |
| Video Evidence | pre_incident.mp4, trigger_frame.jpg (per incident_id) | MinIO / AWS S3 — /clips/{incident_id}/ | 30-second pre-incident video clips and trigger-frame keyframe snapshots. |
| Trail Thumbnails | Per-sighting .jpg crops (per person_id, camera_id, timestamp) | MinIO / AWS S3 — /trail_thumbs/{person_id}/ | Individual person crop thumbnails for suspect trail timeline rendering. |
| PDF Reports | incident_report.pdf, weekly_summary.pdf, monthly_summary.pdf | MinIO / AWS S3 — /reports/{incident_id}/ and /reports/scheduled/ | Generated police incident reports and scheduled analytics summaries. |

- Data Flow and Processing

**Table 3.4: Data Flow and Processing**

| Process / Action | Source | Destination | Data Stored / Processed |
|---|---|---|---|
| AI Crime Detection | CCTV RTSP Stream → AI Pipeline | Redis Queue → PostgreSQL incidents | crime_type, confidence, camera_id, timestamp, bounding boxes, priority |
| Evidence Capture | FrameBuffer (RAM) → Celery Worker | MinIO / AWS S3 → PostgreSQL update | 30s video clip, trigger frame snapshot; S3 paths written to incident record |
| Real-Time Alert Push | TriageAgent → Redis Pub/Sub | Socket.IO → Browser Dashboards | Alert payload: incident_id, crime_type, priority, camera_name, confidence |
| Person Re-ID Trail | Camera feeds → OSNet model | Redis registry → PostgreSQL person_sightings | 512-d embeddings, sighting records, GPS-ordered trail data |
| Operator Verification | Operator Dashboard → FastAPI API | PostgreSQL incidents + incident_events | VERIFY/DISMISS action, operator_id, notes, status transition, audit event |
| Police Dispatch | Police Dashboard → FastAPI API | PostgreSQL update → FCM → Mobile App | field_officer_id, dispatch_officer_id, status=DISPATCHED, FCM push payload |
| Field Status Updates | Mobile App → FastAPI API | PostgreSQL → Redis Pub/Sub → Police Dashboard | EN_ROUTE/ON_SCENE/RESOLVED status, field_officer_id, device_timestamp |
| Crime Analytics | PostgreSQL aggregate queries | Redis cache → React.js Chart.js | Crime heatmap grids, temporal trends, area risk scores, response time SLA stats |
| Chatbot Query | Browser input → FastAPI → LangChain | PostgreSQL (read-only) → Google Gemini | NL question, generated SQL, result rows, plain English answer, audit log |
| Scheduled Reports | Celery Beat scheduler | AnalyticsEngine → S3 → SendGrid Email | Weekly/monthly PDF summaries emailed to station commanders with S3 download link |
| Admin User CRUD | Admin Panel (M13) → FastAPI /admin/users | PostgreSQL — users → audit_logs | New user record, bcrypt-hashed password, role assignment, CREATED_USER audit event |
| Admin Camera CRUD | Admin Panel (M13) → FastAPI /admin/cameras | PostgreSQL — cameras → StreamManager | Encrypted RTSP URL, camera metadata, zone assignment, REGISTERED_CAMERA audit event |
| Admin AI Config Update | Admin Panel (M13) → FastAPI /admin/ai-config | Redis config store → GatekeeperPipeline workers | Updated confidence thresholds, gatekeeper params; UPDATED_AI_CONFIG audit event |
| Admin Audit Export | Admin Panel (M13) → FastAPI /admin/audit-logs/export | PostgreSQL — audit_logs → CSV download | Filtered audit log rows exported as UTF-8 CSV; EXPORTED_AUDIT_LOGS event written |

- Data Security

Nigraan ensures full protection of sensitive law enforcement data through:

- Encryption
- AES-256 encryption for data at rest (AWS RDS PostgreSQL, S3 bucket server-side encryption).
- TLS 1.3 for all data in transit between clients, FastAPI, and external APIs.
- RTSP camera URLs encrypted using application-level AES-256 before storage in PostgreSQL.
- Access Control
- JWT role-based access control with HS256 signing enforced at every FastAPI route.
- Role guards: OPERATOR cannot access police dispatch endpoints; FIELD_OFFICER cannot access analytics or chatbot.
- S3 bucket private — all evidence access via pre-signed URLs with 1-hour expiry.
- Authentication
- bcrypt password hashing with cost factor 12. Account lockout after 5 failed attempts for 30 minutes.
- JWT access tokens (1-hour TTL) and refresh tokens (7-day TTL) with Redis-based token blacklist on logout.
- Audit and Privacy
- All authentication events, status transitions, and admin actions logged immutably to audit_logs table.
- Chatbot queries fully logged to chatbot_queries table with generated SQL for security review.
- 90-day S3 lifecycle policy automatically purges video evidence in compliance with data retention regulations.

This secure data design ensures reliable handling of crime evidence, user records, AI-driven intelligence, and law enforcement coordination data while maintaining performance, auditability, and privacy across all Nigraan modules.
