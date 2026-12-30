# Nigraan

**On-premises AI video surveillance and guard dispatch for gated communities.**

[![CI](https://github.com/allyyahmad/nigraan/actions/workflows/ci.yml/badge.svg)](https://github.com/allyyahmad/nigraan/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)
![React 19](https://img.shields.io/badge/react-19-61DAFB?logo=react&logoColor=black)
![Expo](https://img.shields.io/badge/expo-android-000020?logo=expo&logoColor=white)
![ONNX Runtime CPU](https://img.shields.io/badge/ONNX_Runtime-CPU_only-005CED?logo=onnx&logoColor=white)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-green)](LICENSE)

[![Nigraan: operator console and guard app](docs/media/nigraan-hero.jpg)](https://github.com/allyyahmad/nigraan/releases/tag/v1.0)

Nigraan turns the CCTV cameras a housing society already has into an active
security system. It watches every camera at once, recognises a fight, robbery,
shooting or trespass within seconds, shows the operator the evidence, and sends
the nearest guard to the scene with a phone app. It runs on **one computer on
the premises, on CPU only, with no cloud**: it keeps working when the internet
is down, and video never leaves the site.

*Nigraan* is Urdu for "one who keeps watch". Final Year Project, BS Data
Science, COMSATS University Islamabad.

- [See it working](#see-it-working)
- [Why it exists](#why-it-exists)
- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [Running a demonstration](#running-a-demonstration)
- [Configuration](#configuration)
- [Operations](#operations)
- [Security and privacy](#security-and-privacy)
- [The AI models](#the-ai-models)
- [Repository](#repository)
- [Documentation](#documentation)

---

## See it working

| Video | Length | |
|---|---|---|
| **Product walkthrough**, with subtitles: one fight alert from camera to resolved case | 4:35 | [MP4](https://github.com/allyyahmad/nigraan/releases/download/v1.0/Nigraan_Walkthrough.mp4) · [subtitles](https://github.com/allyyahmad/nigraan/releases/download/v1.0/Nigraan_Walkthrough.srt) |
| **Live demo**: the running system, from the first alert to the case report | 4:35 | [MP4](https://github.com/allyyahmad/nigraan/releases/download/v1.0/Nigraan_Live_Demo.mp4) |
| **Guard app**: sign-in, assignment, on the way, on scene, resolve, panic | 1:49 | [MP4](https://github.com/allyyahmad/nigraan/releases/download/v1.0/Nigraan_Guard_App.mp4) |
| **Expo film**: the problem, the pipeline and the team (COMSATS Career Expo 2026) | 3:00 | [MP4](https://github.com/allyyahmad/nigraan/releases/download/v1.0/Nigraan_Expo_Film.mp4) |

<table>
<tr>
<td width="74%"><img src="docs/media/walkthrough-storyboard.jpg" alt="Storyboard of the walkthrough: setup, low-light enhancement, person detection, camera wall, pending review, dispatch, guard app, offline queue, resolution, response log, report, assistant, audit log"></td>
<td width="26%"><img src="docs/media/guard-app.gif" alt="Guard app: accepting and resolving an incident"></td>
</tr>
<tr>
<td><sub>The walkthrough in 16 frames, one alert end to end</sub></td>
<td><sub>The guard app (2× speed)</sub></td>
</tr>
</table>

| Operator console | Security command |
|---|---|
| ![Operator console: camera wall and the alert queue](nigraan-frontend/public/project/console.png) | ![Security command: estate map with incidents and guards](nigraan-frontend/public/project/command.png) |

## Why it exists

A society has 20 to 80 cameras and one to three guards at night. Nobody can
watch that many screens, so CCTV is usually reviewed after a crime rather than
during one. Commercial video analytics is priced per camera per year and runs
in the cloud, which needs upload bandwidth the site does not have and stops
detecting when the connection drops. Nigraan puts the computation next to the
cameras, keeps a person in charge of every decision that matters, and uses the
network only to coordinate people.

## What it does

| For | Capability |
|---|---|
| **Operator** | A live camera wall and an alert queue ordered by priority. Each alert opens with stills at once, a blurred preview clip within seconds and the full clip after; verify or dismiss in two clicks; dispatch the nearest guard. Draws the zones and hours in which presence is trespass |
| **Security command** | A map of the estate with cameras, guards and open incidents; dispatch and reassignment; escalations that nobody answered |
| **Guard** (Android app) | Assignments with location and evidence; acknowledge, on scene, resolve; a panic button that raises a CRITICAL alert and sends help; English and Urdu; keeps working offline and replays its actions without duplicates |
| **Society manager** | A day report and a morning shift briefing, incident trends, a heatmap, and a security assistant that answers questions about past incidents in plain language |
| **Administrator** | Accounts and roles with a second factor, cameras, zones, AI thresholds, system health, backups and an append-only audit log |

**Detection.** Five cheap filters (frame skip, low-light correction, motion,
person, movement) discard most frames before any model runs. A small CNN
(Tier-1) screens what is left; a video transformer (Tier-2) names the crime
only when Tier-1 escalates. Trespass is a rule over zones and schedules, not a
model, so it is exact and repeatable. A suspect can be followed from camera to
camera by appearance (clothing and build), never by face.

**Nothing waits unattended.** An unacknowledged alert escalates after 60
seconds; a verified one with no guard is assigned automatically after 90.

## Architecture

```mermaid
flowchart LR
    cams["IP cameras<br/>(RTSP)"]

    subgraph site["On-site server · Docker Compose"]
        pipe["pipeline<br/>filters · Tier-1 · Tier-2<br/>zone rules · Re-ID"]
        gw["rtsp<br/>MediaMTX video gateway"]
        redis[("Redis 7<br/>detection stream · queues")]
        triage["triage<br/>priority · routing"]
        pg[("PostgreSQL 15")]
        api["api<br/>FastAPI · Socket.IO"]
        work["worker + beat<br/>evidence · timers<br/>email · push"]
        minio[("MinIO<br/>evidence")]
        web["web<br/>Caddy · port 8080"]
    end

    cams --> pipe
    cams --> gw
    pipe -- detections --> redis
    redis --> triage --> pg
    api <--> pg
    api <--> redis
    work <--> redis
    work --> minio
    gw --> api
    web --> api
    web --> console["Web console<br/>operator · command<br/>manager · admin"]
    web --> phone["Guard app<br/>Android"]
```

| Service | Role |
|---|---|
| `pipeline` | Reads every camera, runs the filters and models, publishes detections to a Redis stream |
| `triage` | Consumes the stream through a consumer group: one incident per detection, prioritised and routed, even across a crash |
| `api` | REST and Socket.IO for the console and the app; the same role checks on both |
| `worker`, `beat` | Evidence (clips, face blur), notifications (email, push), escalation timers, retention |
| `postgres`, `redis`, `minio` | Records, the event stream and durable queues, evidence storage |
| `rtsp` | MediaMTX: serves each camera to the browser's live wall, and simulates cameras for development |
| `web` | Caddy: the console, API, live socket and evidence on one address, the only port the phones need |
| `mailpit` | Catches every email in development, at <http://localhost:8025> |

**Stack.** Python 3.11, FastAPI, SQLAlchemy and Alembic, Celery, ONNX Runtime
on CPU, OpenCV, YOLOv8n, YuNet, OSNet, VideoMAE · React 19, TypeScript, Vite,
Leaflet · Expo (React Native) · Docker Compose, Caddy, MediaMTX, FFmpeg ·
PyTorch on Kaggle GPUs for training only.

## Quick start

### What you need

| | Minimum (as demonstrated) | Recommended for a site |
|---|---|---|
| CPU | 4 cores (Intel i5-8265U), no GPU | 6 to 8 cores |
| Memory | 8 GB, with 4 GB given to Docker | 16 GB |
| Cameras live | 2 to 4 | 8 or more |
| Software | Docker Desktop (Compose 2.24+), Python 3.10+, Node 20+, pnpm 10 | |

Windows, macOS and Linux all work. On Windows, Docker Desktop needs WSL2; see
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md#toolchain) for giving it enough memory.

The AI models are not in git. Put the team's `nigraan-unpushed-files.zip` in
your Downloads folder (or pass `--models-zip PATH`); setup restores the models
from it and verifies each one's checksum.

### Install

```bash
git clone https://github.com/allyyahmad/nigraan.git
cd nigraan
python scripts/setup.py --demo
```

One command, safe to run again. It checks the tools and says how to install
anything missing; restores and verifies the models; creates the settings files,
asking for the email login and camera addresses (Enter skips any); installs the
JavaScript packages; builds, starts, migrates and seeds the stack; and starts
demo mode. The first run takes a while to build; after that, a few minutes.

| Option | Effect |
|---|---|
| *(none)* | Set up for development instead of demo mode |
| `--check` | Report what is missing; change nothing |
| `--yes` | Ask nothing; leave email and cameras blank |
| `--rebuild` | Rebuild every image, after a dependency change |

`make setup` does the same for anyone who prefers `make`.

### Sign in

Open <http://localhost:8080>. Every seeded account's password is
`nigraan-dev-1234`.

| Account | Role | Second factor |
|---|---|---|
| `operator@nigraan.example` | Operator | |
| `command@nigraan.example` | Security command | Authenticator |
| `guard@nigraan.example` | Field guard (use the app) | |
| `manager@nigraan.example` | Society manager | |
| `admin@nigraan.example` | Administrator | Authenticator |

For the two accounts with a second factor, add the development key
`NIGRAANDEVSEEDTOTPKEY234567ABCDE` to any authenticator app (Google
Authenticator, Microsoft Authenticator, 1Password). These credentials are
published on purpose and are for demonstration only.

**The guard app.** Install the APK on an Android phone on the same Wi-Fi. On its
sign-in screen, *Server* is the address setup printed, for example
`192.168.1.7:8080`.

## Running a demonstration

| Demo | What it shows | Guide |
|---|---|---|
| **Live, with real cameras** | Two phones running IP Webcam as cameras, real detection, the guard app on a phone; a guided run that checks each step worked | [`deploy/README.md`](deploy/README.md#demo-mode-recording-and-presenting) |
| Recorded clips on real models | Measured UCF-Crime clips served as cameras through the real pipeline | [`demo/real/README.md`](demo/real/README.md) |
| Scripted recording | Acted footage with crimes raised at fixed moments, for the presentation video; everything after detection is real | [`demo/README.md`](demo/README.md) |

For the live demo:

```bash
make demo-reset-real   # the demo estate: the cameras in .env.demo, 90 days of history, an empty queue
make demo-check        # pre-flight: services, cameras, the phones' address, guards on duty, email
make demo-run          # the demo's chapters, one at a time, checking each worked
```

The talk track, timings and fallbacks are in
[`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md); the pitch, numbers and panel
questions in [`docs/PRESENTATION_GUIDE.md`](docs/PRESENTATION_GUIDE.md).

## Configuration

Settings live in three files at the root, all ignored by git:

| File | Holds | Written by |
|---|---|---|
| `.env` | Internal passwords (database, MinIO) and any port or model override; every value has a default in `docker-compose.yml` | `setup.py`. On a brand-new machine it generates random internal passwords |
| `.env.demo` | Demo mode only: the real email relay (Gmail), where seeded logins' email goes, the phone cameras' addresses | `setup.py`, from [`.env.demo.example`](.env.demo.example) |
| `.env.lan` | This laptop's Wi-Fi address, which changes per network | `make demo-up`, on every start |

[`.env.example`](.env.example) documents every setting.
[`deploy/README.md`](deploy/README.md) covers public access through a
Cloudflare Tunnel, real email through Gmail or Brevo, and push to the guard app.

> **Never change the internal passwords once data exists.** Postgres keeps the
> password it was created with, and every service would be locked out. They are
> not anyone's sign-in password; those live in the database.

## Operations

| Task | Command |
|---|---|
| Status and health of every service | `make ps` |
| Follow the logs | `make logs` |
| Switch to demo mode / back to development | `make demo-up` / `make dev-up` |
| Stop (data kept) | `make down` |
| Update the phone cameras' addresses | edit `.env.demo`, then `make demo-cameras` |
| Unlock an account / reset a password or authenticator | `make unlock EMAIL=…` / `make reset-password EMAIL=…` / `make reset-totp EMAIL=…` |
| Back up and restore | Automatic every night at 04:00; restoring is [`docs/RESTORE_RUNBOOK.md`](docs/RESTORE_RUNBOOK.md) |

`make help` lists everything. The console's **System** page shows each
service's health, camera streams, the latest backup and the evidence store.

**Resilience built in.** Every service restarts by itself and has a real health
check. Detections survive a crash of the consumer (none lost, none duplicated).
After a power cut, Redis checks its log and repairs a damaged end before
starting, keeping a copy of the original. Messages that need the internet wait
in a durable queue and replay without duplicates when it returns.

### Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Setup stops at the tools step | It names what is missing and how to install it |
| A port is busy | Another program holds 5432, 6379, 8000, 8080 or 9000. Stop it, or set a different port in `.env` |
| A camera shows Offline | The phone's IP Webcam server stopped or its address changed. Restart it; if the address changed, update `.env.demo` and run `make demo-cameras`. `make demo-check` names the camera and what to check |
| The pipeline reports unhealthy | No camera is streaming. It becomes healthy when the first frames arrive |
| Phones cannot reach the server | Laptop and phone on different networks, or the laptop's address changed. `make demo-up` prints the current one |
| An email does not arrive | In development every email goes to Mailpit, <http://localhost:8025>. In demo mode check the Gmail settings in `.env.demo` |
| Sign-in fails with a valid authenticator code | Each code is accepted once; wait for the next one |

## Security and privacy

- **Accounts:** bcrypt passwords; RS256 tokens with 15-minute lifetime and
  rotating refresh tokens in HttpOnly cookies with CSRF protection; an
  authenticator code for administrators and security command; rate limiting
  before lockout, so an attacker cannot lock the control room out.
- **Authorisation:** five roles, checked on every API call and every socket
  event; a guard sees only their own incidents; row-level security in Postgres;
  services connect as least-privilege database roles.
- **Audit:** every sign-in, refusal, state change, evidence unmask and admin
  action goes to an append-only table (UPDATE and DELETE revoked).
- **Privacy:** faces blurred in stored evidence; unblurred originals expire
  after 30 days and need a written reason and a five-minute link; no facial
  recognition anywhere; video never leaves the site.
- **Network:** in demo mode only port 8080 is reachable from the Wi-Fi;
  camera addresses are encrypted at rest.
- **The assistant** never writes SQL: it fills a pre-written, parameterised
  query, so injection has nowhere to go.

The full model, threats and the steps before a real deployment are in
[`docs/SECURITY.md`](docs/SECURITY.md).

## The AI models

| Model | Job | Measured |
|---|---|---|
| Tier-1 v4, EfficientNet-B0 on motion stacks | "Is this worth a closer look?" | 79.6% of held-out events detected; about 9 ms per input on CPU |
| Tier-2 v5, VideoMAE, INT8 | Fight, robbery, shooting or normal | 61 to 63% correct class on held-out UCF-Crime events; 1% of normal windows would alert, none HIGH |
| YOLOv8n, YuNet, OSNet | Person, face (for blurring), appearance (for Re-ID) | Pretrained |

All figures come from a held-out split that neither model trained on, with
pass marks fixed before training. Weak points are reported, not hidden: a
trained weapon detector failed its own test and is not installed, so weapons
can only raise an existing alert's priority. Details, datasets and method:
[`models/README.md`](models/README.md) and
[`docs/PRESENTATION_GUIDE.md`](docs/PRESENTATION_GUIDE.md#6-the-models-how-they-were-made-and-the-honest-results).

## Repository

```text
nigraan/
├── nigraan-backend/     FastAPI API, pipeline, triage, workers, migrations, tests
├── nigraan-frontend/    React console: operator, command, manager, admin
├── nigraan-mobile/      Expo guard app (Android)
├── nigraan-ai/          Research and training; produces the .onnx models, runs nothing in production
├── models/              The deployed models (not in git) and how each was made
├── deploy/              Caddy, tunnel and demo-mode guide
├── demo/                The recorded and scripted demonstrations
├── rtsp/                Camera simulator configuration and fixture clips
├── scripts/             setup.py, demo_run.py and other tools
├── docs/                Specification, plans, security, runbooks, report
├── docker-compose.yml   The whole stack; docker-compose.demo.yml lays demo mode over it
└── Makefile             Shortcuts: make help
```

Each package has its own README for working in it.

## Documentation

| Document | For |
|---|---|
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | Engineers: toolchain, commands, tests, CI, conventions, design rules |
| [`deploy/README.md`](deploy/README.md) | Demo mode, public access, email, push |
| [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) | The demonstration, step by step |
| [`docs/PRESENTATION_GUIDE.md`](docs/PRESENTATION_GUIDE.md) | The pitch, the numbers, the panel's likely questions |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Security model and deployment checklist |
| [`docs/RESTORE_RUNBOOK.md`](docs/RESTORE_RUNBOOK.md) | Restoring from a backup |
| [`docs/SCOPE_v2.md`](docs/SCOPE_v2.md), [`docs/SRS_v2.md`](docs/SRS_v2.md), [`docs/MODULES_v2.md`](docs/MODULES_v2.md), [`docs/WORKFLOW_v2.md`](docs/WORKFLOW_v2.md) | The specification: scope, requirements and decision records, module designs, workflows |
| [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) | How it was built, phase by phase, and where code and specification diverged |
| [v1.0 release](https://github.com/allyyahmad/nigraan/releases/tag/v1.0) | The submitted deliverables (final report as PDF and Word, SRS, SDS, scope, the trial application), the demo videos and the earlier Tier-1 model export |

## Team

Ali Ahmad, Muhammad Hashir, Sarwat Irum Irfani. Supervised by Ms. Nusrat
Shaheen, COMSATS University Islamabad.

## Licence

The code is released under the [MIT Licence](LICENSE).

Third-party models and data keep their own terms. The models are not in this repository, and setup restores them
separately (see [`models/README.md`](models/README.md)). YOLOv8n is © Ultralytics under AGPL-3.0. UCF-Crime, used to
train and evaluate Tier-1 and Tier-2, is licensed for research use only. Anyone deploying Nigraan commercially needs
their own licence for those, or replacement models.
