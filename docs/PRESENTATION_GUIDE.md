# Nigraan: presentation guide

Everything you need to explain the project: what it is, what we used, how each part was made, the numbers to remember,
how to demo it, and answers to the questions a panel will ask. Numbers come from the project's own result files and the
final report (`Nigraan_Final_Report.pdf`, attached to the [v1.0 release](https://github.com/allyyahmad/nigraan/releases/tag/v1.0)).

---

## 1. The 30-second pitch

> Nigraan is an AI surveillance and dispatch system that runs on **one computer inside the premises**, with no cloud.
> It watches the cameras a society already has, notices a fight, robbery or shooting, tells the operator within seconds
> with evidence, sends the nearest guard to the scene, and lets the operator follow a suspect from camera to camera.
> It keeps working when the internet is down, and video never leaves the site.

**Name:** Nigraan is Urdu for "one who keeps watch".
**Team:** Ali Ahmad, Muhammad Hashir, Sarwat Irum Irfani. Supervisor: Ms. Nusrat Shaheen.

---

## 2. The problem (say this first)

1. **Nobody can watch 30 screens.** A society has 20 to 80 cameras and 1 to 3 night guards. Attention fades in minutes, so CCTV is only reviewed after a crime.
2. **Night-time blindness.** Normal cameras and simple motion tools fail in low light, when most crimes happen.
3. **Slow communication.** Even when someone notices, telling a guard is a phone call with no evidence and no record.

**Why existing products do not fit:**
- Commercial AI (BriefCam, Avigilon, Sirix) is priced per camera per year and runs in the cloud.
- 8 cameras at 2 Mbps need about 16 Mbps of upload all day. Local internet cannot supply that.
- When the internet drops, a cloud system stops detecting. Here, "the internet is down" is an ordinary day.
- Safe City systems are city-scale and not available to a private society.
- Sending residents' video abroad is also a privacy problem.

**Our answer: compute at the edge** (next to the cameras), coordination over the local network.

---

## 3. The system in one picture

```
 Cameras (RTSP) -> Detection pipeline -> Redis stream -> Triage -> PostgreSQL
                    (filters + 2 models)   (durable)     (priority)   |
                                                              |        v
                                  Evidence worker <-----------+   Socket.IO
                                  (clips, blur, MinIO)                |
                                                    Operator console / Command console / Guard phone
```

Everything inside the box runs on one on-site server using Docker Compose. Use the conceptual-architecture figure in
Chapter 3 of the report as your main slide.

**The 13 modules (M01 to M13), one line each**

| Module | What it does |
|---|---|
| M01 Authentication | Sign-in, roles, tokens, lockout, audit |
| M02 Video ingestion | Connects to cameras, keeps a rolling buffer, tracks stream health |
| M03 AI pipeline | Filters frames, runs the two models, zone rules, weapon branch |
| M04 Re-identification | Follow a person across cameras (clothing and body shape, not faces) |
| M05 Evidence | Stills and clips, face blur, secure storage, retention |
| M06 Incident lifecycle | Priority, state machine, escalation, dispatch, notifications |
| M07 Operator dashboard | Camera wall, alert queue, verify or dismiss, zone editor |
| M08 Command dashboard | Map, dispatch, reports |
| M09 Analytics | Heatmap, trends, patrol planning |
| M10 Model performance | Per-class metrics, false-alarm rate, active-learning export |
| M11 Guard app | Assignments, status, panic button, Urdu, offline mode |
| M12 Security assistant | Answers questions about past incidents, shift briefings |
| M13 Admin and watchdog | Accounts, cameras, settings, audit log, backups, health |

**Team split (if asked):** Sarwat: backend (M01, M02, M06, M13). Hashir: AI and data (M03, M04, M09, M10). Ali: front end, evidence, mobile, assistant (M05, M07, M08, M11, M12).

---

## 4. How a crime becomes an alert (the core story)

This is the most important part to explain well. Walk through it in order.

### 4.1 Frame filtering (the "gatekeeper"), all on CPU
Raw video is huge, so we throw most of it away cheaply before any AI runs:
1. **Frame skip:** keep 1 frame in N.
2. **Low-light enhancement:** if the frame is dark, apply CLAHE (contrast) and gamma.
3. **Bouncer 1, motion (MOG2 background subtraction):** drop the frame if motion is under 2% or over 60% of the picture (nothing happening, or the camera shaking).
4. **Bouncer 2, person (YOLOv8n):** drop if no person is found.
5. **Bouncer 3, chaos (Farneback optical flow):** drop if the movement is calm and routine.

### 4.2 Tier-1: the cheap screener
- **Model:** EfficientNet-B0 (small CNN), about 9 ms per input on CPU.
- **Input:** a "motion stack", three channels made of the differences between the current frame and the frames 2, 5 and 10 steps earlier. It shows movement, not the background.
- **Job:** answer only "is this worth a closer look?", normal or anomalous. It never names the crime.
- **K-of-N rule:** escalate only when 3 of the last 5 scores pass the threshold (0.23). This stops one noisy frame from raising an alert.

### 4.3 Tier-2: the heavy classifier
- **Model:** VideoMAE (a video transformer), pretrained on Kinetics-400, top 4 blocks fine-tuned.
- **Input:** 16 frames over 4 seconds, cropped around the people.
- **Output:** Fight/Assault, Robbery, Shooting or Normal, with a confidence, or "unsure".
- **Cost:** about 1.5 s per window on CPU (INT8). It runs only when Tier-1 escalates, so it is a small share of all windows.
- It never invents an answer: late, busy or unsure becomes "unclassified" with a reason.

### 4.4 Intrusion is a rule, not a model
Trespass has no visual signature, so it is a rule: if a person's feet (bottom of the box) are inside an operator-drawn
zone during its scheduled hours, raise Intrusion. It fires in 0.36 s, is explainable, and is repeatable in a live demo.

### 4.5 Weapon branch
A weapon signal can raise an existing alert by one level but can never create an alert alone. We tested a trained weapon
detector, and it did not pass its held-out test (see section 6), so the branch is a supporting signal only.

### 4.6 Priority and routing
- Panic button: CRITICAL, auto-verified, dispatched.
- Zone event: the zone's own priority.
- Model event: confidence 0.85 or more is HIGH, 0.65 or more is MEDIUM, below that is LOW (logged, nobody is bothered).
- A weapon raises one level.
- HIGH goes to the operator and command together; MEDIUM to the operator; CRITICAL to both and to the nearest guard.
- **Nothing sits unattended:** pending for 60 s escalates (siren, command told); verified for 90 s is auto-assigned to the nearest free guard.

### 4.7 Evidence, within seconds
1. Three stills in about half a second.
2. An instant blurred preview clip a few seconds later.
3. The full clip after a 20-second post-roll, which replaces the preview.
Faces are blurred in the stored copy. If the face detector is missing, nothing is published. The restricted original
is kept 30 days; only command or an admin can request it, with a written reason, a 5-minute link and an audit entry.
Verified incidents are kept for a year; a legal hold stops deletion.

### 4.8 Follow a person across cameras (Re-ID)
Every couple of seconds the system stores a face-blurred picture and an appearance vector (OSNet, 512 numbers) for each
tracked person. On a high alert the operator sees who was in frame, picks the suspect, and the system searches the last
30 minutes for matches (cosine similarity 0.80 or more), then draws the route on the map and marks gaps over 2 minutes.
**No face recognition.** The operator confirms the match, because people in similar clothes can look alike.

---

## 5. What we used, and why

| Part | Technology | Why this choice |
|---|---|---|
| Backend | Python 3.11, FastAPI | Fast, typed, auto-generates an API contract |
| Database | PostgreSQL 15 | Transactions, row-level security, append-only audit tables |
| Event stream and cache | Redis 7 | Durable streams with acknowledgement, K-of-N windows, rate limits |
| Evidence storage | MinIO | S3-style storage on the premises, signed expiring links |
| Background jobs | Celery and Celery Beat | Evidence, notifications, timers, retention |
| Real-time | Socket.IO | Rooms per role and per guard; same authorisation as REST |
| AI inference | ONNX Runtime on CPU | No GPU needed on site; models are exported once |
| Vision | OpenCV, YOLOv8n, YuNet (faces), OSNet (Re-ID) | Small, fast, available as pretrained weights |
| Training | PyTorch, Hugging Face, Ultralytics on Kaggle GPUs | The only GPU use in the project |
| Web app | React 19, TypeScript, Vite, Leaflet | Operator, command, admin, assistant pages; free OpenStreetMap maps |
| Mobile app | Expo (React Native) | One code base for Android and iOS; Urdu and offline |
| Deployment | Docker Compose, Caddy, MediaMTX and FFmpeg | One command sets a machine up (`python scripts/setup.py`); any RTSP camera works, phones included, and a simulator stands in when there are none |
| Testing | PyTest, Vitest, Playwright, GitHub Actions | Backend, web and browser tests run on every change |

---

## 6. The models: how they were made and the honest results

### Datasets
- **Tier-1:** UBI-Fights, RLVS, ShanghaiTech (normal), UCF-Crime Normal, CCTV-Fights.
- **Tier-2:** UCF-Crime videos for fighting, assault, robbery and shooting, plus Normal windows.
- **Why UCF-Crime is hard:** it has only a video-level label (a 3-minute video labelled "Robbery" may contain 6 seconds of robbery), it is blurry, and it has few shootings.

### What we did about it (this is a strength: say it)
- **Manual annotation:** the team watched every video and recorded the start and end second of each event: 288 events from 254 videos.
- **Scene-grouped splits:** all clips from one video stay on one side, so we never test on a scene we trained on.
- **One held-out split** (fingerprint 7aab705dc443) that neither model ever trained on, with pass marks fixed before training.
- **Found and fixed our own flaw:** the first Tier-1 asked one frame to name a crime, and learned corridors instead of behaviour. We measured it, rebuilt Tier-1 as a binary screener over motion input, and moved class naming to Tier-2.
- **Shortcut tests:** frozen-frame test (one frame repeated 16 times), same-camera ordinary footage, per-source breakdowns.
- **A dataset we rejected:** one supplementary robbery set had 51% unreadable frames and was being recognised instead of the crime. We removed it.

### Results (deployed: Tier-1 v4 and Tier-2 v5)

| Measure | Result |
|---|---|
| Tier-1 v4 on the held-out split (93 events) | Detects 79.6% of all events and 88.8% of those that pass the gatekeeper |
| Tier-1 v4 ordinary footage | 29.3% of ordinary minutes escalate (it is a recall-first screener) |
| Tier-2 v5, 5-fold cross-validation | Accuracy 0.76; crime-only macro-F1 0.68; 13.2% of crimes called Normal |
| Tier-2 v5, held-out UCF events | 61.3% correct class with one window, 63.4% with five |
| Tier-2 v5 on held-out Normal footage | 1% of windows would alert, none HIGH |
| Speed | Tier-1 about 9 ms; Tier-2 INT8 about 1.6 s per window (FP32 2.0 s), identical answers |
| Weapon detector | **Did not pass**: 5.6% recall on a held-out camera against a 20% target, so it is not installed |

### How to talk about the weak points (do not hide them)
- **Shooting is the weakest class** because UCF-Crime has only 50 shooting videos and they are blurry. Say what the fix is: more footage and held-out locations.
- **The weapon detector failed its own test.** Say this as a strength of method: "we set the pass mark before training, it failed, so we did not ship it. The weapon branch only supports other alerts."
- **BO-1 target was F1 0.70; crime-only macro-F1 is 0.68.** Say "close, not met, and here is why".
- **The eight demo clips are a demonstration, not an evaluation.** The held-out split is the evaluation.

---

## 7. Security and privacy (panels like this)

- **Passwords:** bcrypt, cost 12. **Tokens:** RS256 JWT, 15 minutes, rotating refresh tokens in HttpOnly cookies with a CSRF token.
- **Second factor:** authenticator code for admin and command.
- **Roles:** operator, command, guard, admin, manager, enforced on every REST call and every socket. A guard sees only their own incidents.
- **Brute force:** rate limit per IP before lockout, so an attacker cannot lock the control room.
- **Revocation:** deactivating a user closes their sockets and refuses their tokens at once.
- **Camera addresses** encrypted at rest; credentials never logged.
- **Audit:** every login, denial, transition, unmask and admin action is written to an append-only table (UPDATE and DELETE revoked in the database).
- **Assistant:** no model-written SQL. It picks from pre-written parameterised queries, which removes the injection risk.
- **Privacy by design:** faces blurred, restricted originals expire, appearance-only Re-ID, video never leaves the site.

---

## 8. Reliability design ideas to explain

- **Exactly one incident per detection.** The incident id is a UUIDv5 of the stream message id. If a message is redelivered, no duplicate is created.
- **Crash safety.** If the triage process dies, the stream keeps the messages and the next consumer reclaims them (tested: 20 published, killed, all 20 created, none duplicated).
- **Idempotent guard actions.** Every action carries a `client_action_id`. A phone that loses signal queues its actions and replays them later; a repeated id returns the first result, so a step is never applied twice.
- **Internet outage ("partition tolerance").** Detection, consoles, recording, dispatch over the LAN and the guard app all keep working. Outbound messages wait in a durable queue and replay without duplicates.
- **Graceful degradation.** Late evidence falls back to stills; a missing model falls back to a logged stand-in that never raises alerts.

---

## 9. Measured numbers to memorise

| Number | Meaning |
|---|---|
| 13 | modules |
| 5 | user roles |
| 0.36 s | person enters an armed zone to alert |
| 0.2 s | saved zone armed in the running pipeline |
| 0.07 to 0.24 s | detection published to incident created (idle server) |
| 0.014 s | incident to operator screen (median) |
| 2 clicks | verify or dismiss |
| 60 s / 90 s | escalation timers |
| 3 of 5 | K-of-N window |
| 0.65 / 0.85 | alert and HIGH confidence thresholds |
| 29 | database migrations |
| 1,846 | backend tests, all passing (December 2026) |
| 175 | web tests, all passing |
| 4 | cameras the demo laptop sustains live |
| 30 days / 1 year | original and case-folder retention |

---

## 10. The demo (about 12 minutes)

The live demo runs on **real cameras**: two Android phones running IP Webcam, plus a guard's phone with the Nigraan app,
all on one Wi-Fi with the laptop. `make demo-run` walks through seven chapters: it tells you what to show and say, then
checks that each step worked and how long it took. Setup, timings and fallbacks are in `docs/DEMO_SCRIPT.md`, "The live
demo".

**30 minutes before:** laptop on mains power, other apps closed. Run `make demo-up`, start IP Webcam on both phones,
then `make demo-reset-real`. Put the guard's phone on duty. **Wait two minutes**, then `make demo-check`, which must show
every line OK.

1. **Setting up the estate (admin).** Add a person, add a phone as a camera with *Test connection*, draw a zone in front
   of it. "The people who run the estate set it up themselves."
2. **Intrusion, a rule.** Someone walks into the zone; the HIGH alert arrives in seconds. "Person, place and time: a
   rule is more accurate and explainable than AI for trespass."
3. **Response on the guard's phone.** Verify in two clicks, dispatch the nearest guard; on the phone: the assignment,
   Accept, On scene, Resolve with an outcome. Every step is timed.
4. **The AI detecting crimes.** The Recorded footage camera comes on and the real models name the crime live. Show the
   keyframes with blurred faces, and a dismissal with its 10-second Undo. Say plainly: "real fights are not on cue, so
   this camera replays staged footage as a camera stream; the same models decide."
5. **A guard's panic.** Hold the panic button; CRITICAL on both consoles, the nearest other guard sent by the system.
6. **A camera lost.** Stop IP Webcam on a phone: a Camera offline alert. "Losing sight of a place is a security event."
7. **Review.** Analytics, the Day report printed as a PDF, one question to the assistant, the audit log in plain words.

Close with the outage story: "If the internet drops, all of this keeps working on the local network."

If a chapter does not work, `demo-run` offers retry or skip; every chapter stands on its own. Rehearse the whole run
once with the phones, ideally led by someone who did not build it.

---

## 11. Questions the panel is likely to ask, with answers

**Why not use the cloud?**
Cost and bandwidth: 8 cameras at 2 Mbps need about 16 Mbps upload all day. Reliability: a cloud system stops when the internet drops. Privacy: residents' video would leave the premises. So compute is at the edge and only coordination uses the internet.

**Why two models, not one?**
A heavy video model on every frame cannot run on a CPU. The cheap screener decides whether to spend compute; the heavy model runs on a small share of windows and names the crime. Two models agreeing also cuts false alarms.

**Why is Intrusion a rule, not AI?**
Trespass is a predicate over person, place and time, with no appearance signature. A rule is more accurate, cheaper, explainable and repeatable.

**Your accuracy is only about 61%. Is that good enough?**
It is measured honestly on held-out scenes the model never saw, with UCF-Crime's blurry footage and few shootings. The system does not act on one model answer: a human verifies medium alerts, and high alerts need both models and a confidence gate. Next step is site-specific footage to re-tune. The design makes the models replaceable.

**Why did the weapon detector fail, and what do you do about it?**
It worked on photos but not on small, blurred CCTV weapons from a camera it had not seen, and the training CCTV came from only two cameras. We fixed the pass mark before training, it failed, so we did not ship it. Weapons only raise the priority of an existing alert. A later version needs staged footage from several cameras and places.

**How do you avoid false alarms?**
Five filters before any model, the 3-of-5 window, a second model that can say Normal, a confidence gate, one alert per camera per 30 seconds, and a human check on medium alerts. On held-out Normal footage about 1% of windows would alert and none would be HIGH. A per-shift rate on a real site needs a shadow-mode trial.

**What about privacy and facial recognition?**
No facial recognition anywhere. Re-ID uses clothing and body shape. Faces are blurred in stored evidence. Originals expire and every access needs a reason and is audited.

**Is the Re-ID reliable?**
It suggests matches and the operator confirms, because people in similar clothing can be confused. That is stated as a limitation.

**What happens if a guard's phone loses signal?**
Actions are queued locally with unique ids and replayed in order on reconnection. The server treats a repeated id as already done.

**How does it scale?**
Capacity is CPU-bound. The demo laptop (4 cores, 8 GB) runs 4 cameras; a site server of 6 to 8 cores and 16 GB is the target. Per-stage timings show where the cost is, and the pipeline can be split across processes later.

**What is new in your project?**
The combination: a CPU cascade that fits an edge box, scene-grouped held-out evaluation with fixed pass marks, a correction found by measurement (Tier-1 redesign), rules where rules are better, instant evidence, operator-chosen Re-ID, partition-tolerant dispatch, and privacy by construction.

**Did you test it?**
Over 1,800 automated backend tests, all passing (decision-table tests for the business rules, exhaustive state-machine tests, integration tests with a killed consumer, replay tests), 175 web tests, browser journeys with accessibility checks, and model tests for shortcuts, held-out evaluation and parity between training and the live pipeline.

**What are the limitations?**
Training data is public and blurry, weapon recognition is limited at CCTV distance, the demo laptop caps live cameras at four, one site per deployment, phones off the site Wi-Fi need a VPN, and fixed cameras only (no PTZ). All of these are in the report with the plan to address them.

**What would you do next?**
A pilot at a real site with shadow-mode measurement, more shooting and robbery data, a weapon model trained on staged multi-camera footage, a queue and grid for simultaneous incidents, and guard connectivity over mobile data through a VPN.

---

## 12. How to present it (structure for the slides)

1. Title and team (1 slide)
2. Problem and why current products do not fit (1 to 2 slides)
3. The idea: edge AI, human in the loop (1 slide)
4. Architecture picture and the 13 modules (2 slides)
5. How a crime becomes an alert: gatekeeper, Tier-1, Tier-2, rules, priority (2 to 3 slides)
6. Evidence and privacy; Re-ID (1 to 2 slides)
7. Live demo (8 to 10 minutes)
8. Models: data, method, held-out results, honest limits (2 slides)
9. Security, reliability, testing (1 to 2 slides)
10. Limitations and future work (1 slide)
11. Conclusion and questions (1 slide)

**Delivery tips:** open with the problem, not the technology. Say "measured" when you quote a number and name what it was measured on. When asked about a weakness, state it, say why, and say what you would do. Keep the report's figures (architecture, class, sequence, state, data-flow) in a backup section for detailed questions.
