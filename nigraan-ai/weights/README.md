# weights/

Exported model artefacts. **Everything here except this file is git-ignored** — weights are large, binary, and regenerable.

## The artefact contract

This directory is the seam between research and production:

- `nigraan-ai/` **produces** `.onnx` files here.
- `nigraan-backend/app/pipeline/` **consumes** them by path convention.
- Nothing else crosses. Notebooks are never imported into the backend; production inference is written fresh on the backend side.

## Expected files

| File | Produced by | Consumed by |
|---|---|---|
| `yolov8n.onnx` | `training/run_two_stage_gatekeeper.py --export-onnx` | `pipeline/gatekeeper` (B2 person) |
| `tier1_screener.onnx` | Tier-1 training (plan Phase 5) | `pipeline/tier1` |
| `tier2_videomae.onnx` | Tier-2 fine-tune (plan Phase 5) | `pipeline/tier2` |
| `weapon_yolo.onnx` | Weapon fine-tune (plan Phase 5) | `pipeline/weapon` |
| `osnet_x0_25.onnx` | OSNet export | `pipeline/reid` |

## Naming

`<component>_<variant>.onnx`, lowercase, no version in the filename — versions are tracked in the `model_evaluations` table alongside the metrics that justify them. A file called `tier1_screener_v3_final_FINAL.onnx` tells you nothing about whether it is better than v2.

## Sharing

These are not committed, so getting them onto a teammate's machine is manual: shared drive, release attachment, or re-export from the training script. If a weights file is missing, the pipeline falls back to its heuristic implementation and logs a warning at boot rather than crashing (see `pipeline/tier1`).
