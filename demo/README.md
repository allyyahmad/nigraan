# Scripted demo (for recording the presentation video)

> **DEMO ONLY.** This folder records the project demo with staged footage. With `DEMO_MODE=true` the
> crime models (Tier-1, Tier-2, weapon) and live Re-ID are **not run**: the two crimes are raised at fixed
> moments of our acted videos, and the suspect's sightings are fixed too. Everything after the
> detection is the real system: incident, alert, evidence, verify, dispatch to the nearest guard, guard
> app, Re-ID trail and map, lookout to all guards, command map, admin.
>
> Every scripted alert is written to the audit log as `DEMO_SCRIPTED_DETECTION`, and Reset deletes them,
> so they never mix with real results. Say so if anyone asks: the demo shows the flow; the model
> results are in the report.

## What the recording shows (about 4 minutes)

Four Bahria Town cameras on the operator wall. After `demo.ps1 go`:

| Time | What happens |
|---|---|
| ~0:30 | **FIGHT** on *Phase 4 – Street 1*: the tile turns red with FIGHTING, an alert with sound, evidence = the whole fight video with a red box |
| ~0:50 – 1:35 | The man in the black jacket walks *Phase 5 → Phase 6 → Phase 7 → Phase 5* (yellow "Person of interest" box): the suspect trail fills in on a map |
| ~3:40 | **ROBBERY** on *Phase 7 – Commercial Market* |

The timeline, cameras, clips and moments are all in `scripted/demo_config.json`.

## What you need (once)

1. **Windows, Docker Desktop, Node + pnpm**, and the backend's Python environment
   `nigraan-backend\.venv` with its packages (`python -m venv .venv`, then
   `.venv\Scripts\pip install -r requirements.lock` and `pip install --no-deps -e .`).
   Frontend packages: `pnpm install` in `nigraan-frontend`; guard app: `pnpm install` in `nigraan-mobile`.
2. **The models** in `models\` (not in git; copy the folder from Sarwat, or `make weights`):
   `yolov8n.onnx`, `face_detection_yunet_2023mar.onnx`, and `osnet_x0_25_msmt17.onnx`
   (or `osnet_x0_25.onnx`).
3. **The videos** in `nigraan-ai\testing-vedios\` (not in git; copy the folder from Sarwat):
   `Acted_vedios_1(fighting).mp4`, `Acted_vedios_2.mp4`, `Acted_vedios_3(robbery).mp4`,
   `Acted_vedios_4.mp4` … `Acted_vedios_7.mp4`, and `normal.mp4`, `normal 2.mp4` … `normal 7.mp4`.
4. Stop any other Nigraan stack you run (it would hold the same ports: 5432, 6379, 9000, 8554, 8000, 5173, 8081).

## Set up (once), from the repository root in PowerShell

```powershell
powershell -ExecutionPolicy Bypass -File demo\scripted\setup_demo.ps1
powershell -ExecutionPolicy Bypass -File demo\scripted\build_demo.ps1
```

- `setup_demo.ps1` starts Postgres/Redis/MinIO in Docker, makes the keys, migrates and seeds the
  database, and turns it into the Bahria Town estate (4 cameras, guards Imran Shah, Ali Raza,
  Usman Tariq, Hamza Khan).
- `build_demo.ps1` (20–30 minutes) makes the camera-shaped clips, the red crime boxes, the suspect's
  tracking and crops (faces blurred), the evidence videos and the 5-minute four-camera reel, in
  `demo\scripted\work\` (not in git). Then open `demo\scripted\work\out\check_track.jpg`: the yellow box
  must be on the man in the black jacket and white shirt.

## Record

1. **Start everything:** `powershell -ExecutionPolicy Bypass -File demo\scripted\start_demo.ps1`,
   then **wait about 2 minutes**.
2. **Open three browsers** (one per person, so the sign-ins do not replace each other).
   Password for every account: `nigraan-dev-1234`.

   | Browser | Address | Sign in as |
   |---|---|---|
   | Chrome | http://localhost:5173 | `operator@nigraan.example` (operator dashboard) |
   | Edge | http://localhost:8081 | `guard@nigraan.example` (Imran Shah, gets the fight), then **Go on duty** |
   | Opera / Chrome private window | http://localhost:8081 | `guard.phase5@nigraan.example` (Ali Raza, gets the lookout), then **Go on duty** |

3. When ready: `powershell -ExecutionPolicy Bypass -File demo\scripted\demo.ps1 go`
   (clears the queue and plays the video from the start). On the operator page press **F5**, **click
   once** (browsers only play the alert sound after a click), and start recording.
4. **Fight (~0:30):** click *Fighting*, then **Verify**, then **Dispatch** (goes to Imran). In Imran's
   window: **Open**, then **Accept**, then **I am on scene**.
5. **After ~1:40:** *Full record* on the fight. On *Evidence*, **Jump to 0:14**. On *Suspect trail*, tick
   the man "Seen on 4 cameras": the route and map appear. **Share with all guards**, then show Ali
   Raza's window ("Look out for").
6. **Robbery (~3:40):** click *Robbery*, then **Verify**, then **Dispatch** (goes to Hamza Khan).
7. In Imran's window: **Resolve**, then *A real incident*, then **Resolve**.
8. For the security-command and admin screens: sign in as `command@nigraan.example` or
   `admin@nigraan.example`; the 6-digit code is shown by
   `powershell -ExecutionPolicy Bypass -File demo\scripted\codes.ps1` (refreshes every second).

**Another take:** run `demo.ps1 go` again. **Stop:** `demo\scripted\stop_demo.ps1` (add `-Docker` to
stop the containers too). The same Reset / Start buttons are on *Admin → System → Scripted demo*.

## If something goes wrong

| Symptom | Fix |
|---|---|
| A page does not open / port busy | `stop_demo.ps1`, then `start_demo.ps1` again (it also stops leftovers from an earlier start) |
| No alert when the fight is on screen | `demo.ps1 status` shows where the director thinks the video is; its log is `demo\scripted\work\logs\director.log` |
| Guard app shows "Locked" after a page reload | type the password (reopening asks for it); during the demo it does not lock by itself |
| Old alerts in the queue | `demo.ps1 reset` (or `go`) |
| The yellow box follows the wrong person | in `demo_config.json`, `suspect.seeds` holds points on him per video (second, x, y in 640x360); rebuild |

## How it works (for the code review)

- `scripted/director.py` reads the Phase 4 stream, matches each frame against the reel to know exactly
  where the video is, and at the configured moments publishes the detection to the same Redis stream the
  pipeline uses, marks the incident scripted, gives it the whole video as evidence and the people in the
  frame as Re-ID candidates, and records the suspect's sightings as he walks.
- The backend's demo hooks only act with `DEMO_MODE=true`: `app/demo/` (state, Start/Reset routes),
  the pipeline (no crime models), the trail (the scripted suspect's route), the evidence (the whole
  video), the camera health (no "offline" while the demo restarts its own video).
- The console shows the demo's red FIGHTING / ROBBERY tile tags, the crime-start marker on the evidence
  video and the Start/Reset buttons only when the backend answers `/api/v1/demo/state`.
- The guard app skips its 5-minute idle lock only against a server that has the demo route.
