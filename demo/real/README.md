# Real-model demo (dataset clips, the deployed models decide)

A separate demo from `demo/scripted` (which stays as it is). Here **nothing is scripted**: four
labelled dataset clips play on the Bahria Town cameras, with normal footage between them, and the
deployed cascade (gatekeeper → Tier-1 EfficientNet-B0 → Tier-2 VideoMAE INT8) watches the cameras live
and raises whatever it detects. Verify, dispatch, guard app, evidence, command map, audit log and
analytics then run exactly as in production.

## What plays (`real_config.json`, a 5-minute loop)

The first minute is quiet on purpose: after `go` restarts the video, each camera's motion detector
relearns its background (about 50 s) before the models see anything.

| Time after `real.ps1 go` | Camera | Clip | Measured on this tile (replay, deployed models) |
|---|---|---|---|
| ~1:20 – 2:05 (alert ~1:40) | Phase 6 – Main Boulevard | Shooting029 (UCF-Crime, **not in training**) | **Shooting 0.97** |
| ~2:15 – 3:15 (alert ~2:35) | Phase 7 – Commercial Market | Shooting004 | **Shooting 0.97** |
| ~3:25 – 4:10 (alert ~3:35) | Phase 4 – Street 1 | Fighting018 | **Fight/Assault 0.93** |
| ~4:30 – 4:40 (alert ~4:35) | Phase 5 – Street 10 | Robbery089 | **Robbery 0.91** |

The confidences are the models' own on exactly these tiles (`python -m app.pipeline.replay`); live, on
this laptop, the moment and the number can vary a little. Each 4:3 clip fills the 16:9 tile the way the
models scored best on it (`fit` in the config): cropped (Shooting029: 0.96 on the original file, not detected with black bars,
0.97 cropped) or with black side bars (Shooting004: 0.97 with bars, not detected cropped).
Normal footage raised no alerts.

## Needs

The scripted demo's one-time setup (`demo/scripted/setup_demo.ps1`: database, keys, Bahria estate),
the models in `models\` (as there, plus `tier1\tier1_v3.onnx` and `tier2\tier2_videomae_int8.onnx`),
and the dataset clips above and `normal*.mp4` in `nigraan-ai\testing-vedios\`.

## Run

```powershell
powershell -ExecutionPolicy Bypass -File demo\real\build_real.ps1     # once, ~5 minutes
powershell -ExecutionPolicy Bypass -File demo\real\start_real.ps1     # wait ~2 minutes: the models load
powershell -ExecutionPolicy Bypass -File demo\real\real.ps1 go        # a clean take: open alerts dismissed, reel from 0:00
```

Open the operator dashboard (http://localhost:5173, `operator@nigraan.example` / `nigraan-dev-1234`),
press F5 and click once (sound), and record. Guards: http://localhost:8081, as in the scripted demo
(the phone does not lock itself while either demo runs). Command and admin sign in with the 6-digit
code from `demo\scripted\codes.ps1`.

To go back to the scripted demo: `demo\scripted\start_demo.ps1` (each start stops the other demo).
