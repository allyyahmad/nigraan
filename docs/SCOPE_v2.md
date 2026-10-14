# Nigraan — Project Scope Document

> **Project Title:** Nigraan — Edge-AI Surveillance for Bounded Premises
> **Institution:** COMSATS University Islamabad (CUI), Islamabad Campus
> **Programme:** Bachelor of Science in Data Science (2023–2027)
> **Document Version:** 2.3
> **Date:** 2026-09-05
> **Project Category:** C (Problem Solving and Artificial Intelligence) — with elements of B (Web Application) and H (Image Processing)
> **Status:** CURRENT — the scope contract for the whole chain. Realigned to `IDEA.md` v1.3.
> **Replaces:** SCOPE.md v1.0 (archived) · supersedes SCOPE_v2.md v2.0 (2026-05-04)
> **Source-of-truth:** `IDEA.md` v1.3 — every claim in this document inherits from IDEA.md and must not contradict it.
> **Revision rationale:** §25.

---

## How to read this document (note for the team)

Every section below has two parts:

1. **The formal content** the panel will read.
2. A short *"Plain-English summary"* box you can use during the defence if anyone — panel, supervisor, or a teammate — asks "what does this mean in one sentence?".

If you can re-explain each box in your own words to the rest of the team, you are presentation-ready for that section.

---

## Team

| Name | Registration No. |
|---|---|
| Muhammad Hashir | CIIT/SP23-BDS-034/ISB |
| Sarwat Irum Irfani | CIIT/SP23-BDS-046/ISB |
| Ali Ahmad | CIIT/SP23-BDS-006/ISB |

**Supervisor:** Mam Nusrat Shaheen
**Project Sponsor:** COMSATS University Islamabad, Islamabad Campus
**Final Year Project Committee:** Project evaluation

---

## 1. Abstract

Existing CCTV systems at gated housing societies, university campuses, and industrial parks generate far more video than the small night-shift guard team can meaningfully watch. Cameras become **passive evidence archives** instead of active prevention tools. Commercial AI surveillance products that solve this problem (BriefCam, Avigilon, Sirix, IntelliSee) are subscription-based, cloud-tied, and priced for enterprise budgets — making them inaccessible for the local mid-tier buyer.

**Nigraan** is an **edge-AI surveillance and dispatch system** designed for bounded high-risk premises. Inference runs where the cameras are: on a single commodity mini-PC inside the customer's local network — no cloud GPU, no proprietary cameras, no per-camera subscription. This is a forced choice, not a stylistic one: streaming 8–30 continuous video feeds to a cloud service would cost more in bandwidth and licensing than the entire hardware budget, which is exactly why the commercial alternatives are priced out of this market.

Nigraan detects four learned crime classes (**Fighting, Assault, Robbery, Shooting**) using a two-tier cascade — a cheap binary screener over motion-encoded input, followed by a heavy spatiotemporal classifier that runs on roughly 1 % of frames — and detects **Intrusion** through a deterministic zone-and-schedule rule engine. A multi-stage filtering gatekeeper keeps the system viable on CPU. Person Re-Identification answers *"where did the suspect come from / where did they go"* across cameras without using facial biometrics. Detected events flow through a confidence-tiered triage to the operator, the security command, and a mobile app used by responding guards.

Because an edge system sits on the wrong side of an unreliable link from the services it notifies, Nigraan is **designed for network partitions**: outbound delivery uses store-and-forward with eventual consistency and idempotent replay, and the guard mobile app is offline-first. **When the link fails, detection, recording, alerting and suspect tracking continue uninterrupted.**

> **Plain-English summary:** *Nigraan is a low-cost brain installed next to the cameras. It watches every feed at once, raises alerts when a real crime starts, tracks the suspect across cameras, and pings the right guard's phone. Sending all that video to the cloud would cost more than the whole system — so we don't. And because the internet here is unreliable, everything important keeps working when it drops.*

---

## 2. Introduction

The number of cameras installed in private premises in Pakistan has grown rapidly over the last decade — DHA and Bahria-style housing societies routinely deploy 20–80 cameras across their internal roads, gates, and common areas. The economic problem is the **mismatch between camera count and watcher count**. A society with 40 cameras typically has 1–3 night-shift guards. Continuous human attention drops sharply within 20 minutes; the result is that most installed CCTV is reviewed only after an incident, not during one.

Government Safe-City projects (Islamabad Safe City ~2,000 cameras, Punjab Safe Cities Authority ~10,000+ cameras across Lahore and other cities) operate at city scale and use foreign-vendor analytics — they are not procurable by a private society or campus. International commercial AI products (BriefCam, Avigilon, Sirix, IntelliSee, Eagle Eye Networks, Deep Sentinel) are subscription-licensed in USD per camera per year and assume reliable, high-upload internet.

**Both assumptions fail here.** Eight cameras at 2 Mbps is roughly 16 Mbps of *sustained upload, twenty-four hours a day*. Typical society-grade connections in Pakistan cannot supply that, and at thirty cameras the requirement becomes absurd. Any architecture that assumes continuous video upload has already failed this market before pricing is even discussed. There is also a data-sovereignty dimension: residents' video leaving the premises for a foreign datacentre is a political and reputational problem for a society management committee, independent of technical merit.

Nigraan exists to fill this gap with **a system that runs inference locally on commodity hardware, requires no recurring subscription, keeps video inside the perimeter, continues operating through network partitions, and is operationally tuned for Pakistani contexts** (WhatsApp delivery, low bandwidth, Urdu interface for field users, no biometric identification).

> **Plain-English summary:** *Cameras are everywhere; people watching them are not. Foreign products need cloud and money we don't have — and the upload bandwidth they assume simply doesn't exist here. Government Safe-City systems are not for sale to a society. Nigraan is the missing local option.*

---

## 3. Problem Statement

Three concrete failures define the surveillance gap Nigraan addresses:

1. **Detection failure** — One night-shift guard cannot meaningfully monitor a wall of 30 live feeds. Important events are missed in real time.
2. **Night-time blindness** — Standard cameras and basic motion analytics degrade sharply in low light, exactly when most premise crimes occur.
3. **Communication gap** — Even when an event is noticed, alerting the responding guard (in another building, in the field, or off-shift) is slow and informal — a phone call or radio call with no attached evidence and no incident record.

**Why "just use walkie-talkies" is not a sufficient answer:** In a small, single-room premises (e.g. a retail shop), radios are sufficient. The problem space Nigraan targets is fundamentally different: premises with multiple buildings, multi-floor structures, perimeter walls, and 10+ cameras where a small night-shift cannot maintain visual coverage of every feed simultaneously. **In these environments, the bottleneck is not communication between guards — it is detection of the event itself, which radio cannot solve.**

> **Plain-English summary:** *Three failures: nobody is watching enough screens, the dark hides everything, and even when something is noticed, alerting the right person is slow. Walkie-talkies do not fix the first two failures, and that is the fight we are picking.*

---

## 4. Solution Overview

Nigraan converts a passive multi-camera CCTV install into an active decision-support system through seven co-operating layers, each addressing a specific failure mode of either prior commercial systems or pure-AI prototypes:

1. **Existing-camera ingestion (RTSP, no new hardware)** — installs onto whatever cameras are already there, preferring each camera's low-resolution sub-stream profile.
2. **Multi-stage frame filtering (CPU-friendly gatekeeper)** — discards 90 %+ of incoming frames before any classifier runs, making CPU-only deployment viable.
3. **Two-tier cascade (binary screener → temporal classifier)** — a cheap binary model over motion-encoded input decides *whether to spend compute*; the heavy spatiotemporal model decides *what happened*, and only runs on the ~1 % of windows that escalate.
4. **Deterministic zone-and-schedule rules** — Intrusion is a predicate over person, place and time, not a visual category. It is detected by rule, not by model, which makes it more accurate, cheaper, explainable, and deterministic in a live demo.
5. **Priority-tiered routing with human-in-the-loop where it adds information** — CRITICAL events (high-confidence class **plus** a corroborating weapon signal, or a panic press) are auto-verified and dispatched to the nearest on-duty guard immediately, with both the operator and command notified and either able to recall in one action. HIGH events reach the operator and command queues simultaneously and either may verify. MEDIUM events go to an operator for one-click verification — this is where human judgement genuinely adds information. LOW is logged silently. **Either the operator or command may dispatch**, and nothing may sit unattended: `PENDING_VERIFICATION` escalates at 60 s, `VERIFIED` auto-assigns at 90 s. Reduces false alarms without paying a human round-trip on the cases that cannot wait (BDR-008).
6. **Cross-camera suspect tracking via appearance-based Re-ID** — answers "where did they come from / where did they go" without facial biometrics, sidestepping legal and ethical concerns.
7. **Partition-tolerant delivery** — alerts reach operators (web), command (web), and guards (mobile) over the LAN. When the internet link is up, delivery additionally fans out to WhatsApp, SMS, Email and push. **Core functions continue with the internet physically disconnected**, and queued messages replay idempotently on reconnection.

> **Plain-English summary:** *Cheap filtering first, expensive AI only when it's worth it, rules where rules beat models, humans verify ambiguous cases, suspects tracked across cameras, alerts delivered on every channel that works — and everything important keeps running when the link drops.*

### 4.1 Business Objectives

All targets are tagged: **[Target]** = we will measure it · **[Literature]** = published basis · **[Demo]** = live in defence.

| ID | Objective | Measurable Target | Tag |
|---|---|---|---|
| **BO-1** | Develop a two-tier crime detection cascade — a binary anomaly screener over motion-encoded input, and a temporal classifier assigning one of 4 classes (Fighting, Assault, Robbery, Shooting). | Event-level weighted-average F1 ≥ 0.70, reported per class on three held-out sets. | [Target] |
| **BO-2** | Implement a deterministic zone-and-schedule rule engine detecting Intrusion, with an operator-facing zone/tripwire editor. | Intrusion alert fires within 2 s of a person entering an active zone; zero model involvement. | [Demo] |
| **BO-3** | Implement a low-light enhancement module (CLAHE + gamma) so detection remains useful at night. | ≥ 40 % relative F1 lift, measured on genuinely dark real footage. | [Target] |
| **BO-4** | Design and implement AI-assisted triage prioritising High / Medium / Low confidence with human verification on Medium. | Operator can verify or dismiss in ≤ 2 clicks, at equal interaction cost. | [Demo] |
| **BO-5** | Build a real-time alerting system delivering verified incidents to operator, command dashboard, and mobile app. | End-to-end latency < 3 s on 8+ concurrent streams; mobile push ≤ 10 s of verification. | [Target] |
| **BO-6** | Ensure real-time processing efficiency on commodity CPU hardware via frame skipping, gatekeeper, sub-stream ingestion and ONNX Runtime. | < 10 % of frames reach the temporal classifier; per-model CPU budget published. | [Target] |
| **BO-7** | Build a React Native mobile app for on-site guards with push notifications, status updates, panic button, **Urdu interface**, and an offline-first local write log. | Offline updates reconcile within 30 s of reconnection, with no duplicate transitions. | [Target] |
| **BO-8** | Implement a **Security Intelligence Assistant** providing templated analytics queries, automated shift briefings and incident report narration, with an on-device model fallback when the link is down. | 100 % of database access via pre-written parameterised templates — zero model-composed SQL; briefings generate offline. | [Target] |
| **BO-9** | Provide analytical dashboards (heatmaps, temporal trends, patrol-planning views, model-performance metrics). | All metrics refreshed at most every 15 minutes. | [Target] |
| **BO-10** | **Maintain end-to-end CPU-only edge deployability** — full system runs on a single commodity mini-PC with no GPU on site and no cloud dependency for any core function. | Per-site BOM ≤ PKR 250,000; system continues operating with the internet cable physically removed. | [Demo] |
| **BO-11** | **Demonstrate a measured false-alarm rate on ordinary footage**, and publish a scene-bias ablation validating the Tier-1 design. | ≤ 2 unverified alerts per camera per 8-hour shift; background-only control accuracy reported alongside the full model. | [Target] |

> **Plain-English summary:** *Eleven measurable promises. Each one has either a number we will report, a published basis, or a live demo. No vague "we will improve security" claims.*

---

## 5. Vision Statement

For **the security teams of gated housing societies, university campuses, and industrial parks** who are overwhelmed by continuous manual monitoring of large CCTV networks and unable to respond proactively due to **human fatigue, poor night-time visibility, and fragmented communication channels between operators and field guards**, **the Nigraan platform is** an edge-AI, real-time crime detection and decision-support system **that** automatically detects criminal activity from live CCTV feeds using a two-tier cascade and a deterministic zone rule engine, prioritises alerts through an intelligent triage mechanism, delivers verified incidents to on-site command dashboards and a mobile app within seconds, tracks suspect movements across cameras using appearance-based Person Re-Identification, and provides data-driven analytics to support patrol planning. **Unlike** conventional CCTV that relies entirely on human vigilance, and existing commercial AI platforms (BriefCam, Avigilon, Sirix, IntelliSee, Eagle Eye Networks) that run inference in the cloud on subscription pricing and assume upload bandwidth this market does not have, **our product Nigraan** runs inference **on the premises**, keeps all video inside the perimeter, **remains fully operational through network partitions**, and is operationally tuned for the Pakistani mid-tier buyer (WhatsApp delivery, Urdu interface, no biometrics, no per-camera subscription, no GPU on site).

> **Plain-English summary:** *We name who we serve, what problem they have, what Nigraan is, and exactly why it is different from each named competitor — without inflating the difference. Every distinct claim in this paragraph is also a numbered objective.*

---

## 6. Scope

### 6.1 In-Scope

The Nigraan platform development covers:

- **Live multi-camera ingestion** from RTSP IP cameras at a single bounded premises (sub-stream profile preferred).
- **Two-tier cascade detection** of 4 learned crime classes (Fighting, Assault, Robbery, Shooting).
- **Rule-based Intrusion detection** via a zone-and-schedule engine, with an **operator-facing zone/tripwire editor**.
- **Weapon sub-detection** that raises the priority of an existing alert and annotates evidence — never raises an alert alone. Zone-and-shift suppression for registered guards.
- **Low-light enhancement** (CLAHE + gamma) applied automatically to dark frames.
- **AI-assisted triage** routing alerts as High / Medium / Low priority.
- **Cross-camera Person Re-ID** for appearance-based suspect trail construction (forward + backward in time), with bounded embedding cost.
- **Operator Surveillance Dashboard** (web).
- **Security Command Dashboard** (web) with map, dispatch controls, analytics and incident reports.
- **Mobile app for on-site security guards** (React Native, Android + iOS) with push notifications, evidence viewing, status updates, assignment accept/reject, panic button, **Urdu interface with RTL layout**, and an offline-first local write log.
- **Multi-channel notifications** with store-and-forward delivery: FCM Push and SMS shipped live; WhatsApp Business and Email implemented as adapters against the same interface.
- **Privacy-preserving evidence**: automatic blurring of bystander faces, with audit-logged unmask.
- **Analytical dashboards**: heatmaps, temporal trends, patrol-planning views, model-performance metrics.
- **Closed active-learning loop**: operator dismissals, operator-reported **missed detections**, and **guard on-scene outcomes** all feed the offline retraining dataset.
- **Evaluation harness**: event-level matching protocol, three held-out test sets, false-alarm-rate measurement, scene-bias ablation.
- **Admin panel** with user and camera registry, zone configuration, and hot-applied pipeline configuration.
- **Watchdog and operational tooling**: service health monitoring with admin SMS, structured logging, nightly backup with tested restore, CI pipeline, RTSP simulator, one-command deployment.
- **Partition-tolerant operation** as a system-level guarantee.
- **Optional cloud metadata sync** (feature-flagged; metadata only, never video).

### 6.2 Out-of-Scope

Explicit boundaries we will defend:

- **No biometric / facial identification.** Re-ID uses appearance-only embeddings (clothing, body shape) — no face matching, no NADRA-style identity lookup.
- **No video leaves the premises.** Evidence and live streams never transit the internet. Only incident metadata is eligible for optional off-site sync.
- **No model-composed SQL.** The Security Intelligence Assistant selects from pre-written parameterised query templates and fills slots. It never writes SQL. This eliminates the injection and escape risk class rather than filtering for it.
- **No autonomous police dispatch.** Every off-site notification requires a human verification step.
- **No new camera hardware required.** Works with any RTSP camera.
- **No proprietary VMS lock-in.** Open-source stack from end to end.
- **No multi-tenant SaaS.** Each deployment is single-organisation, single-site.
- **No predictive crime forecasting.** We surface trends; we do not predict future crimes.
- **No cloud dependency for core functions.** All detection, alerting, recording, and operator workflows must work with the internet cable physically unplugged.
- **No real-time production model retraining.** Active learning collects labelled examples; retraining is offline between releases.

### 6.3 Future Scope (Designed-For, Not Built-In)

The following are deliberately deferred. The v1 architecture leaves an explicit hook for each so adding it later does not require rework. **Each deferral has a technical reason, not merely a schedule reason** — this is what makes the boundary defensible.

| Capability | Why deferred | Architectural hook left in place |
|---|---|---|
| **Audio detection** (gunshot, scream, glass-break) | Most cameras at the pilot lack microphones; depends on hardware we cannot guarantee. | Detection event bus has a reserved `audio_detection` channel; the triage agent already accepts a generic `(modality, class, confidence)` tuple. |
| **PTZ auto-tracking** | Panning invalidates the fixed-view assumption MOG2 depends on — the whole frame becomes motion, blinding the gatekeeper on that camera during the very incident we care about. It also breaks the fixed geometry the Re-ID trail and map pins rely on, and requires hardware absent at the pilot. | M02 retains the ONVIF `send_ptz()` transport function; only the tracking control loop is deferred. |
| **ANPR and licence-plate redaction** | Independent CV pipeline with its own model and dataset; plates are rarely legible at CCTV distance in the pedestrian-focused classes v1 targets. | A parallel sub-detector branch is reserved in M03; M05's blur pipeline is model-agnostic and accepts an additional detector without restructuring. |
| **Loitering detection** | Meaningful only once the zone engine and base classes are stable; adds per-person, per-zone dwell-time state. | The v1 zone engine already evaluates `(person, zone, time)`; loitering is the same predicate with a duration threshold. |
| **Manual evidence redaction editor** | Face auto-blur already satisfies the privacy requirement; manual redaction is polish. | M05's blur stage is a pipeline step; a manual mask is an additional input to the same stage. |
| **Multi-site read-only aggregation console** | Only meaningful after deployment at ≥ 2 sites. | The v1 optional cloud metadata sync already pushes exactly the records such a console would consume. |

> **Plain-English summary:** *In-scope = what we build. Out-of-scope = what we deliberately will not build. Future-scope = what we did not build now but designed the system to accept later. When the panel asks "what about audio or PTZ?", the answer is "designed-for, not built-in — here is the hook, and here is the technical reason it is not in v1."*

---

## 7. Edge Deployment and Partition Tolerance

Nigraan is an **edge-AI system**: inference runs on the premises, adjacent to the cameras. A direct consequence is that the system sits on the wrong side of an unreliable network link from the services it wants to notify. Rather than treating that as a defect to be tolerated, we treat it as a design requirement.

### 7.1 Why compute is at the edge

| | Cloud-inference surveillance | **Nigraan (edge inference)** |
|---|---|---|
| Bandwidth, 8 cameras | ~16 Mbps sustained upload, 24/7 | ~0 (LAN only) |
| Cost model | Per-camera annual subscription + cloud GPU | One-time hardware, no recurring fee |
| **Behaviour during ISP outage** | **Detection stops entirely** | **Detection, recording, dashboards and mobile continue** |
| Resident video leaves the premises | Yes | **No** |
| Detection latency | Round-trip to datacentre | Sub-second, local |
| Cloud used for | Everything | Notification fan-out + optional metadata sync |

The third row is decisive. A security system whose detection stops when the ISP has a bad afternoon is not a security system — and in this deployment context, "the internet is down" is an ordinary Tuesday.

### 7.2 The two operating modes

| Mode | Behaviour |
|---|---|
| **Connected** | Everything in LAN-primary mode, **plus** outbound notification fan-out, off-site mobile access, optional cloud metadata sync, and full natural-language assistant output via the cloud model. |
| **Partitioned** *(internet link down)* | Detection, operator dashboard, command dashboard, mobile app on local WiFi, evidence recording and suspect tracking all continue **uninterrupted**. Outbound notifications are held in a durable local queue. A persistent banner indicates the partition; an audible siren on the operator dashboard is the redundant alert channel. The assistant falls back to the on-device model for briefings, and templated queries return formatted tables with no model involvement at all. |

**The mechanism, in systems terms:** outbound delivery is **store-and-forward with eventual consistency**. Notifications are appended to a durable local queue during a partition and **replayed idempotently** on reconnection, keyed so a replayed message cannot produce a duplicate alert. The guard mobile app is **offline-first**: status transitions are written to a local log with a client-generated action ID and reconciled against the server on reconnect, with the server treating repeated action IDs as no-ops. This is a partition-tolerant (AP) design trading momentary staleness of off-site observers for uninterrupted availability of on-site operations — the correct trade for this domain, since everyone who must act is inside the perimeter.

### 7.3 Cloud-optional coordination tier

When connectivity is available, incident **metadata** — class, confidence, timestamps, zone, status, thumbnail reference — may be pushed to an optional cloud endpoint. Video and evidence files are never included.

This provides off-site backup of the incident record (an answer to *"what if the edge server is stolen or destroyed?"*), remote visibility for an off-site security manager, and the foundation for the future multi-site console. Bandwidth cost is a few kilobytes per incident against 16 Mbps of continuous video. The tier is feature-flagged; disabling it changes no on-site behaviour.

**The principle: compute at the edge, coordination in the cloud.**

> **Plain-English summary:** *Two modes. Connected = everything works. Link down = everything inside the building still works; outbound messages queue and send themselves when the line returns, without duplicating. Cloud is used for coordination, never for video.*

---

## 8. Detection Architecture (Plain English)

Memorise this section.

### 8.0 System Data-Flow Diagram (which module touches what, and when)

This diagram exists to make the boundary between modules **visually obvious**. A frame flows *through* modules in a chain — it never sits in two modules at once. The same is true for every other piece of data. **There is no overlap.**

```
                                                            ┌───────────────────────────────┐
                                                            │  M01 — Auth & RBAC            │
                                                            │  (every API call passes here) │
                                                            └────────────┬──────────────────┘
                                                                         │ JWT validation
                                                                         ▼
 ┌───────────┐    RTSP   ┌─────────────────────────┐  decoded  ┌───────────────────────────┐
 │ IP Camera ├──────────►│  M02 — Video Ingestion  ├──frames──►│ M03 — AI Video Pipeline    │
 │ (RTSP     │           │  • RTSP socket          │  in RAM   │ • Low-light enhance        │
 │  sub-     │           │  • Decode bytes→array   │  buffer   │ • Gatekeeper (3 stages)    │
 │  stream)  │           │  • Bounded rolling buf. │           │ • Zone + schedule rules    │
 │           │           │  • Stream health        │           │ • Tier-1 binary screener   │
 │           │           │  • Camera metadata      │           │ • Sliding-window aggregator│
 │           │           │  (NO ML, NO inference)  │           │ • Tier-2 temporal classifier│
 └───────────┘           └────┬────────────────────┘           │ • Weapon sub-detector      │
                              │                                └───────────┬───────────────┘
                              │ raw frames                                 │ DetectionEvent
                              │ (pre-incident                              │ (durable stream)
                              │  snapshot on alert)                        ▼
                              │                              ┌───────────────────────────────┐
                              ▼                              │ M06 — Incident Lifecycle      │
                ┌──────────────────────────┐                 │ • State machine               │
                │ M05 — Evidence Capture   │                 │   DETECTED → PENDING → ...    │
                │ • 30-sec pre-clip extract│◄────────────────┤ • Socket.IO to M07            │
                │ • Face auto-blur         │                 │ • Store-and-forward fan-out:  │
                │ • Encode H.264           │                 │   FCM / SMS (+ WA / Email)    │
                │ • Upload to MinIO        │                 │ • Durable local queue         │
                │ • Pre-signed URL         │                 │ • Optional cloud metadata sync│
                └──────────┬───────────────┘                 └─┬───────┬──────────┬──────────┘
                           │ evidence URL                      │       │          │
                           │                                   │       │          │ FCM push
                           ▼                                   ▼       ▼          ▼
                ┌──────────────────────────┐    person   ┌─────────┐ ┌─────────┐ ┌──────────┐
                │ PostgreSQL Incidents DB  │    crops    │ M07     │ │ M08     │ │ M11      │
                │ (single source of truth) │◄───┐        │ Operator│ │ Sec Cmd │ │ Mobile   │
                └──────────┬───────────────┘    │        │ Dash    │ │ Dash    │ │ App      │
                           │                    │        │ (web)   │ │ (web)   │ │ (RN)     │
            read-only      │ writes/reads       │        │ verify/ │ │ dispatch│ │ acknow., │
            queries        │                    │        │ dismiss │ │ map     │ │ panic,   │
        ┌──────────────────┼────────────────────┼────┐   │ zone    │ │ reports │ │ offline  │
        │                  │                    │    │   │ editor  │ │         │ │ Urdu     │
        ▼                  ▼                    │    │   └─────────┘ └─────────┘ └──────────┘
   ┌──────────┐      ┌───────────┐              │    │
   │ M09      │      │ M12       │       ┌──────┴──┐ │
   │ Crime    │      │ Security  │       │ M04     │ │
   │ Analytics│      │ Intel.    │       │ Re-ID   │ │
   │ • Heatmap│      │ Assistant │       │ • OSNet │ │
   │ • Trends │      │ • Templated       │ • Bounded│ │
   │ • Patrol │      │   queries │       │   cost  │ │
   │   view   │      │ • Briefing│       │ • Trail │ │
   └──────────┘      │ • Narration       │   build │ │
                     │ • Offline │       └─────────┘ │
                     │   fallback│                   │
                     └───────────┘                   │
                                                     │
                          ┌──────────────┐           │
                          │ M10          │           │
                          │ Model Perf + │◄──────────┘
                          │ Evaluation + │   gatekeeper metrics · dismissals ·
                          │ Active-      │   missed-detection reports ·
                          │ Learning     │   guard outcomes
                          └──────────────┘

                          ┌──────────────────────────────────────────┐
                          │ M13 — Admin Panel + Watchdog             │
                          │ • User CRUD · Camera + Zone registry     │
                          │ • Hot pipeline config · Audit browser    │
                          │ • Service health + admin SMS on down     │
                          │ • Nightly backup + tested restore        │
                          └──────────────────────────────────────────┘
```

**Read this diagram top-to-bottom and the answer to "why are M02 and M03 different?" becomes self-evident:** M02 lives at the network boundary and produces decoded frames; M03 consumes those frames and produces DetectionEvents; M06 consumes DetectionEvents and produces dashboard updates and notifications. **A frame never lives in two boxes at once; a responsibility never spans two boxes.** Note also that there is now **no arrow from M03 back to M02** — the PTZ control loop that created that cycle has been deferred, so the module graph is genuinely acyclic.

### 8.1 The frame's journey, step by step

```
 1. Camera (RTSP sub-stream)   → frame arrives at 30 fps
 2. Frame Skipper              → keep 1 in N (default N=3); 67% dropped
 3. Bouncer 1 — Motion (MOG2)  → drop if motion < 2% or > 60% of frame
 4. Bouncer 2 — Person (YOLO)  → drop if no person present
 5. Bouncer 3 — Chaos (OptFlow)→ drop if motion is calm/routine
 6. Tier-1 — Binary Screener   → EfficientNet-B0 on motion-stacked input.
                                 Normal or anomalous? It does NOT assign a class.
 7. Sliding-Window Aggregator  → escalate only if 8 of last 10 sampled frames agree
 8. Tier-2 — Temporal Classifier → VideoMAE on the 16-frame buffer; assigns one of
                                 4 classes + confidence (only ~1% reach here)
 9. Triage Agent               → HIGH (≥90%) / MEDIUM (60–89%) / LOW (<60%)
10. Action Layer               → operator queue + dashboards + notifications
```

Step 1 happens inside M02. Steps 2–8 happen inside M03. Steps 9–10 happen inside M06.

**Parallel branch — Zone-and-schedule rules (Intrusion).** Bouncer 2's person detections are additionally evaluated against the configured zone polygons and their active hours. A person inside an active zone raises an Intrusion alert immediately, with no model involvement. This runs alongside the classifier cascade, not inside it.

**Parallel branch — Weapon sub-detection.** A separate YOLO weapon detector runs on Bouncer-2-passing frames at a reduced rate. Because weapon detection at CCTV resolution has limited precision, a weapon hit **never raises an alert on its own** — it elevates the priority of an existing action or zone alert and annotates the stored evidence. Detections are suppressed when the carrier is inside a registered guard zone during a registered guard shift.

**Parallel branch — Cross-camera Re-ID.** Detected persons receive a 128-D appearance embedding (OSNet — non-biometric), extracted **once per tracked person every ~2 seconds** to bound CPU cost. When a HIGH alert fires, the system queries the last 30 minutes across all cameras for cosine-similarity matches, producing a chronological backward trail ("where did the suspect come from") and continuing forward ("where did they go").

> **Plain-English summary:** *A frame must survive five filters before the heavy model looks at it — and the cheap model only says "suspicious or not", never "what crime". Intrusion is caught by a rule, not a model. Weapons raise the priority of an alert but never create one. Once a real event fires, we look backwards across all cameras to find where the suspect came from and forwards to find where they went — using clothing and body shape, never a face.*

### 8.2 Why this architecture replaced its predecessors

The original v1 architecture used a single heavy 3D CNN (C3D / SlowFast) on every gatekeeper-passing frame. Version 2.0 replaced that with a two-tier cascade whose Tier-1 was a single-frame six-class image classifier. **Version 2.1 corrects Tier-1 again** — the row marked ⚠ below is the change made during design review, and it is the most important design decision in the system.

| Weakness | What goes wrong | How the current design fixes it |
|---|---|---|
| All-or-nothing inference (v1) | Even harmless "person walking calmly" frames spin up an expensive inference | Tier-1 acts as a cheap second filter before the heavy model |
| Single point of failure in classification (v1) | One model decides; no backstop; false positives go straight to the operator | Two independent models must agree; ensemble effect cuts the false-positive rate |
| Hard dependency on heavy compute (v1) | C3D / SlowFast is 2–4 s per 16-frame window on CPU × 16 cameras = unworkable | EfficientNet-B0 is ~80 ms on CPU; VideoMAE runs only on the ~1 % Tier-1 escalates → **CPU-only is technically honest** |
| No temporal smoothing (v1) | A single noisy window can fire a false alert | K-of-N sliding window: single-frame noise cannot trigger an alert |
| ⚠ **Frame classifier trained on video-level labels (v2.0)** | UCF-Crime gives one label per video. A 4-minute "Assault" clip with an 8-second assault yields hundreds of frames labelled `Assault` of which a handful contain one. The only signal consistent across them is the **background** — so the model learns the corridor, not the behaviour. It scores well on the same corpus and collapses elsewhere. **No amount of class rebalancing fixes a label-structure problem.** | **Tier-1 is trained only on frame-level-annotated sources** (§10) |
| ⚠ **Single frames do not contain the answer (v2.0)** | Fighting and Assault are distinguished by reciprocity over time; Robbery by coercion, not appearance; a handgun at CCTV distance is a handful of pixels. These are *temporal* classes. | **Tier-1 answers a binary question on motion-encoded input**; all class assignment moves to Tier-2, the only component that observes time |
| ⚠ **Aggregator starved by a multi-class Tier-1 (v2.0)** | Requiring 8 of 10 frames to agree on *the same one of five confusable classes* would almost never fire, silently destroying recall | Over a **binary** screener, 8-of-10 is a robust temporal filter working as designed. K and N are runtime-configurable |
| **Intrusion modelled as a learned class (v1 and v2.0)** | Intrusion is a predicate over person, place and time. There is no appearance signature for trespass; asking a classifier to learn one degrades the classes around it | **Deterministic zone-and-schedule rule** on Bouncer 2's person detections — more accurate, cheaper, explainable, deterministic in a live demo, and it reduces the learned task from five classes to four |

**One-sentence panel answer (memorise this):**
> *"The single-stage temporal pipeline assumed a GPU and gave coarse output. The two-tier hybrid fixed that — but our first Tier-1 asked a single frame to name a crime, trained on video-level labels, so it was learning backgrounds rather than behaviour. We measured that, restructured Tier-1 into a binary screener over motion-encoded input trained only on frame-level-annotated data, moved all class assignment to the temporal stage, and made Intrusion a deterministic rule rather than a class. The cascade is unchanged; what each stage is asked to decide is now something it can actually decide."*

> **Plain-English summary:** *Old design = one heavy model on every frame, needs GPU. Second design = cheap model naming crimes from single frames — which cannot work, because the labels were wrong and one frame doesn't show a crime. Current design = cheap model answering only "is this worth looking at", heavy model naming the crime, and a plain rule for trespass. We found the flaw ourselves and measured it.*

---

## 9. Modules (M01 – M13)

> **Important note on module count and ownership boundaries:**
> The previous panel raised concern that *"the same kind of work was distributed across different modules"*. This document explicitly avoids that mistake.
>
> We keep the **13-module structure**. New capabilities are **not** split into new modules; each is added as a functional requirement inside the module that already owns the surface area it touches. This keeps boundaries clean and prevents responsibility duplication.
>
> The full FR-by-FR specification lives in `SRS_v2.md` §5 and `MODULES_v2.md`.

### Module Index

| ID | Module | Priority | Owner Vertical |
|---|---|---|---|
| **M01** | User Authentication & Access Control | CRITICAL | Sarwat (Backend) |
| **M02** | Video Ingestion & Stream Management | CRITICAL | Sarwat (Backend) |
| **M03** | AI Video Processing Pipeline (two-tier cascade + zone rules + weapon) | CRITICAL | Hashir (AI/ML) |
| **M04** | Person Re-Identification & Tracking (cross-camera, forward + backward) | HIGH | Hashir (AI/ML) |
| **M05** | Evidence Capture, Storage & Privacy Blurring | HIGH | Ali (Frontend / Integration) |
| **M06** | Incident Lifecycle & Partition-Tolerant Dispatch | CRITICAL | Sarwat (Backend) |
| **M07** | Operator Surveillance Dashboard + Zone Editor | HIGH | Ali (Frontend) |
| **M08** | Security Command Dashboard *(renamed from "Police Command")* | HIGH | Ali (Frontend) |
| **M09** | Crime Analytics & Reporting | MEDIUM | Hashir (Data) |
| **M10** | Model Performance, Evaluation & Active-Learning | MEDIUM | Hashir (AI/ML) |
| **M11** | Mobile Application for On-Site Guards *(renamed from "Field Officers")* with Panic Button + Urdu | HIGH | Ali (Frontend / Mobile) |
| **M12** | Security Intelligence Assistant *(renamed from "AI Chatbot")* | MEDIUM | Ali (Frontend / Integration) |
| **M13** | Admin Panel + Watchdog + Operational Tooling | HIGH | Sarwat (Backend) |

### Capability → module-absorption map

**Every capability lives inside exactly one module — no overlap.**

| Capability | Absorbed into | Why this module |
|---|---|---|
| Two-tier cascade (Tier-1 binary screener + Tier-2 VideoMAE) | M03 | Same data, same processing surface |
| Motion-stacked input construction | M03 | A pre-processing step of Tier-1 |
| Sliding-window aggregator (K-of-N temporal smoothing) | M03 | Same processing pipeline |
| **Zone-and-schedule rule engine (Intrusion)** | M03 | Evaluated on Bouncer 2's person detections; same event bus, same triage path |
| **Zone drawing / editing UI** | M07 | It is a user-facing drawing surface over a camera view |
| Weapon sub-detector + zone/shift suppression | M03 | Reuses YOLO infra, same event bus |
| Cross-camera Re-ID (forward + backward trail), bounded cost | M04 | M04 already owns appearance embeddings |
| Face auto-blurring on evidence | M05 | M05 already owns evidence transformations |
| Audit-logged unmask | M05 (action) + M01 (audit table) | Action in M05, log entry via M01's audit infra |
| Store-and-forward notification fan-out + idempotent replay | M06 | M06 already owns the dispatch event |
| **Optional cloud metadata sync** | M06 | It is another outbound effect of the same incident event |
| **Unattended-alert escalation timer** | M06 | A timer-driven transition on the state machine M06 owns |
| Panic button on mobile | M11 | Lives entirely inside the mobile surface |
| **Urdu / RTL localisation** | M11 (UI) + M12 (assistant output) | Each surface localises its own strings |
| **Missed-detection reporting** | M07 (capture) + M10 (consumption) | Operator reports it; the label pipeline consumes it |
| **Guard on-scene outcome capture** | M11 (capture) + M10 (consumption) | Same split |
| Active-learning export (all three label sources) | M10 | M10 already owns model versions and metrics |
| **Three-test-set evaluation + event-matching + FAR + ablation** | M10 | M10 already owns evaluation reporting |
| Watchdog + admin SMS-on-down | M13 | M13 already owns the system-health surface |
| **CI, structured logging, backup/restore, RTSP simulator, one-command deploy** | M13 | M13 owns operational concerns |
| Partition-tolerant operation | System-level NFR (§12) + FRs in M02 (reconnect), M06 (queue + replay), M11 (offline log) | A cross-cutting property, not a new module |

> **Plain-English summary for the team:** *We did NOT add new modules. We made the existing 13 richer. Zone rules live where the person detector already lives; the zone editor lives where the UI already lives. Each capability has exactly one home, so no two modules do the same work — exactly what the panel told us to fix.*

### 9.1 Module Boundary Contract — what each module OWNS and is FORBIDDEN from doing

> **Why this section exists:** The previous panel asked *"isn't M02 doing the same thing as M03?"*. The honest answer is no, but the earlier documentation only said what each module *does*, never what it is *forbidden from doing*. That ambiguity is what lets a panel imagine overlap.
>
> **How to use this in the defence:** if the panel asks "doesn't M_X also do this?", look up M_X in this table and read the "Forbidden from" column out loud. The answer is built into the design.

| Module | OWNS *(this and only this)* | FORBIDDEN FROM *(belongs to another module)* |
|---|---|---|
| **M01** Auth & Access | JWT issuance + validation · RBAC role guard on every API request and every Socket.IO handshake · password hashing · rate limiting + lockout · CSRF protection · audit-log writes for security events | Storing business data · running ML models · serving any UI · making outbound network calls (no SMS/Email/WhatsApp/FCM) |
| **M02** Video Ingestion | RTSP socket lifecycle · frame decoding (bytes → NumPy) · **bounded rolling per-camera buffer with a stated byte budget** · stream health (HEALTHY/DEGRADED/OFFLINE) · camera metadata in DB · ONVIF PTZ transport function (hook retained; no v1 caller) | Running any ML model or inference · writing to MinIO · writing to the incidents DB · generating alerts · sending notifications |
| **M03** AI Video Pipeline | Low-light enhancement · 3-stage gatekeeper · motion-stack construction · Tier-1 binary screener · sliding-window aggregator · Tier-2 temporal classifier · **zone-and-schedule rule evaluation** · weapon sub-detector + zone/shift suppression · publishing DetectionEvent to a durable stream | Opening any RTSP/network socket · writing evidence files · writing to the incidents DB directly · sending notifications · running auth checks · **rendering the zone editor UI (that's M07)** |
| **M04** Person Re-ID | OSNet appearance-embedding extraction (128-D), rate-bounded per tracked person · embedding index · cosine matching · forward + backward chronological SuspectTrail construction · serving trail to M07/M08 | Running crime classification · facial / biometric identification · writing to incidents DB · UI rendering |
| **M05** Evidence + Privacy Blur | Pre-incident clip extraction from M02's buffer · keyframe snapshots · **face auto-blur** · H.264 encoding · upload to MinIO · pre-signed URL generation · audit-logged unmask | Running ML detection (consumes M03's events) · making notification fan-out decisions · maintaining frame buffers (uses M02's) · UI rendering · **licence-plate detection (deferred)** |
| **M06** Incident Lifecycle + Dispatch | Incident state machine (DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED → ACKNOWLEDGED → ON_SCENE → RESOLVED, with DISMISSED from PENDING_VERIFICATION) · **unattended-alert escalation timer** · Socket.IO push to M07 · store-and-forward fan-out with **idempotent replay** · durable offline queue · optional cloud metadata sync · `incident_events` audit | Detecting crimes · running models · capturing evidence · rendering any UI · authenticating users · field-side status decisions (those originate at M11) |
| **M07** Operator Dashboard + Zone Editor | Real-time camera grid · alert queue panel · evidence viewer · Verify / Dismiss at symmetric interaction cost · dismissal undo window · **missed-detection reporting** · **zone/tripwire drawing editor** · suspect-trail timeline · Socket.IO consumption | Server-side state changes (calls M06) · running ML · **evaluating zone rules (that's M03)** · evidence file storage · dispatching guards (that's M08) · admin user CRUD |
| **M08** Security Command Dashboard | Interactive Leaflet map · incident pins · guard location badges · dispatch controls with nearest-guard default · **print-stylesheet incident report** · phase-duration response analytics · trail polylines | Operator alert verification (that's M07) · raw camera grid · running ML · admin functions · mobile-specific behaviour |
| **M09** Crime Analytics | Crime heatmap · temporal trend charts · **patrol-planning view (busiest hours and zones from raw counts)** · analytics summaries | Real-time alert handling · model-performance metrics (that's M10) · assistant query interface (that's M12) · admin operations · **any composite risk index with unvalidated weights** |
| **M10** Model Perf + Evaluation + Active-Learning | Per-class P/R/F1 with Pass/Fail badges · confusion matrix · gatekeeper funnel chart · **three-test-set evaluation with a defined event-matching rule** · **false-alarm rate on normal footage** · **scene-bias ablation results** · active-learning export from dismissals + missed detections + guard outcomes · model version history | Crime/incident analytics (that's M09) · running training in production (export only) · admin user CRUD |
| **M11** Mobile App | React Native UI (Android/iOS) · **Urdu strings + RTL layout** · FCM push reception + deep-link · biometric login · embedded incident map · status buttons · **assignment accept/reject** · **guard outcome capture on resolve** · panic button · **offline-first local write log with client action IDs** | Server-side state-machine logic (sends requests to M06; never owns truth) · running ML on device · operator-grade alert verification (that's M07) · admin functions |
| **M12** Security Intelligence Assistant | Intent routing · **parameterised query templates (never model-composed SQL)** · incident report narration from bounded structured payloads · scheduled shift briefing generation · **on-device model fallback when partitioned** · Urdu output · query + response audit log · rate limiting | Pre-built dashboards (that's M09) · model-performance metrics (that's M10) · any data modification · authenticating users (uses M01) · **composing SQL** |
| **M13** Admin + Watchdog + Ops | User CRUD + role assignment · camera and **zone** registry CRUD · pipeline configuration hot-applied without restart · audit-log browser · system-health dashboard + non-technical status page · service watchdog with admin SMS · **nightly backup with tested restore** · CI pipeline · structured logging configuration | Authenticating user requests at runtime (that's M01 — M13 manages user *records*) · running ML · serving evidence · operator workflows · field-guard workflows |

> **Plain-English rule for the team:** *If a panelist asks "isn't this the same as Module X?", read out the "Forbidden from" column for the module they're asking about. The answer is built into the design — by contract.*

### Module-level summary (one paragraph each)

**M01 — User Authentication & Access Control.** Single trust boundary. Issues JWT access tokens (15-min) + HttpOnly refresh tokens (7-day), with CSRF protection on state-changing routes. Five roles: OPERATOR, SECURITY_COMMAND, FIELD_GUARD, ADMIN, SOCIETY_MANAGER. **Also authenticates the Socket.IO handshake and assigns rooms from the role claim**, so real-time delivery is governed by the same guard as REST. Per-IP rate limiting precedes account lockout, so an attacker cannot disable the control room by failing logins. AuditLog table append-only.

**M02 — Video Ingestion & Stream Management.** Maintains persistent RTSP connections to all registered cameras, preferring each camera's sub-stream profile. AES-256 encrypts URLs at rest. Each camera keeps a **bounded rolling buffer with an explicit byte budget** (encoded packets or reduced-rate decoded frames, capped per camera) for pre-incident clip extraction by M05 — sized so total buffer memory cannot exhaust the edge box. Stream health exposed via API. Auto-reconnects within 5 s. Contains no ML.

**M03 — AI Video Processing Pipeline (the heart of the system).** Receives frames from M02, applies CLAHE/gamma low-light enhancement, runs the three-stage gatekeeper (MOG2 → YOLOv8n → optical flow), constructs the motion stack, runs the **Tier-1 binary screener** on every surviving frame, aggregates K-of-N votes, and escalates to **Tier-2 VideoMAE** only on confirmed windows (~1 %), which assigns one of 4 classes. **Zone-and-schedule rules** are evaluated in parallel on Bouncer 2's person detections and raise Intrusion alerts directly. A **parallel weapon sub-detector** raises priority and annotates evidence without ever raising an alert alone. Publishes DetectionEvents to a durable stream consumed by M06.

**M04 — Person Re-Identification & Tracking.** Extracts 128-D appearance embeddings (OSNet), rate-bounded to roughly one crop per tracked person every 2 seconds so the sustained CPU cost is capped. On HIGH alert, runs cosine-similarity queries **backward** and **forward** across all cameras for the last 30 minutes, building a chronological SuspectTrail with blind-spot annotations. Explicitly non-biometric.

**M05 — Evidence Capture, Storage & Privacy Blurring.** Async Celery worker extracts a pre-incident clip + keyframes from M02's buffer, encodes H.264 MP4, **auto-blurs bystander faces**, and stores to MinIO. Pre-signed URLs (1-hour expiry). **Audit-logged unmask** for unredacted access. 90-day retention. Licence-plate blurring is deferred (§6.3).

**M06 — Incident Lifecycle & Partition-Tolerant Dispatch.** State machine `DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED → ACKNOWLEDGED → ON_SCENE → RESOLVED / DISMISSED`, with a **timer-driven escalation** when an alert sits unattended past its threshold. The triage agent runs as a **dedicated consumer process reading a durable stream** — not in-process behind the API — so detections are never lost to a restart and never duplicated across workers. On VERIFIED, fans out notifications through Celery with retry. During a partition, outbound messages queue durably and **replay idempotently** on reconnection. Optionally pushes incident metadata to a cloud endpoint.

**M07 — Operator Surveillance Dashboard + Zone Editor.** Real-time camera grid. Alert queue with priority sort and defined multi-alert behaviour. Evidence review panel. Suspect trail visualisation. **Verify and Dismiss at equal interaction cost**, each within 2 clicks, with a 10-second undo on dismissal. **Missed-detection reporting.** **Zone/tripwire drawing editor** for configuring restricted areas and active hours. Socket.IO-driven; no page refresh.

**M08 — Security Command Dashboard.** Interactive Leaflet map showing camera positions, colour-coded incident pins, suspect-trail polylines and guard location badges. Dispatch controls with a nearest-on-duty-guard default. Incident reports produced via a print stylesheet rather than a server-side layout engine. Tab views: Evidence, Suspect Trail, Response Log.

**M09 — Crime Analytics & Reporting.** Heatmap over verified incident locations. Temporal trend charts (hour / day / week / month). Crime-type breakdown. **Patrol-planning view** — busiest hours and busiest zones derived directly from incident counts, with no composite index. Analytics summaries.

**M10 — Model Performance, Evaluation & Active-Learning.** Per-class precision/recall/F1 with Pass/Fail badges. Confusion matrix. Gatekeeper funnel chart. **Three-test-set evaluation** against a written event-matching rule. **False-alarm rate per camera-hour** from shadow-mode logging. **Scene-bias ablation results.** **Active-learning export** packaging all three label sources — dismissals, operator-reported missed detections, and guard on-scene outcomes — into a retraining-ready dataset.

**M11 — Mobile App for On-Site Security Guards & Responders.** React Native (Android + iOS), **with Urdu strings and RTL layout**. FCM push within 10 s of dispatch. Biometric login. Embedded incident map. Status buttons: EN ROUTE / ON SCENE / RESOLVED, plus **accept/reject** on assignment and **outcome capture** on resolve. **Panic button** with a confirm window. Status updates written to an **offline-first local log with client action IDs**, reconciled idempotently on reconnect, with queue state visible to the guard.

**M12 — Security Intelligence Assistant.** Three skills behind an intent router: **templated analytics queries** (the model selects a pre-written parameterised query and fills slots — it never composes SQL), **incident narration** (plain-English report text from a bounded structured payload), and **scheduled shift briefings** (automatic overnight summary delivered each morning). Answers in English or Urdu. Falls back to an on-device quantised model when partitioned, so briefings still generate offline; templated queries need no model at all. Retained defence-in-depth: read-only DB role, audit logging, rate limiting.

**M13 — Admin Panel + Watchdog + Operational Tooling.** User, camera and **zone** registry. Pipeline configuration applied without restart. Audit-log browser. Service health monitoring with admin SMS on sustained failure, backed by container restart policies rather than a bespoke supervisor. **Non-technical status page** for the society manager. **Nightly backup with a documented and once-executed restore.** CI pipeline, structured logging, RTSP simulator and one-command deployment.

> **Plain-English summary for the team:** *13 modules, each with a single responsibility. Read each paragraph above and you can defend it. The absorption map tells you exactly which module a panel question lands in.*

---

## 10. Datasets Strategy

Datasets are assigned roles according to **what their labels can actually support**. This is where version 2.0 went wrong, and correcting it is the most consequential change in this revision.

### 10.1 The label-structure problem

Datasets in this domain come in two kinds, and they are not interchangeable:

- **Video-level labels** (UCF-Crime, XD-Violence) — one label for an entire untrimmed video. Usable for training clip-level temporal models on *trimmed segments*. **Not usable for training a per-frame classifier**: a 4-minute "Assault" video with an 8-second assault produces hundreds of frames labelled `Assault` of which a handful contain one, so the only consistent signal is the background.
- **Frame-level labels** (UBI-Fights, ShanghaiTech, NWPU Campus, CUHK Avenue) — every frame annotated normal or anomalous. The only sources suitable for training or evaluating a frame-level screener.

### 10.2 Corrected dataset stack

| Role | Dataset | Why it is in the stack |
|---|---|---|
| **Tier-1 binary screener — primary** | **UBI-Fights** (frame-level annotated) | Provides clean positives *and* clean negatives **from the same video and the same camera**, so background cannot separate the classes. The strongest available structural defence against scene bias. |
| **Tier-1 — balanced trimmed positives** | **RWF-2000** | Perfectly balanced (1000/1000), tightly trimmed real-CCTV violence clips. |
| **Tier-1 — source diversity** | **RLVS** (1000/1000) | Different sources and framing from RWF-2000; guards against single-corpus overfitting. |
| **Tier-1 — negatives** | **ShanghaiTech + NWPU Campus normal splits** | Hours of labelled-normal fixed-camera campus surveillance — the closest freely available match to our deployment domain. |
| **Tier-2 temporal classifier** | **UCF-Crime test-split segments**, cut using the Sultani et al. temporal annotations | The 290 test videos ship with frame-level start/end annotations; cutting trimmed clips from these gives Tier-2 correctly-labelled temporal examples. Version 2.0 did not use this resource. |
| **Tier-2 — multi-context** | **XD-Violence** (surveillance-like subset, ≤ 20 % of mix) | Adds context diversity. Capped because much of the corpus is movie footage, whose cinematic framing our CCTV will never exhibit. |
| **Deployment proxy test set** | **NWPU Campus** and/or **ShanghaiTech held-out** | Campus surveillance, fixed cameras, frame-level labels, bounded-premises domain. Freely available. |
| **Deployment proxy — bonus** | **CRxK (2025)**, *if obtainable* | Multi-view re-enacted CCTV crimes. Access unconfirmed — treated as a bonus, never a dependency (R10). |
| **Own staged set** | Self-recorded: ~30–40 staged incidents, 2 h normal footage, ~50 cross-camera person pairs | Roughly one afternoon with three team members and a campus. The only dataset resembling our actual deployment — and the only one nobody could have downloaded. |
| **YOLO low-light fine-tune** | **DarkFace** | Real low-light images with person/face boxes. Replaces ExDark, which is still images of cats, cars and bicycles and cannot harden a person detector for our conditions. |
| **Weapon sub-detector** | **Roboflow weapon-detection-cctv v3 + ACF + Sohas** | Sohas adds CCTV-context weapon imagery to two datasets skewed toward close-range, high-resolution shots. |
| **Re-ID benchmark** | **MSMT17** + our own recorded pairs | 15 cameras, multi-time including night, indoor and outdoor. Market-1501 is daytime and high-resolution and says nothing about our conditions. |

**Excluded on ethical grounds:** DukeMTMC-reID, withdrawn by its authors over consent concerns — consistent with our no-biometrics position.

### 10.3 Splitting discipline

All splits are **scene-aware**: frames or clips from the same source video — and where identifiable, the same physical scene — never appear in both training and test. A random frame-level split would place near-identical frames on both sides and inflate every reported number.

### 10.4 Three-test-set evaluation

Every accuracy metric is reported on three held-out sets, per class, transparently:

1. **UCF-Crime test split** — academic comparability.
2. **Campus deployment proxy** (NWPU / ShanghaiTech) — fixed-camera surveillance domain.
3. **Own staged set** — the real deployment proxy.

Plus two studies that validate the architecture itself: the **scene-bias ablation** (train once normally, once with person regions blacked out — if the background-only control still scores well, the model never needed the people) and the **cross-dataset transfer** comparison between video-level-labelled and frame-level-labelled training sources.

Dataset licences and access status are recorded and verified in `DATA_PLAN.md`; the measurement protocol is defined in `EVAL_PLAN.md`.

> **Plain-English summary:** *Each dataset has one job, assigned by what its labels can support. We do not train a frame model on video labels — that was the mistake that made the old design learn backgrounds. We test on three different sets, and we run a control experiment to prove the model is looking at people rather than rooms.*

---

## 11. Success Criteria

| ID | Criterion | Tag | How we defend it |
|---|---|---|---|
| **SC-1** | **Event-level** weighted-average F1 ≥ 0.70 across the 4 learned classes, reported per class on **three** held-out sets (UCF-Crime test split, campus deployment proxy, own staged set). | [Target] | Published baselines on UCF-Crime range 0.55–0.80 weighted F1 (Sultani 2018; Karim WACV 2024). The event-matching rule is defined precisely in `EVAL_PLAN.md`, so the number is falsifiable. |
| **SC-2** | End-to-end detection latency < 3 s on **8+ concurrent RTSP streams**, CPU-only, with a published per-model CPU budget. | [Target] | Decomposed into sub-budgets: ingest ≤ 200 ms · gatekeeper ≤ 50 ms · Tier-1 ≤ 80 ms · Tier-2 (when triggered) ≤ 1.5 s · push ≤ 200 ms. The budget accounts for *all* concurrent models — cascade, weapon detector and Re-ID — not the action pipeline alone. |
| **SC-3** | < 10 % of frames reach Tier-2 under typical busy scenes. | [Target] | Live counter on the gatekeeper funnel chart — verifiable in demo. |
| **SC-4** | Low-light enhancement lifts F1 by ≥ 40 % relative to unenhanced baseline, measured on **genuinely dark real footage**, not only synthetically darkened frames. | [Target] | CLAHE + gamma is published with 30–50 % reported gains in low-light object detection (ExDark, BVI-Lowlight benchmarks). |
| **SC-5** | Operator can verify or dismiss in ≤ 2 clicks from the main view, **at equal interaction cost for both actions**. | [Demo] | Click-count verifiable live. Symmetry is deliberate: an asymmetry would engineer the over-trust failure mode identified in R6. |
| **SC-6** | Mobile push delivery ≤ 10 s of operator verification (connected mode). | [Target] | FCM SLA + measured timestamps in `incident_events`. |
| **SC-7** | System continues detecting, alerting, recording and tracking suspects with the internet physically disconnected; queued notifications replay **without duplicates** on reconnection; the assistant still generates a shift briefing offline. | [Demo] | We will pull the Ethernet cable on stage, generate a briefing with it still unplugged, then re-plug and show the queue flush cleanly. |
| **SC-8** | Per-site one-time cost ≤ PKR 250,000 (vs commercial > USD 50,000). | [Literature + BOM] | Public pricing references + our BOM in §15. |
| **SC-9** | **≤ 2 unverified alerts per camera per 8-hour shift on normal footage** — measured in shadow mode across the pilot dry-run week, with a pre-pilot proxy on a public labelled-normal campus split. | [Target] | The metric that actually determines deployability. F1 on curated crime clips says nothing about whether an operator receives 4 alerts a night or 400. Shadow mode records *decisions*, not footage, so it costs no additional recording effort. |
| **SC-10** | **Scene-bias ablation reported** — background-only control accuracy published alongside the full model, for both the original and corrected Tier-1 designs. | [Target] | A negative result honestly reported is a stronger contribution than a target quietly hit. |

**Defending numerical claims (the rule):** Every measurable claim is tagged **[Target]** (we will measure it and report what we get, even if under), **[Literature]** (cited basis), or **[Demo]** (panel-verifiable live). No number appears that cannot be traced to one of these three foundations.

> **Plain-English summary:** *Ten measurable promises across three categories of defence: targets we will measure, literature somebody else measured, and demos we perform live. No number floats unsupported — and two of them (SC-9, SC-10) are numbers most projects would rather not publish.*

---

## 12. Non-Functional Requirements (System-Level Summary)

Full per-module NFRs live in `SRS_v2.md` §6. This is the system-wide summary.

| Category | Requirement |
|---|---|
| **Performance** | End-to-end < 3 s for 8+ concurrent streams (CPU-only) with a published per-model CPU budget; dashboards load < 2 s; mobile push ≤ 10 s |
| **Capacity** | **8–12 cameras on the reference mini-PC (to be measured)**; scaling beyond by adding worker containers or an edge accelerator. We commit only to what we measure. |
| **Accuracy** | Event-level weighted F1 ≥ 0.70 on 4 classes across three test sets; **Re-ID Rank-1 measured on MSMT17 and on ≥ 50 site-recorded cross-camera pairs**; low-light F1 lift ≥ 40 %; false-alarm rate ≤ 2 per camera per shift |
| **Availability** | Full function under network partition; container restart policies plus health monitoring; admin SMS if a critical service is down > 60 s |
| **Reliability** | RTSP reconnect ≤ 5 s; notification retry 3× with back-off; **all outbound messages durably queued and idempotently replayed**; **nightly backup with a tested restore procedure** |
| **Security & Privacy** | bcrypt cost ≥ 12; JWT in HttpOnly cookies with CSRF protection; **Socket.IO handshake authenticated and rooms role-gated**; per-IP rate limiting on auth; AES-256 RTSP URLs; TLS 1.3 inter-service; read-only DB role for the assistant; **no model-composed SQL**; face auto-blur on evidence; immutable audit log; API docs gated in production |
| **Observability** | **Structured JSON logging with correlation IDs traceable from frame to incident to notification**; gatekeeper and pipeline counters persisted and charted over time |
| **Usability** | Critical actions ≤ 2 clicks at symmetric cost; alerts visible < 5 s without refresh; mobile glanceable with ≥ 44 × 44 px touch targets; **Urdu strings and RTL layout on the mobile app and assistant output** |
| **Portability** | Backend in Docker Compose on Ubuntu 22.04; React on Chrome/Firefox/Edge; React Native on Android 10+ / iOS 14+ |
| **Maintainability** | OpenAPI auto-docs; hot-reload pipeline config; **CI running tests and lint on every push**; PyTest ≥ 80 % coverage on backend and AI modules; one-command deployment; documented runbook |
| **Scalability** | Celery and AI workers horizontally scalable; Docker Compose → Kubernetes upgrade path without application code change |

> **Plain-English summary:** *NFRs are the rules every module follows regardless of feature. Speed, capacity, accuracy, uptime, reliability, security, observability, usability, portability, maintainability, scalability — one row each, and capacity is now a number we will measure rather than one we hope for.*

---

## 13. Risks & Mitigations

| # | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R1 | **Label noise** — video-level labels used for frame-level training produce a model that learns scene context rather than behaviour | H | **H** | Tier-1 trained **only** on frame-level-annotated sources (§10) · binary target · motion-stacked input · scene-bias ablation as a standing control (SC-10) · scene-aware splitting |
| R2 | Residual class imbalance hurts minority-class F1 (Shooting, Robbery) | H | M | Focal loss + WeightedRandomSampler + RWF-2000 / RLVS oversample + weapon detector as a priority signal for Shooting |
| R3 | RTSP stream instability / codec mismatch at pilot | M | H | OpenCV + FFmpeg fallback · 5 s auto-reconnect with exponential back-off · stream-health monitoring with operator notification |
| R4 | Tier-2 latency exceeds its 1.5 s budget on the chosen mini-PC | M | H | Reduce VideoMAE input frames 16 → 8 · INT8 quantisation budgeted from the start rather than kept in reserve · ultimate fallback: Tier-1 + temporal voting only |
| R5 | **Aggregate CPU demand exceeds the edge box** once all models run concurrently | M | H | Camera sub-streams · Re-ID embedding rate-bounded per tracked person · weapon detector at reduced rate · published per-model CPU budget (SC-2) · honest 8–12 camera claim |
| R6 | Operator over-trust → blind verification of every alert | M | M | Mandatory bounded dismissal reason · **symmetric interaction cost for verify and dismiss** (SC-5) · 10-second undo · UI warning if dismissal rate > 30 % |
| R7 | Pilot-site unavailability on demo day | M | H | RTSP simulator as a **first-class development fixture** used throughout the project, not an untested contingency · own staged clips as second backup |
| R8 | Active-learning label drift from sloppy dismissal reasons | L | M | Bounded reason dropdown (no free text) · admin review before retraining · three independent label sources cross-check each other |
| R9 | Assistant prompt injection / SQL escape | L | **L** *(reduced from H)* | **Templated parameterised queries — the model never composes SQL**, so the escape class does not exist. Retained defence-in-depth: `GRANT SELECT`-only role, audit log, rate limit |
| R10 | **CRxK proves inaccessible** | M | L *(reduced from H)* | NWPU Campus and ShanghaiTech are the primary deployment proxies; CRxK is a bonus, never a dependency. Access verified in week 1 |
| R11 | Cascade architecture multiplicatively reduces recall if any stage is precision-tuned | M | H | Recall-biased thresholds at every gate (recall ≥ 0.95 per stage) · weapon and Re-ID as parallel cross-checks, not cascade stages · per-stage drop logging · **operator missed-detection reporting measures real-world recall directly** |
| R12 | Privacy concern about CCTV AI in a housing society | M | M | Face auto-blurring · explicit no-biometrics policy · **no video leaves the premises** · audit log of every evidence access and unmask |
| R13 | Container or dependency upgrade introduces a breaking change | L | M | Pinned image versions · monthly review · staging-first upgrade workflow · **CI regression suite on every push** |

> **Plain-English summary:** *Thirteen identified risks, each with a likelihood, an impact and a written mitigation. Two risks were downgraded this revision because we removed the thing that caused them rather than adding a guard against it — the strongest kind of mitigation.*

---

## 14. Tools and Technologies

### 14.1 Development & Design Tools

| Tool | Purpose |
|---|---|
| VS Code | IDE |
| Draw.io | Architecture, DFD, use-case diagrams |
| Figma | UI/UX mockups |
| Visual Paradigm | UML modelling |
| **GitHub Actions** | CI — tests, lint and type-check on every push |
| **MediaMTX / FFmpeg** | RTSP simulator — development fixture and demo fallback |
| MS Word / Markdown | Documentation |
| MS PowerPoint | Defence presentation |

### 14.2 Implementation Stack (with rationale)

| Category | Technology | Rationale |
|---|---|---|
| Core language | Python 3.10+ | Dominant ML/CV ecosystem; same language across AI and backend |
| AI training | PyTorch (on **Kaggle GPU**) | Standard; ONNX export. Training is off-site; **inference is CPU-only on the edge box** |
| Tier-1 binary screener | EfficientNet-B0 on motion-stacked input | 5 MB; ~80 ms/frame on CPU; ImageNet-pretrained; a binary target is far less scene-biased than a multi-class one |
| Tier-2 temporal classifier | VideoMAE (HF) | Pretrained on Kinetics-400; fine-tunes in days; the only component that observes time, so the only one that assigns a class |
| Person detection | YOLOv8n | > 100 FPS on strong CPUs; proven CCTV accuracy; also feeds the zone rule engine |
| Zone rules | Shapely / point-in-polygon + schedule check | Deterministic, explainable, near-zero cost |
| Re-ID | OSNet (torchreid) | Lightweight appearance embedding; non-biometric; rate-bounded per track |
| Inference runtime | ONNX Runtime (CPU EP, INT8) | 2–3× CPU speedup over raw PyTorch |
| Image processing | OpenCV 4.x | RTSP, CLAHE, gamma, MOG2, optical flow |
| Backend | FastAPI | Async-first; auto OpenAPI; same language as AI |
| Async tasks | Celery + Redis | Decouples evidence and notifications from the request cycle |
| Event transport | **Redis Streams (consumer groups)** | Durable and acknowledged, unlike pub/sub — a detection cannot be lost to a restart or duplicated across workers |
| Database | PostgreSQL 15 | ACID; JSONB for zones and config; audit log; indexed for the analytics query patterns |
| Cache + queues + index | Redis 7 (**AOF persistence**) | Broker, pub/sub fan-out, embedding index, aggregator state, **durable offline notification queue**, rate-limit counters. AOF is required so the queue survives power loss |
| Object storage | MinIO (S3-compatible) | Pre-signed URL evidence access; self-hosted on the edge box |
| Operator + Command UI | React 18 + Vite + TypeScript + shadcn/ui + Tailwind | Component-based real-time UI; type-safe end-to-end via OpenAPI-generated types |
| Web state + server cache | Redux Toolkit + RTK Query | Single store for client and server state; time-travel DevTools accelerate state-machine debugging |
| Mobile | React Native + Expo | Single codebase Android + iOS; Expo Notifications, AsyncStorage, expo-secure-store, react-native-maps |
| Localisation | **`i18n-js` + `I18nManager` RTL** | Urdu strings and right-to-left layout on the mobile surface |
| Map | Leaflet.js + OSM tiles (web) · react-native-maps (mobile) | Free; no API key; offline tile cache supported |
| Real-time | Socket.IO (`python-socketio` + clients), **JWT-authenticated handshake** | Auto-reconnect with long-poll fallback; rooms assigned from the role claim |
| Static file server | Nginx 1.25 | Serves the Vite build; HTTPS reverse-proxy to FastAPI on the edge box |
| Notifications | FCM Push + Twilio SMS **(live)** · WhatsApp Business + SendGrid Email **(adapters)** | Two channels shipped live; the fan-out architecture is channel-agnostic, so the remaining two are adapters against the same interface |
| Assistant — connected | Google Gemini API | Intent routing, narration and briefing phrasing; strong Urdu |
| Assistant — partitioned | **`llama.cpp` + a ~3B quantised instruct model** | Briefings and narration continue offline on CPU; restricted to scheduled or on-demand generation, not interactive chat |
| Reports | **Print stylesheet + browser print-to-PDF** | Same artefact as a server-side layout engine, at a fraction of the effort |
| Containers | Docker + Docker Compose | Reproducible deployment; single-command bring-up; restart policies provide the supervision layer |
| Backup | `pg_dump` to a second disk + documented restore | The single most important operational safeguard for a one-box deployment |
| Logging | **Structured JSON logs with correlation IDs** | Makes the 24-hour pilot run diagnosable rather than pass/fail |
| Testing | PyTest · Vitest · Locust · GitHub Actions | Unit, component, load — enforced by CI rather than asserted in a document |

> **Plain-English summary:** *Every tool justified in one sentence. We picked the boring option in every category, because boring tools are tools other people have already taken the bullets for. Two things changed this revision: durable streams instead of fire-and-forget pub/sub, and an offline model so the assistant survives a partition like everything else does.*

---

## 15. Hardware Bill of Materials (per pilot site)

| Component | Specification | Approx. Cost (PKR) |
|---|---|---|
| Edge mini-PC server | 4–8 vCPU · 16 GB RAM · Intel NUC-class or refurb workstation | 80,000 – 120,000 |
| (Optional) Hailo-8 M.2 accelerator | 26 TOPS edge AI accelerator | ~70,000 |
| Primary storage SSD | 1 TB NVMe | 25,000 |
| **Backup disk** | 1 TB SATA SSD or HDD for nightly `pg_dump` and evidence snapshots | 8,000 – 15,000 |
| Networking + UPS | Gigabit switch · small UPS **with a graceful-shutdown hook** so the box powers down cleanly rather than corrupting the database | 25,000 – 35,000 |
| **Total per site (without accelerator)** | | **~ 140,000 – 190,000** |
| **Total per site (with accelerator)** | | **~ 210,000 – 260,000** |

Compared to commercial alternatives (licensing > USD 50,000 plus per-camera annual subscription), this is a one-time cost with no recurring fees.

> **Plain-English summary:** *One mini-PC per site, plus a second disk so a single drive failure doesn't destroy the evidence, plus a UPS that actually shuts the machine down properly. Optional accelerator card for headroom. Under PKR 250K.*

---

## 16. Three-Person Workload Justification

The previous panel asked: *"is there enough work here for 3 students?"* and *"is the same work being duplicated across modules?"*. Here is our answer to both.

### 16.1 Vertical-slice ownership (no duplication)

Each member owns a **complete vertical slice**. Ownership was rebalanced in this revision so that no single member holds both the platform bottleneck — authentication and incident lifecycle, which block everyone else's integration — and a large number of independent modules.

| Member | Vertical | Modules Owned | Concrete Deliverables |
|---|---|---|---|
| **Muhammad Hashir** | **AI / ML and Evaluation Research** | M03, M04, M09, M10 | Tier-1 binary screener with motion-stack input · Tier-2 VideoMAE fine-tuning · Zone rule engine (pipeline side) · Weapon sub-detector with zone/shift suppression · OSNet Re-ID with bounded cost and forward + backward trails · **Scene-bias ablation and cross-dataset transfer study** · **Three-test-set evaluation harness with event-matching protocol** · False-alarm-rate measurement · Active-learning export from three label sources · Crime analytics and patrol-planning views · ONNX export and INT8 quantisation |
| **Sarwat Irum Irfani** | **Backend Platform and Reliability** | M01, M02, M06, M13 | FastAPI auth, RBAC, CSRF and Socket.IO handshake authentication · RTSP ingestion with sub-stream preference and bounded buffering · Incident state machine with escalation timer · **Durable-stream triage agent as a dedicated consumer** · Store-and-forward notification layer with idempotent replay · Optional cloud metadata sync · Watchdog and admin panel · **CI pipeline, structured logging, backup and restore, RTSP simulator, one-command deployment** |
| **Ali Ahmad** | **Frontend, Mobile, Assistant** | M05, M07, M08, M11, M12 | Operator Dashboard with symmetric verify/dismiss, undo and missed-detection reporting · **Zone/tripwire drawing editor** · Security Command Dashboard with map and dispatch · React Native mobile app **with Urdu and RTL** · Assignment accept/reject and guard outcome capture · Offline-first local write log · Panic button · Evidence pipeline with face auto-blur and audit-logged unmask · **Security Intelligence Assistant — templated queries, shift briefings, narration, offline fallback** · UAT and field testing |

**Why no duplication:** Each module appears in exactly one column. Each capability lives in exactly one module (§9 absorption map). A capability cannot be in two modules at once, and a module cannot be in two members' columns. The "same work in different places" failure mode is structurally prevented.

### 16.2 Workload depth, not module count

We deliberately did **not** inflate the module count to defend workload. Each of the 13 modules absorbs additional requirements; the workload is justified by **what each member ships inside their modules**.

**A note on how scope was measured in this revision.** We removed nine features that were expensive to build, risky to operate, or invisible to a user: PTZ auto-tracking, licence-plate blurring, the Bluetooth panic accessory, weapon auto-escalation, appearance-based guard whitelisting, the area risk score, server-side PDF layout, configuration rollback, and the learned Intrusion class. In their place we added a controlled experiment, a three-test-set evaluation harness with a defined matching protocol, a zone rules engine with a drawing editor, Urdu localisation, a closed three-source active-learning loop, and a full operational tooling layer (CI, structured logging, backup and restore, RTSP simulator, one-command deployment).

**We did not shrink the project. We replaced components only a machine can see with capabilities anyone can operate, and added a research contribution — every one of them demonstrable in a five-minute demo.**

> **Plain-English summary:** *Three vertical slices, no overlap. Hashir owns the brain and the science. Sarwat owns the platform and keeps it running. Ali owns everything a human touches. Each module belongs to exactly one slice — so we cannot accidentally duplicate work, which was the panel's complaint last time.*

---

## 17. Methodology

Nigraan follows an **Iterative-Incremental SDLC with Mockup-Driven Requirement Elicitation**. 40 Figma mockups were used to derive functional requirements before any code was written. Development proceeds in three increments, **ordered so that a complete end-to-end path exists early and is then improved** — rather than building modules in dependency order and integrating only at the end, which defers the discovery of integration problems to the point where there is no time to fix them.

1. **Increment 1 — Thin vertical slice.** Foundations (CI, simulator, seed data, one-command deploy), then M01 auth, M02 ingestion, the gatekeeper, the **zone rule engine**, M06 lifecycle, M07 operator dashboard and M11 mobile. *Exit criterion: a person walks into a configured zone, an operator verifies the alert, a guard's phone buzzes, and the guard resolves it.* The complete product loop, working, before any model is trained.
2. **Increment 2 — AI core.** Tier-1 binary screener, Tier-2 temporal classifier, M04 Re-ID, M05 evidence with face blur, M10 evaluation harness with all three test sets, the ablation study, and missed-detection capture.
3. **Increment 3 — Resilience, command surface and assistant.** Partition tolerance end-to-end (durable queue, idempotent replay, offline banner), M08 command dashboard, M09 analytics, M12 assistant with offline fallback, M13 watchdog and operational tooling, Urdu localisation.

Each increment ends with **integration testing and supervisor review**. We chose this over pure Agile because the AI portion needs a stable interface to the dashboards before iteration is meaningful, and over pure Waterfall because UI requirements continue to evolve as we observe operator workflows.

> **Plain-English summary:** *Three big slices. The first one makes the whole loop work end-to-end with a rule instead of a model, so we are improving a working system rather than hoping one appears at the end. Then the AI. Then resilience and polish.*

---

## 18. Pilot Plan (Summary)

- **Pilot site:** Gated housing society (specific society to be confirmed; §22 open item).
- **Cameras tapped:** 3–6 RTSP feeds (subset of the society's existing CCTV), sub-stream profile.
- **Duration:** 1-week dry-run **with shadow-mode false-alarm logging** (SC-9) + 24-hour continuous live test before defence.
- **Demo plan (8 acts):** live multi-camera grid → zone editor (draw a restricted area live) → staged intrusion alert firing deterministically → cross-camera Re-ID timeline → **Ethernet-cable pull, then generate a shift briefing with the cable still out, then re-plug and show the queue flush without duplicates** → gatekeeper funnel chart → privacy-blur and audit-logged unmask → evaluation dashboard with three test sets, the measured false-alarm rate, and the scene-bias ablation result.
- **Backup:** RTSP simulator with pre-recorded pilot footage. Because the simulator is a development fixture used throughout the project, it is not an untested contingency.

Full pilot plan including consent template, install checklist, shadow-mode protocol and demo runbook lives in `PILOT_PLAN.md`.

---

## 19. Stakeholders

| Role | Stakeholder |
|---|---|
| Project Sponsor | COMSATS University Islamabad, Islamabad Campus |
| Project Team | Muhammad Hashir · Sarwat Irum Irfani · Ali Ahmad |
| Project Supervisor | Mam Nusrat Shaheen |
| Final Year Project Committee | Project evaluation |
| Pilot Site Stakeholder | Gated society management (society name TBC) |

---

## 20. Module-Based Work Division

| Member | Reg. No. | Modules |
|---|---|---|
| Muhammad Hashir | SP23-BDS-034 | M03, M04, M09, M10 |
| Sarwat Irum Irfani | SP23-BDS-046 | M01, M02, M06, M13 |
| Ali Ahmad | SP23-BDS-006 | M05, M07, M08, M11, M12 |

Cross-cutting concerns (deployment, integration testing, documentation, presentation prep) are shared. Individual module ownership may flex during execution; the **vertical ownership** in §16 is the binding commitment.

---

## 21. Work Breakdown Structure (WBS)

**Total estimated duration:** ~280 days across 6 phases, **including a declared 15 % buffer**. A plan without slack is a plan that fails; a plan with declared slack is one a reviewer can trust.

### Phase 0 — De-risking (10 days, runs before and alongside Phase 1)

| ID | Task | Owner | Days |
|---|---|---|---|
| 0.1 | RTSP simulator, CI pipeline, seed data, one-command deployment | S | 2 |
| 0.2 | Dataset access verification and licence recording for every entry in §10.2 | H | 2 |
| 0.3 | **Scene-bias ablation + cross-dataset transfer experiments** | H | 4 |
| 0.4 | Self-recorded dataset: staged incidents, normal footage, cross-camera pairs | All | 1 |
| 0.5 | `DATA_PLAN.md` and `EVAL_PLAN.md` written — **done 2026-09-14** | H | 1 |

### Phase 1 — Planning & Analysis (30 days)

| ID | Task | Owner | Days |
|---|---|---|---|
| 1.1 | Documentation chain realignment to IDEA v1.1 | All | 10 |
| 1.2 | Stakeholder requirement gathering (pilot society NOC) | All | 10 |
| 1.3 | Existing system study + environment setup | H, A | 5 |
| 1.4 | Finalise project plan & vertical-slice work division | All | 5 |

### Phase 2 — System Design (35 days)

| ID | Task | Owner | Days |
|---|---|---|---|
| 2.1 | System architecture, DFD L0/L1, use-case diagrams | H, S | 10 |
| 2.2 | Database schema, incident state machine, stream contracts, index plan | S, A | 10 |
| 2.3 | UI/UX wireframes (Operator + Zone Editor + Command + Mobile + Urdu) | S, A | 10 |
| 2.4 | AI pipeline architecture + dataset preparation | H | 5 |

### Phase 3 — Development (120 days)

**Increment 1 — thin vertical slice**

| ID | Module | Owner | Days |
|---|---|---|---|
| 3.1.1 | M01 — Auth, RBAC, CSRF, Socket.IO handshake | S | 12 |
| 3.1.2 | M02 — Ingestion, sub-streams, bounded buffer | S | 15 |
| 3.1.3 | M03a — Gatekeeper (Bouncers 1–3) + **zone rule engine** | H | 12 |
| 3.1.4 | M06 — Lifecycle, durable-stream triage, escalation timer | S | 15 |
| 3.1.5 | M07a — Operator dashboard + **zone editor** | A | 16 |
| 3.1.6 | M11a — Mobile: push, status, accept/reject, offline log | A | 14 |

**Increment 2 — AI core**

| ID | Module | Owner | Days |
|---|---|---|---|
| 3.2.1 | M03b — Tier-1 binary screener + aggregator + weapon detector | H | 22 |
| 3.2.2 | M03c — Tier-2 VideoMAE + ONNX + INT8 | H | 15 |
| 3.2.3 | M04 — Re-ID with bounded cost + trails | H | 14 |
| 3.2.4 | M05 — Evidence + face blur + unmask | A | 14 |
| 3.2.5 | M10 — Evaluation harness, three test sets, FAR, ablation reporting | H | 15 |

**Increment 3 — resilience, command, assistant**

| ID | Module | Owner | Days |
|---|---|---|---|
| 3.3.1 | M06b — Store-and-forward, idempotent replay, cloud metadata sync | S | 10 |
| 3.3.2 | M08 — Command dashboard + map + reports | A | 15 |
| 3.3.3 | M09 — Analytics + patrol-planning views | H | 10 |
| 3.3.4 | M12 — Assistant: templates, briefing, narration, offline fallback | A | 14 |
| 3.3.5 | M11b — Urdu + RTL localisation | A | 4 |
| 3.3.6 | M13 — Admin panel, watchdog, backup/restore, logging | S | 14 |

### Phase 4 — Testing & Integration (40 days)

| ID | Task | Owner | Days |
|---|---|---|---|
| 4.1 | Unit and component testing per module (target ≥ 80 %), enforced by CI | Owners | 12 |
| 4.2 | System integration (AI ↔ DB ↔ dashboards ↔ mobile) | All | 14 |
| 4.3 | Pilot-site field testing, shadow-mode FAR week, partition rehearsal | A, H | 9 |
| 4.4 | Security and performance hardening; CPU budget measurement | S | 5 |

### Phase 5 — Deployment & Documentation (25 days)

| ID | Task | Owner | Days |
|---|---|---|---|
| 5.1 | Pilot deployment + dry-run + 24 h live test | S, A | 10 |
| 5.2 | User manuals, runbook, technical documentation | H | 8 |
| 5.3 | Defence presentation prep + demo rehearsal | All | 7 |

### Phase 6 — Declared buffer (20 days)

Reserved for exam periods, illness, a training run that fails to converge, hardware failure, and pilot-site scheduling. **This phase has no assigned tasks by design.**

### 21.1 Descope ladder

If schedule pressure requires cutting, features are cut **in this order**, and this order is agreed with the supervisor in advance:

1. Security Intelligence Assistant offline fallback (assistant becomes connected-only)
2. Crime analytics patrol-planning views
3. Command dashboard incident reports
4. Weapon sub-detector
5. Re-ID cross-camera trail
6. Optional cloud metadata sync

**Never cut:** the cascade · partition tolerance · the mobile guard loop · the evaluation harness.

> **Plain-English summary:** *280 days across six phases, every task with an owner and a day count, twenty days of declared slack, and a written list of what gets cut first if we run late. No "everyone does everything" rows, and no pretence that nothing will go wrong.*

---

## 22. Open Items

- [ ] Specific pilot society confirmed (society name)
- [ ] Camera vendor, RTSP URL format and **sub-stream profile availability** at pilot site
- [ ] On-site mini-PC install vs remote install
- [ ] NOC / consent letter template signed
- [ ] Edge mini-PC SKU finalised
- [ ] **Dataset access verified and licences recorded** for every entry in §10.2 *(week 1, blocking)*
- [ ] **CRxK accessibility confirmed or formally abandoned** per R10 *(week 1)*
- [ ] Own staged dataset recorded
- [ ] Supabase removal from the operator dashboard completed and verified

*Resolved since v2.0:* cloud training budget — Kaggle GPU access (30 h/week) confirmed; no paid cloud compute required.

---

## 23. References

> Access URLs and licence terms for every dataset are recorded and verified in `DATA_PLAN.md`.

### Datasets — action and anomaly
1. **UCF-Crime** — Sultani, Chen & Shah, "Real-world Anomaly Detection in Surveillance Videos" (CVPR 2018). *Used for Tier-2 trimmed segments via the released temporal annotations, and as an academic benchmark split.*
2. **UBI-Fights** — Degardin & Proença, University of Beira Interior (2020). *Frame-level annotated; primary Tier-1 training source.*
3. **RWF-2000** — Cheng, Cai & Li, "RWF-2000: An Open Large Scale Video Database for Violence Detection" (2019).
4. **RLVS — Real Life Violence Situations** — Soliman et al. (2019).
5. **XD-Violence** — Wu et al., "Not only Look, but also Listen: Multimodal Violence Detection under Weak Supervision" (ECCV 2020).
6. **ShanghaiTech Campus** — Liu et al., "Future Frame Prediction for Anomaly Detection — A New Baseline" (CVPR 2018).
7. **NWPU Campus** — Cao et al., "A New Comprehensive Benchmark for Semi-supervised Video Anomaly Detection and Anticipation" (CVPR 2023).
8. **CUHK Avenue** — Lu, Shi & Jia, "Abnormal Event Detection at 150 FPS in MATLAB" (ICCV 2013).
9. **CRxK (2025)** — multi-view re-enacted CCTV crime dataset. *Bonus test set; access to be confirmed.*

### Datasets — supporting
10. **DarkFace** — low-light face/person detection benchmark (UG2+ challenge).
11. **Roboflow weapon-detection-cctv v3**.
12. **ACF — Armed CCTV Footage Dataset** (MDPI Sensors, 2022).
13. **Sohas weapon detection** — Pérez-Hernández et al. (Knowledge-Based Systems, 2020).
14. **MSMT17** — Wei et al., "Person Transfer GAN to Bridge Domain Gap for Person Re-Identification" (CVPR 2018).
15. **ExDark** — Loh & Chan (2018). *Retired from the stack; retained as a low-light literature reference.*

### Models & architectures
16. **EfficientNet** — Tan & Le (2019).
17. **VideoMAE** — Tong et al. (2022).
18. **YOLOv8** — Ultralytics (2023).
19. **OSNet** — Zhou et al., "Omni-Scale Feature Learning for Person Re-Identification" (2019).
20. **C3D** — Tran et al. (2015). *Referenced only in the architecture-evolution comparison, §8.2.*
21. **SlowFast** — Feichtenhofer et al. (2019). *As above.*

### Low-light & methods
22. **CLAHE** — Zuiderveld (1994).
23. **BVI-Lowlight** (2024) — registered low-light video benchmark.
24. **Karim et al.**, "Real-Time Weakly Supervised Video Anomaly Detection" (WACV 2024).
25. **Optimizing Violence Detection: 3D vs single-frame comparison** — arXiv 2411.01348 (2024).

### Competitive references
26. **BriefCam** · 27. **Avigilon (Motorola Solutions)** · 28. **IntelliSee** · 29. **Sirix Monitoring** · 30. **Eagle Eye Networks** · 31. **Punjab Safe Cities Authority** · 32. **Islamabad Safe City**

---

## 24. Document Lineage

Numbering matches `IDEA.md` §19 exactly. Where the two disagree, IDEA wins and this table is corrected.

| Step | Document | Status |
|---|---|---|
| 1 | `IDEA.md` | **CURRENT — source of truth** |
| 2 | **`SCOPE_v2.md`** *(this document)* | **CURRENT** |
| 3 | `SRS_v2.md` | **CURRENT** — realigned; holds the decision records |
| 4 | `MODULES_v2.md` | **CURRENT** — realigned |
| 5 | `WORKFLOW_v2.md` | **CURRENT** — realigned |
| 6 | `TECH_STACK_REVIEW.md` | **CURRENT** — realigned |
| 7 | `IMPLEMENTATION_PLAN.md` | **CURRENT** — the phased plan the team works from |
| 8 | `SDS_UPDATE_PLAN.md` | **CURRENT** — change list for the Word SDS deliverable |
| 9 | `DATA_PLAN.md` | **Written 2026-09-14.** Dataset register with licence/access verification pending as task 5.1; splitting discipline and the UCF train/eval partition (§4.1); self-collection and consent protocol |
| 10 | `EVAL_PLAN.md` | **Written 2026-09-14, pre-registered before any training.** Operationalises SRS Ch. 9's matching rule; three-test-set protocol; SC-9 false-alarm methodology; SC-10 ablation design; amendment log |
| 11 | `WBS.md` | Schedule absorbed into §23 and `IMPLEMENTATION_PLAN.md` §12; buffer is plan Phase 7. **Only the descope ladder remains unwritten** |
| 12 | `PILOT_PLAN.md` | To be written |
| 13 | `RUNBOOK.md` | To be written |
| 14 | `SECURITY.md` | To be written |
| 15 | *(Decision records)* | Held in `SRS_v2.md` **Appendix A** (BDR-001, backend choice) and **Appendix B** (BDR-002 … BDR-009). Kept inside the SRS rather than a separate `ADR/` directory, so the chain stays at one file per artefact. |
| — | `SCOPE.md` v1.0 · `SRS.md` v1.0 · `SRS_MODULES.md` v1.0 · `WORKFLOW.md` v1.0 · `SDS_v2.md` | ARCHIVED in `archive/` — kept for evolution reference, superseded in full |

**Rule:** No document below this one in the chain may contradict it. If a contradiction is discovered, `IDEA.md` and this document are updated first, then everything downstream is realigned.

---

## 25. Revision History

| Version | Date | Change | Rationale |
|---|---|---|---|
| **2.0** | 2026-05-04 | Rewritten from SCOPE v1.0: two-tier hybrid, 13-module structure, boundary contract, claim tagging | Panel feedback on module overlap and unsupported claims |
| **2.1** | 2026-08-04 | **Tier-1 restructured** to a binary screener over motion-stacked input; all class assignment moved to Tier-2 (§8.2) | Video-level labels cannot support frame-level training; single frames do not carry the information needed to separate the classes |
| | | **Intrusion reclassified** as a deterministic zone-and-schedule rule; zone editor added to M07; tripwires removed from future scope (§8.1, §9) | Intrusion is a predicate over person, place and time, not a visual category |
| | | **Dataset stack corrected** — roles reassigned by label structure; frame-level-annotated sources adopted for Tier-1; UCF-Crime temporal annotations adopted for Tier-2; three-test-set evaluation replaces two (§10) | Correct the label-structure error at its source |
| | | **PTZ auto-tracking, licence-plate blurring, Bluetooth accessory, weapon auto-escalation, appearance-based guard whitelist, area risk score, server-side PDF layout and config rollback removed** (§6.3, §9, §16.2) | Cost and risk disproportionate to value; PTZ additionally blinds MOG2 on the affected camera |
| | | **M12 redesigned** as the Security Intelligence Assistant — templated queries, shift briefings, narration, offline model fallback (§9) | Open NL→SQL solves a non-recurring need and carried the project's largest security surface; R9 drops from High to Low impact |
| | | **Terminology aligned to edge-systems vocabulary**; §7 rewritten as Edge Deployment and Partition Tolerance; cloud-optional coordination tier added | The architecture was being described by what it lacks rather than what it does |
| | | **Architecture corrections**: durable Redis Streams replace pub/sub for detection events; triage agent moved to a dedicated consumer process; bounded frame buffer with a stated byte budget; Socket.IO handshake authentication; CSRF; idempotent replay; PTZ back-edge removed so the module graph is genuinely acyclic (§8.0, §9.1, §12) | Each was a defect that would have surfaced as a production bug or a security gap |
| | | **SC-1 revised** to event-level across three test sets; **SC-9 (false-alarm rate)** and **SC-10 (scene-bias ablation)** added; capacity claim revised to a measured 8–12 cameras (§11, §12) | Add the metric that determines deployability; commit only to what we measure |
| | | **Operational tooling added to scope**: CI, structured logging, backup and restore, RTSP simulator, one-command deployment (§6.1, §9, §14) | Converts maintainability claims from assertions into evidence |
| | | **Ownership rebalanced** (M09 → Hashir, M12 → Ali); **methodology reordered** so a thin vertical slice completes first; **Phase 0 de-risking and Phase 6 buffer added**; **descope ladder written** (§16, §17, §21) | Platform bottleneck removed from the critical path; integration risk moved earlier; slack declared rather than assumed |
| **2.2** | 2026-08-06 | **§4 item 5 rewritten** from "confidence-tiered triage" to the priority-tiered routing that is actually specified — CRITICAL auto-dispatch, HIGH to both queues, operator dispatch authority, and the two escalation timers (BDR-008) | The section promised that high-confidence events go straight to command. No such path existed in the state machine, so the scope document was describing a system nobody had specified |
| **2.3** | 2026-09-05 | **§24 lineage table rewritten to agree with `IDEA.md` §19 row for row** — the two had diverged into 14 rows versus 15, disagreeing on `WBS.md`, on `ADR/`, and on every status. The decision-record row extended from BDR-002 … BDR-007 to **BDR-009**, so a reader following it no longer misses operator dispatch and LAN-primary delivery. `DATA_PLAN.md` and `EVAL_PLAN.md` marked as blocking Phase 5 and cross-referenced to the §23 milestone that has gone undelivered. A **Status** line added to the header, and the version removed from the H1 title, which said v2.1 while the version line said 2.2 | Two lineage tables that disagree are worse than one, because each looks authoritative |

---

*End of SCOPE_v2.md — version 2.3, 2026-09-05.*
