"""FR-M04-08's threshold measured on real person crops from the demo clips.

    cd nigraan-backend
    PERSON_MODEL_PATH=../models/yolov8n.onnx python ../nigraan-ai/evaluation/integration/calibrate_reid.py \\
        ../nigraan-ai/testing-vedios ../models/osnet_x0_25.onnx

Same person: two embeddings of one IoU track at least 2 s apart. Different
people: embeddings from two different clips (no person appears in two of them).
Runs the backend's own Bouncer-2 detector, tracker and embedder, so the numbers
are the deployed pipeline's. Produced `REID_SIMILARITY_THRESHOLD = 0.80`.
"""

from __future__ import annotations

import itertools
import random
import sys
from pathlib import Path

import cv2
import numpy as np

BACKEND = Path(__file__).resolve().parents[3] / "nigraan-backend"
sys.path.insert(0, str(BACKEND))
from app.pipeline.gatekeeper.bouncer2_person import build_person_detector  # noqa: E402
from app.pipeline.reid.embedder import OSNetEmbedder  # noqa: E402
from app.pipeline.reid.recorder import box_from, crop_of  # noqa: E402
from app.pipeline.reid.tracker import IoUTracker  # noqa: E402


def main(videos_dir: str, weights: str) -> None:
    detector, embedder = build_person_detector(), OSNetEmbedder(Path(weights))
    tracks: dict[tuple[str, int], list[tuple[float, np.ndarray]]] = {}
    for video in sorted(Path(videos_dir).glob("test*.mp4")):
        cap = cv2.VideoCapture(str(video))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        tracker, i = IoUTracker(), 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = i / fps
            i += 1
            if i % 6:
                continue  # ~5 fps, the pipeline's Bouncer-2 cadence
            boxes = [box_from(p.box, frame) for p in detector.detect(frame)]
            for a in tracker.update(boxes, now=t):
                if not a.should_embed:
                    continue
                crop = crop_of(frame, a.box)
                if crop is None or crop.shape[0] < 32 or crop.shape[1] < 12:
                    continue
                tracks.setdefault((video.stem, a.track_id), []).append((t, embedder.embed(crop)))

    pos = [
        float(a[1] @ b[1])
        for xs in tracks.values()
        for a, b in itertools.combinations(xs, 2)
        if abs(a[0] - b[0]) >= 2
    ]
    vectors = [(k[0], v) for k, xs in tracks.items() for _, v in xs]
    rng, neg = random.Random(0), []  # noqa: S311 — sampling pairs, not security
    for _ in range(20000):
        (va, a), (vb, b) = rng.sample(vectors, 2)
        if va != vb:
            neg.append(float(a @ b))
    pos_a, neg_a = np.array(pos), np.array(neg)
    print(
        f"{len(vectors)} embeddings; same-person pairs {len(pos_a)}, different-people pairs {len(neg_a)}"
    )
    print(
        f"same person: median {np.median(pos_a):.3f}; different: median {np.median(neg_a):.3f}, "
        f"99th percentile {np.percentile(neg_a, 99):.3f}"
    )
    for th in (0.75, 0.80, 0.85, 0.90):
        print(
            f"threshold {th:.2f}: strangers matched {100 * (neg_a >= th).mean():5.2f} %, "
            f"same person matched {100 * (pos_a >= th).mean():5.1f} %"
        )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
