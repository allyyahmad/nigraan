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
| `osnet_x0_25.onnx` | Re-ID trail (`REID_MODEL_PATH`) | **present, and not enabled** — see below |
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

## `osnet_x0_25.onnx` — provenance

**No fine-tuning.** OSNet-x0.25 is ImageNet-pretrained from the authors of the
architecture, and FR-M04-07 bounds what the embedding may encode — clothing,
body shape and gait, never facial features — which is enforced at the *input*
by `strip_head()` rather than promised. That is why this stage is not GPU work.

`torchreid` is not installed to use one self-contained module: the package
builds a Cython ranking extension and pulls in a CV stack. `osnet.py` is
fetched from the upstream repository and its checksum printed. **It is `master`,
not a pinned commit** — no release tag carries this file — so the hash is the
guard rather than the URL. A changed hash means the architecture changed.

```text
architecture https://raw.githubusercontent.com/KaiyangZhou/deep-person-reid/
             master/torchreid/models/osnet.py
sha256       c7c1c29187d6330f859c91da229271531920464c7011aec13842a086b2263cae

checkpoint   osnet_x0_25_imagenet.pth   2,973,731 bytes
sha256       f54941a66bad4ddd07f2907f498c810ce639ce7a1abeaf2a151f8da118d84693
source       https://drive.google.com/uc?id=1rb8UN5ZzPKRc_xvtHlyDh-cSz88YX9hs
             (torchreid's own model zoo, read from the module's `pretrained_urls`)

exported     osnet_x0_25.onnx             891,014 bytes
sha256       7691785e956d10b26163bc615670c7653d7820667f8927edfff3e06598213cf1
opset        12 · legacy exporter · self-contained, no external data
graph        images [1,3,256,128] -> embedding [1,512]
loaded       565 parameters, 0 untrained
discarded    classifier.bias, classifier.weight — the 1000-class ImageNet head,
             which eval-mode inference never reaches
```

Reproduce with `make weights`. Torch is installed inside a throwaway
`python:3.11-slim` container and discarded with it; the backend never imports
it and runs the graph through ONNX Runtime.

### 512 dimensions, where FR-M04-01 says 128

**A deliberate deviation, decided on a measurement.** OSNet-x0.25's own output
is **512-D**: the architecture ends in an `fc` layer projecting the last conv
stage's 128 channels up to it, followed by a BatchNorm. The 128 in the
requirement is that **channel count**, read off the wrong line — it is not the
published embedding width. The export's completeness guard proved it by failing
on a `classifier.weight` shaped for 512 inputs.

There were three ways to answer that, and two of them are wrong:

- **Rebuild `fc` as 128→128.** The checkpoint's `fc` is shaped for 512 outputs
  and cannot load, so the final projection stays **randomly initialised**. The
  graph exports, the shape is right, and the embeddings are a random projection
  of real features — plausible numbers with a cosine score beside them.
- **Drop `fc`** (`feature_dim=-1`) and take the pooled conv features: 128
  channels, every one pretrained. Honest, and it throws away the BatchNorm —
  see the comparison below.
- **Keep `fc`** and emit 512. What the export does. Every parameter in the
  graph came from the checkpoint, or the export fails rather than writing a
  file.

The requirement's *intent* is an appearance embedding that can tell two people
apart. 512 serves it; 128 defeats it. `EMBEDDING_DIM` carries the reasoning and
`test_the_dimension_is_a_recorded_deviation` pins it so a future change has to
be argued rather than typed.

### The measured cost, and why `REID_MODEL_PATH` is still empty

Measured through `OSNetEmbedder` on the **exported graph**, so the head-strip
and the 256×128 resize apply as they would in the pipeline. Synthetic
garment-colour crops, five subjects:

| | cosine |
| --- | --- |
| same subject, different noise | **0.9686 – 0.9854** |
| different subjects | 0.7116 – 0.8560 |
| margin | **+0.1125** |

There is real separation, so the model discriminates — and
`REID_SIMILARITY_THRESHOLD` is **0.75**, which falls *inside* the unrelated
band. **7 of the 10 unrelated pairs clear it:**

```text
white  vs green   0.8560   matches at 0.75
red    vs blue    0.8395   matches
red    vs black   0.8293   matches
white  vs black   0.7920   matches
black  vs green   0.7781   matches
blue   vs white   0.7773   matches
blue   vs black   0.7770   matches
blue   vs green   0.7495
red    vs white   0.7366
red    vs green   0.7116
```

That is worse than a floor which is uniformly too low: it rejects some
strangers and accepts most, so the wrong links look **selective** rather than
obviously broken. Not a degraded feature — a confidently wrong one, which is
the single outcome `build_embedder()` refuses a stub to avoid.

`build_embedder()` therefore logs a warning at every start-up while the
threshold sits at or below 0.75, because whoever sets `REID_MODEL_PATH` is not
necessarily whoever read this file.

So the weights are exported and the feature is **deliberately off**:
`REID_MODEL_PATH` stays empty until a threshold is calibrated against real
person crops, which is FR-M04-08's accuracy report. Synthetic colour patches
are enough to show the distribution is concentrated and not enough to choose a
production number. **Inert is worse than working; wrong is worse than inert.**

### 128-D against 512-D, measured on the same inputs

This is the measurement the width was chosen on. Both variants built from the
same checkpoint, both fully pretrained, same five synthetic subjects:

| variant | params | same subject | different subjects | margin |
| --- | --- | --- | --- | --- |
| **128-D**, `fc` dropped | 558 | 0.9926 – 0.9957 | 0.8646 – 0.9588 | **+0.0338** |
| **512-D**, `fc` kept | 565 | 0.9764 – 0.9900 | 0.7241 – 0.8847 | **+0.0917** |

The 512-D embedding separates **2.7× better** and its cross-subject scores
start at 0.72 rather than 0.86 — which is what `fc.1`'s BatchNorm buys. It also
uses seven more pretrained parameters, the projection and its statistics,
rather than discarding them.

Those are torch-level numbers, taken without the head-strip or the resize, so
they differ slightly from the through-the-graph table above; both variants saw
identical inputs, which is what makes them comparable.

**Neither is usable at 0.75.** So FR-M04-04's threshold needs calibrating
whichever width was chosen — that part of O-25 is open regardless.

These are colour patches, not people, so the absolute numbers will not carry
over — the **comparison** does, because both variants saw identical inputs.
The switch was made while it was free: `EMBEDDING_DIM` is enforced on every
write by `index.py`, and `person_sightings` and the Redis index held
**nothing** at the time. They will not stay empty once a threshold is set, and
after that a width change means discarding every stored vector.

Also recorded, because both were found only by running the export: torch 2.9's
default exporter **ignored `opset_version=12`** and then failed to down-convert
(`axes_input_to_attribute.h:55`) while exiting 0, and it wrote the weights to a
separate `osnet_x0_25.onnx.data`, so copying the `.onnx` alone — which is what
anyone would do — produced a model that fails at load. The script uses the
legacy exporter and fails outright if a sidecar appears.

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
