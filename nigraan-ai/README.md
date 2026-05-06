# nigraan-ai

AI/ML models and notebooks for FYP Nigraan.

## Directory layout

```
nigraan-ai/
├── notebooks/           # Jupyter exploration notebooks
│   └── bouncer1_mog2.ipynb   # Bouncer-1: MoG2 background subtraction baseline
├── training/            # Training scripts and configs (added in Phase 3)
│   └── run_two_stage_gatekeeper.py
├── weights/             # Exported ONNX / PT model files (git-ignored)
└── requirements.txt     # Python dependencies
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

## Models

| Model | Phase | Purpose |
|---|---|---|
| Bouncer-1 (MoG2) | Phase 0 | Motion-triggered clip extraction baseline |
| Bouncer-2 (YOLOv8n) | Phase 3 | Person detector — replaces MoG2 |
| Tier-1 EfficientNet-B0 | Phase 3 | 80 ms/frame crime classifier (ONNX CPU) |
| Tier-2 VideoMAE | Phase 3 | Temporal re-verification (~1% of frames) |
