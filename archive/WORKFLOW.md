# Nigraan — Complete System Workflow

> ## ⛔ SUPERSEDED — DO NOT USE AS A SOURCE OF TRUTH
>
> This is WORKFLOW v2.0, kept only as a historical record.
> **The current document is `docs/WORKFLOW_v2.md` — always read the version in the repository.**
>
> Its header reads "Updated Post-Evaluation Remarks", which describes a *previous* round of remarks, not the current chain.
>
> Nothing in `archive/` is maintained. Where it disagrees with `docs/`,
> `docs/` is correct and this file is simply out of date. See the root
> `README.md` for the current document chain.

**Project:** Nigraan — AI-Assisted Crime Detection & Decision Support
**Team:** Muhammad Hashir (034) · Sarwat Irum Irfani (046) · Ali Ahmad (006)
**Supervisor:** Dr. Nusrat Shaheen
**Institution:** COMSATS University Islamabad — BS Data Science 2023–2027
**Document Version:** 2.0 — Updated Post-Evaluation Remarks

---

## 1. System Overview

Nigraan is a real-time AI-assisted surveillance system that transforms passive CCTV monitoring into an active, intelligent crime detection and decision-support platform. The system ingests live RTSP video streams from CCTV cameras, runs them through a multi-stage AI pipeline, and delivers structured evidence packages to a Police Command Dashboard when verified incidents are detected.

This document describes the **complete end-to-end workflow** after incorporating all evaluation feedback, including:
- Multi-stage gatekeeper filtering
- Person Re-ID multi-camera tracking
- Adaptive video streaming
- AI chatbot integration
- Mobile app for field officers
- Full deployment and testing strategy

### 1.1 Technology Stack Summary

| Layer | Technology | Purpose |
|---|---|---|
| **AI / ML** | PyTorch, YOLOv8, OSNet Re-ID, OpenCV, ONNX Runtime | Detection, tracking, preprocessing |
| **Backend** | FastAPI (Python), Celery, Redis | API server, async task queue, caching |
| **Frontend** | React.js, Leaflet.js, HLS.js, Socket.IO | Operator & Police dashboards |
| **Mobile App** | React Native + Firebase FCM | Field officer app with push alerts |
| **Database** | PostgreSQL, Redis, MinIO / AWS S3 | Incidents, queues, video evidence |
| **Streaming** | MJPEG (dev), HLS via FFmpeg (prod) | Live camera feeds to browser |
| **Notifications** | Twilio SMS, SendGrid Email, FCM | Multi-channel alert dispatch |
| **Deployment** | Docker, Docker Compose, AWS EC2/S3 | Containerised production deployment |
| **Chatbot** | Gemini API, LangChain, FastAPI | Natural language incident queries |
| **Testing** | PyTest, Locust, Postman | Unit, load, integration testing |

---

## 2. Complete Processing Pipeline

The following stages describe every step from a raw CCTV signal to a police dispatch alert. Each stage lists what happens, why it exists, and exactly which tools implement it.

### Stage 1 — Video Ingestion

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **RTSP Connection** | Each CCTV camera broadcasts a live feed over the local network using RTSP. The backend opens a persistent connection to each camera URL (e.g., `rtsp://192.168.1.14:554/stream`) and pulls frames continuously. | OpenCV — `cv2.VideoCapture(rtsp_url)`; FFmpeg as fallback for unstable streams. |
| **Camera Registry** | Every camera has metadata in DB: Camera ID, GPS coordinates, zone/sector, installation date. Every extracted frame is tagged with Camera ID and timestamp immediately. | PostgreSQL — `cameras` table: id, location, gps_lat, gps_lng, zone, status. |
| **Stream Health Monitor** | A background process pings every camera every 30 seconds. If a stream drops, the Operator Dashboard is notified immediately and the camera tile shows an offline indicator. | Python asyncio background task; Redis status flags; WebSocket push to frontend. |
| **Rolling Frame Buffer** | Each camera maintains a **60-second circular buffer** in memory — critical for capturing the **pre-incident clip** when an alert fires. Constantly overwrites old frames. | Python `collections.deque(maxlen=fps*60)` per camera, in background thread. |

### Stage 2 — Frame Extraction & Optimisation

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Frame Skipping** | Processing every frame at 30fps is unnecessary and expensive. Pipeline processes every 2nd or 3rd frame (configurable). A fight does not start/end in a single frame — temporal context over 16 frames is what the model needs. | OpenCV frame counter — `frame_count % SKIP_INTERVAL != 0 → continue`. |
| **Resolution Downscaling** | Full HD (1920×1080) frames resized to **640×360** before processing — **9× compute reduction** with negligible accuracy impact for target crime classes. | OpenCV — `cv2.resize(frame, (640, 360))` with INTER_AREA interpolation. |
| **Frame Tagging** | Every surviving frame packaged as: `{frame: ndarray, camera_id: str, timestamp: datetime, frame_number: int}`. Metadata persists through every downstream stage. | Python `dict`, datetime module. |

### Stage 3 — Low-Light Enhancement

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Brightness Detection** | System computes mean pixel intensity of Y-channel (luminance) in YCrCb colour space. If mean < threshold (e.g., 70/255), frame flagged as low-light and routed to enhancement. | OpenCV — `cv2.cvtColor` to YCrCb; `np.mean(y_channel)`. |
| **Gamma Correction** | Applied first — lifts dark regions non-linearly via lookup table. Gamma 1.5–2.0 effective for surveillance footage. Bright regions preserved while shadows become visible. | NumPy power function via lookup table — `cv2.LUT()`. |
| **CLAHE Enhancement** | Contrast Limited Adaptive Histogram Equalisation applied to Y-channel after gamma. Unlike global hist-eq, CLAHE works on small tiles — a streetlight in one corner does not wash out the rest of the frame. | OpenCV — `cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8)).apply()`. |
| **Output** | Enhanced frame replaces original and continues identically. Flag `is_enhanced=True` added to metadata for logging. | Python in-place frame replacement; metadata flag update. |

### Stage 4 — Multi-Stage Gatekeeper (Bouncer System)

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Bouncer 1 — MOG2 Motion Check** | Background subtraction → foreground mask. Active-pixel ratio computed. **< 2%:** environmental noise (wind, lighting flicker) — drop. **> 60%:** camera shake / rain — drop. Only **2–60% motion** proceeds. | OpenCV — `cv2.createBackgroundSubtractorMOG2(history=500, varThreshold=50)`; `np.count_nonzero(fg_mask) / fg_mask.size`. |
| **Bouncer 2 — YOLOv8 Nano Person Detection** | YOLOv8n (3 MB model, ~8 ms on CPU) on frames passing Bouncer 1. Detects only **class 0 (person)**. No person → drop. Eliminates motion from animals, vehicles, environmental changes. | Ultralytics YOLOv8n — `yolo_nano(frame, classes=[0], verbose=False)`; CPU inference ~100+ FPS. |
| **Bouncer 3 — Optical Flow Chaos Score** | Farneback Optical Flow computes motion vectors per pixel inside each detected person bbox. Normal walking → consistent low-magnitude vectors all one direction. Fighting / assault → chaotic high-magnitude conflicting vectors. **Chaos = std_dev(angles) × mean(magnitude).** Below threshold → frame skipped but **NOT cleared from buffer**. | OpenCV — `cv2.calcOpticalFlowFarneback()`, `cv2.cartToPolar()`; NumPy `std`, `mean`. |
| **Frame Buffer Management** | Frames passing all three bouncers added to **16-frame sliding buffer**. Buffer cleared only when scene goes fully static (Bouncer 1 fails). Intentional — a fight builds across frames; buffer must accumulate temporal context across gatekeeper decisions. | Python list as sliding window — `frame_buffer.append()`; `frame_buffer = frame_buffer[8:]` after heavy model runs. |

### Stage 5 — AI Crime Detection Model (Heavy Model)

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Input Preparation** | When buffer holds 16 frames → stacked into tensor shape `(1, 3, 16, 224, 224)`. Pixels normalised to [-1, 1] via ImageNet mean/std. Tensor moved to GPU. | PyTorch — `torch.FloatTensor()`, `tensor.permute(3,0,1,2).unsqueeze(0)`, `tensor.to('cuda')`. |
| **Model Architecture** | C3D / SlowFast 3D-CNN processes the 16-frame sequence. 3D convolutions capture spatial features (what things look like) and temporal patterns (how things move across frames). Output: softmax over **6 classes**. | PyTorch — C3D / SlowFast trained on UCF-Crime + ExDark-augmented dark frames. **ONNX Runtime** for optimised inference deployment. |
| **Crime Classes** | Fighting, Robbery, Assault, Shooting, Intrusion, Normal. Candidate alert created **only if top class confidence > 40% and class != Normal**. | PyTorch softmax output; `torch.max()` for class + confidence. |
| **Model Output** | Candidate alert object: `{crime_type, confidence, camera_id, timestamp, trigger_frame, bounding_boxes}`. Passed to Triage Agent. | Python dataclass / dict; passed to Redis queue for Triage Agent consumption. |

### Stage 6 — Person Re-ID & Multi-Camera Tracking

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Continuous Tracking (All Cameras)** | Parallel to crime detection, YOLOv8n runs on every camera and crops every detected person from the frame. **Runs 24/7 on all cameras** — not only when incidents are suspected. | YOLOv8n bbox crops; Python multiprocessing — one process per camera. |
| **Appearance Embedding Extraction** | Each crop passed through **OSNet-x0.25** (lightweight Re-ID model). Outputs **512-dim embedding** — numerical fingerprint of appearance (clothing colour, body shape, accessories). L2-normalised to unit vector. | TorchReID — `osnet_x0_25` pretrained; `torch.no_grad()`; `embedding / embedding.norm()`. |
| **Person Registry & Matching** | New embedding compared via **cosine similarity** to all known persons. **> 0.85** → same person (sighting added to trail). **< 0.85** → new person (new entry). **Spatial-temporal feasibility check** prevents false matches: a person seen at Camera A cannot appear at Camera B 500 m away 10 seconds later. | Python dict registry; `scipy.spatial.distance.cosine`; GPS distance formula; time gap validation. |
| **Trail Construction** | Each registry entry accumulates chronological trail: `[{camera_id, timestamp, snapshot, embedding, bbox}]`. When incident fires → suspect Person ID looked up → complete trail retrieved showing every camera passed through. | PostgreSQL — `person_sightings` (person_id, camera_id, timestamp, snapshot_path); Redis hot registry cache. |
| **Evidence Compilation** | Trail formatted into timeline: snapshots, timestamps, camera locations, blind-spot gap flags. Map view draws physical path between camera GPS points showing suspect's route. | PostGIS for GPS distance queries; Python trail sorter; React frontend map path rendering via Leaflet.js. |

### Stage 7 — AI-Assisted Auto-Triage Agent

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Priority Classification** | **HIGH (≥ 90%)** — flagged to operator with red visual indicators. **MEDIUM (60–89%)** — operator review queue. **LOW (< 60%)** — silently logged, no notification. | Python business logic; Redis priority queues (`ZADD` with score = confidence for ordered retrieval). |
| **Temporal Consistency Check** | Before escalating, agent checks if same crime type detected on same camera in **last 15 seconds**. Repeated detections increase effective priority. Single isolated spike may be artefact; sustained detections are genuine. | Redis `ZRANGEBYSCORE` on recent detections sorted set; 15-second sliding window. |
| **Alert Object Creation** | Full alert record written to PostgreSQL: `{incident_id, crime_type, confidence, camera_id, timestamp, priority, person_id (from Re-ID), status: PENDING, pre_clip_path, snapshot_path}`. | PostgreSQL INSERT; UUID for incident_id; FK to `person_sightings`. |
| **Evidence Capture Trigger** | Simultaneously, Celery task dispatched to extract pre-incident clip (last 30 s from rolling buffer) + trigger snapshot to MinIO/S3. Evidence paths written back to alert record. | Celery async task; `cv2.VideoWriter` for clip extraction from deque; boto3 / MinIO client for S3 upload. |

### Stage 8 — Operator Surveillance Dashboard

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Live Camera Grid** | 16 feeds in responsive grid (4×4 default; switchable to 2×2, 3×3, fullscreen). Each tile: live MJPEG stream, camera label, status dot (green/red/yellow), active alert badge if detection in progress. **IntersectionObserver pauses off-screen tiles → ~70% bandwidth savings**. | React.js grid; MJPEG streaming via FastAPI StreamingResponse; Browser IntersectionObserver API. |
| **Adaptive Stream Quality** | Grid: **640×360 @ 10 fps** (low bandwidth). Operator click → focused: **1280×720 @ 20 fps**. Fullscreen: **1080p @ 30 fps**. Quality passed as URL query string. | OpenCV `cv2.resize()` per profile; React state-driven `src` URL with `quality=` param. |
| **Alert Queue Panel** | Real-time list sorted by priority. Each card: priority badge (red/yellow), crime type, confidence, camera, elapsed time. Action buttons per card: VERIFY, DISMISS, VIEW EVIDENCE. Counter badge shows total. | React state via Socket.IO WebSocket push from FastAPI. |
| **Active Alert Detail Panel** | Pre-incident video clip + scrub controls; key frame strip with bbox + confidence overlays; person trail thumbnails from other cameras; operator notes field; large VERIFY / DISMISS buttons. | React.js video player; Canvas overlay for bbox rendering; Socket.IO for real-time updates. |
| **Operator Actions** | **VERIFY** → status VERIFIED, forwards to Police Dashboard via WebSocket, triggers notification pipeline. **DISMISS** → marks false positive, logs dismissal with operator ID for retraining feedback. | FastAPI `PATCH /incidents/{id}/verify`; Redis pub/sub broadcasting to Police Dashboard WebSocket. |

### Stage 9 — Notification & Dispatch Pipeline

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Parallel Notification Dispatch** | On verification, three notifications fire **simultaneously** (not sequentially) via Celery parallel tasks: SMS to on-duty station, Email to duty officer with snapshot attachment, Push notification to field officer mobile app. | Celery `group()` for parallel execution — Twilio (SMS), SendGrid (Email), Firebase Cloud Messaging FCM (push). |
| **SMS Content** | Incident type, location name, GPS, incident ID, short URL to evidence page on Police Dashboard. | Twilio Python SDK — `client.messages.create()`. |
| **Email Content** | Subject: *NIGRAAN ALERT — Fighting Detected — G-9 Bazaar*. Body: full incident summary. Attachment: `trigger_snapshot.jpg`. Link: direct URL to incident detail page. | SendGrid Python SDK with attachment support. |
| **Push Notification** | Title: *Crime Alert — Fighting*. Body: *G-9 Bazaar, 23:41*. Deep link opens specific incident in mobile app directly. | Firebase Admin SDK — `messaging.send()` with data payload for deep linking. |
| **Delivery Logging** | Every delivery attempt + result (success / fail + error code) logged to `notifications` table in PostgreSQL for audit. | PostgreSQL `notifications` table; Celery task result backend. |

### Stage 10 — Police Command Dashboard

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Interactive Map View** | Leaflet.js map centred on monitored area. Camera positions = blue icons. Incident pins colour-coded (red pulsing = active, orange = dispatched, green = resolved). Pin click → quick-view popup. Officer positions as badge icons if mobile app active. Crime heatmap toggle overlay. | React.js + Leaflet.js + OpenStreetMap; PostGIS for GPS queries; WebSocket for real-time pin updates. |
| **Suspect Trail Map Path** | When incident selected → **dotted polyline** drawn on map connecting GPS coordinates of every camera the suspect was tracked through, showing physical route. | Leaflet.js `L.polyline()` with GPS from person trail; React state. |
| **Active Incidents Panel** | Simplified incident cards (no jargon): crime type, location, suspect description, time elapsed, current status. Action buttons: ACKNOWLEDGE, DISPATCH UNIT, EN ROUTE, ON SCENE, RESOLVED — each updates status with timestamp for response-time tracking. | React.js; FastAPI PATCH endpoint for status; PostgreSQL `incident_lifecycle` table. |
| **Incident Detail — Evidence Tab** | Video player with pre+post incident clip, scrubbing, frame-by-frame, fullscreen, download. Key frame strip below player. | React.js HTML5 video player; clip served from MinIO/S3 via pre-signed URLs. |
| **Incident Detail — Suspect Trail Tab** | Visual timeline showing every camera sighting before incident with thumbnails, timestamps, camera names, blind-spot gap flags. Each thumbnail clickable → plays footage from that camera at that time. | React.js timeline component; thumbnails from MinIO/S3. |
| **Incident Detail — Response Log Tab** | Chronological log: AI detection time, operator verification time, dispatch time, officer arrival time, resolution time. Auto-calculated response time metric at bottom. | PostgreSQL `incident_events` table — `event_type`, `timestamp`. |
| **PDF Report Generation** | Single button generates formal PDF: incident summary, evidence snapshots, suspect trail, response timeline. Formatted as official police document for records / court. | ReportLab / WeasyPrint; served as downloadable PDF from FastAPI endpoint. |

### Stage 11 — Mobile App: Field Officer

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Real-time Push Alerts** | On verified incident dispatch, field officers receive immediate push. Tap → deep-links directly to incident detail screen with suspect description and location. | React Native; Firebase Cloud Messaging (FCM). |
| **Incident Detail Screen** | Crime type, location on map, suspect description, video evidence (streamed from S3), current status. Designed for **glanceability** — large text, minimal taps. | React Native; `react-native-maps`; `react-native-video`. |
| **Status Updates from Field** | Officers update incident status from app: EN ROUTE, ON SCENE, RESOLVED. Each update timestamped and synced to Police Dashboard in real time. | FastAPI PATCH endpoint; WebSocket broadcast to Police Dashboard. |
| **Offline Resilience** | If network lost, status updates queued locally and synced on reconnect. Evidence clips cached on device after first load. | React Native AsyncStorage offline queue; automatic retry on reconnect. |

### Stage 12 — AI Chatbot: Crime Intelligence

| Layer | What Happens | Tools / Technology |
|---|---|---|
| **Natural Language Interface** | Both Operator and Police dashboards include persistent chatbot bar at bottom. Officers type plain English questions; chatbot responds with data-driven answers and optional charts. | React.js chat UI; FastAPI `/chatbot/query` endpoint. |
| **Query Processing with RAG** | User question → backend. LangChain constructs prompt including question + relevant schema context (table/column names). LLM (**Gemini API**) generates safe SQL. Query runs on PostgreSQL. Results formatted as plain English. | LangChain Python — LLMChain with SQL agent; Google Gemini API; PostgreSQL read-only execution. |
| **Example Queries Handled** | *How many robberies in G-9 this month?* / *Which camera has the most false positives?* / *Show all unresolved incidents from last night.* / *What time did Patrol Car 7 arrive for INC-00847?* / *Which area has the highest crime rate this week?* | LangChain SQL agent; parameterised query templates for common patterns. |
| **Safety Guardrails** | Only **SELECT** queries — INSERT, UPDATE, DELETE blocked. Responses rate-limited. All queries logged for audit. | SQL query validation layer in FastAPI before execution; Redis rate limiting. |

---

## 3. Analytics & Crime Intelligence Module

| Feature | Description | Tools |
|---|---|---|
| **Crime Heatmap** | Geographic density map of verified incidents overlaid on city map. Gradient: green (low) → red (high). Real-time updates as incidents resolved. | Leaflet.js heatmap plugin; PostGIS spatial queries aggregating incident coordinates. |
| **Temporal Trend Charts** | Bar + line charts: incident frequency by hour of day, day of week, month. Identifies peak crime windows for patrol planning. | Chart.js / Plotly; Pandas groupby aggregation on PostgreSQL data. |
| **Crime Type Breakdown** | Pie + bar charts: distribution of crime types per zone. Drill-down — click a zone to see specific breakdown. | Chart.js; React state for drill-down filtering; FastAPI aggregation endpoints. |
| **Area Risk Scoring** | Each zone gets dynamic risk score (Low / Medium / High / Critical) updated daily based on rolling 30-day history. Displayed on map as coloured zone overlay. | Python risk scoring formula — weighted sum of incident count + crime severity + recency. PostgreSQL materialised view via daily Celery scheduled task. |
| **Model Performance Dashboard** | Precision, Recall, F1 per crime class. False positive rate over time. Operator dismiss rate (proxy for FP). AI-verified vs manually-corrected comparison. | Scikit-learn metrics; Plotly time-series charts; PostgreSQL incident outcome tracking. |
| **Automated PDF Reports** | Monthly + weekly summary reports auto-generated and emailed to station commanders. Contains all charts, key stats, notable incidents. | ReportLab; Celery beat scheduler; SendGrid for dispatch. |

---

## 4. Deployment Architecture

### 4.1 Containerisation with Docker

The entire system is packaged into Docker containers managed by Docker Compose. Each service is isolated, independently deployable, and reproducible.

| Container | Contents | Exposed Port |
|---|---|---|
| **nigraan-api** | FastAPI backend — all REST + WebSocket endpoints | 8000 |
| **nigraan-ai** | AI detection pipeline — camera stream processors, Gatekeeper, Heavy Model inference | Internal only |
| **nigraan-worker** | Celery worker — evidence capture, notifications, report generation | Internal only |
| **nigraan-frontend** | React.js built static files served via Nginx | 80 / 443 |
| **postgres** | PostgreSQL 15 — primary relational DB | 5432 (internal) |
| **redis** | Redis 7 — task queue, pub/sub, hot cache | 6379 (internal) |
| **minio** | MinIO object storage — clips + snapshots | 9000 (API), 9001 (console) |

### 4.2 Cloud Deployment Architecture (AWS)

| AWS Service | Purpose | Configuration |
|---|---|---|
| **EC2 (t3.large)** | Hosts Docker containers — API, AI worker, Celery, Redis, Nginx | 2 vCPU, 8 GB RAM, Ubuntu 22.04, Docker + Docker Compose |
| **EC2 (g4dn.xlarge)** | Dedicated GPU instance for AI model inference | NVIDIA T4 GPU, 16 GB RAM — runs `nigraan-ai` only |
| **S3 Bucket** | Production video evidence storage (replaces MinIO) | Private bucket, pre-signed URLs, **lifecycle policy deletes clips after 90 days** |
| **RDS PostgreSQL** | Managed PostgreSQL — automated backups, HA | `db.t3.medium`, multi-AZ failover, daily snapshots |
| **ElastiCache Redis** | Managed Redis for Celery + pub/sub | `cache.t3.micro` |
| **CloudFront CDN** | React frontend static files with global low latency | Distribution → S3 with built React app |
| **Route 53** | DNS — domain → EC2 load balancer IP | A record `nigraan.yourdomain.com` → EC2 Elastic IP |

### 4.3 Model Serving Strategy

The AI detection model is served through **ONNX Runtime**, not raw PyTorch:

- Trained PyTorch model exported to ONNX after training.
- ONNX Runtime applies hardware-specific optimisations (graph fusion, quantisation) automatically.
- Achieves **2–3× faster inference** vs raw PyTorch with no accuracy loss.
- A FastAPI endpoint wraps the ONNX session and accepts frame batches, returning confidence scores.
- This **separates model serving from streaming pipeline** — `nigraan-ai` calls model endpoint via localhost HTTP, making the model **independently replaceable** without touching pipeline code.

### 4.4 CI/CD Pipeline

GitHub Actions automates build and deployment. On every push to `main`:
1. Python unit tests run via PyTest.
2. React frontend is built.
3. Docker images built and pushed to DockerHub.
4. EC2 pulls new images and restarts containers via Docker Compose.

This ensures the deployed version always matches the repository and eliminates manual deployment.

---

## 5. Data Storage Strategy

| Data Type | Storage | Dev Environment | Production (AWS) |
|---|---|---|---|
| Incident records, alerts, status | Relational DB | Local PostgreSQL (Docker) | AWS RDS PostgreSQL — automated backups |
| Person sightings & trails | Relational DB | Local PostgreSQL (Docker) | AWS RDS PostgreSQL with PostGIS extension |
| Camera metadata & config | Relational DB | Local PostgreSQL (Docker) | AWS RDS PostgreSQL |
| Video clips (pre/post incident) | Object Storage | Local MinIO | AWS S3 — private bucket, pre-signed URLs |
| Snapshot images (key frames) | Object Storage | Local MinIO | AWS S3 — same bucket, `/snapshots/` prefix |
| Person trail thumbnails | Object Storage | Local MinIO | AWS S3 — `/trail_thumbs/` prefix |
| Celery task queue | In-memory cache | Local Redis (Docker) | AWS ElastiCache Redis |
| WebSocket pub/sub channels | In-memory cache | Local Redis (Docker) | AWS ElastiCache Redis |
| Active alert priority queue | In-memory cache | Local Redis (Docker) | AWS ElastiCache Redis |
| Rolling frame buffer (60 s) | RAM / Memory | Python deque in-process | RAM on EC2 GPU instance — not persisted |
| Trained ML model weights | File system | Local `.pt` / `.onnx` file | EC2 EBS volume, versioned in Git LFS |
| HLS video stream chunks | Temp file system | Local `/tmp/hls/` | EC2 `/tmp/` — ephemeral, auto-deleted |
| Generated PDF reports | Object Storage | Local MinIO | AWS S3 — `/reports/` prefix, emailed via S3 URL |

---

## 6. Testing Strategy

| Test Type | What Is Tested | How | Pass Criteria |
|---|---|---|---|
| **Unit Tests** | Every preprocessing function, triage rule, API endpoint individually in isolation | PyTest — one test file per module. Mock camera inputs using saved `.mp4` clips from UCF-Crime. | **80%+ code coverage.** Zero unhandled exceptions on valid inputs. |
| **Model Evaluation** | Detection model accuracy per crime class on held-out UCF-Crime test split (never seen during training) | Scikit-learn `classification_report` — Precision, Recall, F1 per class. Confusion matrix. | **F1 > 0.70** for Fighting, Robbery, Assault. Report published in final document. |
| **Gatekeeper Validation** | What % of frames each bouncer filters — confirm heavy model runs **< 10%** of time in busy scene simulation | Inject 30-min busy street footage; log gatekeeper pass/fail counts at each stage. | Heavy model triggered on **fewer than 10%** of incoming frames. |
| **Integration Tests** | Full end-to-end flow: inject test video clip → verify alert appears on Police Dashboard → confirm evidence files saved to MinIO | Postman automated collection + Python test scripts checking DB state and MinIO after injection. | Alert reaches Police Dashboard within **5 seconds** of clip injection. Evidence files exist in MinIO. |
| **Load / Stress Tests** | Simulate 4, 8, 12, 16 concurrent RTSP streams. Measure CPU, GPU, RAM, detection latency at each level. | `Locust.io` for API load + FFmpeg simulating multiple RTSP streams. | System stable at 16 streams with detection latency **< 3 seconds**. |
| **Re-ID Accuracy Test** | Person Re-ID matching accuracy — same person detected across 3+ cameras in controlled test | Record test volunteer walking past 3 cameras; verify single Person ID assigned across all 3 sightings. | Correct trail constructed for **80%+** of test walkthroughs. |
| **UI Acceptance Tests** | Every dashboard interaction: verify flow, map pins, status updates, PDF generation, chatbot queries | Structured UAT checklist with pass/fail. Tested by team acting as operator and police officer. | **100%** of UAT checklist items pass without system errors. |

---

## 7. Team Work Division — 3 Member Justification

Each member owns a distinct engineering track. These tracks run in parallel during development and require different technical skills, justifying three separate contributors throughout the full project duration.

| Member | Track | Modules Owned | Key Deliverables |
|---|---|---|---|
| **Muhammad Hashir (034)** | AI Pipeline & Backend Core | Video Ingestion, Preprocessing, Low-Light Enhancement, Multi-Stage Gatekeeper, Crime Detection Model, ONNX Model Serving, FastAPI Backend, Unit Tests | Trained C3D model; Gatekeeper pipeline code; FastAPI REST + WebSocket server; Docker containers for AI + API |
| **Sarwat Irum Irfani (046)** | Operator Dashboard & Chatbot | User Auth, Triage Agent, Operator Surveillance Dashboard, Evidence Capture, Notification System, AI Chatbot (LangChain + Gemini), Integration Tests | React Operator Dashboard; Redis triage queues; MJPEG/HLS streaming UI; Chatbot backend + UI; Celery notification workers |
| **Ali Ahmad (006)** | Police Dashboard, Mobile App & Deployment | Police Command Dashboard, Person Re-ID & Trail System, Mobile App (React Native), Analytics Module, PDF Report Generation, Docker Deployment, AWS Architecture, Load Tests | React Police Dashboard; Leaflet map with trails; React Native mobile app; Docker Compose file; AWS deployment guide; Automated PDF reports |

---

## 8. End-to-End Flow Summary

The following table summarises the complete flow from camera to police officer dispatch in a single consolidated view.

| # | Stage | Input → Output | Where Data Lives |
|---|---|---|---|
| 1 | **Video Ingestion** | RTSP stream → Tagged raw frames + 60s rolling buffer per camera | RAM (rolling buffer); PostgreSQL (camera metadata) |
| 2 | **Frame Extraction** | Raw frames → Skipped, resized, tagged frames | RAM (in-pipeline, not persisted) |
| 3 | **Low-Light Enhancement** | Dark frames → CLAHE-enhanced frames | RAM (in-pipeline, not persisted) |
| 4 | **Multi-Stage Gatekeeper** | All frames → Only frames with chaotic human motion | RAM (frame buffer, 16 frames) |
| 5 | **Re-ID Tracking (Parallel)** | Person crops from all cameras → Person registry with chronological trails | Redis (hot cache); PostgreSQL (`person_sightings`) |
| 6 | **AI Crime Detection** | 16-frame buffer → Crime type + confidence score | RAM (model output) |
| 7 | **Auto-Triage Agent** | Candidate alert → HIGH/MEDIUM/LOW priority alert | PostgreSQL (`incidents`); Redis (priority queues) |
| 8 | **Evidence Capture** | Rolling buffer + trigger frame → Pre-incident clip + snapshot | MinIO / AWS S3 (clips + images) |
| 9 | **Operator Dashboard** | Active alerts → Operator VERIFY / DISMISS decision | PostgreSQL (incident status update) |
| 10 | **Notifications** | Verified incident → SMS + Email + Push notification | PostgreSQL (notifications log) |
| 11 | **Police Dashboard** | Verified incident → Map pin + evidence brief + suspect trail | PostgreSQL + MinIO/S3 (served to frontend) |
| 12 | **Mobile App** | Push notification → Officer updates status from field | PostgreSQL (`incident_events`) |
| 13 | **Analytics** | All verified incidents → Heatmaps + trends + risk scores | PostgreSQL (aggregation queries + materialised views) |
| 14 | **Chatbot** | Natural language query → SQL query → Plain English answer | PostgreSQL (read-only); Gemini API |
| 15 | **PDF Reports** | Incident record → Formatted downloadable PDF document | MinIO / AWS S3 (`/reports/` prefix) |

---

**NIGRAAN — Turning surveillance cameras into an active crime prevention system.**
Muhammad Hashir · Sarwat Irum Irfani · Ali Ahmad — Supervised by Dr. Nusrat Shaheen
