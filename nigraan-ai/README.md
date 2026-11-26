# nigraan-ai

Research, training and model-export workspace for FYP Nigraan.

> **This package does not run in production.** It produces `.onnx` weight files
> that `nigraan-backend/app/pipeline/` loads by path convention. Notebooks are
> never imported into the backend — production inference is rewritten cleanly on
> the backend side. See `docs/IMPLEMENTATION_PLAN.md` §7.

**How the trained models were integrated, measured and fixed, what is still wrong and what comes next:
[`MODEL_INTEGRATION.md`](MODEL_INTEGRATION.md).**

## Directory layout

```
nigraan-ai/
├── notebooks/           # Jupyter exploration and the Kaggle training runs
│   ├── bouncer1_mog2.ipynb      Bouncer-1: MOG2 background-subtraction baseline
│   ├── nigraan-tier-1-training-v2 (5).ipynb       Tier-1 v3 training (Kaggle)
│   └── nigraan-tier2-training-v4-merged (2).ipynb Tier-2 v4 training (Kaggle)
├── tier1_backend/       # Tier-1 v3 export: preprocessing.json, results.json, tier1_infer.py
├── tier2_backend/       # Tier-2 v4 export: tier2_config.json, cv_summary.json, tier2_infer.py
├── training/            # CPU-runnable scripts and training configs
│   └── run_two_stage_gatekeeper.py
├── tests/               # PyTest over decision logic
│   └── test_gatekeeper_decisions.py
├── weights/             # Exported ONNX / PT files (git-ignored)
└── requirements.txt
```

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
jupyter notebook notebooks/bouncer1_mog2.ipynb
```

## Two-stage gatekeeper runner

```bash
python training/run_two_stage_gatekeeper.py \
  --input path/to/video.mp4 \
  --out outputs/gatekeeper.jsonl \
  --yolo-model yolov8n.pt \
  --export-onnx
```

For a dependency-light Bouncer-1 smoke run, add `--disable-b2`. Each JSONL row
contains `frame_idx`, `b1_decision`, `motion_ratio`, `b2_person_present`,
`b2_max_conf`, and `final_decision`.

```bash
pytest tests/
```

## The cascade

The bouncers are **sequential stages of one gatekeeper**, not alternatives — each
narrows what the next one sees. A frame must survive all three before any
classifier runs. This is what makes CPU-only deployment viable (BO-6).

```
frame → skip 1-in-N → B1 motion → B2 person → B3 chaos → motion stack → Tier-1 → aggregator → Tier-2
                                      │
                                      └─ parallel: zone rules · weapon detector · Re-ID
```

**Tier-1 is a binary screener.** It answers *"is this worth spending compute on?"*
and returns a single probability. It does **not** assign a crime class — that is
Tier-2's job, and only for the ~1 % of windows that escalate. This is the most
important thing to get right in this package; see `docs/SRS_v2.md` Appendix B,
BDR-002 for why.

**Intrusion is not in the model at all.** It is raised by a deterministic
zone-and-schedule rule in the backend (BDR-003). The learned classifier has
**four** classes.

## Components

| Component | What it does | Training needed | Status |
|---|---|---|---|
| Bouncer-1 (MOG2) | Drops frames with motion < 2 % or > 60 % of frame | None — classical CV | ✅ Implemented |
| Bouncer-2 (YOLOv8n) | Drops frames with no person present | **None — pretrained COCO weights**, person is class 0 | ✅ Implemented |
| Bouncer-3 (Farneback) | Drops calm/routine motion by optical-flow chaos | None — classical CV | ✅ In the backend (Phase 3) |
| Motion-stack builder | 3-channel composite: frame, 5-frame diff, 10-frame diff | None — frame arithmetic | ✅ In the backend; mirrored in `model_contract.py` for training |
| **Tier-1 binary screener** (EfficientNet-B0) | P(anomalous) over the motion stack — **no class** | ✅ **GPU** | ✅ **v3 trained and running** — val AUC 0.83, recall 0.95 at threshold 0.10 |
| **Tier-2 classifier** (VideoMAE) | One of **3** classes (Fight/Assault merged, D61) + confidence, on escalated windows only | ✅ **GPU** | ✅ **v4 trained and running** — 5-fold macro-F1 0.67 ± 0.08 |
| Weapon sub-detector (YOLO) | Priority booster only — never raises an alert alone | Pretrained works; fine-tune improves precision | ⬜ Plan Phase 5 |
| Person Re-ID (OSNet) | 512-D appearance embedding, non-biometric | **None — pretrained weights usable as-is** | 🟡 Backend done, off until its threshold is calibrated (O-25) |
| Zone rule engine | Intrusion via point-in-polygon + schedule | **No model** — lives in the backend | ✅ In the backend (Phase 3) |

Only the two rows marked **GPU** require training capacity. Everything else is
classical CV, pretrained weights, or plain arithmetic — which is why the pipeline
can be built and demonstrated end-to-end before training begins
(`docs/IMPLEMENTATION_PLAN.md` §3).

## Handing Tier-1 and Tier-2 to the pipeline

**An export is a bundle, not a file**: the `.onnx`, the config file the
notebook wrote (`preprocessing.json` / `tier2_config.json`), and the reference
inference script (`tier1_infer.py` / `tier2_infer.py`). The pipeline reads its
whole recipe from the config — frame rate, offsets, crop, normalisation, label
order — and `nigraan-backend/tests/test_model_parity.py` runs the reference
script beside the pipeline on the same frames to prove both feed the model
identically. Keep the reference script in step with the notebook; it is the
specification the backend is tested against.

Copy the `.onnx` and config into the repository's `models/tier1/` or
`models/tier2/` and follow `models/README.md`. The current models' numbers, and
their three disagreements with the SRS (D61–D63), are recorded there.

These folders are excluded from ruff (`pyproject.toml`) for the same reason
`notebooks/` is: they are what training used, and a lint-driven rewrite is
the one change that would weaken the parity proof.

## Evaluation rules

Non-negotiable, because these are what the project is judged on:

- **Event-level matching** — ±5 s tolerance, one-to-one, greedy by start time.
  Frame-level accuracy is not reported as a headline number.
- **Three test sets** — UCF-Crime, a campus proxy, and our own staged footage —
  reported side by side, never averaged into one figure.
- **Scene-bias ablation** — a background-only control with person regions masked,
  published alongside every model result.
- **No number from a stub implementation** (`HeuristicScreener`,
  `ScriptedClassifier`) may appear in any results table. Metrics come only from
  trained models on held-out sets. See `docs/IMPLEMENTATION_PLAN.md` §9.1.

## Training environment

Training runs off-site on GPU; inference runs on edge CPU. That split is
deliberate and is not a departure from the CPU-only deployment commitment —
see `docs/TECH_STACK_REVIEW.md` §15 for quotas, session limits and per-job costs.

## Source of truth

`docs/SRS_v2.md` Chapter 8 (datasets) and Chapter 9 (evaluation protocol);
`docs/IDEA.md` §13 (corpus roles and why each dataset was chosen).
**Update the docs first** if any of the above needs to change.
