"""Tier-1 binary screener.

Answers "is this worth spending compute on?" and returns a probability.
It does NOT assign a crime class — that is tier2 s job (BDR-002).

Two implementations behind one Protocol: a heuristic screener that works
today, and the ONNX EfficientNet-B0 once trained. Selected by config.
"""
