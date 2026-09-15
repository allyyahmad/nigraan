# Nigraan — Project Idea Document

> **Tagline:** Edge-AI Surveillance for Bounded Premises
> **Document type:** Idea Lock (Step 1 of project documentation)
> **Version:** 1.3
> **Date:** 2026-09-05
> **Status:** CURRENT — supersedes v1.0 (2026-05-04) following design review. Revision rationale in §20.

---

## 1. Project Identity

| Field | Value |
|---|---|
| **Project Title** | Nigraan |
| **Subtitle** | Edge-AI Surveillance and Decision-Support System for Bounded Premises |
| **Institution** | COMSATS University Islamabad (CUI), Islamabad Campus |
| **Programme** | Bachelor of Science in Data Science (2023–2027) |
| **Project Category** | C (Problem Solving and Artificial Intelligence) — with elements of B (Web Application) and H (Image Processing) |
| **Supervisor** | Mam Nusrat Shaheen |
| **Project Sponsor** | COMSATS University Islamabad, Islamabad Campus |

### Team

| Name | Registration No. |
|---|---|
| Muhammad Hashir | CIIT/SP23-BDS-034/ISB |
| Sarwat Irum Irfani | CIIT/SP23-BDS-046/ISB |
| Ali Ahmad | CIIT/SP23-BDS-006/ISB |

---

## 2. One-Paragraph Pitch

> **Nigraan is an edge-AI surveillance and dispatch system for bounded high-risk premises** — gated housing societies, university campuses, industrial parks — where CCTV is already installed but a small night-shift guard team cannot physically monitor every camera at once. **Inference runs where the cameras are**: on a single edge-class server inside the customer's local network, with no per-camera subscription and no proprietary hardware. This is not a stylistic preference — streaming 8–30 continuous video feeds to a cloud GPU would cost more in bandwidth and licensing than the entire hardware budget, which is precisely why the commercial alternatives are priced out of this market. A multi-stage filtering cascade makes real-time multi-camera inference viable on commodity CPU. Nigraan detects four learned crime classes — **Fighting, Assault, Robbery, Shooting** — using a two-tier spatiotemporal model, and **Intrusion** through a deterministic zone-and-schedule rule engine. Detections route through a confidence-tiered triage to the on-site operator dashboard, the security command dashboard, and a mobile app used by responding guards. Because an edge system must survive network partitions, it is **designed** for them: outbound notifications use **store-and-forward with eventual consistency**, replayed idempotently on reconnection, and the guard mobile app is offline-first with a local write log. Cloud is used where cloud makes sense — opportunistic notification fan-out (WhatsApp, SMS, email, push) and optional off-site metadata sync. **Compute at the edge, coordination in the cloud.** When the link fails, detection, recording, alerting and suspect tracking continue uninterrupted.

---

## 3. The Problem We Are Solving

Modern bounded premises like gated housing societies typically have **20–80 cameras** but only **1–3 night-shift security guards**. Sustained human attention across a video wall is a documented failure mode: operator vigilance drops sharply within 20 minutes. As a result, most installed CCTV serves only as **post-incident evidence** rather than as a preventive tool.

Three specific failures define the problem:

1. **Detection failure** — One guard cannot watch 30 feeds. Important events are missed in real time.
2. **Night-time blindness** — Standard cameras and basic motion analytics degrade sharply in low light, exactly when most premise crimes occur.
3. **Communication gap** — Even when an event is noticed, alerting responding guards (in the field, in another building, off-shift) is slow and informal — usually a phone call or radio with no attached evidence and no incident record.

**These three failures together turn a multi-million-rupee CCTV investment into a passive evidence archive. Nigraan converts that archive into a real-time decision-support system without requiring any new camera hardware or GPU servers on site.**

---

## 4. Why This Problem Matters in Pakistan / Our Context

- **Gated housing societies** (DHA, Bahria, Eden, etc.) have made significant CCTV investments but typically rely on a tiny night-shift watching a wall of monitors.
- **Government Safe-City projects** (Islamabad Safe City ~2,000 cameras, Punjab Safe Cities Authority ~10,000+ cameras) exist at city scale, but private bounded premises cannot procure those systems and would not deploy foreign vendor software anyway (a 2026 Profit-by-Pakistan-Today story about Israeli analytics in ICT cameras illustrates the political sensitivity).
- **Cloud-based analytics is not merely expensive here — it is infeasible.** Eight cameras at 2 Mbps is ~16 Mbps of *sustained upload, 24/7*. Typical society-grade connections in Pakistan cannot supply that, and at 30 cameras the requirement becomes absurd. Any architecture that assumes continuous video upload has already failed this market before pricing is discussed.
- **Commercial alternatives** (BriefCam, Avigilon, IntelliSee, Sirix, Eagle Eye Networks, Deep Sentinel) are subscription-based, cloud-tied, or hardware-locked — pricing ranges from thousands of USD per year to enterprise license fees that local housing societies and campuses simply cannot pay.
- **Data-sovereignty concerns are real.** Residents' video leaving the premises for a foreign datacentre is a political and reputational problem for a society management committee, independent of any technical merit.
- **No edge-deployed, locally-relevant alternative exists** for the mid-tier bounded-premises buyer in Pakistan. That gap is what Nigraan fills.

---

## 5. Target Users

> **Note on role naming:** Three roles below were renamed from the original SRS v1 to align with the gated-housing-society deployment context. Functional responsibilities are unchanged. *"Police / Dispatch Officer"* → *"Security Command / Dispatcher"*; *"Field Officer (Mobile App)"* → *"On-Site Security Guard / Responder"*; *"Crime Analyst / Station Commander"* → *"Estate / Society Manager"*. All downstream documents use the new names.

| Role | Who they are | Duties in the system | What they use |
|---|---|---|---|
| **Surveillance Operator** | 1–3 control-room staff per shift, on site continuously | Verifies or dismisses alerts with a bounded reason · **dispatches guards** · reports missed detections · draws zones and schedules · requests audited evidence unmask | Operator Dashboard + Zone Editor (web) |
| **Security Command / Dispatcher** | Senior security manager, often off-site | Coordinates when several incidents run at once · dispatches and **reassigns** guards · site-wide map and overview · produces incident reports · off-site oversight | Command Dashboard (web) with map, analytics, assistant |
| **On-Site Security Guard / Responder** | Field guards who physically respond | Accepts or declines a dispatch · acknowledges → on scene → resolves · **records what they actually found** · panic button · works offline | Mobile app, LAN-first push, offline-first sync, **Urdu interface** |
| **System Administrator** | Society / campus IT staff | Manages users, cameras, zones, AI thresholds · reviews the audit log · runs backups and restore drills · watches system health | Admin Panel |
| **Estate / Society Manager** | The buyer/owner of the deployment | **Read-only.** Reviews monthly trends, the daily shift briefing, and analytics. No operational authority | Reporting dashboards + Security Intelligence Assistant |

> **On the operator/command relationship.** These are not two approval gates in series. The operator is the on-site decision-maker: they hold the video, make the verification call, and **may dispatch directly**. Security Command exists for coordination across multiple simultaneous incidents, reassignment, off-site visibility, and reporting — not as a mandatory relay between the operator and a guard. Requiring a frequently off-site second party to forward an on-site judgement would add latency without adding information, and would make a person who is sometimes asleep a dependency on the critical path. See `SRS_v2.md` Appendix B, **BDR-008**.
>
> The guard's resolution outcome deserves note too: a human physically went and looked, which makes it the highest-quality label the entire system produces — better than any model output and better than an operator's screen-based judgement.

---

## 6. Target Deployment Profile

| Aspect | Specification |
|---|---|
| **Pilot site type** | Gated housing society (DHA / Bahria / similar) |
| **Cameras per deployment** | **8–12 IP cameras on the reference mini-PC** (to be measured, per SC-2). The architecture scales beyond this by adding AI worker containers or an edge accelerator; we commit only to what we measure. |
| **Camera requirement** | Any RTSP-capable IP camera, any vendor. **Sub-stream profile preferred** (typically 640×360) — decoding the low-resolution secondary stream that virtually all IP cameras expose is the single largest CPU saving available to the system. |
| **Edge hardware** | Single on-prem mini-PC: 4–8 vCPU, 16 GB RAM, 1 TB NVMe SSD + 1 TB backup disk. Optional Hailo-8 / Jetson Orin Nano accelerator for higher stream counts. |
| **Model training** | Off-site on **Kaggle GPU** (30 h/week, confirmed available). **Inference is CPU-only at the deployment site** — there is no GPU at the pilot, and none is required. This train/infer boundary is a hard architectural commitment (BO-9). |
| **Operators** | 1–4 simultaneous operator sessions |
| **Field guards on mobile** | 1–10 active devices |
| **Connectivity** | LAN-primary. Internet is used only for outbound coordination (notifications, optional metadata sync) and is never required for detection, recording, or on-site workflows. |
| **Estimated per-site cost** | PKR 200,000 – 250,000 (one-time, no subscriptions) |

---

## 7. What the System Does (Core Capabilities)

1. **Live multi-camera ingestion** from existing RTSP cameras (sub-stream preferred) — no new hardware required.
2. **Real-time crime detection** for 4 learned classes — Fighting, Assault, Robbery, Shooting — via a two-tier cascade (binary screener → temporal classifier).
3. **Rule-based Intrusion detection** via a **zone-and-schedule rule engine**, with an operator-facing **zone/tripwire editor** for drawing restricted areas and setting active hours. Deterministic, explainable, and configurable per camera.
4. **Weapon sub-detection** that **raises the priority of an existing alert and annotates the evidence**. It never raises an alert on its own — see §10.
5. **Low-light enhancement** (CLAHE + gamma) so night-time detection remains usable.
6. **Confidence-tiered triage** routing alerts to operators (mid-confidence) and direct to command (high-confidence).
7. **Cross-camera suspect tracking** via appearance-based Person Re-Identification — answers "where did they come from, where did they go" *without using facial biometrics*.
8. **Mobile app for responders** with push notifications, panic button, evidence viewing, status updates, assignment accept/reject, and an offline-first local write log that reconciles on reconnection.
9. **Multi-channel notifications** with store-and-forward delivery — WhatsApp Business, SMS, Email, FCM Push when the link is up; queued and idempotently replayed when it is not.
10. **Privacy-preserving evidence** — automatic blurring of bystander faces before evidence is shown or exported, with audit-logged unmask.
11. **Analytical dashboards** — heatmaps, temporal trends, patrol-planning views, model evaluation metrics.
12. **Security Intelligence Assistant** — templated analytics queries, automated daily shift briefings, and plain-English incident report narration, with an on-device LLM fallback so it continues to function offline (§10.4).
13. **Closed active-learning loop** — operator dismissals, **operator-reported missed detections**, and **guard on-scene outcomes** all feed the next model iteration. All three label sources, not just dismissals.
14. **Self-healing watchdog** — auto-restarts crashed services, alerts admin if any component is down for > 60 s.
15. **Urdu-language interface** on the guard mobile app and assistant output, with right-to-left layout — because the field users who most need this system are least comfortable operating in English.

---

## 8. What the System Will NOT Do (Out of Scope)

These are explicit boundaries we will defend in the panel:

- ❌ **No biometric / facial identification.** Re-ID uses *appearance-only* embeddings (clothing, body shape) — no face matching, no NADRA-style identity lookup.
- ❌ **No video leaves the premises.** Evidence and live streams never transit the internet. Only incident *metadata* is eligible for optional off-site sync.
- ❌ **No LLM-generated SQL.** The Security Intelligence Assistant selects from pre-written parameterised query templates and fills slots. It never composes SQL. This eliminates the injection/escape risk class rather than filtering it.
- ❌ **No autonomous police dispatch.** Every off-site notification requires a human verification step.
- ❌ **No new camera hardware required.** Works with any existing RTSP camera.
- ❌ **No proprietary VMS lock-in.** Open-source stack from end to end.
- ❌ **No multi-tenant SaaS.** Each deployment is single-organisation, single-site.
- ❌ **No predictive crime forecasting.** We surface trends; we do not claim to predict future crimes.
- ❌ **No cloud dependency for core functions.** All detection, alerting, recording, and operator workflows must work with the internet cable physically unplugged.
- ❌ **No real-time production model retraining.** Active learning *collects* labelled examples; retraining is performed offline by the team between releases.

> **Note on Audio detection:** Audio is **not in v1 scope** but it is **not "out of scope" either** — see §8b. We have deliberately left an architectural hook for it so adding audio in a later iteration does not require any rework of v1.

---

## 8b. Future Scope (Designed-For, Not Built-In)

These capabilities are **intentionally deferred to a future iteration of Nigraan**. We have already designed v1 so that adding any of these later requires no rework of the core architecture — only new modules slotting into the existing event bus and dashboards.

| Capability | Why deferred from v1 | Architectural hook left in place |
|---|---|---|
| **Audio detection** (gunshot, scream, glass-break via YAMNet / PANNs) | Most CCTV cameras at our pilot site lack microphones; depends on hardware we cannot guarantee. | The detection event bus in M03 has a reserved `audio_detection` channel; the triage agent in M06 already accepts a generic `(modality, class, confidence)` tuple — adding audio is a one-module addition. |
| **PTZ auto-tracking** (camera automatically follows a suspect) | Panning the camera invalidates the fixed-view assumption that MOG2 motion detection depends on — the whole frame becomes motion, blinding the gatekeeper on that camera during the very incident we care about. It also breaks the fixed geometry the Re-ID trail and map pins rely on, and requires PTZ hardware not present at the pilot. **Deferred on technical grounds, not schedule grounds.** | M02 exposes an ONVIF `send_ptz()` transport function; the wire-level integration exists, only the tracking control loop is deferred. |
| **ANPR and license-plate redaction** | Independent CV pipeline with its own model and dataset; plates are rarely legible at CCTV distance in the pedestrian-focused crime classes v1 targets. | A parallel sub-detector branch is reserved in M03; M05's blur pipeline is model-agnostic and accepts an additional detector without restructuring. |
| **Loitering detection** | Meaningful only once the zone engine and the base classes are stable; adds dwell-time state tracking per person per zone. | The v1 zone engine already evaluates `(person, zone, time)`; loitering is the same predicate with a duration threshold. |
| **Multi-site read-only aggregation console** | Only meaningful after v1 is deployed at ≥ 2 sites. | The v1 optional cloud metadata sync (§9.3) already pushes exactly the records such a console would consume. |

This section exists for one reason: when the panel asks *"what about audio / PTZ / ANPR?"*, the answer is *"designed-for, not built-in — here is the hook, and here is the technical reason it is not in v1"*. That is much stronger than *"out of scope"*.

---

## 9. Edge Deployment and Partition Tolerance

Nigraan is an **edge-AI system**: inference runs on the premises, adjacent to the cameras. A direct consequence of that choice is that the system sits on the wrong side of an unreliable network link from the services it wants to notify. Rather than treating this as a defect to be tolerated, we treat it as a design requirement and engineer for it explicitly.

### 9.1 Why compute is at the edge

| | Cloud-inference surveillance | **Nigraan (edge inference)** |
|---|---|---|
| Bandwidth, 8 cameras | ~16 Mbps sustained upload, 24/7 | ~0 (LAN only) |
| Cost model | Per-camera annual subscription + cloud GPU | One-time hardware, no recurring fee |
| **Behaviour during ISP outage** | **Detection stops entirely** — cameras cannot reach the inference server | **Detection, recording, dashboards and mobile continue** |
| Resident video leaves the premises | Yes | **No** |
| Detection latency | Round-trip to datacentre | Sub-second, local |
| Cloud used for | Everything | Notification fan-out + optional metadata sync |

The third row is the decisive one. A security system whose detection stops when the ISP has a bad afternoon is not a security system — and in our deployment context, "the internet is down" is an ordinary Tuesday.

### 9.2 The two operating modes

| Mode | Behaviour |
|---|---|
| **Connected** | Everything in LAN-primary mode, **plus** outbound notification fan-out (WhatsApp / SMS / Email / FCM), off-site mobile access, optional cloud metadata sync, and full natural-language assistant output via the cloud LLM. |
| **Partitioned** *(internet link down)* | Detection, operator dashboard, command dashboard, mobile app on local WiFi, evidence recording and suspect tracking all continue **uninterrupted**. Outbound notifications are held in a durable local queue. A persistent banner indicates the partition; an audible siren on the operator dashboard acts as the redundant alert channel. The assistant falls back to the on-device model for briefings and to formatted tables for templated queries. |

**The mechanism, stated in systems terms:** outbound delivery is **store-and-forward with eventual consistency**. Notifications are appended to a durable local queue during a partition and **replayed idempotently** on reconnection, keyed so that a replayed message cannot produce a duplicate alert. The guard mobile app is **offline-first**: status transitions are written to a local log with a client-generated action ID and reconciled against the server on reconnect, with the server treating repeated action IDs as no-ops. This is a partition-tolerant (AP) design that trades momentary staleness of off-site observers for uninterrupted availability of on-site operations — the correct trade for this domain, since the people who must act are all inside the perimeter.

### 9.3 Cloud-optional coordination tier

When connectivity is available, incident **metadata** — class, confidence, timestamps, zone, status, thumbnail reference — may be pushed to an optional cloud endpoint. Video and evidence files are never included.

This gives us off-site backup of the incident record (an answer to *"what if the edge server is stolen or burns?"*), remote visibility for an off-site security manager, and the foundation for the future multi-site console (§8b). Bandwidth cost is a few kilobytes per incident against 16 Mbps of continuous video. The tier is feature-flagged and entirely optional; disabling it changes no on-site behaviour.

**The principle: compute at the edge, coordination in the cloud.**

---

## 10. Detection Architecture (Plain English)

A frame's journey from camera to operator alert:

```
 1. Camera (RTSP sub-stream)   → frame arrives at 30 fps
 2. Frame Skipper              → keep 1 in N (default N=3); 67% dropped immediately
 3. Bouncer 1 — Motion (MOG2)  → drop if motion < 2% or > 60% of frame
 4. Bouncer 2 — Person (YOLOv8n) → drop if no person present
 5. Bouncer 3 — Chaos (Optical Flow) → drop if motion is calm/routine
 6. Tier-1 — Binary Screener   → EfficientNet-B0 on a motion-stacked input.
                                 Answers ONE question: normal, or anomalous?
                                 It does NOT assign a crime class.
 7. Sliding-Window Aggregator  → escalate only if 8 of the last 10 sampled frames agree
    (Redis, 15 s)                that something is anomalous
 8. Tier-2 — Temporal Classifier → VideoMAE (fine-tuned) on the 16-frame buffer.
                                 Assigns one of 4 classes + confidence.
                                 Only ~1% of frames reach here.
 9. Triage Agent               → HIGH (≥90%) / MEDIUM (60–89%) / LOW (<60%)
10. Action layer               → operator queue + dashboards + notifications
```

**Why this design works on a CPU-only machine:** fewer than 1% of incoming frames ever reach the heavy temporal model. Every drop along the way is logged with its reason — visible live on the gatekeeper funnel chart, demonstrable in the panel demo.

### 10.1 Why Tier-1 is binary, and why its input is motion-stacked

This is the most important design decision in the system, and it changed during design review. The original design had Tier-1 assign one of six classes from a single RGB frame. Two independent problems make that unsound:

**Problem 1 — the labels are wrong.** UCF-Crime provides **one label per video**. A four-minute "Assault" clip in which the assault lasts eight seconds yields hundreds of frames labelled `Assault`, of which a handful actually contain an assault. Training a frame classifier on those labels means the overwhelming majority of positive examples are mislabelled. The only signal consistent across all of them is the **background**. The model learns the corridor, not the behaviour — scoring well on the UCF-Crime test split (same corridors) and collapsing on anything else. No amount of class rebalancing fixes a label-structure problem.

**Problem 2 — single frames do not contain the answer.** Fighting and Assault are distinguished by reciprocity over time. Robbery is defined by coercion, not appearance — a still frame of a handover is indistinguishable from a transaction. A handgun at CCTV distance occupies a handful of pixels. These classes are *temporal*; asking a single-frame model to separate them is asking for information the input does not carry.

**The fix, in three parts:**

1. **Tier-1 answers a binary question** — normal or anomalous. That is all the cascade needs from it: a decision about whether to *spend compute*, not a decision about *what happened*. A binary target is a far easier and far less scene-biased learning problem.
2. **Tier-1's input encodes motion.** Instead of a raw RGB frame, we feed a three-channel stack: `[frame_t, |frame_t − frame_{t−5}|, |frame_t − frame_{t−10}|]`. Same EfficientNet-B0, same ~80 ms CPU budget, same ONNX export — but the model can now see *movement*, which is where the signal actually lives.
3. **All class assignment happens at Tier-2.** VideoMAE over 16 frames is the only component in the system that observes time, so it is the only component qualified to name the class.

**Consequence for the aggregator:** requiring 8 of 10 frames to agree on the *same one of five confusable classes* would almost never fire, silently destroying recall. Over a binary screener, 8-of-10 is a robust temporal filter that does exactly what it was designed to do. K and N are runtime-configurable from the admin panel.

We report the evidence for this decision transparently — see SC-10 and §13.4.

### 10.2 Intrusion is a rule, not a learned class

Intrusion is not a visual category. It is a predicate: **a person, in a restricted zone, during restricted hours**. There is no appearance signature for trespass, and asking a classifier to learn one is a category error that also degrades the classes around it.

So Intrusion is implemented as a **deterministic zone-and-schedule rule** evaluated directly on Bouncer 2's person detections. An administrator draws zone polygons on the camera view and sets active hours; a person detected inside an active zone raises an Intrusion alert immediately, with no model involvement.

This is more accurate than a learned class, cheaper to run, fully explainable to a panel and to a society management committee, deterministic in a live demo, and it reduces the learned model's task from five classes to four. There is no downside.

### 10.3 Parallel branches

**Weapon sub-detection.** A separate YOLO-based weapon detector runs on Bouncer-2-passing frames. Weapon detection at CCTV resolution has limited precision, so a weapon hit **never raises an alert on its own** — it **elevates the priority of an existing action or zone alert and annotates the stored evidence**. Detections are suppressed when the carrier is inside a registered guard zone during a registered guard shift. (The appearance-signature whitelist from v1.0 was removed: it stacked a fragile matching problem on top of a fragile detector, and could be defeated by anyone wearing a guard uniform. The zone-and-shift rule is deterministic and auditable.)

**Cross-camera suspect tracking (Person Re-ID).** Detected persons receive a 128-D appearance embedding (OSNet — non-biometric). To bound CPU cost, embeddings are extracted **once per tracked person every ~2 seconds** rather than on every crop of every frame. When a HIGH alert fires, the system queries the last 30 minutes across all cameras for cosine-similarity matches, producing a chronological "where did the suspect come from" trail, and continues forward to answer "where did they go".

### 10.4 The Security Intelligence Assistant

Open-ended natural-language database querying answers a question a manager asks once. The tasks that actually recur in a security operation are writing the morning handover, writing incident reports, and finding one specific past event. The assistant is built around those, as three skills behind an intent router:

- **Templated analytics query** — the model classifies a question into one of ~15 pre-written parameterised SQL templates and fills the slots. It never composes SQL, which removes the injection and escape risk class entirely rather than filtering for it.
- **Incident narration** — given an incident's structured record, generate the plain-English paragraph for the report. The model sees a bounded JSON payload, never the database.
- **Scheduled shift briefing** — every morning, an automatic summary of overnight incidents, dismissal rate, camera health, unresolved items and the busiest zone, delivered to dashboard, email or WhatsApp, in English or Urdu.

**Partition behaviour:** templated queries need no model at all when offline and return formatted tables. Briefings and narration fall back to a small quantised on-device model (~2 GB, CPU) — slower, and therefore restricted to scheduled or explicitly-requested generation rather than interactive chat, a limitation we state rather than hide. The practical result is that even the assistant keeps working with the cable unplugged.

---

## 11. Why Our Approach Is Different (Competitive Landscape)

| Capability | BriefCam / Avigilon / Genetec | Sirix / IntelliSee / Actuate | Eagle Eye / Deep Sentinel | Govt Safe-City (PSCA) | **Nigraan** |
|---|---|---|---|---|---|
| Real-time detection | Mostly forensic | Yes | Yes | Yes | **Yes** |
| Works on existing IP cameras | Avigilon needs own | Yes | Cloud-only | Govt-installed | **Yes** |
| Inference location | Server / cloud | Cloud | Cloud | Central | **Edge (on premises)** |
| **Behaviour during ISP outage** | Degraded | **Detection stops** | **Detection stops** | Limited | **Detection continues** |
| Resident video leaves premises | Often | Yes | Yes | Yes | **No** |
| Cost model | Heavy license | Subscription | Subscription | Govt CAPEX | **One-time, OSS** |
| Target buyer | Enterprise / city | US schools | SMB / homes | Government | **Societies, campuses, industrial sites** |
| Pakistan-specific (Urdu UI, local SIM SMS, WhatsApp, low-bandwidth) | No | No | No | Partial | **Yes** |
| Mobile app for guards, offline-first | No | No | Limited | No | **Yes** |
| Cross-camera Re-ID without biometrics | Partial | No | No | No | **Yes** |
| Privacy auto-blurring | No | No | No | No | **Yes** |

---

## 12. Three-Person Workload Justification

The previous panel asked: *"is there enough work here for 3 students?"* Yes — and it is partitioned into three full vertical slices of comparable depth. Ownership was rebalanced during design review so that no single member holds both the platform bottleneck (auth and incident lifecycle, which block everyone else's integration) and a large number of independent modules.

| Member | Owned Vertical | Major Deliverables |
|---|---|---|
| **Muhammad Hashir** | **AI / ML and Evaluation Research** | Tier-1 binary screener (motion-stacked EfficientNet) · Tier-2 VideoMAE fine-tuning · Weapon sub-detector · Person Re-ID (OSNet) with bounded embedding cost · **Scene-bias ablation and cross-dataset transfer study** · **Three-test-set evaluation harness with event-level matching protocol** · Active-learning data pipeline · Crime analytics · ONNX export and CPU inference optimisation |
| **Sarwat Irum Irfani** | **Backend Platform and Reliability** | FastAPI backend and JWT/RBAC auth · RTSP ingestion with bounded buffering · Incident state machine and durable-stream triage agent · Store-and-forward notification layer with idempotent replay · Watchdog and admin panel · **CI pipeline, structured logging, backup and restore** · Offline-sync server endpoints |
| **Ali Ahmad** | **Frontend, Mobile, Assistant** | Operator Dashboard (React) · Security Command Dashboard (React + Leaflet) · **Zone/tripwire editor** · React Native mobile app with **Urdu and RTL** · Panic button · Evidence capture pipeline and privacy auto-blurring · **Security Intelligence Assistant (all three skills + offline fallback)** · Low-light enhancement integration · UAT and field testing |

This split gives each member one unambiguous "deep" track. Cross-cutting concerns (deployment, integration testing, documentation, presentation) are shared. Depending on real-world progress, individual modules can flex between owners during execution — the *vertical ownership* is the commitment.

**A note on how scope was measured.** During design review we removed nine features that were expensive to build, risky to operate, or invisible to a user — PTZ auto-tracking, licence-plate blurring, the Bluetooth panic accessory, weapon auto-escalation, appearance-based guard whitelisting, the area risk score, server-side PDF layout, configuration rollback, and the learned Intrusion class. In their place we added a controlled experiment, a three-test-set evaluation harness, a zone rules engine with editor, localisation, a closed active-learning loop, and a full operational tooling layer (CI, logging, backup, simulator, one-command deployment). **We did not shrink the project. We replaced components only a machine can see with capabilities anyone can operate, and added a research contribution — every one of them demonstrable in a five-minute demo.**

**Time-permitting features (added only if main modules are delivered ahead of schedule):**
- Manual evidence redaction editor
- Loitering detection (dwell-time predicate on the existing zone engine)
- Additional notification channels beyond the two shipped live
- Multi-site read-only aggregation console

---

## 13. Datasets Strategy

We deliberately do **not** rely on self-collected data as the primary source. Instead we stack free, established datasets — but with roles assigned according to **what their labels can actually support**, which is where v1.0 went wrong.

### 13.1 The label-structure problem, stated plainly

Datasets in this domain come in two kinds, and they are not interchangeable:

- **Video-level labels** (UCF-Crime, XD-Violence): one label for an entire untrimmed video. Usable for training clip-level temporal models on *trimmed segments*. **Not usable for training a per-frame classifier** — see §10.1.
- **Frame-level labels** (UBI-Fights, ShanghaiTech, NWPU Campus, CUHK Avenue): every frame is annotated as normal or anomalous. These are the only sources suitable for training or evaluating a frame-level screener.

v1.0 assigned UCF-Crime frame extracts to Tier-1 training. v1.1 corrects this.

### 13.2 Corrected dataset stack

| Role | Dataset | Why it is in the stack |
|---|---|---|
| **Tier-1 binary screener — primary** | **UBI-Fights** (~80 h, frame-level annotated) | Provides clean positives *and* clean negatives **from the same video and the same camera**, so the background cannot separate the classes. This is the strongest available structural defence against scene bias. |
| **Tier-1 — balanced trimmed positives** | **RWF-2000** | Perfectly balanced (1000/1000), tightly trimmed real-CCTV violence clips. |
| **Tier-1 — source diversity** | **RLVS** (Real Life Violence Situations, 1000/1000) | Different sources and framing from RWF-2000; guards against single-corpus overfitting. |
| **Tier-1 — negatives** | **ShanghaiTech Campus + NWPU Campus normal splits** | Hours of labelled-normal fixed-camera campus surveillance — the closest freely available match to our deployment domain. |
| **Tier-2 temporal classifier** | **UCF-Crime test-split segments** cut using the Sultani et al. **temporal annotations** | The 290 test videos ship with frame-level start/end annotations. Cutting trimmed clips from these gives Tier-2 correctly-labelled temporal examples — a resource v1.0 did not use. |
| **Tier-2 — multi-context** | **XD-Violence** (surveillance-like subset, ≤ 20 % of mix) | Adds context diversity. Capped because much of the corpus is movie footage, whose cinematic framing and camera motion our CCTV will never exhibit. |
| **Deployment proxy test set** | **NWPU Campus** and/or **ShanghaiTech held-out** | Campus surveillance, fixed cameras, frame-level labels, bounded-premises domain. Freely available. |
| **Deployment proxy — bonus** | **CRxK (2025)** *if obtainable* | Multi-view re-enacted CCTV crimes. Access unconfirmed — treated as a bonus, never as a dependency (R10). |
| **Own staged set** | Self-recorded, ~30–40 staged incidents + 2 h normal footage + ~50 cross-camera person pairs | Roughly one afternoon of work with three team members and a campus. The only dataset that resembles our actual deployment — and the only one nobody could have downloaded. |
| **YOLO low-light fine-tune** | **DarkFace** (6,000 real low-light images with person/face boxes) | Real night-time person detection. Replaces ExDark, which is still images of cats, cars and bicycles and cannot harden a person detector for our conditions. |
| **Weapon sub-detector** | **Roboflow weapon-detection-cctv v3** + **ACF** + **Sohas** | Sohas adds CCTV-context weapon imagery to two datasets that skew close-range and high-resolution. |
| **Re-ID benchmark** | **MSMT17** + our own recorded pairs | 15 cameras, multi-time including night, indoor and outdoor. Market-1501 is daytime and high-resolution and tells us nothing about our conditions. |

**Excluded on ethical grounds:** DukeMTMC-reID, withdrawn by its authors over consent concerns. We note this explicitly because it is consistent with our no-biometrics position.

### 13.3 Splitting discipline

All splits are **scene-aware**. Frames or clips from the same source video — and where identifiable, the same physical scene — never appear in both training and test. A random frame-level split would place near-identical frames on both sides and inflate every number we report.

Every dataset's licence and access status is recorded in `DATA_PLAN.md`, verified before use.

### 13.4 Two experiments that validate the design

Both are reported in the model performance dashboard and defended in the viva:

- **Scene-bias ablation** — train the identical Tier-1 twice, once normally and once on frames with person regions blacked out. If the background-only control still scores well, the model never needed the people. Reported as SC-10.
- **Cross-dataset transfer** — train on video-level-labelled frames, test on a frame-level-labelled campus set; then train on frame-level sources and test the same way. The gap between the two is the measured justification for §10.1.

---

## 14. Success Criteria

All targets are tagged **[Target]** (to be measured), **[Literature]** (cited basis), or **[Demo]** (panel-verifiable live).

| ID | Criterion | Tag | How we defend it |
|---|---|---|---|
| **SC-1** | **Event-level** weighted-average F1 ≥ 0.70 across the 4 learned classes, reported separately on **three** held-out sets: UCF-Crime test split, a campus deployment proxy (NWPU / ShanghaiTech), and our own staged set. | [Target] | Published baselines on UCF-Crime range 0.55–0.80 weighted F1 (Sultani 2018; Karim WACV 2024). The event-level matching rule is defined precisely in `EVAL_PLAN.md` so the number is falsifiable. Per-class breakdown reported transparently on all three sets. |
| **SC-2** | End-to-end detection latency < 3 s on **8+ concurrent RTSP streams**, CPU-only, with the measured per-model CPU budget published. | [Target] | Decomposed into measurable sub-budgets: ingest ≤ 200 ms · gatekeeper ≤ 50 ms · Tier-1 ≤ 80 ms · Tier-2 (when triggered) ≤ 1.5 s · push ≤ 200 ms. Budget accounts for *all* concurrent models — action cascade, weapon detector and Re-ID — not the action pipeline alone. |
| **SC-3** | < 10 % of frames reach Tier-2 under typical busy scenes. | [Target] | Live counter on the gatekeeper funnel chart — verifiable in demo. |
| **SC-4** | Low-light enhancement lifts F1 by ≥ 40 % relative to unenhanced baseline, measured on **genuinely dark real footage** (campus night clips and our own night recordings), not only synthetically darkened frames. | [Target] | CLAHE + gamma is published with reported 30–50 % gains in low-light object detection (ExDark, BVI-Lowlight benchmarks). |
| **SC-5** | Operator can verify or dismiss in ≤ 2 clicks from the main dashboard view, with the two actions costing the same number of interactions. | [Demo] | Click-count verifiable live. Symmetric cost is deliberate — an asymmetry would engineer the over-trust failure mode identified in R4. |
| **SC-6** | Mobile push delivery ≤ 10 s of operator verification (connected mode). | [Target] | FCM SLA + measured timestamps in `incident_events`. |
| **SC-7** | System continues detecting, alerting, recording and tracking suspects with the internet physically disconnected; queued notifications flush idempotently on reconnection; the assistant still produces a shift briefing offline. | [Demo] | We will pull the Ethernet cable on stage, then generate a briefing with it still unplugged. |
| **SC-8** | Per-site one-time cost ≤ PKR 250,000 (vs commercial > USD 50,000). | [Literature + BOM] | BriefCam/Sirix/IntelliSee public pricing references; our BOM appendix. |
| **SC-9** | **≤ 2 unverified alerts per camera per 8-hour shift on normal footage** — measured in shadow mode over the pilot dry-run week, with a pre-pilot proxy on a public labelled-normal campus split. | [Target] | The metric that actually determines deployability. F1 on curated crime clips says nothing about whether an operator receives 4 alerts a night or 400. Shadow mode records *decisions*, not footage, so it costs no extra recording effort. |
| **SC-10** | **Scene-bias ablation reported**: background-only control accuracy published alongside the full model, on both the original and corrected Tier-1 designs. | [Target] | A negative result honestly reported is a stronger contribution than a target quietly hit. §13.4. |

---

## 15. Risks & Mitigations

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | **Label noise** — video-level labels used for frame-level training produce a model that learns scene context rather than behaviour | H | **H** | Tier-1 trained **only** on frame-level-annotated sources (§13.2) · binary target · motion-stacked input · scene-bias ablation as a standing control (SC-10) · scene-aware splitting |
| R2 | Residual class imbalance hurts minority-class F1 (Shooting, Robbery) | H | M | Focal loss + WeightedRandomSampler + RWF-2000/RLVS oversample + weapon detector as a priority signal for Shooting |
| R3 | RTSP stream instability or codec mismatch in pilot | M | H | OpenCV + FFmpeg fallback · 5-second auto-reconnect with exponential back-off · stream-health monitoring with operator notification |
| R4 | Tier-2 latency exceeds its 1.5 s budget on the chosen mini-PC | M | H | Reduce VideoMAE input frames 16 → 8 · INT8 quantisation budgeted from the start rather than kept as a fallback · ultimate fallback: ship Tier-1 + temporal voting only |
| R5 | **Aggregate CPU demand exceeds the edge box** once all models run concurrently | M | H | Camera sub-streams instead of main streams · Re-ID embedding gated to one crop per track per 2 s · weapon detector run at reduced rate · published per-model CPU budget (SC-2) · honest capacity claim of 8–12 cameras rather than 30 |
| R6 | Operator over-trust → blind verification of every alert | M | M | Mandatory bounded dismissal reason · **symmetric interaction cost for verify and dismiss** (SC-5) · 10-second undo · UI warning if dismissal rate > 30 % |
| R7 | Pilot site unavailability during defence demo | M | H | RTSP simulator playing back pilot footage as a first-class development and demo fixture · own staged clips as second backup |
| R8 | Active-learning label drift from sloppy dismissal reasons | L | M | Bounded reason dropdown (no free text) · admin review before any retraining · three independent label sources cross-check each other (§7.13) |
| R9 | Assistant prompt injection or SQL escape | L | **L** *(reduced from H)* | **Templated parameterised queries — the model never composes SQL**, so the escape class does not exist. Retained defence-in-depth: `GRANT SELECT`-only DB role, audit logging, rate limiting |
| R10 | **CRxK proves inaccessible** (licence, registration, institutional access) | M | L *(reduced from H)* | NWPU Campus and ShanghaiTech serve as the primary deployment proxies; CRxK is a bonus, never a dependency. Access verified in week 1 |
| R11 | Cascade architecture multiplicatively reduces recall if any stage is precision-tuned | M | H | Recall-biased thresholds at every gate (recall ≥ 0.95 per stage) · weapon and Re-ID as parallel cross-checks, not cascade stages · per-stage drop logging · **operator missed-detection reporting measures real-world recall directly** |
| R12 | Privacy concern about CCTV AI in a housing society | M | M | Face auto-blurring · explicit no-biometrics policy · no video leaves the premises · audit log of every evidence access and unmask |

---

## 16. Pilot Plan & Demo Strategy

### Pilot site
- **Type:** A gated housing society (working pilot site to be confirmed; preferred: a society where one team member has a personal contact for camera access).
- **Cameras tapped:** 3–6 RTSP feeds (subset of the society's existing CCTV), sub-stream profile.
- **Duration:** 1-week dry-run (with **shadow-mode false-alarm logging**, per SC-9) + 24-hour continuous live test before defence.

### Demo plan for the defence
1. **Live multi-camera operator dashboard** with at least 4 RTSP feeds — real-time detection.
2. **Zone editor** — draw a restricted polygon on a live camera view, set active hours, save.
3. **Staged intrusion** — a team member walks into that zone → Intrusion alert fires deterministically → operator verifies → Command Dashboard receives → mobile push arrives within 10 s. Time-stamped end to end.
4. **Cross-camera tracking** — the same person walks across 3 cameras → Re-ID timeline polyline draws on the map.
5. **Partition demo** — pull the Ethernet cable mid-demo. Detection, dashboards and mobile (on local WiFi) keep working. **Then, with the cable still out, generate a shift briefing** — the on-device assistant answers. Re-plug the cable; queued WhatsApp notifications flush without duplicates.
6. **Gatekeeper funnel chart** — live counters proving < 10 % of frames reach Tier-2.
7. **Privacy demo** — evidence playback with bystander faces blurred; audit-logged unmask.
8. **Evaluation dashboard** — per-class F1 across all three test sets, the false-alarm rate from the shadow-mode week, and **the scene-bias ablation result**, with pass/fail badges. Honest numbers.

If the pilot site cannot be accessed on demo day, the RTSP simulator playing pre-recorded pilot footage is the backup — and because the simulator is a development fixture used throughout the project, it is not an untested contingency.

---

## 17. Why We're Proud of This Project

Nigraan is the kind of project we would be comfortable deploying at our own family's housing society tomorrow.

- It addresses a real, present-day problem in our local context — not a theoretical one borrowed from a US/EU paper.
- It honestly admits its limits (no biometrics, no autonomous dispatch, no PTZ tracking, no audio without hardware) instead of overclaiming.
- It is engineered for the constraints actually faced in Pakistan — *no GPU at the deployment site, unreliable connectivity, limited upload bandwidth, low budget, low technical literacy of end users, and a strong preference that resident video never leaves the premises*. Model training uses off-site GPU; **inference runs on commodity CPU at the edge**, and that boundary is a design commitment rather than a convenience.
- It assembles a **defensible technical contribution** — a multi-stage gatekeeper, a two-tier cascade whose Tier-1 design is justified by a controlled experiment, appearance-only Re-ID, a partition-tolerant delivery layer, and edge-only deployment — that we can explain, draw on a whiteboard, and demonstrate live.
- **We revised our own specification when the evidence went against it.** The Tier-1 restructure in §10.1 came from confronting a label-structure problem in our data rather than defending version 1.0.
- Every numerical claim in this document is traceable to a citation, a measurement we will perform, or a calculation we can show.
- It produces a system that one person in our team could maintain solo after we graduate — supported by a CI pipeline, structured logs, a tested backup and restore path, and a one-command deployment.

That last point is what we are most proud of. Most FYPs end at the defence. Nigraan is being designed to be **good enough that we would actually use it**.

---

## 18. Open Items Pending Confirmation

- [ ] Final pilot site confirmed (specific society name, even if private)
- [ ] Camera vendor / RTSP URL format and **sub-stream profile availability** at pilot site
- [ ] Whether pilot allows on-site mini-PC installation or requires remote access
- [ ] Letter of consent / NOC template for using society cameras
- [ ] Choice of edge mini-PC SKU (Intel NUC, refurb workstation, or Hailo-8 add-in)
- [ ] **Dataset access verified and licences recorded** for every entry in §13.2 — UBI-Fights, RLVS, ShanghaiTech, NWPU Campus, DarkFace, Sohas, MSMT17 *(week 1, blocking)*
- [ ] **CRxK accessibility confirmed or formally abandoned** per R10 *(week 1)*
- [ ] Own staged dataset recorded (~1 afternoon)

*Resolved since v1.0:* cloud training budget — Kaggle GPU access (30 h/week) confirmed available; no paid cloud compute required.

---

## 19. Document Plan

This `IDEA.md` is the **source-of-truth** for everything below it. No document in the chain may contradict it; if a contradiction arises, this document is updated first and everything downstream is realigned.

| Step | Document | Status |
|---|---|---|
| 1 | **`IDEA.md`** *(this doc)* | **CURRENT — source of truth** |
| 2 | `SCOPE_v2.md` | **CURRENT** — realigned to IDEA v1.2 |
| 3 | `SRS_v2.md` | **CURRENT** — realigned; holds the decision records |
| 4 | `MODULES_v2.md` | **CURRENT** — realigned |
| 5 | `WORKFLOW_v2.md` | **CURRENT** — realigned |
| 6 | `TECH_STACK_REVIEW.md` | **CURRENT** — realigned |
| 7 | `IMPLEMENTATION_PLAN.md` | **CURRENT** — the phased plan the team works from |
| 8 | `SDS_UPDATE_PLAN.md` | **CURRENT** — change list for the Word SDS deliverable |
| 9 | **`DATA_PLAN.md`** | Dataset roles, licences, access status, splitting discipline, self-collection protocol. **Written 2026-09-14**; every licence row is `UNVERIFIED` until task 5.1 completes, and no dataset may be used before its row is verified |
| 10 | **`EVAL_PLAN.md`** | Event-level matching rule, three-test-set protocol, false-alarm methodology, ablation design. **Written 2026-09-14, before any model was trained** — see its §2.1 for the UCF-Crime train/eval overlap this surfaced |
| 11 | **`WBS.md`** *(new)* | Schedule with declared buffer and descope ladder. **Largely absorbed:** the schedule lives in `SCOPE_v2.md` §23 and `IMPLEMENTATION_PLAN.md` §12, the buffer is Phase 7. **Only the descope ladder is still unwritten** |
| 12 | **`PILOT_PLAN.md`** *(new)* | Consent template, install checklist, shadow-mode protocol, demo runbook. Not yet written |
| 13 | **`RUNBOOK.md`** *(new)* | Operational recovery procedures. **The backup-and-restore chapter exists as `RESTORE_RUNBOOK.md` (task 6.7), written from a drill that was executed rather than ahead of it.** The rest — a camera that will not reconnect, a full disk, a stuck queue — is task 6.9 |
| 14 | **`SECURITY.md`** *(new)* | Threat model and consolidated security requirements. **Written 2026-09-15 (task 6.10)** — all thirteen NFR-SEC rows checked against the code; five fall short, and NFR-SEC-4 was a MUST nobody had recorded |
| 15 | *(Decision records)* | Held in `SRS_v2.md` **Appendix A** (BDR-001) and **Appendix B** (BDR-002 … BDR-009) — **not** a separate `ADR/` directory, so the chain stays at one file per artefact |

---

## 20. Revision History

| Version | Date | Change | Rationale |
|---|---|---|---|
| **1.0** | 2026-05-04 | Initial idea lock | — |
| **1.1** | 2026-08-03 | **Tier-1 restructured** from single-frame 6-class classifier to binary screener on motion-stacked input; all class assignment moved to Tier-2 (§10.1) | Video-level labels cannot support frame-level training; single frames do not contain the information needed to separate the classes |
| | | **Intrusion reclassified** from learned class to deterministic zone-and-schedule rule; zone/tripwire editor added; tripwires removed from future scope (§10.2) | Intrusion is a predicate over person, place and time, not a visual category |
| | | **Dataset stack corrected** — roles reassigned by label structure; UBI-Fights, RLVS, ShanghaiTech, NWPU, DarkFace, Sohas, MSMT17 added; UCF-Crime temporal annotations adopted for Tier-2; ExDark and Market-1501 retired (§13) | Correct the label-structure error at its source |
| | | **PTZ auto-tracking deferred** to future scope (§8b) | Panning blinds MOG2 on the affected camera and invalidates fixed-view geometry; deferred on technical grounds |
| | | **Weapon detection demoted** from auto-CRITICAL to priority booster; appearance-signature whitelist removed in favour of zone-and-shift rule (§10.3) | Limited precision at CCTV resolution; auto-escalation manufactures the operator-distrust failure mode in R6 |
| | | **Licence-plate blurring and Bluetooth panic accessory removed**; area risk score, server-side PDF layout and config rollback simplified (§12) | Cost and risk disproportionate to value |
| | | **Assistant redesigned** as templated query + shift briefing + report narration, with offline model fallback (§10.4) | Open NL→SQL solves a non-recurring need and carried the project's largest security surface |
| | | **Terminology aligned to edge-systems vocabulary** throughout — edge AI, partition tolerance, store-and-forward, eventual consistency, idempotent replay; §9 rewritten and cloud-optional coordination tier added | The architecture was being described by what it lacks rather than what it does |
| | | **SC-1 revised** to event-level across three test sets; **SC-9 (false-alarm rate)** and **SC-10 (scene-bias ablation)** added; SC-2 capacity claim revised to a measured 8–12 cameras | Add the metric that determines deployability; make every claim falsifiable |
| | | Closed active-learning loop (missed-detection reporting + guard outcomes); ownership rebalanced; operational tooling added to scope (§7, §12) | Dismissals alone bias the model toward precision; platform bottleneck removed from the critical path |
| **1.2** | 2026-08-06 | **§5 rewritten as duties rather than surfaces**, with the operator/command relationship stated explicitly: the operator may dispatch directly, and Security Command is a coordination and oversight role rather than a mandatory relay (BDR-008) | The role table listed what each person *used* but not what they *do*, which let a two-gates-in-series reading stand — one that would have put a frequently off-site person on the critical path |
| **1.3** | 2026-09-05 | **§19 document plan rewritten.** The `ADR/` directory this table mandated contradicted `SCOPE_v2.md` §24, which keeps the decision records inside the SRS; the SRS appendices win, so row 15 now points there and no `ADR/` is expected. Statuses corrected — six documents still marked "realignment pending" have been realigned. `WBS.md` recorded honestly: its schedule landed in `SCOPE_v2.md` §23 and the plan's §12, its buffer is plan Phase 7, and **only its descope ladder was outstanding** — now written as `IMPLEMENTATION_PLAN.md` §10.1. `DATA_PLAN.md` and `EVAL_PLAN.md` flagged as blocking Phase 5 | A source-of-truth document cannot leave the chain guessing which of two structures is authoritative, and eight of the fifteen rows were describing a state of the world eight months out of date |

---

*End of IDEA.md — version 1.3, 2026-09-05.*
