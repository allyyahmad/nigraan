# SDS Update Plan — `Nigraan_SDS_v2_M13.docx` Compatibility Pass

> **Version:** 1.4
> **Date:** 2026-09-05
> **Status:** CURRENT — not yet applied to the `.docx`. The Word deliverable still reflects the v2.0 chain.
> **Purpose:** Complete change list for updating the existing Word SDS to match the current locked document chain.
> **Source-of-truth chain:** `IDEA.md` v1.3 → `SCOPE_v2.md` v2.3 → `SRS_v2.md` v2.5 → `MODULES_v2.md` v2.5 → `WORKFLOW_v2.md` v2.5 → `TECH_STACK_REVIEW.md` v1.2
> **Source docx:** `Nigraan_SDS_v2_M13.docx` (attached to the [v1.0 release](https://github.com/allyyahmad/nigraan/releases/tag/v1.0))
> **Target filename:** `Nigraan_SDS_v3_M13.docx` (version bump so the old doc is preserved)

> ### ⚠ What changed between v1.0 and v1.1 of this plan
>
> Plan v1.0 (2026-05-04) was written against the **v2.0** chain. That chain has since been corrected in six documents during design review. The most consequential corrections — each of which invalidates part of plan v1.0 — are:
>
> 1. **Tier-1 is a binary anomaly screener, not a six-class classifier.** It answers *"is this worth spending compute on?"*, never *"what crime is this?"* (BDR-002)
> 2. **Intrusion is detected by a deterministic zone-and-schedule rule, not by a model.** The learned classifier has **4** classes, not 5. (BDR-003)
> 3. **Detection events move over Redis Streams with a consumer group**, consumed by a dedicated Triage process — not fire-and-forget pub/sub inside a web worker. (BDR-004)
> 4. **The assistant selects a pre-written parameterised SQL template and fills slots.** There is no LangChain SQL agent and no four-layer SQL validator, because no SQL is generated. (BDR-005)
> 5. **PTZ auto-tracking is deferred**; the zone rule engine takes its place in the design. (BDR-006)
> 6. **Weapon detection is a priority booster, never an alert source**, and suppression is by zone-and-shift, not by appearance signature. (BDR-007)
>
> Plus: Urdu/RTL support is now a requirement, Supabase is removed outright rather than migrated, the bespoke watchdog supervisor is replaced by Docker restart policies, and false-alarm rate is measured by **shadow mode** rather than by recording a day of footage.
>
> **If you were working from plan v1.0, discard it.** Roughly a third of its figure decisions and half of its find-and-replace table are now wrong in a way that would actively introduce errors.

---

## 0. Cross-document consistency verdict (re-run 2026-08-04)

Every v2.1 document was swept for stale terminology before this change list was produced. Raw occurrence counts, with each one classified:

| Term swept | IDEA | SCOPE | SRS | MODULES | WORKFLOW | TECH_STACK | Classification |
|---|---|---|---|---|---|---|---|
| `Supabase` / `PostgREST` / `GoTrue` | 0 | 1 | 11 | 6 | 0 | 4 | ✅ All deliberate — SCOPE's is a removal checklist item; SRS's are inside BDR-001 (the decision record explaining the removal); MODULES' are migration notes; TECH_STACK's are rejected-alternative rationale |
| `PTZ` / `ONVIF` | 5 | 7 | 7 | 6 | 4 | 3 | ✅ All deliberate — deferral rationale (BDR-006), future-scope entries, and the retained `send_ptz()` transport stub in M02 |
| `LangChain` / `Gemini` / `Market-1501` / `C3D` / `SlowFast` | 2 | 6 | 2 | 3 | 1 | 6 | ✅ All deliberate — "what we replaced" comparisons, rejected-alternative lists, revision-history rows |
| `risk score` / `AreaRiskScore` | 2 | 2 | 2 | 5 | 0 | 0 | ✅ All deliberate — FR-M09-03 explicitly *forbids* publishing a composite risk score and explains why; the remainder are the removal notes |

**Conclusion:** the six-document chain is self-consistent. Every stale-looking mention is a deliberate reference — a decision record, a removal note, a rejected alternative, or a before/after comparison. **No further changes are needed in IDEA / SCOPE / SRS / MODULES / WORKFLOW / TECH_STACK_REVIEW before updating the SDS.**

### 0.1 One document outside the chain is now stale — flagged, not fixed

`docs/IMPLEMENTATION_PLAN.md` v1.0 (2026-05-05) declares its source-of-truth chain as the **v2.0** documents and contains 14 Supabase references plus 2 PTZ references that are *not* removal notes — they are live instructions.

It is not part of the SDS update and is not touched by this plan, but **it will mislead anyone who codes from it.** Realign it separately before implementation resumes. Its §1 "current state on disk" audit is still accurate and worth keeping; its §3 target structure, §4 ordering and §5 testing bar need the same six corrections listed at the top of this document.

---

## 1. SDS docx structural inventory

The current `Nigraan_SDS_v2_M13.docx` contains:

- **272 paragraphs** of text (Chapter 3: Design and Architecture)
- **4 tables** (Table 3.1, 3.2, 3.3, 3.4)
- **32 embedded images** (figures)
- **6 sections** (3.1 Overview, 3.2 Conceptual Diagram, 3.3 Architecture Style, 3.4 Design Models, 3.5 Data Design, plus heading-only sub-sections)

### 1.1 Image inventory — all 32, with v2.1 decisions

Decisions changed from plan v1.0 are marked **⚠ CHANGED**.

| # | Filename | Current caption | v2.1 decision |
|---|---|---|---|
| 1 | `image1.png` | Figure 3.1: Conceptual Architecture (Eight-Layer Stack) | **REPLACE + RETITLE → "Seven-Layer Solution Stack".** ⚠ CHANGED — SCOPE §4 now defines **seven** co-operating layers, and layer 4 is *deterministic zone-and-schedule rules*, which did not exist in v2.0. Source: SCOPE_v2 §4 |
| 2 | `image2.png` | Figure 3.2: Layered Architecture Diagram | **REPLACE.** Deployment layers, distinct from Fig 3.1. Remove Supabase/PostgREST and GPU. Add the Reliability layer. Source: SRS_v2 §3.1 |
| 3 | `image3.jpeg` | Figure 3.3a: Class — Incident | **REPLACE.** ⚠ CHANGED — was "light edit". Needs new fields `source (MODEL\|ZONE_RULE\|PANIC)`, `zone_id`, `guard_outcome`, `correlation_id`; `status` is now **8** values. Source: SRS_v2 §7.1 |
| 4 | `image4.jpeg` | Figure 3.3b: Class — Camera | **REVIEW + LIGHT EDIT.** ⚠ CHANGED — `is_ptz_capable` is **no longer required** (PTZ deferred). Add `prefer_substream`, `frame_skip`, `zone_id`, `last_heartbeat` |
| 5 | `image5.png` | Figure 3.3c: Class — User | **REPLACE.** 5-value role enum, **plus new `language (EN\|UR)` field** ⚠ |
| 6 | — | *(no current figure)* | **NEW → Figure 3.3d: Class — Zone.** ⚠ NEW — `polygon`, `active_schedule`, `default_priority`, `is_guard_zone`, `is_active`. This is the entity behind BO-2 and has no v2.0 counterpart |
| 7 | `image6.png` | Figure 3.3d: Class — PersonSighting | **RENUMBER → 3.3e + light edit.** Confirm **128-D** (not 512-D); add `cosine_score`, `is_new_identity` |
| 8 | `image7.jpeg` | Figure 3.3e: Class — GatekeeperPipeline | **RENUMBER → 3.3f + REPLACE.** ⚠ CHANGED — must now show `MotionStackBuilder`, `ZoneRuleEngine`, `ScheduleMatcher` and `ShadowModeRecorder` alongside the three bouncers. Source: MODULES_v2 M03 class tree |
| 9 | `image8.png` | Figure 3.3f: Class — CrimeDetectionModel | **SPLIT INTO TWO → 3.3g + 3.3h.** ⚠ CHANGED — 3.3g = `Tier1BinaryScreener` (**binary output, no class**) + `SlidingWindowAggregator` + `Tier2Classifier` (**4 classes**). 3.3h = `WeaponDetector` + `ZoneShiftSuppressor` (**not** `GuardWhitelistSuppressor`) |
| 10 | `image9.jpeg` | Figure 3.3g: Class — ReIDEngine | **RENUMBER → 3.3i + light edit.** Forward + backward trail methods; rate-bounded extraction (1 embedding per track per ~2 s) shown as an explicit method |
| 11 | `image10.jpeg` | Figure 3.3h: Class — AnalyticsEngine | **RENUMBER → 3.3j + REPLACE.** ⚠ CHANGED — `risk_scores.py` is gone; the class is now `PatrolPlanningAggregator` (counts + recency, no composite index). Source: MODULES_v2 M09 |
| 12 | `image11.png` | Figure 3.3i: Class — ChatbotService | **RENUMBER → 3.3k + REPLACE + RENAME → "SecurityIntelligenceAssistant".** ⚠ CHANGED — the four-layer SQL validator **does not exist**. Show `IntentRouter`, `templates/`, `SlotFiller`, `IncidentNarrator`, `ShiftBriefingGenerator`, `engines/{cloud,local}`, `readonly_db`. Source: MODULES_v2 M12 |
| 13 | `image12.jpeg` | Figure 3.3j: Class — AdminService | **RENUMBER → 3.3l + REPLACE.** ⚠ CHANGED — **no `WatchdogMonitor`**; it is now `HealthPoller` (reads container health, performs no supervision). Add `ZoneService`, `NightlyBackup`, `RestoreProcedure`, `PlainLanguageStatus`, `logging_config` |
| 14 | `image13.jpeg` | Figure 3.4: Activity — AI Crime Detection Pipeline | **REPLACE.** ⚠ CHANGED — must show the motion-stack build step, a **binary** Tier-1, and the zone rule as a **parallel branch off Bouncer 2**. The PTZ branch is removed. Source: WORKFLOW_v2 §B2 |
| 15 | `image14.jpeg` | Figure 3.5: Activity — Operator Alert Verification | **REPLACE + RETITLE** → "…Verification, Dismissal and Missed-Detection Reporting". ⚠ CHANGED — verify and dismiss must be drawn at **equal interaction cost**; add the missed-detection path. Source: WORKFLOW_v2 §C1 |
| 16 | `image15.jpeg` | Figure 3.6: Activity — Police Dispatch & Field Officer Coordination | **REPLACE + RENAME** → "Activity — Security Command Dispatch & On-Site Guard Coordination". Source: WORKFLOW_v2 §C3 |
| 17 | `image16.png` | Figure 3.7: Activity — Person Re-ID & Suspect Trail | **REPLACE.** Forward + backward trail. Source: WORKFLOW_v2 §D3 |
| 18 | `image17.png` | Figure 3.8: Activity — Admin User & Camera Management | **KEEP with light edit.** Verify the RTSP test step precedes save. Source: WORKFLOW_v2 §G2 |
| 19 | `image18.png` | Figure 3.9: Activity — Admin AI Config & Audit Log Review | **REPLACE.** Redis **pub/sub** hot-config flow — *this one is still correctly pub/sub*; only the detection event bus moved to Streams. Source: WORKFLOW_v2 §G3 |
| 20 | `image19.png` | Figure 3.8 *(sequence)*: User Auth & Role-Based Routing | **RENUMBER → 3.10 + REPLACE.** Numbering collision (§3). 5 redirect destinations. Source: WORKFLOW_v2 §A1 |
| 21 | `image20.png` | Figure 3.9 *(sequence)*: End-to-End AI Incident Alert Creation | **RENUMBER → 3.11 + REPLACE.** ⚠ CHANGED — must show **Redis Streams + dedicated Triage consumer with acknowledgement**, not pub/sub into a web worker. Source: WORKFLOW_v2 §B1 |
| 22 | `image21.png` | Figure 3.10: Sequence — Operator Evidence Review | **RENUMBER → 3.12 + REPLACE.** Privacy-blur step + audit-logged unmask. Source: WORKFLOW_v2 §C1 + §D2 |
| 23 | `image22.png` | Figure 3.11: Sequence — Police Dispatch & Field Officer Response | **RENUMBER → 3.13 + REPLACE + RENAME.** ⚠ **CHANGED AGAIN (BDR-009)** — the delivery lane is now **LAN Socket.IO primary with FCM as an off-site alternative**, plus a transport-ACK step and an `UNDELIVERED` branch. Do not draw FCM as the only path. The dispatcher lane is *"operator or command"*. Source: WORKFLOW_v2 §C3 |
| 24 | `image23.png` | Figure 3.12: Sequence — Person Re-ID & Suspect Trail | **RENUMBER → 3.14 + REPLACE.** Source: WORKFLOW_v2 §D3 |
| 25 | `image24.png` | Figure 3.13: Sequence — AI Chatbot Crime Intelligence Query | **RENUMBER → 3.15 + REPLACE + RENAME** → "Sequence — Assistant Templated Query". ⚠ CHANGED — **do not draw four safety layers.** Draw: question → `IntentRouter` → template ID + bound slots → parameterised execution on the GRANT-SELECT-only role → narration. Source: WORKFLOW_v2 §F1 |
| 26 | `image25.png` | Figure 3.14 *(sequence)*: Admin User Creation & Camera Registration | **RENUMBER → 3.16.** Collision (§3). Source: WORKFLOW_v2 §G1 + §G2 |
| 27 | `image26.png` | Figure 3.15 *(sequence)*: Admin Audit Log Review & AI Config Update | **RENUMBER → 3.17.** Collision (§3). Source: WORKFLOW_v2 §G3 |
| 28 | `image27.png` | Figure 3.14 *(state)*: Incident Lifecycle (M06) | **RENUMBER → 3.18 + REPLACE.** ⚠⚠ **CHANGED AGAIN (BDR-008)** — this is now the most-changed figure in the document. It must show: the **CRITICAL fast path** entering directly at `VERIFIED`; **two** escalation self-loops (60 s on `PENDING_VERIFICATION`, 90 s on `VERIFIED`); `DISMISSED` reachable from **three** states; the **reopen** edge back from `DISMISSED`; and verify/dispatch labelled *"operator **or** command"*. Source: WORKFLOW_v2 §C2 |
| 29 | `image28.png` | Figure 3.15 *(state)*: Camera Stream Health (M02) | **RENUMBER → 3.19 + REPLACE.** Source: WORKFLOW_v2 §A3 |
| 30 | `image29.png` | Figure 3.16 *(state)*: User Auth Session (M01) | **RENUMBER → 3.20.** Verify Locked → Anonymous. Source: WORKFLOW_v2 §A2 |
| 31 | `image30.png` | Figure 3.17 *(state)*: AI Chatbot Query Session (M12) | **RENUMBER → 3.21 + REPLACE + RENAME** → "State — Assistant Request Lifecycle". ⚠ CHANGED — states are now Idle / RateLimitCheck / IntentRouting / SlotFilling / Executing / Narrating / Unsupported / RateLimited. There is no "Validating" state, because there is nothing to validate. Source: WORKFLOW_v2 §F2 |
| 32 | `image31.jpeg` | Figure 3.21 *(state)*: Admin User Account Lifecycle (M13) | **RENUMBER → 3.22.** Source: WORKFLOW_v2 §G4 |
| 33 | `image32.png` | Figure 3.22 *(state)*: Admin Camera Registry Lifecycle (M13) | **RENUMBER → 3.23.** Source: WORKFLOW_v2 §G5 |

**Summary of image work**

| Action | Count |
|---|---|
| REPLACE (redraw from scratch) | **20** |
| SPLIT into two new diagrams | **1** (→ 2 figures) |
| RENUMBER + light edit | **8** |
| KEEP with light edit | **1** |
| NEW figures added in §3.2 | **9** |
| **Total figures in the finished SDS** | **~42** (counting 3.3a–3.3l as 12) |

---

## 2. Text changes (find-and-replace pass)

### 2.1 Critical wording replacements

Rows added in v1.1 of this plan are marked **⚠ NEW**.

| Find | Replace with | Rationale |
|---|---|---|
| `Police Command Dashboard` | `Security Command Dashboard` | Role rename (IDEA §5) |
| `Police Officer` (role) | `Security Command Officer` | Role rename |
| `Police Dispatch Officer` | `Security Command / Dispatcher` | Role rename |
| `Field Officer` (role) | `On-Site Security Guard / Responder` | Role rename |
| `POLICE_OFFICER` | `SECURITY_COMMAND` | Enum rename |
| `FIELD_OFFICER` | `FIELD_GUARD` | Enum rename |
| `4 roles` / `four roles` | `5 roles` / `five roles` | Adds SOCIETY_MANAGER |
| `C3D / SlowFast ONNX model` | `two-tier cascade: Tier-1 binary anomaly screener over motion-stacked input → sliding-window aggregator → Tier-2 VideoMAE temporal classifier` | Architecture |
| `ONNX Runtime on GPU` | `ONNX Runtime on commodity CPU` | CPU-only commitment |
| `AWS EC2 g4dn.xlarge (GPU/AI)` | `Edge mini-PC (4–8 vCPU · 16 GB RAM · CPU-only)` | Hardware |
| `AWS EC2 / RDS / S3 / CloudFront` | `Docker Compose on commodity mini-PC` | Edge commitment |
| `community management` | *delete* | Copy-paste artefact from another project's template |
| `JWT (HS256)` | `JWT (RS256)` | NFR-SEC-1 |
| `1-hour TTL` (access token) | `15-minute access token + 7-day refresh token` | FR-M01-01 |
| `512-dimensional appearance embeddings` | `128-dimensional appearance embeddings` | M04 |
| **⚠ NEW** `Tier-1 image classifier` / any phrasing where Tier-1 assigns a crime class | `Tier-1 binary anomaly screener (normal vs anomalous — assigns no class)` | **BDR-002. The single most important replacement in this table.** |
| **⚠ NEW** `5 crime classes` / `five crime types` / `six-class` | `4 model-assigned classes (Fighting, Assault, Robbery, Shooting) plus Intrusion by deterministic rule` | BDR-003 |
| **⚠ NEW** `Intrusion` *(when listed as a model output)* | `Intrusion (zone-and-schedule rule — no model involvement)` | BDR-003 |
| **⚠ NEW** `PTZ auto-track` / `PTZ auto-tracking on HIGH alert` | *delete from design; move to future scope* | BDR-006 |
| **⚠ NEW** `Redis Pub/Sub` *(in the **detection event** path only)* | `Redis Streams with consumer group + acknowledgement` | BDR-004. **Leave pub/sub as-is in the config hot-reload path — that one is still correct.** |
| **⚠ NEW** `Triage Agent in-process service` | `Triage Agent (dedicated consumer process)` | FR-M06-01 |
| **⚠ NEW** `SendGrid` / `SendGrid Email` | `Email over SMTP (Brevo for the pilot; any provider)`, **live** | SRS v2.12 SW-5 |
| **⚠ NEW** `Firebase Cloud Messaging` *(as the server's own integration)* | `Push through Expo's push service, delivered by FCM` | SRS v2.12 SW-5; the server holds no Firebase key |
| **⚠ NEW** `Twilio SMS (live)` | `Twilio SMS (adapter until a provider is contracted)` | D74 |
| **⚠ NEW** `LangChain SQL agent` / `NL→SQL` / `generated SQL` | `templated parameterised query engine (intent → template ID + bound slots)` | BDR-005 |
| **⚠ NEW** `multi-layer SQL safety (4 layers)` / `four-layer SQL validator` | `pre-written parameterised template allow-list; the model never composes SQL` | BDR-005 |
| **⚠ NEW** `Google Gemini` | `cloud LLM (configurable) with on-device `llama.cpp` fallback` | Partition tolerance |
| **⚠ NEW** `AI Chatbot` | `Security Intelligence Assistant` | Module rename (M12) |
| **⚠ NEW** `guard whitelist` / `guard appearance signature` | `zone-and-shift suppression` | BDR-007 |
| **⚠ NEW** weapon detection phrased as raising CRITICAL on its own | `elevates the priority of an existing alert by one level and annotates the evidence; never raises an alert alone` | BDR-007 |
| **⚠ NEW** `LAN-first` / `LAN-Only mode` | `Connected mode / Partitioned mode`; describe as `partition-tolerant (AP) design` | Vocabulary — the panel knows CAP, not "LAN-first" |
| **⚠ NEW** `Watchdog service manager` / `self-healing supervisor` | `Docker restart policies and health checks, with a health poller and admin SMS-on-down` | FR-M13-07 — no bespoke supervisor is written |
| **⚠ NEW** `Docker SDK` | *delete from tech lists* | No longer used |
| **⚠ NEW** `Market-1501` | `MSMT17` | Benchmark change |
| **⚠ NEW** `two-test-set evaluation` / `UCF-Crime + CRxK` | `three-test-set evaluation with event-level matching and a scene-bias ablation control` | SC-10 |
| **⚠ NEW** `AreaRiskScore` / `composite risk score` | `patrol-planning view derived from incident counts and recency` | FR-M09-03 forbids the composite score |
| **⚠ NEW** `Bluetooth panic accessory` | *delete* | Hardware not available; removed from scope |
| **⚠ NEW** `ReportLab` / `WeasyPrint` | `browser print stylesheet (Ctrl-P → PDF)` | Server-side PDF removed |
| **⚠ NEW** any statement that the UI is English-only | `bilingual English / Urdu interface with RTL layout support` | BO-7 |
| **⚠ v1.2** any statement that only Security Command dispatches | `either the operator or Security Command may dispatch` | BDR-008 |
| **⚠ v1.2** `high-confidence events go straight to command` | the four-tier routing table (CRITICAL auto-dispatch · HIGH to both queues · MEDIUM operator · LOW silent) | BDR-008 |
| **⚠ v1.2** FCM described as the guard's notification path | `LAN Socket.IO primary, FCM secondary for off-site devices` | BDR-009 |
| **⚠ v1.2** `30-second pre-incident clip` / keyframes at `T-30s, T-15s, T` | clip `onset ∓ 20 s`; keyframes at `onset − 10 s, onset, onset + 10 s` | FR-M05-01a — detection lags onset by 5–7 s |
| **⚠ v1.2** any statement that only blurred evidence is stored | `blurred public copy + unblurred original in a restricted prefix, 30-day retention` | FR-M05-04a — otherwise the unmask endpoint has nothing to return |
| **⚠ v1.2** `5 crime classes` *(post-correction)* | **7** — adds `UNCLASSIFIED` and `CAMERA_OFFLINE` | FR-M03-17, FR-M02-04a |
| **⚠ v1.3** assistant described as using a cloud LLM when connected | `local model by default; cloud is off-by-default, admin-enabled and redacted` | FR-M12-12/13 — incident specifics do not leave the premises |
| **⚠ v1.3** `deactivating a user` described without session impact | `tokens blacklisted and open Socket.IO connections force-closed within 5 s` | FR-M01-13 |
| **⚠ v1.3** backup described as `pg_dump` alone | `pg_dump + config + evidence bucket, or a stated exclusion` | FR-M13-08a — otherwise a restore yields records whose clips are broken links |

### 2.2 Section additions to the text body

| New content | Where | Source |
|---|---|---|
| **Connected vs Partitioned operating modes** + per-module behaviour table | After §3.3.4, before §3.4 | SCOPE_v2 §7 + WORKFLOW_v2 §E2 |
| **Two-tier cascade rationale**, including *why Tier-1 is binary* | After §3.3.1 Justification | SCOPE_v2 §8.2 + SRS_v2 Appendix B (BDR-002) |
| **⚠ Per-model CPU budget table** | New §3.3.9 | SRS_v2 §3.2.1 |
| **⚠ Zone-and-schedule rule engine** | New §3.3.6 | SRS_v2 FR-M03-08 + WORKFLOW_v2 §B4 |
| **Weapon detector as priority signal** | New §3.3.7 | MODULES_v2 M03 + WORKFLOW_v2 §B3 |
| **Privacy auto-blurring (M05)** | Inside §3.4 | WORKFLOW_v2 §D1 + §D2 |
| **Multi-channel notification fan-out** | Inside §3.4 | WORKFLOW_v2 §E1 |
| **⚠ Backup + tested restore drill** | Inside §3.4 | FR-M13-08 + WORKFLOW_v2 §E4 |
| **Active-learning feedback loop** | Inside §3.4 | WORKFLOW_v2 §F3 |
| **Panic button workflow** | Inside §3.4 | WORKFLOW_v2 §C5 |
| **⚠ Shadow-mode false-alarm measurement** | Inside §3.4 | WORKFLOW_v2 §E5 |
| **⚠ Three-test-set evaluation + scene-bias ablation + event-level matching rule** | Inside §3.4 | SRS_v2 Chapter 9 + WORKFLOW_v2 §F4 |
| **⚠ Urdu / RTL localisation** | Inside §3.4 | TECH_STACK_REVIEW §7.6 |
| **Module Boundary Contract** pointer | Inside §3.4 | SCOPE_v2 §9.1 |
| **⚠ Decision Records** pointer (BDR-001 … BDR-007) | Inside §3.3.1 | SRS_v2 Appendices A + B |
| **⚠ Supabase removal statement** — *not* a migration plan | §3.6 Implementation Status | BDR-001 |

> **⚠ Note on the last row.** Plan v1.0 told you to write a "Lovable-scaffold disclaimer" saying a FastAPI migration was *planned*. That is no longer the position. Supabase is **removed**, not migrated-from-later. Write it in the past-tense-of-decision, not the future-tense-of-intention — a panel reads "migration planned" as "not done yet".

---

## 3. Figure numbering

### 3.0 Collisions to fix first

| Issue | Current (wrong) | Fix |
|---|---|---|
| **Figure 3.8 twice** | Activity — Admin User & Camera Mgmt (para 137) AND Sequence — User Auth (para 156) | Sequence → **3.10**, cascade |
| **Figure 3.9 twice** | Activity — Admin AI Config (para 141) AND Sequence — End-to-End Alert (para 161) | Sequence → **3.11**, cascade |
| **Figure 3.14 twice** | Sequence — Admin User+Camera (para 182) AND State — Incident Lifecycle (para 202) | State group → **3.18+**, cascade |
| **Figure 3.15 twice** | Sequence — Admin Audit+Config (para 186) AND State — Camera Health (para 209) | State group cascade |
| **3.17 → 3.21 gap** | State diagrams skip 3.18–3.20 | Close the gap |

### 3.1 Final numbering scheme

| # | Figure | Was |
|---|---|---|
| 3.1 | Conceptual Architecture — **Seven-Layer Solution Stack** | 3.1 (retitled) |
| 3.2 | Deployment Layered Architecture | 3.2 |
| 3.3a | Class — Incident | 3.3a |
| 3.3b | Class — Camera | 3.3b |
| 3.3c | Class — User | 3.3c |
| **3.3d** | **Class — Zone** | **new** |
| 3.3e | Class — PersonSighting | 3.3d |
| 3.3f | Class — GatekeeperPipeline (incl. motion stack, zone rules, shadow mode) | 3.3e |
| **3.3g** | **Class — Tier1BinaryScreener + SlidingWindowAggregator + Tier2Classifier** | 3.3f (split) |
| **3.3h** | **Class — WeaponDetector + ZoneShiftSuppressor** | 3.3f (split) |
| 3.3i | Class — ReIDEngine | 3.3g |
| 3.3j | Class — AnalyticsEngine (PatrolPlanningAggregator) | 3.3h |
| 3.3k | Class — SecurityIntelligenceAssistant | 3.3i |
| 3.3l | Class — AdminService + Ops | 3.3j |
| 3.4 | Activity — AI Crime Detection Pipeline | 3.4 |
| 3.5 | Activity — Operator Verification, Dismissal & Missed-Detection Reporting | 3.5 |
| 3.6 | Activity — Security Command Dispatch & On-Site Guard Coordination | 3.6 |
| 3.7 | Activity — Person Re-ID & Suspect Trail | 3.7 |
| 3.8 | Activity — Admin User & Camera Management | 3.8 |
| 3.9 | Activity — Admin AI Config Hot-Update | 3.9 |
| **3.10** | Sequence — User Auth & Role-Based Routing | 3.8 *(collision)* |
| **3.11** | Sequence — End-to-End AI Incident Alert Creation | 3.9 *(collision)* |
| 3.12 | Sequence — Operator Evidence Review & Verification | 3.10 |
| 3.13 | Sequence — Security Command Dispatch & Guard Response | 3.11 |
| 3.14 | Sequence — Person Re-ID & Suspect Trail | 3.12 |
| 3.15 | Sequence — **Assistant Templated Query** | 3.13 |
| **3.16** | Sequence — Admin User Creation & Camera Registration | 3.14 *(collision)* |
| **3.17** | Sequence — Admin Audit Log Review & AI Config Update | 3.15 *(collision)* |
| **3.18** | State — Incident Lifecycle (M06) | 3.14 *(collision)* |
| **3.19** | State — Camera Stream Health (M02) | 3.15 *(collision)* |
| 3.20 | State — User Auth Session (M01) | 3.16 |
| 3.21 | State — **Assistant Request Lifecycle** (M12) | 3.17 |
| 3.22 | State — Admin User Account Lifecycle (M13) | 3.21 *(gap closed)* |
| 3.23 | State — Admin Camera Registry Lifecycle (M13) | 3.22 |

### 3.2 New figures to add

| # | Figure | Source | Priority | Why it earns its page |
|---|---|---|---|---|
| **3.24** | Activity — **Zone-and-Schedule Rule Evaluation** | WORKFLOW_v2 §B4 | **Essential** | BO-2 has no figure otherwise. This is the diagram that shows Intrusion is a rule, not a model — the design decision most likely to be challenged |
| **3.25** | Activity — **Shadow-Mode False-Alarm Measurement** | WORKFLOW_v2 §E5 | **Essential** | BO-11 / SC-9. Shows how a false-alarm rate is measured without recording a day of footage |
| **3.26** | Activity — **Three-Test-Set Evaluation + Scene-Bias Ablation** | WORKFLOW_v2 §F4 | **Essential** | SC-10. The ablation control is the strongest methodological claim in the project and currently has no visual |
| **3.27** | Activity — Privacy Auto-Blurring & Audit-Logged Unmask | WORKFLOW_v2 §D1 + §D2 | High | Privacy story |
| **3.28** | Activity — Partition Mode: Durable Queue + Idempotent Replay | WORKFLOW_v2 §E2 | High | The "what if the internet dies" answer |
| **3.29** | Activity — Mobile Offline Write Log + Reconciliation | WORKFLOW_v2 §C4 | High | Pairs with 3.28 |
| **3.30** | Sequence — Panic Button Alert | WORKFLOW_v2 §C5 | Medium | Demo-visible feature |
| **3.31** | Sequence — **Authenticated Socket.IO + Role-Gated Rooms** | WORKFLOW_v2 §A4 | Medium | Closes the authorization hole; a security-minded evaluator will ask |
| **3.32** | Activity — Nightly Backup + Restore Drill | WORKFLOW_v2 §E4 | Medium | Production-readiness evidence |

> **If time runs short**, draw 3.24–3.26 and drop 3.30–3.32. The three essential ones each back a Business Objective that has no other visual representation; the last three back features that are already described adequately in prose.

---

## 4. Table-by-table changes

### 4.1 Table 3.1 — System Architecture Components

| Row | Component | Required changes |
|---|---|---|
| 1 | Frontend Dashboards | Add `axios + socket.io-client`; **remove Supabase JS entirely**; add **zone editor (canvas/SVG)** ⚠ |
| 2 | Mobile App | Rename → "Mobile App (On-Site Security Guards)". Add `socket.io-client`, panic button, **Urdu/RTL via `i18n-js` + `I18nManager`** ⚠. **Remove Bluetooth accessory** ⚠ |
| 3 | Backend API | Rewrite: `FastAPI · Celery · Redis 7 · Socket.IO · PostgreSQL 15 · MinIO`. No Supabase |
| 4 | AI Video Pipeline | ⚠ **Rewrite fully:** "low-light enhancement → three-stage gatekeeper → motion-stack construction → **Tier-1 binary anomaly screener** → sliding-window aggregator → **Tier-2 VideoMAE (4 classes)** on escalation only. Parallel branches: **zone-and-schedule rule engine (Intrusion)**, weapon sub-detector at reduced rate with zone/shift suppression, rate-bounded Re-ID." Tech: `EfficientNet-B0 + VideoMAE + YOLOv8n + OSNet`. **No PTZ** |
| 5 | Person Re-ID | 128-D; forward + backward trail; **rate-bounded to 1 embedding per track per ~2 s** ⚠; appearance-only, no facial features |
| 6 | Task Queue | Celery + Redis broker; Beat for analytics, **shift briefing**, purge, **nightly backup** ⚠ |
| 7 | Primary Database | PostgreSQL 15. **Drop PostGIS** — unused elsewhere in the chain |
| 8 | Cache / Broker | ⚠ **Rewrite:** "Redis 7 with **AOF persistence (mandatory)**. Uses: **detection event Streams with consumer groups**, aggregator window state, Re-ID embedding index, durable outbound notification queue, rate-limit counters, config pub/sub." |
| 9 | Object Storage | MinIO; pre-signed URLs; 90-day lifecycle; blurred copy is public-facing, unblurred original behind audit-logged unmask |
| 10 | Notification Services | Four channels: WhatsApp Business Cloud API + Twilio SMS + SendGrid Email + Firebase FCM |
| 11 | **Security Intelligence Assistant** ⚠ | Rename from "AI Chatbot". Rewrite: "Intent router → pre-written parameterised SQL templates → GRANT-SELECT-only role. **The model never composes SQL.** Cloud LLM with on-device fallback. 30 queries/hr/user." |
| 12 | Deployment | Docker Compose on edge mini-PC, Ubuntu 22.04, CPU-only. **Restart policies provide supervision** ⚠. Remove GPU |
| 13 | *(duplicate AI Chatbot row)* | **Delete** — verify and consolidate into row 11 |
| 14 | Admin Panel (M13) | ⚠ Rename → "Admin Panel + Health + Ops". **Remove `Docker SDK`.** Add `pg_dump` backup/restore, structured logging with correlation IDs, plain-language status page |
| **NEW 15** | **Operating Modes** | "Connected (full feature set) and Partitioned (core operation continues with the internet physically disconnected; outbound messages queue durably and replay idempotently)" |
| **NEW 16** ⚠ | **Zone Rule Engine** | "Deterministic point-in-polygon (Shapely) + schedule evaluation on Bouncer-2 person detections. Raises Intrusion with **zero model involvement**, < 1 ms per detection." |
| **NEW 17** ⚠ | **Development & CI Tooling** | "RTSP simulator (MediaMTX + FFmpeg) for camera-free development, seed data, `make` targets, GitHub Actions CI running tests + lint + typecheck on every push." |

### 4.2 Table 3.2 — Layer Description

| Row | Layer | Required changes |
|---|---|---|
| 1 | Presentation | Add `socket.io-client`; rename mobile audience to "On-Site Guards"; **add Urdu/RTL** ⚠ |
| 2 | API Gateway | FastAPI (REST + Socket.IO). ⚠ **Add: Socket.IO handshake authentication with role-derived room assignment**, and CSRF double-submit tokens |
| 3 | Business Logic | Services: **TriageConsumer (dedicated process)** ⚠, NotificationService, AnalyticsEngine, AssistantService, EvidenceWorker, ActiveLearningExporter, **HealthPoller** ⚠, **BackupService** ⚠. Remove `WatchdogMonitor` |
| 4 | AI / ML | ⚠ **Rewrite:** `MotionStackBuilder` → `Tier1BinaryScreener` (EfficientNet-B0, **binary**) → `SlidingWindowAggregator` → `Tier2Classifier` (VideoMAE, **4 classes**); parallel `ZoneRuleEngine`, `WeaponDetector` + `ZoneShiftSuppressor`, `OSNet` 128-D rate-bounded. **Remove `PTZDecisionEngine`** |
| 5 | Async Task | Evidence extraction with blur, notification fan-out, scheduled analytics, **shift briefing** ⚠, active-learning export, **nightly backup** ⚠ |
| 6 | Data Access | SQLAlchemy ORM, Redis client, MinIO client (boto3), **read-only session for the assistant** ⚠ |
| 7 | Security | JWT **RS256**; bcrypt; TLS 1.3; Redis token blacklist; AES-256 (Fernet) for RTSP URLs; GRANT-SELECT-only role; **template allow-list — no model-composed SQL** ⚠; privacy auto-blur; immutable audit log; **per-IP rate limiting ahead of account lockout** ⚠ |
| 8 | Deployment | Docker Compose; Ubuntu 22.04; 4–8 vCPU + 16 GB RAM + separate backup disk; **CPU-only inference**; optional accelerator |
| **9** | **Reliability** ⚠ | "Docker restart policies and container health checks (**no bespoke supervisor**); health poller with admin SMS-on-down after 60 s; Redis AOF persistence; durable outbound queue; nightly `pg_dump` with a **tested** restore procedure" |
| **10** | **Observability** ⚠ | "Structured JSON logging with correlation IDs propagated from detection through to notification delivery; per-stage gatekeeper drop counters; shadow-mode decision log" |

### 4.3 Table 3.3 — Major Data Entities

Follow **SRS_v2 §7.1** exactly. Changes against plan v1.0:

| Entity | Change |
|---|---|
| **Incident** | ⚠ `crime_class` = Fighting \| Assault \| Robbery \| Shooting \| **Intrusion** — but annotate that the first four come from the model and Intrusion from the rule engine. **Add `source (MODEL\|ZONE_RULE\|PANIC)`** ⚠, `zone_id`, `guard_outcome`, `correlation_id` ⚠. `status` = **8** values. Keep `weapon_signal`, `notification_failed` |
| **Camera** | Add `prefer_substream`, `frame_skip`, `zone_id`, `last_heartbeat`. ⚠ **Remove `is_ptz_capable`** |
| **User** | 5-value role enum + **`language (EN\|UR)`** ⚠ |
| **ZONE** ⚠ | **ADD ENTIRELY** — `zone_id, name, polygon (json), active_schedule (json), default_priority, is_guard_zone, is_active` |
| **IncidentEvent** | Add **`client_action_id`** (idempotency key) ⚠ and `correlation_id` ⚠ |
| **Notification** | Add `WHATSAPP` channel; add **`idempotency_key UK`** ⚠ and `delivered_at` |
| **EvidenceRecord** | `is_blurred`, **`is_partial`** ⚠ (evidence captured from a truncated buffer) |
| **MISSED_DETECTION** ⚠ | **ADD ENTIRELY** — operator-reported misses: `missed_id, user_id, camera_id, event_ts, crime_class, clip_url, exported`. This is how real-world recall gets measured |
| **GATEKEEPER_METRIC** ⚠ | **ADD ENTIRELY** — per-stage drop counters, with a **`shadow_mode`** flag |
| **MODEL_EVALUATION** | ⚠ `dataset` enum = **UCF_CRIME \| CAMPUS_PROXY \| OWN_STAGED \| ABLATION_CONTROL** (4 values, not 2). Add **`alerts_per_camera_hour`** |
| **ASSISTANT_QUERY** ⚠ | Renamed from `ChatbotQuery`. Fields: `resolved_intent`, **`template_id`**, **`bound_params`**, `result_rows`, `engine (CLOUD\|LOCAL\|NONE)`. **There is deliberately no `generated_sql` column** — say so in the table note; the absence is itself the security argument |
| **PANIC_ALERT** | Keep. Fields per ERD |
| **PERSON / PERSON_SIGHTING** | `cosine_score`, `is_new_identity`, 128-D confirmed |
| **AuditLog** | Add action types incl. `UNMASK_REQUESTED`, `UPDATE_AI_CONFIG`, `CREATE_ZONE`, `UPDATE_ZONE` ⚠, `RUN_RESTORE_DRILL` ⚠ |
| ~~AreaRiskScore~~ | ⚠ **DELETE** — FR-M09-03 forbids a composite risk score |
| ~~GuardAppearanceSignature~~ | ⚠ **DELETE** — replaced by zone-and-shift suppression (BDR-007) |
| ~~ServiceHealth~~ | ⚠ **DELETE as a table** — health is a live snapshot served at `/admin/health`, not a persisted entity |

**Also fix:** §3.5 says "10 primary tables". The count is now **17**. Either state 17 or write "all primary tables".

### 4.4 Table 3.4 — Data Flow and Processing

| Row | Change |
|---|---|
| 1 AI Detection | ⚠ "M03 → **Redis Stream `detection`** → **dedicated Triage consumer (consumer group, acknowledged)** → PostgreSQL `incidents`". Add `source`, `weapon_signal` |
| 2 Evidence Capture | "Frame buffer (RAM, ≤ 150 MB/camera) → Celery worker → **MediaPipe face blur** → MinIO → DB update". ⚠ **Remove plate blur** (licence-plate detector removed) |
| 3 Real-Time Push | ⚠ "Triage consumer → Redis → **authenticated Socket.IO server → role-gated rooms** → browser/mobile". Guards receive only their own dispatches |
| 4 Re-ID Trail | "OSNet **128-D**, **1 embedding per track per ~2 s** → Redis index → `person_sightings` → forward + backward trail" |
| 5 Operator Verification | ⚠ Add the **missed-detection reporting** path and note verify/dismiss are at equal click cost |
| 6 Security Command Dispatch | Rename; "→ FCM + WhatsApp + SMS + Email parallel fan-out"; ⚠ add **escalation timer on unacknowledged dispatch** |
| 7 Guard Status Updates | "Mobile → **local write log with `client_action_id`** (if partitioned) → FastAPI on reconnect → **server treats repeated IDs as no-ops**" ⚠ |
| 9 Assistant Query | ⚠ **Rewrite:** "Question → `IntentRouter` → **template ID + validated bound slots** → parameterised execution on GRANT-SELECT-only role → narration. **No SQL is generated at any point.**" |
| 12 Admin Camera CRUD | Add RTSP test-before-save with thumbnail |
| 13 Admin AI Config | "→ `pipeline_config` → **Redis pub/sub `config:pipeline`** → all M03 workers hot-reload < 5 s". *(Pub/sub is correct here.)* |
| **NEW** ⚠ Zone Rule Evaluation | "Bouncer-2 person detection → ground point → **Shapely point-in-polygon** against active `zones.polygon` → schedule check → `ZoneEvent` to the same stream. **< 1 ms, no model.**" |
| **NEW** ⚠ Shadow-Mode FAR | "Pipeline runs with alerting suppressed → decisions (not footage) written to `gatekeeper_metrics` with `shadow_mode = true` → M10 computes **alerts per camera-hour** on ordinary footage" |
| **NEW** ⚠ Three-Set Evaluation | "Active ONNX → UCF-Crime + campus-proxy + own-staged splits → **event-level matching (±5 s, one-to-one, greedy by start time)** → per-class P/R/F1 → plus **background-only ablation control** → `model_evaluations`" |
| **NEW** ⚠ Backup + Restore Drill | "Celery Beat nightly → `pg_dump` + config export → secondary disk → 7 daily / 4 weekly rotation → **restore executed and verified at least once before pilot**" |
| **NEW** Notification Fan-Out | "Celery group (4 parallel sub-tasks) → WhatsApp + SMS + Email + FCM, 3× retry / 10 s back-off, **keyed by `idempotency_key`**" ⚠ |
| **NEW** Partition Queue | "Reachability check → if partitioned: **durable Redis queue (AOF-backed)** → on reconnect drain FIFO → **idempotent replay; a replayed message cannot produce a duplicate alert**" ⚠ |
| **NEW** Active-Learning Export | "Three label sources — operator dismissals, verified incidents, **operator-reported misses** ⚠ — → Beat nightly 02:00 → `/active_learning/{date}/{class}/` + manifest" |
| **NEW** Panic Alert | "Mobile → `/panic` → `panic_alerts` → Triage creates CRITICAL auto-verified incident → all-channel fan-out + all-on-duty guards" |
| ~~PTZ Auto-Track~~ | ⚠ **DELETE** |
| ~~Watchdog Docker SDK polling~~ | ⚠ **REPLACE** with "Docker restart policies + health checks; M13 polls `/admin/health`; SMS to admins after 60 s unhealthy (5-min debounce)" |

---

## 5. New sub-sections to add

| § | Title | Source | Length |
|---|---|---|---|
| **3.3.5** | Two-Tier Cascade — Architecture and Why Tier-1 Is Binary | SCOPE_v2 §8.2 + SRS_v2 Appendix B (BDR-002) | ~2 pages |
| **3.3.6** ⚠ | Deterministic Zone-and-Schedule Rule Engine (Intrusion) | SRS_v2 FR-M03-08 + WORKFLOW_v2 §B4 | ~1 page |
| **3.3.7** | Weapon Detection as a Priority Signal | MODULES_v2 M03 + WORKFLOW_v2 §B3 | ~0.75 page |
| **3.3.8** | Partition Tolerance — Connected and Partitioned Modes | SCOPE_v2 §7 + WORKFLOW_v2 §E2 | ~1.5 pages |
| **3.3.9** ⚠ | Per-Model CPU Budget and Honest Capacity Claim | SRS_v2 §3.2.1 | ~1 page (table) |
| **3.4.5** | Privacy Auto-Blurring & Audit-Logged Unmask (M05) | WORKFLOW_v2 §D1 + §D2 | ~1 page |
| **3.4.6** | Multi-Channel Notification Fan-Out (M06) | WORKFLOW_v2 §E1 | ~0.5 page |
| **3.4.7** | Mobile Offline Write Log + Idempotent Reconciliation (M11) | WORKFLOW_v2 §C4 | ~0.75 page |
| **3.4.8** | Panic Button Workflow (M11 → M06) | WORKFLOW_v2 §C5 | ~0.5 page |
| **3.4.9** ⚠ | Service Health, Restart Policies, Backup and Tested Restore (M13) | FR-M13-07/08 + WORKFLOW_v2 §E3 + §E4 | ~0.75 page |
| **3.4.10** | Active-Learning Export from Three Label Sources (M10) | WORKFLOW_v2 §F3 | ~0.5 page |
| **3.4.11** ⚠ | Evaluation Methodology — Three Test Sets, Event-Level Matching, Scene-Bias Ablation | SRS_v2 Chapter 9 + WORKFLOW_v2 §F4 | ~1.5 pages |
| **3.4.12** ⚠ | Shadow-Mode False-Alarm Measurement | WORKFLOW_v2 §E5 | ~0.5 page |
| **3.4.13** ⚠ | Bilingual Interface — English / Urdu with RTL Layout | TECH_STACK_REVIEW §7.6 | ~0.5 page |
| **3.6** ⚠ | Architectural Decision Records (BDR-001 … BDR-007) | SRS_v2 Appendices A + B | ~1.5 pages |
| **3.7** | Module Boundary Contract (OWNS / FORBIDDEN) | SCOPE_v2 §9.1 | ~1 page (13-row table) |
| **3.8** | Implementation Status Snapshot | SRS_v2 §11 / MODULES_v2 status notes | ~0.5 page |

**Total new prose: ~16 pages.**

> **§3.6 is the highest-value new section in this list.** Seven numbered decision records, each with the alternative that was rejected and why, is the single most direct answer to *"did you actually think about this, or did you just pick whatever was in the tutorial?"* Write it even if you cut something else.

---

## 6. Copy-paste artefacts and naming bugs

| Bug | Location | Fix |
|---|---|---|
| **"community management"** | §3.3.1 Justification | Delete — copy-paste from a different project's SDS template |
| **"10 primary tables"** | §3.5 Data Storage | Now **17** |
| `AnalyticsEngine` / `AdminService` named inconsistently across Tables 3.1 and 3.2 | Tables 3.1, 3.2 | Pick one canonical name; use it everywhere |
| `FIELD_OFFICER` in Access Control | §3.5 | → `FIELD_GUARD` |
| ⚠ **"AI Chatbot"** used as a formal component name | Throughout | → **"Security Intelligence Assistant"**. "Chatbot" undersells a component that does templated analytics, scheduled briefings and report narration |
| ⚠ Any sentence implying Tier-1 outputs a crime class | Throughout §3.3 and Table 3.1 | This is the error most likely to survive a careless find-and-replace. **Read §3.3 line by line, not with Ctrl-H** |

---

## 7. Diagram production

Use **WORKFLOW_v2.md** as the content source for every behavioural diagram — its mermaid blocks are the specification. Two rendering routes:

- **`mmdc` (mermaid-cli)** — batch-render every block to PNG. Fastest, consistent, lowest effort.
- **Draw.io / Visual Paradigm** — better visual polish for a panel-facing document, roughly 3× the time.

**Pick one and do not switch mid-way.** Mixed rendering styles across 42 figures look worse than either style used consistently.

### 7.1 Effort estimate

| Group | Count | Est. |
|---|---|---|
| Architecture (3.1, 3.2) | 2 | 1.5 h |
| Class diagrams (3.3a–3.3l) | 12 | 3.5 h |
| Activity redraws (3.4–3.9) | 6 | 3.5 h |
| Sequence redraws (3.10–3.17) | 8 | 5.5 h |
| State redraws (3.18–3.23) | 6 | 2.5 h |
| New figures (3.24–3.32) | 9 | 5 h |
| **Total** | **43** | **~21–24 h** |

*(Plan v1.0 estimated 16–18 h for 32 figures. The increase is the 9 new figures, the class-diagram split, and the fact that several "light edit" figures became full replacements.)*

### 7.2 Distribution

| Person | Figures | Est. |
|---|---|---|
| **Hashir** | 3.3f–3.3j, 3.4, 3.7, 3.11, 3.14, 3.24, 3.25, 3.26 — pipeline, Tier-1/Tier-2, weapon, zone rules, Re-ID, evaluation | ~8 h |
| **Sarwat** | 3.1, 3.2, 3.3a–3.3d, 3.3l, 3.8, 3.9, 3.10, 3.16, 3.17, 3.18–3.23, 3.31, 3.32 — architecture, entities, auth, admin, state machines, backup | ~9 h |
| **Ali** | 3.3k, 3.5, 3.6, 3.12, 3.13, 3.15, 3.27, 3.28, 3.29, 3.30 — dashboards, evidence, dispatch, assistant, mobile, panic | ~7 h |

### 7.3 Draw these first

If the schedule slips, these five carry the most weight with an evaluator:

1. **3.4** — Activity, AI Crime Detection Pipeline *(the whole project in one figure)*
2. **3.11** — Sequence, End-to-End Alert Creation
3. **3.18** — State, Incident Lifecycle
4. **3.24** — Activity, Zone Rule Evaluation *(the design decision most likely to be challenged)*
5. **3.1** — Conceptual Seven-Layer Stack

---

## 8. Effort budget and sequencing

> ⚠ **Plan v1.0's "40-hour window" was keyed to a deadline that has passed.** The work below is presented as an effort budget with a dependency order, not a clock. Re-anchor it to whatever the current submission date is.

**Total: ~44–52 person-hours.**

| # | Phase | Owner | Est. | Depends on |
|---|---|---|---|---|
| 1 | **Find-and-replace pass** (§2.1) — one row at a time, visually inspecting each | Sarwat | 4–5 h | — |
| 2 | **Line-by-line read of §3.3** for Tier-1 phrasing that survived find-and-replace (§6, last row) | Hashir | 1.5 h | 1 |
| 3 | **Table updates** (§4) — 3.1, 3.2, then 3.3, 3.4 | Sarwat + Hashir | 6–7 h | 1 |
| 4 | **Figure renumbering** (§3) — collisions first, then cascade, then every in-body cross-reference | Sarwat | 4–5 h | — *(can run parallel to 1–3)* |
| 5 | **Diagram production** (§7) | All three in parallel | 21–24 h | 4 |
| 6 | **New sub-sections** (§5) — ~16 pages | All three | 8–10 h | 3 |
| 7 | **Final QA** — TOC, cross-references, page numbers, PDF render | Sarwat as doc owner | 3 h | all |

**Critical path:** 4 → 5. Renumbering must be settled before figures are placed, or every caption gets touched twice. Start it immediately, in parallel with the text pass.

**If the budget is cut**, drop in this order: (a) figures 3.30–3.32, (b) §3.4.8 and §3.4.10, (c) the Draw.io polish route in favour of raw `mmdc` output. **Do not** drop §3.6 (decision records), §3.3.5 (why Tier-1 is binary), or §3.3.9 (CPU budget) — those three are what separate this from a document that merely lists technologies.

---

## 9. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | Diagram work overruns | Pre-commit to `mmdc` or Draw.io. Do not switch |
| R2 | Find-and-replace breaks Word formatting | Replace one row at a time, inspect visually, save incrementally with version suffixes |
| R3 | Tables 3.3 / 3.4 break page layout | "Repeat Header Row" on; allow break across pages |
| R4 | Renumbering silently breaks in-body cross-references | After renumbering, search every `"Figure 3."` occurrence in body text and verify each by hand |
| R5 | Image quality drops on insertion | Export at 2× display size; PNG for line drawings |
| R6 | A change gets missed | One doc owner (Sarwat) does the final consolidation pass |
| R7 | Render environment mismatch | Render once, embed the PNG — never embed live mermaid |
| R8 | File exceeds a portal size cap | Word → Compress Pictures before final export |
| **R9** ⚠ | **A stale Tier-1 description survives** — "Tier-1 classifies the crime type" is a single sentence that undoes the project's main design argument | Phase 2 exists solely for this. Have the person who *did not* run the find-and-replace do the read |
| **R10** ⚠ | **Someone codes from the stale `IMPLEMENTATION_PLAN.md`** (§0.1) | Realign or clearly mark it stale before implementation resumes |
| **R11** ⚠ | **Diagrams drift from WORKFLOW_v2 during redraw** — three people redrawing from prose introduces three interpretations | Redraw from the **mermaid blocks**, not the prose. If a mermaid block seems wrong, fix WORKFLOW_v2 first, then draw |

---

## 10. Delivery checklist

**Terminology**
- [ ] Zero `Police` / `Field Officer` role mentions (except the legitimate "no autonomous police dispatch" out-of-scope clause)
- [ ] Zero `Supabase` / `PostgREST` / `GoTrue` mentions except inside the BDR-001 paragraph
- [ ] Zero `C3D` / `SlowFast` mentions except as the named rejected alternative
- [ ] Zero `GPU` / `AWS EC2 g4dn` mentions except as optional/contextualised
- [ ] ⚠ Zero sentences where **Tier-1 assigns a crime class** — verified by line-by-line read, not search
- [ ] ⚠ Zero `LangChain` / generated-SQL / four-layer-validator mentions
- [ ] ⚠ Zero `PTZ auto-track` mentions in the design (future scope only)
- [ ] ⚠ Zero `AI Chatbot` mentions as a component name
- [ ] ⚠ `Redis Streams` in the detection path; `Redis pub/sub` retained only in the config path
- [ ] `community management` artefact removed

**Content**
- [ ] All 4 tables updated per §4, including the 3 new rows in Table 3.1 and 2 new layers in Table 3.2
- [ ] Table 3.3 reflects all 17 entities, with `ZONE`, `MISSED_DETECTION`, `GATEKEEPER_METRIC` added and `AreaRiskScore`, `GuardAppearanceSignature`, `ServiceHealth` deleted
- [ ] ⚠ `ASSISTANT_QUERY` table note states there is no `generated_sql` column, and why
- [ ] All 17 new sub-sections added per §5
- [ ] ⚠ §3.6 Decision Records present with all seven BDRs

**Figures**
- [ ] All 43 figures replaced, renumbered or verified per §1.1 and §3.1
- [ ] No duplicate figure numbers; no gaps
- [ ] At minimum figures 3.24, 3.25, 3.26 added
- [ ] Every in-body `"Figure 3.x"` cross-reference verified by hand

**Production**
- [ ] TOC regenerated · page numbers correct · PDF render verified · ≤ 25 MB
- [ ] Filename `Nigraan_SDS_v3_M13.docx`

---

## 11. Quick reference — where the canonical answer lives

| Topic | Authoritative doc |
|---|---|
| Project identity, team, vision | `IDEA.md` |
| Operating modes / partition tolerance | `IDEA.md` §9 + `SCOPE_v2.md` §7 |
| Module list + boundary contract | `SCOPE_v2.md` §9 + §9.1 |
| Detection architecture (cascade, binary Tier-1, zone rules) | `SCOPE_v2.md` §8 + `SRS_v2.md` §3.2 |
| **Why Tier-1 is binary** | `SRS_v2.md` Appendix B — BDR-002 |
| **Why Intrusion is a rule** | `SRS_v2.md` Appendix B — BDR-003 |
| CPU budget and capacity claim | `SRS_v2.md` §3.2.1 |
| Process topology + data ownership | `SRS_v2.md` §3.4 |
| Backend stack decision | `SRS_v2.md` Appendix A — BDR-001 |
| Per-module FRs | `SRS_v2.md` Chapter 5 |
| Per-module deep specs (APIs, schemas, classes) | `MODULES_v2.md` |
| Behavioural workflows (sequence / activity / state) | `WORKFLOW_v2.md` |
| Technology choices and rejected alternatives | `TECH_STACK_REVIEW.md` |
| Success criteria | `SCOPE_v2.md` §11 + `SRS_v2.md` Chapter 9 |
| **Event-level matching rule** | `SRS_v2.md` Chapter 9 |
| Risks | `IDEA.md` §15 + `SRS_v2.md` Chapter 10 |
| Datasets | `IDEA.md` §13 + `SCOPE_v2.md` §10 |
| ERD | `SRS_v2.md` §7.1 |
| Training infrastructure (Kaggle) | `TECH_STACK_REVIEW.md` §15 |

---

## 12. Revision History

| Version | Date | Change | Reason |
|---|---|---|---|
| 1.0 | 2026-05-04 | Initial change list against the v2.0 chain | 40-hour SDS update push |
| **1.4** | **2026-09-05** | **Re-run against the document-chain audit.** The find-and-replace table inherits the corrected requirement ids — `FR-M07-16/17`, `FR-M12-12/13/14`, `FR-M13-12` … `FR-M13-15` — and `FR-M06-12a` is gone, merged into `FR-M06-09b`. A **Status** line added recording that this plan has **not yet been applied**: the Word deliverable still reflects the v2.0 chain | Applying a change list built on duplicate requirement ids would carry the duplicates into the SDS, where they are far more expensive to find |
| **1.3** | **2026-08-06** | **Third review pass folded in** — three find-and-replace rows added for assistant locality, session revocation and evidence backup; chain reference advanced to SRS v2.4 / MODULES v2.3 / WORKFLOW v2.4 | Auth, assistant, active-learning and ops review surfaced changes that alter SDS prose |
| **1.2** | **2026-08-06** | **Re-run against BDR-008/009 and the second pipeline review.** Figure 3.18 (incident lifecycle) flagged as the most-changed figure in the document — CRITICAL fast path, two escalation loops, three DISMISSED routes, reopen edge. Figure 3.13 (dispatch) re-specified with LAN-primary delivery, transport ACK and an `UNDELIVERED` branch. Find-and-replace table extended by 7 rows covering dispatch authority, routing tiers, evidence anchoring, retained originals and the 7-value class enum | Role routing and the guard-notification channel both changed after v1.1 was written; anyone drawing from v1.1 would produce a state machine and a dispatch sequence that no longer match the system |
| **1.1** | **2026-08-04** | **Re-run against the realigned v2.1 chain.** Figure inventory revised (11 decisions changed, 1 split, 9 new); find-and-replace table extended by 19 rows; Table 3.3 entity list corrected (3 added, 3 deleted); Table 3.4 gains 6 flows and loses 2; §5 grows from 14 to 17 sub-sections; effort re-estimated at 44–52 h; schedule de-anchored from the passed deadline; §0.1 flags `IMPLEMENTATION_PLAN.md` as stale | Six structural corrections to the source chain (BDR-002 … BDR-007) invalidated roughly a third of plan v1.0 |

---

*End of SDS_UPDATE_PLAN.md v1.4 — 2026-09-05. Master change list for producing `Nigraan_SDS_v3_M13.docx`.*
