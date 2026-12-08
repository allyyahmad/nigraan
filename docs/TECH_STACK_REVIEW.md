# Nigraan — Tech Stack Review

> **Version:** 1.3
> **Date:** 2026-11-27
> **Status:** CURRENT — realigned to the v2.4 chain. Covers BDR-001 … BDR-009.
> **Purpose:** A complete, defensible review of every technology in the v2 doc chain — why it was chosen, what alternatives exist, and why each alternative was rejected. Use this as the panel-defence reference and as the basis for any deliberate stack swap.
> **Source-of-truth:** `IDEA.md` v1.3 · `SCOPE_v2.md` v2.3 §14 · `SRS_v2.md` v2.5 (per-module Stack lines, decisions BDR-001 … BDR-009) · `MODULES_v2.md` v2.5
> **Revision rationale:** §17.

---

## 0. How to read this document

For each technology named in the v2 docs, this page answers four questions:

1. **What it does in Nigraan** — the concrete responsibility.
2. **Why it was chosen** — rationale grounded in our constraints.
3. **Alternatives considered** — real options the team weighed.
4. **Why each alternative was skipped** — the explicit reason it lost.

Every "Why skipped" line is a sentence the team should be able to say out loud at the panel.

The constraints that drive almost every decision:

- **C1 — CPU-only inference at the edge.** No GPU at the deployment site. Anything that assumes one at *inference* time is out.
  *Note the boundary:* **training** happens off-site on Kaggle GPU (§16). That is a development-time resource and changes nothing about C1. Confusing the two is the easiest way to misread this stack.
- **C2 — Edge-primary, partition-tolerant.** Anything that requires the internet for a *core* function is out for that function. It may still appear as a connected-mode enhancement, provided the system degrades rather than stops.
- **C3 — 3-person FYP team over ~6 months.** Anything whose learning curve costs more than the value it adds is out.
- **C4 — Cost ≤ PKR 250,000 per site, no recurring fees.** Anything subscription-priced is out.

---

## 1. Programming Languages

### 1.1 Python 3.10+ — the core language for AI + backend

| Field | Detail |
|---|---|
| **Where** | Every backend module, every AI worker, all data tooling |
| **Why** | One language for ML training, inference, REST API, async tasks and operational jobs. The same engineer moves between AI and backend without context-switching. PyTorch, OpenCV, Ultralytics, ONNX Runtime, FastAPI, Celery, MediaPipe, TorchReID, Shapely — every dependency we need has a first-class Python binding. |
| **Alternatives** | (a) Node.js + TF.js (b) Go + ONNX bindings (c) Rust + tract/candle (d) C++ + LibTorch (e) Java + DJL |
| **Why skipped** | (a) ML ecosystem is second-class; papers release PyTorch first. (b) Superb concurrency, thin ML ecosystem. (c) Memory safety wins, but every ML library lags PyTorch by a year or more. (d) Fastest possible, but three students cannot ship dashboards + ML + backend in C++ in six months. (e) Heavy memory footprint on a 16 GB mini-PC, no advantage in iteration speed. |

### 1.2 TypeScript — for web + mobile UIs

| Field | Detail |
|---|---|
| **Where** | M07 Operator Dashboard + Zone Editor, M08 Command Dashboard, M11 Mobile App, M13 Admin Panel |
| **Why** | Static typing prevents the most common React bug. Pydantic models convert to TS types via OpenAPI generation, giving end-to-end type safety from route to component. The eight-state incident machine, the transitions payload and the socket event shapes are exactly the surfaces that benefit from a type-checker. |
| **Alternatives** | (a) Plain JavaScript (b) Dart |
| **Why skipped** | (a) Chosen by the original scaffold; upgraded deliberately. (b) Would require Flutter (§7). |

---

## 2. Backend Web Framework

### 2.1 FastAPI — the only HTTP server in the stack

| Field | Detail |
|---|---|
| **Where** | M01, M02 (camera control API), M06, M09, M12, M13 |
| **Why** | Async-first. Auto-generates OpenAPI at `/docs` (gated in production per FR-M13-10). Pydantic models double as data contracts shared with the AI workers. Same language as ML. |
| **Alternatives** | (a) Django + DRF (b) Flask (c) Node + Express/Fastify (d) Go + Gin (e) Spring Boot |
| **Why skipped** | (a) Too opinionated for a project needing Celery + WebSocket + ML inference; sync ORM would block on slow queries. (b) Sync by default; WebSocket needs monkeypatching; OpenAPI is a third-party plugin that rots. (c) Different language from the AI workers → schema drift plus two skill sets on a three-person team. (d) See §1.1. (e) JVM footprint on a 16 GB host; no team experience. |

### 2.2 `fastapi-users` — auth library for M01

| Field | Detail |
|---|---|
| **Where** | M01 — JWT issuance, password hashing wiring, refresh-token rotation |
| **Why** | Drop-in JWT + bcrypt + refresh rotation; saves a week of boilerplate on a solved problem. Composes cleanly with FastAPI dependency injection for our role guard. |
| **Note** | It does **not** cover three things we implement ourselves: the Socket.IO handshake validator (FR-M01-08), CSRF double-submit (FR-M01-09), and per-IP rate limiting ahead of lockout (FR-M01-04). Those are ours, and they are worth saying so at a viva — they are the parts a panel can see we understood rather than installed. |
| **Alternatives** | (a) Roll-your-own with `python-jose` + `passlib` (b) Authlib (c) Keycloak (d) Auth0 / Clerk / Supabase Auth |
| **Why skipped** | (a) Wastes a week. (b) Optimised for OAuth2 IdP flows we don't need. (c) Extra Java container, 1 GB RAM minimum. (d) Violate C2 and C4; Supabase Auth specifically rejected per BDR-001. |

---

## 3. Async Tasks, Event Transport, Cache

### 3.1 Celery — async task workers

| Where | M05 evidence extraction · M06 notification fan-out · M09 scheduled work · M10 active-learning export and evaluation runs · M12 shift briefing · M13 nightly backup |
|---|---|
| **Why** | Mature retry semantics (3× with back-off, per NFR-REL-3). Built-in Beat scheduler for nightly jobs. Same Python codebase as FastAPI, so shared SQLAlchemy models and Pydantic contracts. |
| **Alternatives** | (a) RQ (b) Dramatiq (c) APScheduler (d) Arq (e) Cloud queues |
| **Why skipped** | (a) No Beat equivalent, weaker retry. (b) Modern but smaller community. (c) In-process only; dies with the API process. (d) Elegant and async-native, but no team experience and Celery is the supervisor-known quantity. (e) Violate C2 and C4. |

### 3.2 Redis Streams — durable event transport ⭐ *changed in this revision*

| Where | The `detection` stream carrying DetectionEvents, ZoneEvents and weapon signals from M03 to M06's triage consumer. |
|---|---|
| **Why** | **This replaces the Redis pub/sub design of v2.0, which had three defects.** With multiple API workers, every worker received every pub/sub message and each would have created a duplicate incident. With one worker, a slow request would have delayed detection processing. And because pub/sub is fire-and-forget, any detection published while the consumer was restarting would have been lost silently — which directly contradicts the reliability requirements the same document made. Streams give us a durable, acknowledged log with consumer groups: exactly-once delivery to a single logical consumer, redelivery of unacknowledged entries after a crash, and a replay window for debugging. |
| **Alternatives** | (a) Redis pub/sub *(the v2.0 choice)* (b) Postgres `LISTEN/NOTIFY` (c) RabbitMQ (d) Kafka (e) A database table polled as a queue |
| **Why skipped** | (a) Rejected for the three defects above — see BDR-004. (b) Also fire-and-forget, with no consumer-group semantics and no replay. (c) Would give durability, but adds a container for one queue when Redis is already in the stack for six other reasons. (d) Log-scale event streaming; enormous overkill on a 16 GB mini-PC. (e) Works, but polling latency fights the sub-second alert requirement and it competes with OLTP traffic on the same database. |

### 3.3 Redis 7 — cache · pub/sub · index · durable queue · counters

| Where | Celery broker · Socket.IO pub/sub fan-out · Re-ID embedding index (M04) · sliding-window aggregator state (M03) · **durable outbound notification queue (M06)** · rate-limit counters (M01, M12) · token blacklist (M01) |
|---|---|
| **Why** | A single in-memory store covers seven distinct needs with sub-millisecond localhost round-trips. |
| **⚠ Required configuration** | **AOF persistence must be enabled.** The outbound notification queue lives in Redis; without AOF it is lost on power failure. On a site whose UPS is sized for a graceful shutdown rather than for riding out an outage, that is a realistic scenario, not a theoretical one — and losing the queue would silently defeat SC-7, the demo the whole project is built around. This is configuration, not code, which is exactly why it is easy to forget. |
| **Alternatives** | (a) RabbitMQ (b) Kafka (c) Memcached (d) NATS |
| **Why skipped** | (a) Heavier; another container; we'd still need Redis for the cache and index. (b) Massive overkill. (c) No persistence, no pub/sub, no list semantics. (d) Elegant, but no team experience and Redis already covers everything. |

---

## 4. Database + Storage

### 4.1 PostgreSQL 15 — single primary OLTP database

| Where | `users`, `cameras`, **`zones`**, `incidents`, `incident_events`, `notifications`, `person_sightings`, `audit_logs`, **`assistant_queries`**, **`missed_detections`**, `model_evaluations`, `gatekeeper_metrics`, `panic_alerts`, `pipeline_config`, `service_health`, `shift_briefings` |
|---|---|
| **Why** | ACID; JSONB for zone polygons and pipeline config; Row-Level Security as defence-in-depth across five roles; mature `pg_dump` backup story, which E4 depends on. Battle-tested at every scale we will reach. |
| **Note on indexes** | The index plan in `SRS_v2.md` §7.4 is part of the specification, not an implementation detail. Without it the alert queue, trail lookups and analytics degrade within a month of real data. |
| **Note on materialised views** | v2.0 specified materialised views for analytics. **Removed** — at the expected data volume an indexed query is instant, and a refresh schedule is machinery to maintain for no measured benefit. They may return if a measurement shows the need. |
| **Alternatives** | (a) MongoDB (b) MySQL (c) SQLite (d) DuckDB (e) CockroachDB (f) TimescaleDB |
| **Why skipped** | (a) Explicitly removed in v2 — strongly relational model where joins matter, and no cross-collection transactions for the state machine. (b) Weaker JSONB. (c) Single-writer; fails with concurrent AI workers. (d) Analytics-only. (e) HA cluster overkill. (f) Great for time series, but our patterns are OLTP with occasional reporting. |

### 4.2 Alembic — schema migrations

| Where | All Postgres schema versioning. |
|---|---|
| **Why** | Standard for SQLAlchemy; auto-generate from model diff; version-controlled; rollback support. Also the artefact that replaced the deleted Supabase SQL migrations. |
| **Alternatives / why skipped** | Hand-written SQL — error-prone across a schema this size with these foreign keys. Django migrations — only if we used Django. `golang-migrate` — language-agnostic but we'd still hand-write SQL. |

### 4.3 SQLAlchemy 2.x (async) — ORM

| Where | Every Postgres access from FastAPI, the triage consumer and the AI workers. |
|---|---|
| **Why** | Async support pairs with FastAPI's event loop. Shared models between API and workers prevent the schema drift that BDR-001 identified as the core argument against a split stack. |
| **Alternatives / why skipped** | Tortoise — small ecosystem. Peewee — sync only. `databases` + raw SQL — loses model-driven schema, defeating the sharing argument. Prisma — Node-first; Python client immature. |

### 4.4 MinIO — object storage

| Where | M05 evidence clips and keyframes · M04 trail thumbnails · M07 missed-detection clips · M10 active-learning export bundles |
|---|---|
| **Why** | S3-compatible, so boto3 works against it and against S3 unchanged. Self-hosts in one container on the mini-PC. Pre-signed URLs satisfy NFR-SEC-2. Lifecycle policies handle 90-day retention without a cron job. |
| **Alternatives** | (a) Plain filesystem (b) AWS S3 only (c) GCS / Azure Blob (d) Ceph |
| **Why skipped** | (a) No pre-signed URLs, no lifecycle policies, backup is your problem. (b) Violates C2 — and would mean video leaving the premises, which NFR-SEC-12 prohibits outright. (c) Same problem plus vendor lock. (d) Petabyte-scale distributed storage. |

---

## 5. Real-Time Push

### 5.1 Socket.IO — WebSocket transport

| Where | Operator dashboard alerts, command map updates, mobile in-app messages. |
|---|---|
| **Why** | Auto-reconnect with exponential back-off out of the box. Long-polling fallback if WebSocket is blocked. Identical client API on web and React Native. Backed by Redis pub/sub for cross-worker broadcast. |
| **⚠ Required implementation** | **The handshake must be authenticated and rooms must be role-derived** (FR-M01-08, workflow A4). v2.0 named Socket.IO in fifteen places and never once stated how a connection is authorised — which left a hole where a field guard's phone would have received every incident on the premises, bypassing every REST role guard in the project. Rooms are assigned from the token's role claim; a client cannot request one. |
| **Alternatives** | (a) Raw WebSocket (b) SSE (c) MQTT (d) Pusher / Ably (e) Postgres LISTEN/NOTIFY |
| **Why skipped** | (a) We'd reimplement reconnect, ping/pong and rooms for no gain. (b) Server-to-client only; no rooms. (c) IoT-class; needs a broker; no native browser client. (d) Cloud-only (C2) and per-message billing (C4). (e) No native browser client; we'd write a Socket.IO-equivalent shim anyway. |

---

## 6. Frontend (Web)

### 6.1 React 18

| Where | M07, M08, M09 charts, M10 dashboards, M12 chat UI, M13 admin panel. |
|---|---|
| **Why** | Component model already in the existing scaffold. Largest ecosystem. Concurrent features help deliver alerts without dropping frames on a dense grid. |
| **Alternatives / why skipped** | Vue — equally valid; lost only because the team already has React from the scaffold. Svelte — nicer DX, but no React Native equivalent for the shared-mobile story. SolidJS — fastest runtime, small ecosystem. Angular — heavier, no team experience. HTMX — falls apart for a real-time multi-camera grid. |

### 6.2 Vite — build tool

| Why | Sub-second HMR via native ESM; no webpack config; first-class TS + JSX; already in use. |
|---|---|
| **Alternatives / why skipped** | Webpack — slower HMR, heavier config. Next.js — full SSR framework; we don't need SSR for an internal LAN dashboard, and it complicates auth and socket state. Parcel — smaller community. Turbopack — Next-coupled. esbuild alone — no dev server. |

### 6.3 shadcn/ui + Radix + Tailwind — component layer

| Why | shadcn copies components into the repo, so no vendor breakage on upgrade. **Radix provides the accessibility we now commit to explicitly** — focus traps for the CRITICAL modal, keyboard navigation for the alert workflow (FR-M07-13), and `aria-live` announcements — for free rather than as bespoke work. Tailwind enforces token discipline. |
|---|---|
| **Alternatives / why skipped** | MUI — heavy bundle, hard to look non-Material. Ant Design — locks in an aesthetic; awkward dark theme. Chakra — close runner-up; lost to shadcn's "code is yours" model. Hand-written — weeks of accessibility bugs we'd fix in production. |

### 6.4 Redux Toolkit + RTK Query — state and server cache

| Why | One library covers client state (grid layout, alert queue, editor state), server cache (incidents, cameras, zones) with dedup and invalidation, and async lifecycles. Time-travel DevTools make the eight-state incident machine debuggable action-by-action. Same store model on web and mobile. Subsumes axios. |
|---|---|
| **Alternatives / why skipped** | React Query + Zustand — the prior choice; RTK covers the same ground in one library with better debugging. SWR — pure server cache. Apollo — GraphQL; we ship REST + WebSocket. Vanilla Redux + saga — RTK exists to replace this. Plain fetch — race conditions, no cache. |

### 6.5 Canvas / SVG polygon drawing — the zone editor ⭐ *new in this revision*

| Where | M07's zone editor (FR-M07-09, workflow G6) — tracing restricted areas over a live camera snapshot. |
|---|---|
| **Why** | The editor draws a handful of polygons over a still image with draggable vertices. Plain SVG over an `<img>`, or a small canvas layer, does this in a few hundred lines with full control over the interaction. There is no need for a mapping or diagramming library. |
| **Alternatives** | (a) Leaflet with an image overlay and `Leaflet.draw` (b) Fabric.js (c) Konva (d) A full diagramming library |
| **Why skipped** | (a) Tempting because Leaflet is already in the stack for M08, and it *would* work — but bending a geographic map into an image-annotation tool brings coordinate-system friction for no benefit. (b)/(c) Capable canvas libraries, but they add a dependency for an interaction we can express directly. (d) Vastly more than we need. |

### 6.6 Recharts — charts

| Where | M09 trends, M10 metric bars, dashboard mini-charts. |
|---|---|
| **Why** | Declarative React components; composes with React state; already integrated. |
| **Alternatives / why skipped** | Chart.js — imperative. Plotly — kept for M10 specifically (§6.7); using it everywhere bloats the bundle. D3 — most flexible, slowest to ship. Visx — D3-on-React, extra learning time. ECharts — heavy. |

### 6.7 Plotly — heatmaps and matrices

| Where | M10 confusion matrix, gatekeeper funnel, **three-test-set comparison and ablation charts**. |
|---|---|
| **Why** | First-class heatmap and funnel components with richer tooltips than Recharts. Confined to M10 to keep the bundle sane elsewhere. |

### 6.8 Leaflet.js + OSM tiles — maps

| Where | M08 command map (cameras, incident pins, **zone polygons**, trail polylines), M09 heatmap overlay. |
|---|---|
| **Why** | Free tiles, no API key, no usage cap, no bill. Heatmap plugin available. Works offline with pre-cached tiles, which matters under partition. |
| **Alternatives / why skipped** | Mapbox — token and per-load fees (C4). Google Maps — same, plus awkward ToS for a private society. MapLibre — viable, but a heavier vector-tile pipeline for one site. deck.gl — designed for million-point GPU rendering. |

### 6.9 HLS.js — video playback

| Where | M07 evidence playback when clips are served as HLS. |
|---|---|
| **Why** | Browsers cannot play RTSP. For the short evidence clips we mostly use progressive MP4; HLS is reserved for the live focused view. |
| **Alternatives / why skipped** | DASH — same role, weaker native support. WebRTC — peer-to-peer; serving many simultaneous viewers from one mini-PC is awkward. |

---

## 7. Frontend (Mobile)

### 7.1 React Native + Expo

| Where | M11 guard app. |
|---|---|
| **Why** | One codebase for Android and iOS. Expo manages the build pipeline. Reuses TypeScript and RTK Query knowledge from web. Battery-optimised push via Expo Notifications. EAS Build avoids needing a Mac for Android work. |
| **Alternatives / why skipped** | Flutter — excellent, but Dart is a new language for the team. Native — two codebases, ~2× effort. Ionic — webview; map and camera feel laggy. NativeScript — small community. KMP — UI is not multi-platform. PWA — no reliable background push on iOS, which kills the entire dispatch premise. |

### 7.2 Expo Notifications (FCM-compatible)

| Why | Wraps APNS and FCM behind one API. **As built (v1.3), Expo's push service carries production push too**: the server posts to Expo, which delivers to FCM with the Firebase credentials uploaded to the Expo project once, so the server holds no Firebase service account, and the same code reaches Expo Go in development and the installed app. |
|---|---|
| **Alternatives / why skipped** | Direct FCM — works, but the wrapper saves platform-config drudgery and we still target FCM in production. OneSignal / Pusher Beams — cloud-only with per-event billing. |

### 7.3 AsyncStorage — offline write log

| Where | M11's local write log with client action IDs (FR-M11-08). |
|---|---|
| **Why** | Simple persistent key-value on both platforms. The log holds tens of entries, not thousands. |
| **Alternatives / why skipped** | MMKV — 5× faster but requires a native build, losing Expo Go convenience for a volume where speed is irrelevant. WatermelonDB / SQLite / Realm — overkill for queueing status updates. |

### 7.4 `expo-secure-store` — token storage

| Why | Keychain on iOS, EncryptedSharedPreferences on Android. Required by NFR-SEC-4. |
|---|---|
| **Alternatives** | AsyncStorage (insecure for tokens), `react-native-keychain` (equivalent, extra dependency). |

### 7.5 `react-native-maps` — embedded map

| Why | Wraps Google and Apple Maps; OSM tile provider works offline. |
|---|---|

### 7.6 `i18n-js` + `I18nManager` — Urdu and RTL ⭐ *new in this revision*

| Where | M11's full interface in English and Urdu with right-to-left layout (FR-M11-10). |
|---|---|
| **Why** | `i18n-js` handles string catalogues and pluralisation; React Native's built-in `I18nManager.forceRTL` flips layout direction natively. The critical discipline is not the library — it is **using logical styling properties (`start`/`end`) rather than physical ones (`left`/`right`) from the first screen**, because retrofitting RTL onto components built for LTR is far more expensive than building both from the start. |
| **Why it matters** | The field users this app serves are frequently more comfortable in Urdu than English. This is not a nice-to-have bolted on for local colour; it is the difference between a guard using the app and a guard ignoring it. |
| **Alternatives** | (a) `react-i18next` (b) `expo-localization` alone (c) Hard-coded string maps |
| **Why skipped** | (a) More powerful, heavier than we need for two languages and a few hundred strings. (b) Provides locale detection but not translation management. (c) Unmaintainable past the first screen. |

---

## 8. Computer Vision + ML

### 8.1 OpenCV 4.x

| Where | M02 RTSP decode · M03 CLAHE, gamma, MOG2, Farneback optical flow, **motion-stack construction** · M05 encoding wiring |
|---|---|
| **Why** | Industry standard. RTSP via `cv2.VideoCapture` with FFmpeg backend. CLAHE, MOG2 and Farneback are built-in C++ implementations. CPU-only and optimisable. |
| **Alternatives / why skipped** | Pillow — no video, no MOG2. GStreamer — production-grade but a week of configuration. PyAV — good FFmpeg wrapper, no MOG2 or optical flow. MMCV — research-oriented, heavy install. |

### 8.2 PyTorch 2.x — training framework

| Where | Tier-1 screener, Tier-2 classifier, YOLO fine-tunes, OSNet — **all trained off-site on Kaggle GPU (§16)**. |
|---|---|
| **Why** | Dynamic graph for fast iteration; mature ONNX export; the framework nearly every recent CV paper uses. |
| **Alternatives / why skipped** | TF/Keras — viable, but our adopted stack (Ultralytics, TorchReID, HF VideoMAE) is PyTorch-first. JAX — research-heavy, niche for production CV. MXNet — deprecated. |

### 8.3 ONNX Runtime CPU EP — inference runtime

| Where | Tier-1, Tier-2, OSNet, both YOLO models — everything that runs at the edge. |
|---|---|
| **Why** | Substantial speedup over raw PyTorch on CPU, with INT8 quantisation supported. Single binary, no GPU dependency. This is the component that makes C1 honest. Provides an upgrade path to Hailo-8 or TensorRT without changing pipeline code (NFR-MAI-2). |
| **Note** | INT8 quantisation is budgeted from the start rather than held as a fallback for R4. It is applied where it preserves F1 within 0.02 of the FP32 baseline — a threshold, not an assumption. |
| **Alternatives / why skipped** | Raw PyTorch — slower CPU inference, larger memory footprint. OpenVINO — faster on Intel but ties us to Intel; ONNX Runtime gives most of the gain with portability. TFLite — would require format conversions. NCNN / MNN — mobile-focused. |

### 8.4 YOLOv8n (Ultralytics) — person detector + weapon detector

| Where | M03 Bouncer 2 (person presence, which also feeds the zone rule engine and Re-ID) and the weapon sub-detector. |
|---|---|
| **Why** | Smallest YOLO variant, well documented, trivial fine-tuning, one-line ONNX export. Its person detections are load-bearing for three separate features, which makes it the most reused model in the stack. |
| **Note on the throughput claim** | v2.0 asserted "> 100 FPS on CPU". That figure comes from strong multi-core desktop CPUs with batching. On a 4–8 vCPU mini-PC, expect substantially less. **NFR-PER-3 now requires the measured figure to be published rather than asserted**, and the CPU budget in `SRS_v2.md` §3.2.1 is built on a conservative 30 ms per frame. |
| **Alternatives / why skipped** | Newer YOLO variants are valid; v8n picked for documentation and zero-config tooling. RT-DETR — heavier on CPU. MobileNet-SSD — weaker accuracy. Faster R-CNN — too slow. Grounding-DINO — over a second per frame on CPU. |

### 8.5 EfficientNet-B0 — Tier-1 binary screener ⭐ *substantially changed in this revision*

| Field | Detail |
|---|---|
| **Where** | M03 Tier-1 — answering "is this worth looking at?" on every gatekeeper-passing frame. |
| **What changed** | v2.0 ran EfficientNet-B0 on a **single RGB frame** producing a **softmax over six classes**. Both halves of that were wrong. The labels were wrong: UCF-Crime gives one label per video, so propagating it to extracted frames mislabels the overwhelming majority of positive frames and leaves background as the only consistent signal — the model learns the corridor, not the behaviour. And the input was wrong: a single frame does not contain the information needed to separate Fighting from Assault, or Robbery from an ordinary handover. |
| **What it is now** | The same model, at the same cost, doing a different job. **Input:** a three-channel motion stack, `[frame_t, ¦frame_t − frame_{t−5}¦, ¦frame_t − frame_{t−10}¦]` — so the network can see movement, which is where the signal actually lives. **Output:** binary, normal or anomalous. All class assignment moves to Tier-2. |
| **Why the model choice still holds** | 5 MB ONNX, ~80 ms per inference on CPU, ImageNet-pretrained. A binary target over motion-encoded input is a far easier and far less scene-biased learning problem than six-way classification of still frames, at identical compute. |
| **Alternatives** | (a) MobileNet-V3 (b) ResNet-50 (c) ConvNeXt-Tiny (d) ViT-Small (e) A small 3D CNN or TSM as Tier-1 |
| **Why skipped** | (a) Comparable speed, slightly lower accuracy. (b) ~25 M parameters, 100 MB ONNX. (c) Accurate but slower on CPU. (d) Patch attention is slow without a GPU. (e) Genuinely tempting — a lightweight temporal model would see motion natively rather than through a hand-built stack. Rejected because it is several times the inference cost at the stage that runs most often, and the motion stack captures most of the benefit for none of it. **If Tier-1 recall proves inadequate after the ablation, this is the first thing to reconsider.** |

### 8.6 VideoMAE — Tier-2 temporal classifier

| Where | M03 Tier-2 — assigning one of four classes on the ~1 % of windows Tier-1 escalates. |
|---|---|
| **Why** | Pretrained on Kinetics-400, a similar action distribution. Masked-autoencoder pretraining is strong on action recognition. HuggingFace integration makes fine-tuning days rather than weeks. Because it runs on so few frames, its CPU cost is tolerable. **It is now the only component that assigns a crime class**, which is correct: it is the only one that observes time. |
| **Alternatives / why skipped** | C3D and SlowFast — explicitly rejected in the v2 redesign; the whole point of the two-tier hybrid was to escape their cost. I3D — harder to fine-tune from HF. MViT — larger. X3D — thinner ecosystem. TSM — older, weaker on long sequences. |

### 8.7 OSNet-x0.25 (TorchReID) — Re-ID embedding

| Where | M04 cross-camera trail construction. |
|---|---|
| **Why** | Lightweight (~1 MB), 128-D embedding, **appearance-only** — no facial features, which is the ethical boundary the project commits to. |
| **⚠ Required implementation** | **Rate-bounded extraction** — one embedding per tracked person per ~2 seconds, behind a cheap IoU tracker (FR-M04-02). v2.0 embedded every crop of every person on every camera continuously, which sounds thorough and was in fact the largest uncapped CPU cost in the system — and it was invisible in the funnel chart, which only accounted for the action cascade. |
| **Note on benchmarking** | **MSMT17 replaces Market-1501 as the headline benchmark.** Market-1501 is daytime, high-resolution and tightly cropped; it flatters performance and predicts nothing about night-time CCTV at distance. MSMT17 spans 15 cameras across multiple times of day including night. A site-recorded set of ≥ 50 cross-camera pairs is reported alongside it. |
| **Alternatives** | (a) FaceNet (b) DeepSORT's internal embedding (c) CLIP image embedding (d) BoT-Re-ID |
| **Why skipped** | (a) Facial — **prohibited** by the no-biometrics boundary in IDEA §8. (b) Designed for single-camera tracking-by-detection; weak across cameras. (c) 512-D semantic embedding, oversized and much harder to argue is non-biometric. (d) ~50 MB, no advantage on edge CPU. |

### 8.8 MediaPipe Face Detection — privacy blur

| Where | M05 face blur before evidence is stored. |
|---|---|
| **Why** | ~5 ms per frame on CPU. **Detection only, no recognition** — which aligns with the no-biometrics constraint rather than quietly straining it. Google-maintained, permissively licensed. |
| **Note** | The licence-plate detector from v2.0 is **removed**. It meant training and running a third detector for a scenario that is marginal in the pedestrian-focused classes v1 targets, and faces are what the privacy requirement actually turns on. |
| **Alternatives / why skipped** | RetinaFace — more accurate, ~10× slower. MTCNN — older and slower. YOLO-Face — extra training when we already run two YOLO models. Haar — high false-negative rate at off-angle faces, which for a privacy filter means leaks. |

### 8.9 Shapely — zone rule geometry ⭐ *new in this revision*

| Where | M03's zone-and-schedule rule engine — point-in-polygon tests against configured zones (FR-M03-08). |
|---|---|
| **Why** | Intrusion is now detected by rule rather than by model (BDR-003), and the rule is geometric: does this person's ground point fall inside this polygon, during this schedule. Shapely does robust point-in-polygon in microseconds and handles the degenerate cases — self-intersection, boundary points, holes — that a hand-rolled ray-casting implementation gets wrong at 2 a.m. on a Tuesday. |
| **Cost** | Negligible: a handful of polygon tests per person detection, budgeted at ≤ 1 ms and effectively free against a 30 ms YOLO pass. |
| **Alternatives** | (a) Hand-rolled ray casting (b) PostGIS (c) `matplotlib.path` |
| **Why skipped** | (a) Twenty lines that work for convex polygons and fail subtly on the rest; robustness is exactly what a library buys here. (b) Genuine geospatial power we do not need — these are pixel coordinates in a camera frame, not points on the earth, and it would mean a Postgres extension for arithmetic done in the pipeline. (c) Works, but pulls a plotting library into an inference worker. |

### 8.10 ONVIF (`onvif-zeep`) — PTZ transport *(retained as a hook, no v1 caller)*

| Where | M02 exposes `send_ptz()`. **Nothing in v1 calls it.** |
|---|---|
| **Why retained** | PTZ auto-tracking is deferred, not abandoned (BDR-006, `SCOPE_v2.md` §6.3). Keeping the wire-level transport means adding the tracking control loop later requires no rework of M02. |
| **Why deferred** | Panning the camera makes the entire frame register as motion, which blinds MOG2 on that camera during the very incident it is following. It also invalidates the fixed geometry the Re-ID trail and map pins depend on, and it requires hardware absent from the pilot. This is a technical deferral, not a schedule one — worth saying precisely that way at a viva. |

---

## 9. Notification Channels

| Channel | Status in v1 | Why | Alternative skipped |
|---|---|---|---|
| **Firebase Cloud Messaging** (through Expo's push service) | **Live, but secondary** | Free, multi-platform mobile push, integrates with Expo; the server sends through Expo and holds no Firebase key (v1.3). **Ships for real, but the dispatch loop does not depend on it** — FCM requires internet, so on-site delivery goes over LAN Socket.IO and FCM covers guards who are off the local network (BDR-009). Making a cloud service the sole path to the one actor standing inside the perimeter was the defect that decision corrects. | OneSignal — cloud-only with per-event billing. Separate APNS + FCM — extra integration for no gain. |
| **Twilio SMS** | **Adapter until a provider is contracted** (D74) | Universal fallback when a smartphone is absent or out of data; works on any GSM SIM. Also carries the admin service alerts (E3) and backup failures (E4). | Local SIM gateways are cheaper but unreliable and need hardware. Vonage and Plivo are equivalent; Twilio has the most familiar Python SDK. |
| **WhatsApp Business Cloud API** | **Adapter** | Pakistan's dominant messaging channel and the right long-term choice for reaching stakeholders. | Implemented against the shared channel interface but not shipped live, because onboarding requires business verification, a Meta app and template approval — **weeks of waiting with no engineering content, and it can simply fail for a student project.** Keeping it off the critical path is a schedule decision, stated rather than hidden. |
| **Email over SMTP** (Brevo for the pilot, Mailpit in development) | **Live** (v1.3) | Invitations, password resets, alert emails and the morning briefing. Plain SMTP from the standard library, so the provider is four settings: Brevo's free plan sends 300 a day, and Mailpit catches everything while developing. | SendGrid's SDK, as first planned: it ties the code to one provider, where every provider speaks SMTP. |

All four are connected-mode only. Under partition they persist to the durable queue and replay idempotently (FR-M06-10).

---

## 10. Security Intelligence Assistant ⭐ *substantially changed in this revision*

### 10.1 What replaced the LangChain SQL agent

| Field | Detail |
|---|---|
| **v2.0 design** | LangChain's SQL agent asked a cloud model to write SQL from the user's question, then defended the result with four layers: keyword rejection, a regex injection scan, a table whitelist, and a read-only database role. |
| **Why it changed** | That is a reasonable way to filter a dangerous thing. This version removes the dangerous thing. Open natural-language-to-SQL also answers a question a manager asks once, while carrying the project's largest security surface and contradicting the partition-tolerance thesis — the system's headline "intelligence" feature required a cloud round-trip. |
| **What it is now** | An **intent router over three skills**. The model classifies the request, and for analytics questions it selects one of roughly fifteen **pre-written parameterised SQL templates** and supplies slot values. **It never composes, emits, or influences SQL syntax.** Slots are type-validated and bound as query parameters. The other two skills — incident narration and scheduled shift briefings — receive a bounded structured payload assembled by the backend and never touch the database at all. |
| **Consequence** | R9 (prompt injection / SQL escape) drops from High impact to Low, because the escape class no longer exists rather than being filtered. The guarantee is test-enforced: a single test asserts every executed statement matches a registered template. |
| **The panel answer** | *"We constrained the generation space instead of filtering the output of an unconstrained generator."* That is a stronger engineering position than four layers of defence, and far easier to prove. |
| **Retained as defence-in-depth** | The `GRANT SELECT`-only Postgres role, the 30-requests-per-hour rate limit, and full audit logging. `assistant_queries` records intent, template ID and bound parameters — **there is no `generated_sql` column, and its absence is the statement of the security model.** |

### 10.2 Cloud LLM — connected mode

| Where | Intent classification, slot extraction, and phrasing for all three skills when the link is up. |
|---|---|
| **Why** | Competent at classification and slot-filling, strong on Urdu output, and free-tier pricing covers our volume. |
| **Alternatives / why skipped** | Paid API tiers — cost and geographic-availability uncertainty. LlamaIndex — RAG-first; we need intent routing, not retrieval. Vanna.ai — managed service with per-query cost. A rules-only classifier — viable for the fifteen templates and worth keeping as the ultimate fallback, but it handles paraphrasing and Urdu poorly. |

### 10.3 `llama.cpp` + a ~3B quantised instruct model — partitioned mode ⭐ *new*

| Where | Narration and shift briefings when the link is down (FR-M12-05, workflow F5). |
|---|---|
| **Why** | This is what makes partition tolerance total rather than partial. A ~2 GB Q4-quantised 3B model runs on the edge CPU at usable speed for text generation. Templated queries need no model at all offline — they return formatted results directly — so the fallback is only needed for prose. |
| **⚠ Stated limitation** | The local model competes with the detection pipeline for CPU. Fallback generation is therefore **restricted to scheduled or explicitly-requested operations**, shows an expected-duration indicator, and **does not support interactive chat**. This limitation is surfaced in the UI rather than hidden — a stated constraint is a strength; a discovered one is a defect. |
| **The demo it enables** | The Ethernet cable is already out for SC-7. Pressing "generate briefing" with it still unplugged, and getting a real briefing, extends the project's best demo moment into a second act. |
| **Alternatives** | (a) A 7B model (b) A 1B model (c) No fallback at all (d) Template-only responses offline |
| **Why skipped** | (a) ~4 GB and materially slower on this hardware; the briefing would take too long to be useful. (b) Fast, but output quality on structured summarisation is poor enough to undermine the point. (c) The v2.0 position — leaves a cloud dependency in the middle of an edge-first architecture. (d) Partially adopted: this **is** what happens for the query skill. It just doesn't produce a readable briefing. |

---

## 11. Report Generation ⭐ *changed in this revision*

### 11.1 Print stylesheet + browser print-to-PDF

| Where | M08 incident reports, M09 analytics summaries. |
|---|---|
| **Why** | v2.0 specified server-side generation with ReportLab or WeasyPrint. That is real layout work — page breaks, image placement, table overflow — for a feature that is, from the user's perspective, a Print button. A dedicated print stylesheet over the existing React view produces the same artefact in a small fraction of the effort, stays automatically in sync with the UI, and removes a server dependency and a Celery task. |
| **Trade-off, stated** | Output varies slightly across browsers. Mitigated by fixing the stylesheet to one target, documenting it, and testing once per browser. For an internal report printed by two or three people, that is the right trade. |
| **Alternatives** | (a) ReportLab (b) WeasyPrint (c) Puppeteer / headless Chromium (d) Cloud services |
| **Why skipped** | (a)/(b) The v2.0 choice — days of layout work for an identical artefact. (c) Adds a ~300 MB Chromium container to a memory-constrained host. (d) Violates C2 and C4. |

---

## 12. Containers, Deployment, Operations

### 12.1 Docker + Docker Compose

| Where | Every service on the edge mini-PC. |
|---|---|
| **Why** | One `docker compose up` brings the stack online (NFR-MAI-6). Reproducible across team laptops. Upgrade path to Kubernetes if multi-site (NFR-SCA-2). |
| **⚠ Restart policies are the supervision layer** | `restart: unless-stopped` plus `HEALTHCHECK` directives recover crashed containers within seconds. **v2.0 specified a bespoke supervisor built on the Docker SDK to do this** — polling containers, tracking restart counts, applying back-off. That work is unnecessary and would have been less reliable than what Docker already provides. M13 keeps only the thin part with real value: a health poller that sends admin SMS on sustained failure and feeds the status page. |
| **Alternatives / why skipped** | Bare-metal systemd — every install drifts. Podman — drop-in, smaller community, nothing gained. k3s — overkill for one box. LXC — heavier, less portable. |

### 12.2 Ubuntu 22.04 LTS

| Why | Support through 2027, covering the defence and post-graduation maintenance. Best driver coverage for capture hardware and USB accelerators. Free. |
|---|---|
| **Alternatives** | Debian 12, Fedora, Alpine, Windows. Ubuntu wins on drivers, community and Docker familiarity. |

### 12.3 `pg_dump` + secondary disk — backup ⭐ *new in this revision*

| Where | M13's nightly backup and the restore drill (FR-M13-08, workflow E4). |
|---|---|
| **Why** | This was **entirely absent from v2.0**, and it was the most serious operational omission in the project: a single mini-PC with a single SSD holding 90 days of evidence and an indefinite incident record — material a society might need for a police case. One disk failure destroyed all of it. `pg_dump` to a physically separate disk, with 7 daily and 4 weekly snapshots, costs a few hours to build and is the difference between a prototype and a system. |
| **⚠ The drill is the requirement** | The restore procedure must be **executed successfully at least once before pilot deployment**. An untested backup is not a backup; it is a file. A `/admin/restore/verify` endpoint restores into a scratch database and checks row counts and schema version. |
| **Alternatives** | (a) Filesystem snapshots (b) Continuous archiving / PITR (c) Cloud backup |
| **Why skipped** | (a) Consistency is not guaranteed for a running database without coordination. (b) Correct at larger scale; a nightly dump is proportionate here and far easier to restore under pressure. (c) Violates C2 — and would mean incident data leaving the premises, which the data-sovereignty position rules out for anything beyond opt-in metadata. |

### 12.4 UPS with a graceful-shutdown hook

| Why | The UPS is in the BOM but v2.0 never hooked it to anything, which meant it only bought an unclean shutdown a few minutes later — with real risk of database or object-store corruption. A shutdown handler triggered on sustained mains loss makes the line item mean something. |
|---|---|

### 12.5 Structured JSON logging + correlation IDs ⭐ *new in this revision*

| Where | Every service (NFR-OBS-1..3, CC5). |
|---|---|
| **Why** | The project's central claim is that this runs unattended on an edge box for a week. When it stops detecting on a Tuesday night, somebody has to be able to answer *why*. v2.0 had a watchdog that restarted containers but recorded nothing about why they died. A `correlation_id` generated at the originating frame batch and propagated through detection → incident → evidence → notification means a single event can be traced across five processes — and appears in `incident_events`, every log line and every error response. |
| **Alternatives** | (a) Prometheus + Grafana (b) An ELK stack (c) A hosted APM (d) Plain text logs |
| **Why skipped** | (a)/(b) Genuinely better observability, and genuinely two more containers plus dashboards to build and maintain on a memory-constrained host. **We persist pipeline counters to Postgres and chart them in M10 instead** — most of the value, none of the containers. (c) Violates C2 and C4. (d) Ungreppable across services; the correlation ID is the entire point. |

---

## 13. Testing and CI ⭐ *substantially expanded in this revision*

| Layer | Tool | Why | Alternative skipped |
|---|---|---|---|
| Backend / AI | **PyTest** | De-facto Python standard; matches NFR-MAI-3. | unittest (verbose), nose (deprecated). |
| Web | **Vitest + React Testing Library** | Vite-aligned, fast, Jest-compatible API. | Jest — slower with Vite. |
| Mobile | **Jest** | RN ecosystem default; covers the transition reducer and offline replay logic. | Detox — deferred; Maestro — promising but unproven for us. |
| E2E | **Playwright** | Full alert lifecycle and dispatch flow. | Cypress — capable; Playwright's multi-browser and trace-viewer story is stronger. |
| Load | **Locust** | Python-native; load scenarios as code. Used to measure the SC-2 CPU budget. | k6 — Go, adds a language. JMeter — heavy GUI. |
| **CI** | **GitHub Actions** ⭐ | **This did not exist in v2.0**, which committed to 80 % coverage without any mechanism to enforce it — making the number a claim rather than a fact. A single workflow running tests, lint and type-check on every push converts an assertion into evidence, takes a couple of hours, and answers the guaranteed "where are your tests?" question with a badge. | GitLab CI / Jenkins — fine, but the repository is on GitHub. |

**Tests that exist because of specific v2.1 changes**, and should be written deliberately rather than left to coverage percentages:

- Kill the triage consumer mid-stream; assert no detection is lost (durable stream, FR-M06-01).
- Replay the mobile write log; assert no duplicate transitions (idempotency, FR-M06-06).
- Connect a guard socket; assert it does not receive another guard's incidents (room scoping, FR-M01-08).
- Assert every statement the assistant executes matches a registered template (FR-M12-02).
- Generate a shift briefing with the network disabled (FR-M12-05).

---

## 14. Development Tooling ⭐ *new section*

### 14.1 RTSP simulator (MediaMTX / FFmpeg)

| Where | A Compose service serving looped video files as RTSP endpoints. |
|---|---|
| **Why** | v2.0 mentioned an RTSP simulator only as a **demo-day backup**. Promoting it to a **development fixture** is the single largest schedule-risk reduction available to the project. Three people cannot share one pilot site, and without it nobody can build or test M02, M03 or M07 against realistic input — a hidden serialisation in the plan. It also makes integration tests deterministic, and it means the demo-day fallback is a path exercised daily rather than an untested contingency. |
| **Alternatives** | (a) A physical camera on a desk (b) File-based input bypassing RTSP (c) `ffmpeg` scripts per developer |
| **Why skipped** | (a) One camera, one developer. (b) Skips the transport layer that R3 identifies as a real risk. (c) Works, but drifts between machines; a Compose service is shared. |

### 14.2 Seed data + `make` targets

| Why | `make up` then `make seed` produces users across all five roles, cameras, zones and historical incidents. This supports demo reliability, onboarding, and the claim in IDEA §17 that one person could maintain the system after graduation — which v2.0 asserted without anything to back it. |
|---|---|

### 14.3 `openapi-typescript`

| Why | Generates TypeScript types from the FastAPI OpenAPI schema, giving genuine end-to-end type safety and replacing the auto-generated Supabase types deleted during the BDR-001 migration. |
|---|---|

---

## 15. Training Infrastructure ⭐ *new section*

### 15.1 Kaggle GPU

| Field | Detail |
|---|---|
| **What** | 30 GPU-hours per week (P100 or T4×2), confirmed available to the team. |
| **Why it matters** | v2.0 assumed a ~PKR 30,000 cloud budget for training and treated GPU availability as a risk. With Kaggle confirmed, that assumption is retired and the team can afford the 5–10 training iterations the work actually needs rather than the one or two a small paid budget would have allowed. |
| **⚠ The boundary that must not blur** | **Training is off-site on GPU; inference is CPU-only at the edge.** Nothing about GPU availability relaxes C1 or weakens BO-10. This distinction is worth stating explicitly at a viva, because "we have GPU access" is exactly the sentence a panel might misread as abandoning the edge commitment. |

### 15.2 Practical constraints to plan around

| Constraint | Consequence |
|---|---|
| 12-hour session cap | Checkpoint to `/kaggle/working` every epoch; design runs to resume, not restart. |
| ~20 GB per dataset source | Stage large corpora as multiple dataset sources rather than one archive. |
| Weekly quota | Roughly 6 Tier-1 runs or 2 VideoMAE runs per week. Plan the ablation and the transfer study into that budget rather than around it. |
| Ephemeral environment | Pin dependency versions in a requirements file committed to the repo, or a rerun three weeks later will not reproduce. |

### 15.3 Expected costs per job

| Job | Estimated GPU time |
|---|---|
| Tier-1 binary screener (motion-stacked) | 2–4 h per run |
| **Scene-bias ablation control** (same architecture, masked persons) | 2–4 h per run |
| Tier-2 VideoMAE fine-tune, 4 classes | 8–14 h per run |
| YOLOv8n low-light fine-tune | 2–3 h |
| Weapon detector fine-tune | 2–3 h |
| OSNet fine-tune (optional) | 3–5 h |

The ablation control costs the same as the model it controls for. That is the actual price of SC-10, and it is affordable.

---

## 16. Final Recommendation

### 16.1 Verdict

The stack is **internally consistent, panel-defensible, and constraint-honest**. Every choice traces to one or more of C1–C4. No tool was added because it was trendy; every alternative has a one-sentence rejection.

Version 2.1 changed six things, and each was a correction rather than a preference: **durable Streams replaced fire-and-forget pub/sub** because events were being lost; **Tier-1's job changed** because its labels could not support the task it was given; **the assistant stopped composing SQL** because eliminating a risk class beats filtering it; **the bespoke supervisor was deleted** because Docker already does it; **backup and CI were added** because their absence was the difference between a prototype and a system; and **a local model was added** so partition tolerance is total rather than partial.

### 16.2 The single most important thing to defend

> *"We picked the boring option in every category. Boring tools are tools other people have already taken the bullets for."*

PostgreSQL · FastAPI · Celery · Redis · Docker · React · React Native · OpenCV · PyTorch · ONNX Runtime — every one is what a production team would pick under the same constraints. These are maintenance-grade choices we can hand off after graduation, not research-grade choices we would regret in month four.

### 16.3 Before changing any tool, check three things

1. **Does the swap break a v2 document?** If yes, amend the document first. Code never gets ahead of the locked chain.
2. **Does it violate a constraint?** Re-read C1–C4. If the new tool needs a GPU *at inference*, the internet for a core function, or a paid plan, the answer is no.
3. **Does one Python codebase still span backend and AI?** This is the single biggest force multiplier in the stack. Anything that splits the language is at minimum a two-week tax.

### 16.4 Most replaceable layers (low swap cost)

| Layer | Replaceable with | Cost |
|---|---|---|
| Vite | Next.js — but reconsider, see §6.2 | 2 days |
| Recharts | Plotly everywhere / D3 / Visx | 3 days |
| AsyncStorage | MMKV | 1 day |
| Twilio | Vonage, Plivo, a local SIM gateway | 1 day |
| Brevo (SMTP) | Any SMTP relay: AWS SES, Mailgun, Postmark | Minutes — four settings in `.env` |
| Leaflet | MapLibre GL | 2 days |
| Locust | k6, JMeter | 2 days |
| Local assistant model | Any other quantised ~3B instruct model | Hours — it is behind an engine interface |
| `i18n-js` | `react-i18next` | 1 day |

### 16.5 Load-bearing — do not swap without redesigning

- **Python** for backend + AI. Replacing this reopens BDR-001.
- **PostgreSQL** as the single OLTP database. Replacing this redoes the ERD and the state machine.
- **FastAPI** as the HTTP framework. Replacing this changes the auth library and the Pydantic contract pattern.
- **Redis Streams** as the detection transport. Replacing this reopens BDR-004 and the durability guarantee in NFR-REL-7.
- **React + React Native** for unified frontend skill. Replacing one means learning a second UI framework mid-project.
- **OpenCV + PyTorch + ONNX Runtime.** The two-tier cascade is built on this trio.
- **Docker Compose** as the deployment unit. Replacing this rewrites M13's operational layer and the partition-mode story.

### 16.6 If you decide to change a layer

Say which layer and to what. The response should confirm whether the swap respects C1–C4, identify which document lines need patching, and update the implementation plan to install the new tool. Until then, this stack stands as the canonical answer.

---

## 17. Revision History

| Version | Date | Change | Rationale |
|---|---|---|---|
| **1.0** | 2026-05-05 | Initial stack review — every technology with rationale and rejected alternatives | Panel-defence reference |
| **1.1** | 2026-08-04 | **§3.2 rewritten** — Redis Streams replace pub/sub as the detection transport; §3.3 adds mandatory AOF persistence | Pub/sub duplicated incidents across API workers and lost events across restarts (BDR-004); an in-memory queue is lost on power failure |
| | | **§8.5 rewritten** — EfficientNet-B0 becomes a binary screener over motion-stacked input; the label-noise and single-frame arguments stated | BDR-002 |
| | | **§10 rewritten** — LangChain SQL agent replaced by intent routing over parameterised templates; §10.3 adds the local `llama.cpp` fallback | BDR-005 — eliminates the injection class rather than filtering it; completes partition tolerance |
| | | **§8.7 revised** — rate-bounded extraction made a requirement; MSMT17 replaces Market-1501 as the headline benchmark | Unbounded embedding extraction was the largest uncapped CPU cost; Market-1501 flatters and predicts nothing |
| | | **§8.9 added** — Shapely for zone rule geometry | Intrusion became a rule rather than a class (BDR-003) |
| | | **§8.10 revised** — ONVIF demoted to a retained hook with no v1 caller | BDR-006 — panning blinds MOG2 on the affected camera |
| | | **§8.8 revised** — licence-plate detector removed; §11 replaced — print stylesheet supersedes server-side PDF | Cost disproportionate to value |
| | | **§5.1, §2.2 revised** — Socket.IO handshake authentication, CSRF and per-IP rate limiting called out as work we implement ourselves | Real-time delivery bypassed the REST authorisation model entirely |
| | | **§9 revised** — two live channels, two adapters, with the WhatsApp onboarding risk stated | Weeks of business verification with no engineering content; not critical-path material |
| | | **§12.1 revised** — Docker restart policies replace the bespoke Docker-SDK supervisor; **§12.3, §12.4, §12.5 added** — backup with restore drill, UPS hook, structured logging | Docker already supervises; backup, power handling and observability were absent entirely |
| | | **§13 expanded** — CI added, plus the five specific tests that exist because of v2.1's changes | An 80 % coverage target with no CI is a claim, not a fact |
| | | **§14 added** — RTSP simulator as a development fixture, seed data, `openapi-typescript` | Without a simulator nobody can build against realistic input; the largest hidden serialisation in the schedule |
| | | **§15 added** — Kaggle GPU, quotas, per-job costs, and the train-on-GPU / infer-on-CPU boundary | Retires the cloud-budget assumption; prevents "we have GPU" being misread as abandoning C1 |
| | | **§6.3, §6.5, §7.6 added or revised** — Radix accessibility commitments, canvas/SVG zone editor, `i18n-js` for Urdu and RTL | New surfaces in v2.1 |
| | | **§16 updated** — replaceable and load-bearing lists revised; verdict rewritten around the six corrections | Reflect the current stack |
| **1.2** | 2026-09-05 | **Provenance corrected** — the source-of-truth line cited `MODULES_v2.md` v2.1 while MODULES stood at v2.3, and a **Status** line was added; the document had none, so nothing in it said whether it was current | A stack review whose own header points at a superseded specification cannot be used to defend the stack |
| **1.3** | 2026-11-27 | **Notifications and remote access as built for the final demo** (§7.2, §9, §16): push through Expo's push service to FCM, email over plain SMTP to any provider instead of SendGrid's SDK, SMS an adapter until a provider is contracted (D74). Remote access is a Cloudflare Tunnel in front of a one-origin Caddy server (`deploy/README.md`): no port forwarding, no public IP, and Cloudflare's certificate on the public side | Built on the project lead's plan for the demo (`IMPLEMENTATION_PLAN.md` 3.92) |

---

*End of TECH_STACK_REVIEW.md — v1.3, 2026-11-27.*
