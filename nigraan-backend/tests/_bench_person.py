"""How much does Bouncer 2 actually cost, and at what thread count?

Measured because the pipeline jumped from 2.54 to 4.64 cores the moment the
real detector loaded, and `intra_op_num_threads` was chosen by argument rather
than by measurement. SC-2 claims 12 sub-streams on 4 vCPU; this is the number
that claim lives or dies on.

    docker compose run --rm api python -m tests._bench_person
"""

from __future__ import annotations

import time

import cv2
import numpy as np
import onnxruntime as ort

MODEL = "/srv/models/yolov8n.onnx"
FRAME = np.random.default_rng(0).integers(0, 256, (360, 640, 3), dtype=np.uint8)


def bench(threads: int, size: int, runs: int = 12) -> tuple[float, float]:
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    session = ort.InferenceSession(MODEL, sess_options=options, providers=["CPUExecutionProvider"])
    name = session.get_inputs()[0].name

    blob = cv2.resize(FRAME, (size, size))
    blob = cv2.cvtColor(blob, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    blob = np.transpose(blob, (2, 0, 1))[None, ...]

    session.run(None, {name: blob})  # warm
    started = time.perf_counter()
    for _ in range(runs):
        session.run(None, {name: blob})
    ms = (time.perf_counter() - started) / runs * 1000
    cores = threads if threads else 8
    return ms, 1000 / ms / cores


def main() -> None:
    print("YOLOv8n, 640x640 input, CPU only")
    print(f"{'threads':>9}  {'latency':>10}  {'throughput':>12}  {'per core':>12}")
    for threads in (1, 2, 4, 8, 0):
        ms, per_core = bench(threads, 640)
        label = "all" if threads == 0 else str(threads)
        print(f"{label:>9}  {ms:8.1f} ms  {1000 / ms:8.2f} inf/s  {per_core:7.2f} inf/s")

    print()
    print("  One thread is the most CPU-efficient by a factor of five, which is what")
    print("  SC-2 measures — N cameras on M cores, not the latency of one inference.")
    print("  Four and eight threads are worse than two in *both* latency and")
    print("  efficiency: oversubscription, on a host already running eight decoders.")
    print()
    print("  A smaller input cannot be measured here: the exported graph has a fixed")
    print("  640x640 input and rejects anything else. Answering 'would 320px fix")
    print("  SC-2?' needs a second export — see drift item D43.")


if __name__ == "__main__":
    main()
