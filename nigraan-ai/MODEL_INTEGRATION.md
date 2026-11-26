# Nigraan: model training, the detection pipeline and its integration

> **What this is.** One record of how Nigraan's detection works end to end: how the models were trained, how
> they were put into the backend, how the pipeline runs from an RTSP camera to the operator's screen, what was
> measured, what was found broken and fixed, what is still wrong today, and what has to happen next.
> **Written:** 2026-11-04, on branch `model-integration`. **Companion documents:** `docs/IMPLEMENTATION_PLAN.md`
> (v3.90: history rows 3.82-3.90, decisions D61-D71), `docs/MODULES_v2.md` §M03, `docs/EVAL_PLAN.md`,
> `models/README.md`.

---

## Contents

1. [Status at a glance](#1-status-at-a-glance)
2. [The models](#2-the-models)
3. [The detection pipeline, stage by stage](#3-the-detection-pipeline-stage-by-stage)
4. [How the models were integrated, step by step](#4-how-the-models-were-integrated-step-by-step)
5. [From a detection to the operator's screen](#5-from-a-detection-to-the-operators-screen)
6. [What was measured](#6-what-was-measured)
7. [What was found broken, and how it was fixed](#7-what-was-found-broken-and-how-it-was-fixed)
8. [Decisions that depart from the SRS](#8-decisions-that-depart-from-the-srs)
9. [Running it: the demo setup](#9-running-it-the-demo-setup)
10. [What is still wrong today](#10-what-is-still-wrong-today)
11. [Next steps, in order](#11-next-steps-in-order)
12. [Where everything is](#12-where-everything-is)

---

## 1. Status at a glance

| Area | State |
|---|---|
| 5-stage cascade (frame skip → low light → MOG2 → person → chaos) | **Working**, on every camera |
| Tier-1 screener (normal vs anomalous) | **Integrated, exactly as trained** (parity test). Flags most normal footage: that is its trained operating point, not an integration fault |
| Tier-2 classifier (Fight/Assault, Robbery, Shooting) | **Integrated, exactly as trained.** On the 8 demo clips: 6/6 crimes detected, 5/6 named right, 90-91 % of named alerts correct |
| Alert rules | **Recalibrated to the model's confidence (D66)**: alert >= 0.65, HIGH >= 0.85, only the model's classifications are shown |
| HIGH alert on the console | **Full-size camera + siren + card (D65)** |
| Low-light enhancement | **On by default** (CLAHE + gamma, below a luminance threshold) |
| Weapon branch | **CPU fallback only** (COCO "knife"); no firearm model yet |
| Cross-source fold, evidence clips | **Working**; evidence degrades to keyframes when extraction is late |
| Re-ID (OSNet) | **Switched on** with a measured threshold (0.80) and face-blurred subject pictures; **identities still chain** (§10) |
| Live capacity on the 4-core dev laptop | **4 cameras**, and even then up to half the escalations go unclassified |
| Tier-2 v5 with a `Normal` class | **Notebook prepared, not trained** (§11) |

The short version: **the models do what they were trained to do, and the pipeline feeds them exactly as training
did.** What made the system look broken was a set of integration and capacity faults (§7) and alert rules that
did not fit the model's confidence scale (§8, D66). What still limits it is (1) Tier-1 flagging most normal
footage, (2) Tier-2 having no way to say "normal", and (3) CPU capacity.

---

## 2. The models

All weights live in `models/` (git-ignored `.onnx`; configs committed). The training notebooks are in
`nigraan-ai/notebooks/`.

### 2.1 Tier-1 v3 — the anomaly screener

| | |
|---|---|
| File | `models/tier1/tier1_v3.onnx` + `models/tier1/preprocessing.json` |
| Notebook | `notebooks/nigraan-tier1-training-v2.ipynb` (the user's `… (5).ipynb`) |
| Architecture | EfficientNet-B0, binary head (one logit → sigmoid) |
| Input | a **motion-only stack**: 3 channels, each `clip(|g_t − g_(t−o)| × 4, 0, 255)` for offsets o = 2, 5, 10 frames of a 10 fps greyscale stream (resampled **by timestamp**), 224×224, divided by 255 and nothing else |
| Threshold | **0.10** (calibrated for recall >= 0.95 on validation) |
| Reported in training (`tier1_backend/results.json`) | val AUC 0.834; at 0.10: recall 0.95, precision 0.35; on UCF: event recall 1.00 but **90 % of normal footage flagged**, ~127 alarm episodes per hour |

How the backend uses it: scored every 0.5 s on frames that passed the cascade; a camera escalates when **K of the
last N scores** pass the threshold (K = 3, N = 5, Redis-backed window, FR-M03-05).

### 2.2 Tier-2 v4-merged — the crime classifier

| | |
|---|---|
| Files | `models/tier2/tier2_videomae_fp32.onnx`, `tier2_videomae_int8.onnx`, `tier2_config.json` |
| Notebook | `notebooks/nigraan-tier2-training-v4-merged.ipynb` (the user's `… (2).ipynb`) |
| Architecture | VideoMAE-base (Kinetics-finetuned), top 4 encoder blocks fine-tuned |
| Classes | **`Fight/Assault`, `Robbery`, `Shooting`** (Fighting and Assault merged, D61). Mapped in the backend to `Fighting`, `Robbery`, `Shooting` |
| Input | 16 frames, stride 2 of an **8 fps** stream (4 s), short side 256, **cropped around the people** (YOLOv8n boxes, margin 0.15, min 0.35 of the short side), 224×224, ImageNet-normalised |
| Training tricks | same-camera "ordinary" footage pushed to equal probabilities; frozen-clip loss (no motion → no opinion) |
| Reported (`tier2_backend/cv_summary.json`, 5-fold grouped CV, 288 events) | accuracy **0.69**, macro-F1 **0.67**; mean confidence 0.64 on events vs 0.51 on ordinary footage |
| `uncertain_below` | 0.431: below it the answer is "unsure" (FR-M03-17) |
| Latency on this CPU | 1.5 s (int8) – 2.0 s (fp32) per window, more under load (D62) |

### 2.3 Supporting models

| Model | File | Used for |
|---|---|---|
| YOLOv8n (COCO), 320 px | `models/yolov8n.onnx` | Bouncer 2 (person), Tier-2's person crop, the weapon fallback (`knife`) |
| OSNet-x0.25 (ImageNet weights), 512-D | `models/osnet_x0_25.onnx` (`make weights`) | Re-ID embeddings (M04) |
| YuNet 2023-mar | `models/face_detection_yunet_2023mar.onnx` | face blur on evidence and Re-ID pictures |

---

## 3. The detection pipeline, stage by stage

One `CameraPipeline` per camera (`nigraan-backend/app/pipeline/runner.py`); the models are loaded once per
process and shared.

```
RTSP ──► StreamReader ──► FrameClock ──► evidence ring buffer (JPEG, 5 fps)
                                     │
                                     ▼
        Gatekeeper cascade (app/pipeline/gatekeeper/cascade.py)
        1 frame skip (every 6th frame in the demo, 3 by default)
        2 low-light enhancement (CLAHE + gamma, only below the luminance threshold)
        3 Bouncer 1: MOG2 motion ratio within [min, max]
        4 Bouncer 2: YOLOv8n person >= 0.25
        5 Bouncer 3: Farneback "chaos" >= threshold
                                     │
                                     ▼
        Learned path (app/pipeline/learned_path.py)
        Tier-1 stack (10 fps by time) ─► score every 0.5 s ─► K-of-N window (Redis)
        Tier-2 clip (8 fps by time, person boxes)      escalate ─► Tier-2 (one at a time per process)
                                     │                                   │
                                     │                 publish_model_event (claim, fold, weapon)
        Weapon branch (1 in 3 Bouncer-2 passes, 3-sample persistence, guard-zone suppression)
        Re-ID: IoU tracker every frame ─► embed + store + blurred picture, beside the loop
        Zone rules (Intrusion) — all zones are switched off in the demo
                                     │
                                     ▼
        Redis stream `detection` ──► triage consumer (M06) ──► incident + priority + evidence request
                                     │
                                     ▼
        Socket.IO ──► operator console (queue, camera wall, HIGH pop-up, siren) and command console
```

Two rules make the learned path match training: **every frame** (including skipped ones) feeds Tier-1's stack and
Tier-2's clip, and both resample **by timestamp**, not by frame count, exactly as the reference scripts do. A gap
of more than 1 s, or time running backwards, restarts the clip (a clip spanning a stall is two scenes).

---

## 4. How the models were integrated, step by step

1. **Placeholders first (task 5.5).** The learned path was written against two interfaces
   (`BinaryScreener`, `Tier2Classifier`) with stand-ins (`heuristic`, `scripted`) so the cascade, the K-of-N window
   and the publisher could run before any weights existed. `LEARNED_PATH_PUBLISH=auto` keeps the stand-ins from
   ever raising an alert.
2. **The trained bundles arrived** in `nigraan-ai/tier1_backend/` and `tier2_backend/` with their reference
   inference scripts (`tier1_infer.py`, `tier2_infer.py`). They were copied to `models/` and the recipe is **read
   from each model's own config** (`app/pipeline/model_manifest.py`): stack offsets and gain, fps, crop margins,
   class list, `uncertain_below`. Nothing about a model is hard-coded twice.
3. **Implementations** — `tier1/binary_screener.py` + `tier1/stack.py` (`ResampledStackBuilder`),
   `tier2/videomae.py` + `tier2/clip_buffer.py` (`ResampledClipBuffer`, PIL resize because training used PIL).
4. **Parity proof** — `tests/test_model_parity.py` runs the reference scripts and the pipeline on the same frames
   and compares the tensors element for element. A model fed differently from training "loads, runs and is wrong
   on every frame"; this test is what rules that out.
5. **Factory with honest fallback** (`app/pipeline/factory.py`): if a model file is missing or will not load, the
   stand-in is used **and logged**. (This is what hid the missing Visual C++ runtime, §7.)
6. **Budget and fallback** — `Tier2Budget`: one inference at a time per process, a time budget
   (`TIER2_TIMEOUT_SECONDS`, 20 s in the demo), and `UNCLASSIFIED` with a reason (`clip-not-full`, `timeout`,
   `busy`, `uncertain`, `error`, `no-model`, now also `normal`) instead of an invented class (FR-M03-17).
7. **Publishing** — `model_publisher.publish_model_event`: one alert per camera per 30 s claim (FR-M03-18), the
   cross-source fold with zone events, and any held weapon signal attached.
8. **Measured offline** with the replay tool (`python -m app.pipeline.replay`), which runs the same classes on a
   video file and writes one JSON line per escalation (§6).
9. **Run live** on the RTSP demo (§9), and fixed what the live runs exposed (§7).

---

## 5. From a detection to the operator's screen

1. **Triage** (`app/incidents/triage_consumer.py`) reads the `detection` stream through a consumer group, creates
   the incident within a second, and assigns priority (`app/incidents/priority.py`).
2. **Priority (D66)**: a named class at >= 0.85 is **HIGH**, >= 0.65 **MEDIUM**, below that **LOW**; every
   `UNCLASSIFIED` (unsure, timed out, busy, short clip, Normal) is **LOW**. A weapon raises it one level. LOW is
   written (analytics, active-learning export) but **reaches nobody**.
3. **Routing (FR-M06-02a)**: HIGH → operator and security command; MEDIUM → operator; CRITICAL → both, auto-verified
   and dispatched.
4. **Evidence (M05)**: 20 s before and after, face-blurred clip plus 3 keyframes in MinIO, signed URLs. When
   extraction is late it keeps keyframes only (FR-M05-07). LOW gets none (FR-M05-01).
5. **The console** (`nigraan-frontend/src/domains/operator/`):
   - camera wall with live frames over the socket; each tile says **what is happening now** ("Fighting · High",
     or **Normal**) and shows **Verifying** while Tier-2 runs (FR-M07-12, `camera:verifying` event);
   - a **HIGH alert opens its camera full size, sounds the siren** for up to 10 s and shows a card with class,
     camera, area, time and confidence (D65);
   - the decision panel shows the evidence and, on HIGH and CRITICAL, **who was in frame** (face-blurred pictures)
     to choose a subject and follow them across cameras (FR-M04-04a).

---

## 6. What was measured

### 6.1 Ground truth for the eight demo clips

Read off the videos by eye (frame strips, close-ups where ambiguous). It is in
`evaluation/integration/ground_truth.py`.

| Clip | What happens | Truth used |
|---|---|---|
| test1 | normal street, then a motorcycle robbery with a knife | Robbery 9-31 s |
| test2 | quiet road; a bag-snatch from a motorcycle | Robbery 34-48 s |
| test3 | night market, normal, then a large street fight | Fighting 68-115 s |
| test4 | traffic only | normal |
| test5 | pedestrians at dusk | normal |
| test6 | warning card, then an attack at a bus stop | Shooting 18-50 s |
| test7 | a group, then everyone scatters and runs | Shooting 32-38 s (probable) |
| test8 | warning card, then an assault filmed by two real cameras | Fighting 6-36 s |

**This is not an evaluation set**: 8 clips, one annotator. EVAL_PLAN's three test sets are still owed (§11).

### 6.2 The models alone (reference scripts, every 4 s window)

- **Tier-2**: right class on **69 of 78 crime windows (88 %)** — Robbery 11/11 (test1), Fighting 20/24 (test3) and
  14/14 (test8), Shooting 16/17 (test6) and 4/4 (test7); weak on test2's snatch (4/8).
- **Tier-1**: flags **100 % of crime windows and 82 % of normal windows** at 0.10 — matching its own training report
  (90 % of normal UCF footage). Raising the threshold does not separate them: at 0.8 it still flags 28 % of normal
  and misses 14 % of crime.

### 6.3 The whole pipeline (replay, fp32 vs int8)

Results in `evaluation/integration/results/`, scored with `score_replay.py`:

| | fp32 | int8 (used live) |
|---|---|---|
| Crimes detected | 6/6 | 6/6 |
| Crimes whose most common label is right | 5/6 | 5/6 |
| Correct class among named alerts | 31/34 (91 %) | 35/39 (90 %) |
| Escalations on normal footage | 34 | 38 |

**Integration did not cost accuracy, and int8 is as good as fp32 here.** The consistent miss is test2's
bag-snatch, called Fighting.

### 6.4 Confidence, and the alert rules (D66)

From `alert_policy.py` on the replay: **right answers have median confidence 0.88** (25th percentile 0.81);
**wrong answers and answers on normal footage have median 0.55-0.57**.

| Rules | Named right | Real crimes at HIGH | Alerts on normal footage |
|---|---|---|---|
| SRS FR-M06-02 (HIGH >= 0.90, everything shown) | 5/6 | 4/6 | 28 (3.1 per minute) |
| **D66** (alert >= 0.65, HIGH >= 0.85, unclassified silent) | 5/6 | 4/6 | **5-6 (0.6-0.7 per minute)** |

Tuned and checked on the same clips: an operating point to confirm on proper test sets.

### 6.5 Re-ID threshold

`calibrate_reid.py`, 1,021 embeddings from the 8 clips through the backend's own detector, tracker and embedder:
different people median 0.574 (99th percentile 0.778), same person median 0.799. Strangers matched **2.6 % at
0.75**, **0.44 % at 0.80**; same person 70 % and 50 %. Hence `REID_SIMILARITY_THRESHOLD = 0.80`. On test8's two
real camera angles the same man in a white T-shirt matched at 0.84; blurred crops also produced false links at
0.80-0.82.

### 6.6 Live (RTSP, 4 cameras, the dev laptop)

Latest run on D66: **every alert shown was a correct Fighting, 5 of them HIGH (0.86-0.94)**; the camera playing
normal traffic and pedestrians showed **nothing**. But **30 of 53 escalations went unclassified** (timeouts and
clips broken by stalls), so the test1 robbery and the shootings did not reach the screen live — the replay, which
has no CPU contention, names them.

---

## 7. What was found broken, and how it was fixed

In the order they were found. Each fix has a test that fails without it unless noted.

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | Merge with the new frontend: migrations clashed | both branches numbered 020-022 | phase-5 migrations renumbered **024-026** after `main`'s 023 |
| 2 | AI settings page broke | it still used `weapon_detector_fps`, replaced by `weapon_detector_stride` (D64) | page, OpenAPI snapshot and types updated |
| 3 | The console showed fights as quiet, healthy cameras | tiles were marked only for HIGH/CRITICAL; the caption said "Healthy" | tiles say what is happening now; MEDIUM outlined; **Verifying** wired (FR-M07-12) |
| 4 | **No detection at all after a restart** | `onnxruntime` could not load (`MSVCP140_1.dll` absent, Visual C++ runtime not installed) → factories fell back to the stand-ins, which publish nothing | signed DLLs copied into the venv (demo); **install the VC++ Redistributable** for real (§11) |
| 5 | Tier-2 clip almost never filled (`clip-not-full`) | frame times computed per frame from two clocks; Windows' 15.6 ms `monotonic()` tick put frames **out of order by 1-9 ms**, which reset full clips | `app/pipeline/frame_clock.py`: one clock offset per camera |
| 6 | Camera loops stalled 1-26 s per frame | Re-ID: embedding on the event loop; every search re-read and decoded every stored vector; a full-keyspace `SCAN` per sighting; OSNet using every core | embedding in a thread, vector cache, `reid:cameras` set, `REID_INTRA_OP_THREADS=1`, **recording beside the frame loop** |
| 7 | Re-ID dropped every sighting after the first | vectors stored as raw bytes, read through `decode_responses=True` clients → `UnicodeDecodeError` | base64 vectors; tests now use a decoding client |
| 8 | Tier-2 starved other cameras | 4 intra-op threads on a 4-core CPU | 3 in the demo (`TIER2_INTRA_OP_THREADS`) |
| 9 | No suspect pictures, so the subject choice was blind | `person_sightings.snapshot_url` never filled | `app/pipeline/reid/crops.py`: face-blurred crop per sighting, signed by the candidates route |
| 10 | HIGH alerts unnoticed | a thin strip of text | full-size camera + siren + card (D65) |
| 11 | No incidents created at all after Redis was flushed | triage retried `NOGROUP` forever | consumer group recreated on `NOGROUP` |
| 12 | Few HIGHs, many false alerts, normal traffic as "Robbery" | FR-M06-02's 0.90 / 0.60 do not fit the model; every UNCLASSIFIED shown at MEDIUM; low answers took the camera's 30 s claim | **D66** (§8); per-camera Tier-2 cooldown (8 s) |
| 13 | "Intrusion" appearing | zone rules (a rule, BDR-003, not the model) | all zones switched off in the demo |

Also: the seed script crashed after seeding (a 4-column table unpacked as 5), the dashboard's sign-in address
mismatch, and Docker/MinIO/Redis recovery after crashes (demo environment only).

---

## 8. Decisions that depart from the SRS

All recorded in `docs/IMPLEMENTATION_PLAN.md`; **the SRS has to be amended for each, or the change reverted.**

| | Decision | SRS |
|---|---|---|
| **D61** | Tier-2 has 3 classes (Fight/Assault merged) | 4 classes |
| **D62** | Tier-2 takes 1.5-3 s per window on CPU | 1.5 s budget |
| **D63** | Tier-1's input is a motion-only stack | a composite with the raw frame |
| **D65** | HIGH sounds the siren and puts the camera full size | siren for CRITICAL; HIGH a chime and banner |
| **D66** | Priority on the model's scale (0.85 / 0.65); only named classes shown; low answers take no claim; 8 s Tier-2 cooldown per camera | HIGH >= 0.90, MEDIUM >= 0.60; UNCLASSIFIED at MEDIUM |

Settings to restore the SRS: `PRIORITY_HIGH_CONFIDENCE=0.90`, `PRIORITY_MEDIUM_CONFIDENCE=0.60`,
`TIER2_CAMERA_COOLDOWN_SECONDS=0` (the UNCLASSIFIED rule is in `priority.py`).

---

## 9. Running it: the demo setup

The demo runs the backend **natively** against Docker infrastructure (the full container stack is too heavy for
the dev laptop). Everything demo-specific is in **`D:\nigraan-demo\`**, outside the repository and outside `%TEMP%`
(a disk cleanup once deleted the camera encryption key):

| File | What |
|---|---|
| `start.ps1` / `stop.ps1 [-Docker]` | start Docker services + API, triage, worker, beat, pipeline, dashboard, guard app; stop them |
| `demo.override.yml` | MinIO from `bitnamilegacy/minio:2025.4.22` (Docker Hub dropped `minio/minio`); RTSP config + port 9997 |
| `mediamtx.yml` | `rtsp/mediamtx.yml` plus a `cam-08` path |
| `keys/` | JWT and camera keys (`python -m app.auth.keys ensure`, `python -m app.core.crypto ensure`) |
| `tools/` | working copies of the scripts in `nigraan-ai/evaluation/integration/` |

**Camera feeds** — `rtsp/fixtures/cam-0X.mp4` (git-ignored), built by
`evaluation/integration/make_fixtures.sh` as chains of the test clips:

| Camera | Plays |
|---|---|
| Main gate entry (cam-01) | test1 robbery → test5 pedestrians → test4 traffic |
| Main gate exit (cam-02) | test8 second camera angle → test2 |
| North wall west (cam-03) | test3 → test6 |
| Rear service lane (cam-08) | test8 first camera angle → test7 |

Demo-only settings in `start.ps1`: int8 Tier-2, `TIER2_TIMEOUT_SECONDS=20`, `TIER2_INTRA_OP_THREADS=3`,
`frame_skip=6` per camera, `DEBUG` only for the API. **Database:** seeded with `python -m app.seed --reset` (as the
owner role), sample incidents removed, zones off, 4 cameras active.

Links: operator dashboard http://localhost:5173 (`operator@nigraan.example` / `nigraan-dev-1234`), guard app
http://localhost:8081, API docs http://localhost:8000/docs. Click once on the dashboard after loading, or the
browser keeps the siren muted.

### 9.1 Running the demo in Docker (since 3.91)

The full container stack now fits the dev laptop, so `docker compose up -d` is enough; nothing lives outside
the repository except the clips and models, which git ignores.

| Setting | Where | Value |
|---|---|---|
| Tier-2 model, budget, threads | compose defaults | int8, 15 s, 3 threads (D62) |
| Frames processed per camera | `PIPELINE_MAX_FPS` | 15 a second |
| Frame skip | AI settings or the camera page, per camera | **6** on this laptop (the SRS default is 3) |
| Person detector | `models/yolov8n.onnx` | the 320 px export (`yolov8n_640.onnx` kept) |
| Re-ID | compose defaults | on, if `models/osnet_*_msmt17.onnx` exist |
| Weapon detector | `WEAPON_COCO_FALLBACK` | off until a trained model exists (task 5.9b) |
| Cameras | the camera page | **4 to 5 streaming** on this laptop; 7 work, with more unclassified alerts |

Camera feeds: build them with `evaluation/integration/make_fixtures.sh` into `rtsp/fixtures/cam-0X.mp4` with a
keyframe every second and no B-frames (`-g 30 -bf 0`), so the simulator passes them through instead of encoding
them again. `cam-08` stays without a feed on purpose: the seeded "Rear service lane" shows a camera going offline.

On the day: mains power (on battery the CPU is throttled and Tier-2 takes twice as long), the Balanced or Best
performance plan, and VS Code, the Docker Desktop window and spare browser tabs closed; together they took about
1.5 of the laptop's cores. `docker compose logs pipeline | grep "stage budget"` shows, every minute, where the
CPU goes.

---

## 10. What is still wrong today

1. **Tier-1 flags most normal footage** (82-90 %). This is its training, and every downstream rule is compensating
   for it. It costs CPU (Tier-2 runs on normal footage) and it is the root of the false alarms.
2. **Tier-2 cannot say "normal".** It must pick one of three crimes; D66 hides its low answers, but a confident
   wrong answer on normal footage (5-6 on the 8 clips) still alerts.
3. **CPU capacity.** On the 4-core laptop, 4 cameras at most, and live up to half the escalations still go
   unclassified, so real crimes (test1's robbery, the shootings) can be missed live while the replay names them.
   SC-2 asks for 8+ cameras.
4. **test2's bag-snatch is called Fighting**, by both fp32 and int8.
5. **Re-ID identities chain.** A sighting joins the identity of its best match; among a thousand stored
   sightings some stranger clears 0.80 (0.44 % per pair), so one "person" reached 984 sightings across three
   cameras. Trails search by the chosen subject's own vector and are usable, but blurred, far-away crops match
   widely and appear in them.
6. **Evidence degrades under load**: a third of HIGH/MEDIUM records had keyframes only; some had nothing an
   operator may see (blur failed, the original is restricted).
7. **No firearm model** (task 5.9b): the weapon branch is COCO "knife" only.
8. **Thresholds D66 were tuned on the clips they were checked on.** No proper evaluation (EVAL_PLAN, SC-1, SC-9)
   exists yet.
9. **Environment**: the Visual C++ runtime is missing (worked around in the venv), the MinIO image needs a
   permanent source for `make demo`, and C: runs low (pagefile, Docker disk).
10. **SRS out of date** for D61-D66.

---

## 11. Next steps, in order

### 11.1 Retrain Tier-2 with a `Normal` class (v5) — prepared

`notebooks/nigraan-tier2-training-v5-normal.ipynb` (generated from v4-merged by
`evaluation/integration/make_v5_notebook.py`). Changes from v4-merged:

- `Normal` as a 4th class; same-camera ordinary windows (4 per video) labelled `Normal` instead of "equal
  probabilities";
- hard negatives from `Training-Normal-Videos-Part-1` and `-Part-2` (Cell 8c: 200 videos, the 2 of 3 sampled windows
  with the most people);
- **`Testing_Normal_Videos` never trained on**: Cell 14b measures false alarms on it with the final model.
  `Normal_Videos_for_Event_Recognition` is not used, since that split can repeat testing videos;
- a Normal window sampled once per epoch and evaluated once; class weights counted in training windows, so Normal
  carries the same total weight as each crime;
- Cell 13 reports crime-only accuracy and macro-F1 (comparable with v4-merged's 0.694 and 0.668), crimes lost to
  Normal, and how many Normal windows would still alert at 0.65 and 0.85;
- the export is a code cell and the video demo is off by default, so Run All reaches the bundle.

These cells were executed against a mock of the dataset's folders with stubbed models; the real training has not run.

Steps:

1. Kaggle → New notebook → upload `nigraan-tier2-training-v5-normal.ipynb`.
2. Add the same inputs as v4 (UCF-Crime full dataset + `ucf_crime_manual_annotations` CSV); **GPU T4/P100, internet
   on**.
3. Run all (estimated 5-6 h; resumable). Adopt on Cell 13's crime-only scores against v4-merged and on Cell 14b's
   held-out figures: crimes lost to Normal, and held-out Normal windows that would alert.
4. Download `tier2_backend_full.zip` from Cell 20; replace `models/tier2/` with its files (**keep the old folder**).
5. The backend already accepts a `Normal` output (`model_manifest.NORMAL_LABEL`): it is logged as "normal" and
   never shown.
6. Re-run the replay and `score_replay.py` / `alert_policy.py` on both models; adopt v5 only if it is better, then
   re-check D66's thresholds on its scale.

### 11.2 Retrain Tier-1 with hard negatives — to prepare

Add normal traffic, crowds and markets as negatives (UCF Normal videos and same-camera ordinary footage), and
choose the operating point for **alarms per hour**, not only recall (training's own report: 127 alarm episodes per
hour at 0.10). This is the change that would reduce the load on everything after it.

### 11.3 Evaluate properly

EVAL_PLAN's protocol on its three test sets (SC-1 event-level F1 >= 0.70 per class; SC-9 <= 2 unverified alerts
per camera per 8-hour shift in shadow mode). Confirm or replace D66's thresholds there, not on the demo clips.

### 11.4 Capacity

Measure SC-2 on the target edge box. Options: a stronger CPU or a GPU; Tier-2 on fewer windows only where it
matters; Re-ID switched off while capacity is short.

### 11.5 Re-ID

A minimum crop size for embedding (far-away, blurred crops are the false links); identity linking that requires
agreement with more than one sighting (to stop chaining); FR-M04-08's pilot-site cross-camera pairs to set the
threshold for real; a lifecycle rule for `reid/` pictures (FR-M04-09).

### 11.6 Weapons, low light, documents

5.9b (firearm fine-tune, GPU), 5.12b (DarkFace fine-tune) and SC-4's low-light measurement; amend the SRS for
D61-D66; install the Visual C++ Redistributable; give `make demo` a working MinIO image.

---

## 12. Where everything is

| What | Where |
|---|---|
| Training notebooks | `nigraan-ai/notebooks/nigraan-tier1-training-v2.ipynb`, `nigraan-tier2-training-v4-merged.ipynb`, `nigraan-tier2-training-v5-normal.ipynb` |
| Reference inference scripts and bundles | `nigraan-ai/tier1_backend/`, `nigraan-ai/tier2_backend/` |
| Deployed models | `models/` (see `models/README.md`) |
| Evaluation tools and results | `nigraan-ai/evaluation/integration/` (`ground_truth.py`, `score_replay.py`, `alert_policy.py`, `calibrate_reid.py`, `make_fixtures.sh`, `make_v5_notebook.py`, `results/`) |
| Pipeline | `nigraan-backend/app/pipeline/` (`runner.py`, `learned_path.py`, `gatekeeper/`, `tier1/`, `tier2/`, `reid/`, `weapon/`, `frame_clock.py`, `verifying.py`, `replay.py`) |
| Alert rules | `nigraan-backend/app/incidents/priority.py`, `app/core/config.py` (`PRIORITY_*`, `TIER2_*`, `REID_*`) |
| Triage | `nigraan-backend/app/incidents/triage_consumer.py`, `fold.py` |
| Console | `nigraan-frontend/src/domains/operator/` (`CameraWall.tsx`, `ArrivalAlerts.tsx`, `useArrivals.ts`, `DecisionPanel.tsx`), `src/domains/incidents/TrailTab.tsx` |
| Plan, decisions, history | `docs/IMPLEMENTATION_PLAN.md` (rows 3.82-3.89, D61-D66) |
| Demo environment | `D:\nigraan-demo\` (not in git) |
