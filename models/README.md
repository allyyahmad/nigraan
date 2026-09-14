# Model weights

Bind-mounted into the `pipeline` container at `/srv/models`, and read-only into
`api` so the test suite can exercise the detector.

**Nothing here is committed.** `.gitattributes` marks `*.onnx` binary and
`.gitignore` excludes it — these are large binaries that do not belong in git,
and a checkout has none of them.

| File | Used by | State |
| --- | --- | --- |
| `yolov8n.onnx` | Bouncer 2 (`PERSON_MODEL_PATH`) | **present** — see below |
| `face_detection_yunet_2023mar.onnx` | Face blur (`FACE_MODEL_PATH`) | **present** — see below |
| `tier1_screener.onnx` | Tier-1 (Phase 5) | absent; `HeuristicScreener` stands in |
| `tier2_videomae.onnx` | Tier-2 (Phase 5) | absent; `ScriptedClassifier` stands in |

Without `yolov8n.onnx`, `build_person_detector()` returns `NoPersonDetector`,
which detects nobody — and FR-M03-08 needs a person's ground point, so **no
Intrusion can fire**. The funnel says so plainly: `PERSON` passes 0 of N.

Without `face_detection_yunet_2023mar.onnx`, `build_face_blurrer()` returns
**`None` rather than a detector that finds nothing**, and the difference is the
whole privacy story. A stub finding no faces would blur nothing while the
extractor wrote the result to the operator-facing prefix and set
`is_blurred = True`; returning `None` keeps every clip restricted and
unpresignable, exactly as it was before task 4.5. The log says so on start-up
and the consumer says `RESTRICTED ONLY` on every extraction.

---

## `yolov8n.onnx` — provenance

**No fine-tuning.** YOLOv8n is COCO-pretrained and class 0 is `person`, which is
all Bouncer 2 asks of it (plan §3). That is why this stage is not GPU work.

Exported from Ultralytics' own release, not fetched from a third-party mirror:
this file *is* the person detector in a security product, so where it came from
matters more than how convenient it was to get.

```text
checkpoint  yolov8n.pt   6,549,796 bytes
sha256      f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36
source      https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt

exported    yolov8n.onnx  12,851,144 bytes
sha256      631a1b96aac9b943bf9b7232b6ec1038df929c3a748cdd62e6e4934ef8c42c14
opset       12 · imgsz 640 · simplified
graph       images [1,3,640,640] -> output0 [1,84,8400]
```

Reproduce it with `make weights`, which runs the export in a throwaway
`python:3.11-slim` container. Torch and ultralytics are installed inside that
container and discarded with it — **nothing lands on the host but the 12 MB
`.onnx`.** The backend never imports either: it runs the exported graph through
ONNX Runtime, which is already a dependency.

### What the graph does and does not include

`output0` is `[1, 84, 8400]` — four box values plus eighty COCO class scores
across 8400 anchors — **with no NMS**, because `export(format="onnx")` adds none
and neither does `nigraan-ai`'s `export_onnx`. So one subject arrives as a
cluster of near-identical boxes: measured, **37 detections for a photo of four
people**. `decode_predictions` applies suppression; do not remove it.

### Threading

`PERSON_INTRA_OP_THREADS` defaults to **1**, and that is a measured choice
rather than a cautious one. ONNX Runtime's default of 0 gives *every* inference
a thread per core, while this pipeline already runs one camera task per camera
against a shared session — up to 64 threads for 8 cores on an 8-core host.

Measured on this host, 640x640, CPU only:

| threads | latency | throughput | **per core** |
| --- | --- | --- | --- |
| 1 | 443 ms | 2.26 inf/s | **2.26** |
| 2 | 358 ms | 2.80 inf/s | 1.40 |
| 4 | 295 ms | 3.39 inf/s | 0.85 |
| 8 | 704 ms | 1.42 inf/s | 0.18 |
| all | 457 ms | 2.19 inf/s | 0.27 |

One thread is the most CPU-efficient by five to eight times, which is what SC-2
measures — twelve sub-streams on four vCPU, not the latency of one inference.
Four and eight threads are worse than two in *both* latency and efficiency:
oversubscription, on a host already running eight decoders.

`tests/_bench_person.py` reproduces the table.

### The cost, stated plainly

With the real detector loaded the pipeline uses **~4.25 cores for 8 cameras** at
640x360/10 fps with frame-skip 3 — about 0.53 cores per camera, against SC-2's
implied budget of 0.33 for *everything* including Tier-1 and Tier-2, which do
not exist yet. See drift item **D43**. The options on the table are a 320px
export, a larger frame-skip stride, or running the detector on the motion region
rather than the whole frame; all three are measurable and none has been chosen.

---

## `face_detection_yunet_2023mar.onnx` — provenance

**No fine-tuning.** YuNet is trained on WIDER FACE, which is this task: find
faces in the open, at an angle, at a distance. Nothing about a Pakistani gated
society makes its bystanders a different distribution.

**YuNet rather than the MediaPipe the plan named, and the substitution is forced
rather than preferred.** `pip install mediapipe` resolves
`opencv-contrib-python 5.0` — a different *major* version of the OpenCV this
pipeline decodes, tracks and muxes with, and the non-headless build, which needs
an X stack the image does not have — plus matplotlib and an audio library. Two
`cv2` distributions in one environment is broken by the OpenCV project's own
account. `cv2.FaceDetectorYN` ships inside the OpenCV already installed.

Fetched from OpenCV's own model zoo. The file is stored there with git-lfs, so
the `raw.githubusercontent.com` host returns a ~130-byte pointer instead of the
graph; `scripts/fetch_face_weights.sh` uses the `media.` endpoint and fails
loudly if what arrives is too small to be a model.

```
source     https://media.githubusercontent.com/media/opencv/opencv_zoo/main/
           models/face_detection_yunet/face_detection_yunet_2023mar.onnx
model      face_detection_yunet_2023mar.onnx  232,589 bytes
sha256     8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
```

**Measured cost**, four dedicated cores, one 640x360 frame:

| detect width | per frame | a 201-frame clip |
| --- | --- | --- |
| 640 (full) | 47.9 ms | 9.6 s |
| 480 | 23.0 ms | 4.6 s |
| **320** (`FACE_DETECT_WIDTH`) | **13.9 ms** | **2.8 s** |

FR-M05-06 allows 10 s for extraction, blurring *and* upload, so detecting at
full resolution would spend the entire budget before a frame was encoded.
