#!/bin/sh
# Export the Re-ID appearance model — FR-M04-01, closing O-25.
#
# Until this script existed, **every line of task 5.10 was inert in every
# deployment**: `build_embedder()` returned `None`, `SightingRecorder.enabled`
# was `False`, no sighting was ever written and `/incidents/{id}/trail` was
# correctly and permanently empty. The CPU work was complete and the feature
# did not exist for a user.
#
# Runs inside a throwaway `python:3.11-slim` container (see `make weights`).
# Torch is installed here and discarded with the container; nothing lands on
# the host but the `.onnx`. The backend never imports torch — it runs the
# exported graph through ONNX Runtime, which it already depends on.
#
# ── The one real decision in this file ───────────────────────────────────────
#
# FR-M04-01 asks for a **128-dimensional** embedding, and `index.py` rejects
# any other width outright. OSNet-x0.25's *documented* output is **512-D**: the
# architecture ends in an `fc` layer mapping the last conv stage's 128 channels
# up to `feature_dim=512`.
#
# There are two ways to get 128 out of it and only one is honest.
#
#   * **Rebuild `fc` as 128→128.** The pretrained checkpoint's `fc` is shaped
#     for 512 outputs, so it cannot load; torchreid silently discards
#     mismatched layers, leaving the final projection **randomly initialised**.
#     The graph would export, the shape would be right, and the embeddings
#     would be a random projection of real features — plausible-looking numbers
#     with a cosine score beside them. That is precisely what `embedder.py`
#     refuses to do with a stub, and it would be worse here, because it arrives
#     looking like a working model.
#
#   * **Drop `fc` entirely** (`feature_dim=-1`), so the embedding is the
#     global-average-pooled output of the last conv stage — **128 channels,
#     every one of them pretrained.** No untrained parameter is in the graph.
#
# This script does the second, and then *proves* it: it asserts that every
# parameter in the exported model came from the checkpoint, and that the only
# discarded keys are the `fc` and `classifier` head. If a single conv or
# batch-norm weight fails to match, the export fails rather than producing a
# file that runs and means nothing.
#
# **The cost, stated plainly:** these are pooled conv features, not the 512-D
# embedding OSNet's published Rank-1 numbers are measured on. FR-M04-08's
# accuracy report must therefore *measure* this model rather than quote the
# paper, and `models/README.md` says so.
set -e

pip install --quiet --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
# `onnxscript` is not optional on torch 2.9+: `torch.onnx.export` imports it
# eagerly for the dynamo exporter, before it looks at any argument, so the
# export fails with `ModuleNotFoundError` even on the legacy path. Found by
# running — the failure arrives after the download and the weight load, at
# the one line that produces the file.
pip install --quiet --no-cache-dir gdown onnx onnxslim onnxruntime onnxscript numpy

cd /out
python /scripts/export_reid_weights.py

rm -f /out/osnet_x0_25_imagenet.pth /out/osnet_arch.py
rm -rf /out/__pycache__
