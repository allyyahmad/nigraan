"""M03 — Production inference pipeline.

Frame flow:
    skip 1-in-N → gatekeeper (B1 motion → B2 person → B3 chaos)
                → motion stack → tier1 (binary) → aggregator → tier2 (4 classes)

Parallel branches off B2, NOT cascade stages:
    zones   — deterministic Intrusion, no model involved (BDR-003)
    weapon  — priority booster only, never raises an alert alone (BDR-007)
    reid    — rate-bounded appearance embeddings, non-biometric

Code here is written fresh against the ONNX artefacts that `nigraan-ai/`
exports. Notebooks are never imported into this package.
"""
