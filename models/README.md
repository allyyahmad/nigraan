# Model weights live here.

Bind-mounted into the `pipeline` container at `/srv/models`.

Nothing in this directory is committed — `.gitignore` excludes `*.onnx`, and
the weights are large binaries that do not belong in git.

Expected files:

| File | Used by | How to get it |
| --- | --- | --- |
| `yolov8n.onnx` | Bouncer 2 (`PERSON_MODEL_PATH`) | `nigraan-ai`'s `export_onnx`, or the ultralytics release |
| `tier1_screener.onnx` | Tier-1 (Phase 5) | trained in `nigraan-ai` |
| `tier2_videomae.onnx` | Tier-2 (Phase 5) | trained in `nigraan-ai` |

**Without `yolov8n.onnx` the pipeline runs and no Intrusion can ever fire**:
`build_person_detector()` falls back to `NoPersonDetector`, which detects
nobody, and FR-M03-08 needs a person's ground point to test against a polygon.
