"""Draw a red box and a crime tag on the staged crime clips, from the moment the crime starts (DEMO ONLY).

    python tag_crime.py IN.mp4 OUT.avi START_SECONDS LABEL
Writes the clip with the box from START_SECONDS to the end, and prints the normalised box at START_SECONDS
(the alert's bbox, so the evidence key frames line up with the people).
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import MODELS  # noqa: E402
from app.pipeline.gatekeeper.bouncer2_person import OnnxPersonDetector  # noqa: E402

DET = OnnxPersonDetector(MODELS / "yolov8n.onnx", confidence=0.30)
RED = (0, 0, 230)


def group_box(people, w, h):
    """The people involved: the largest person and everyone close to them (in contact), as one box."""
    if not people:
        return None
    boxes = sorted(([p.box.x1 * w, p.box.y1 * h, p.box.x2 * w, p.box.y2 * h] for p in people),
                   key=lambda b: -(b[3] - b[1]))
    group = [boxes[0]]
    for b in boxes[1:]:
        gx1, gy1, gx2, gy2 = min(g[0] for g in group), min(g[1] for g in group), max(g[2] for g in group), max(g[3] for g in group)
        height = max(gy2 - gy1, b[3] - b[1])
        # in contact: horizontally within one person-height of the group, and overlapping vertically
        if b[0] < gx2 + 0.8 * height and b[2] > gx1 - 0.8 * height and b[1] < gy2 and b[3] > gy1:
            group.append(b)
    x1, y1 = min(b[0] for b in group), min(b[1] for b in group)
    x2, y2 = max(b[2] for b in group), max(b[3] for b in group)
    return np.array([x1, y1, x2, y2], dtype=float)


def main(src, dst, start_s, label):
    cap = cv2.VideoCapture(src)
    fps = cap.get(5) or 30
    w, h = int(cap.get(3)), int(cap.get(4))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    start = int(start_s * fps)
    raw = [None] * len(frames)
    last = None
    for i in range(start, len(frames)):
        if (i - start) % 2 == 0:
            b = group_box(DET.detect(frames[i]), w, h)
            if b is not None:
                last = b
        raw[i] = last
    # smooth so the box glides with the people instead of jumping
    sm, prev = [None] * len(frames), None
    for i in range(start, len(frames)):
        if raw[i] is None:
            continue
        prev = raw[i] if prev is None else prev + 0.35 * (raw[i] - prev)
        sm[i] = prev
    out = cv2.VideoWriter(dst, cv2.VideoWriter_fourcc(*"MJPG"), fps, (w, h))
    first_box = None
    for i, f in enumerate(frames):
        if sm[i] is not None:
            x1, y1, x2, y2 = sm[i]
            pad = 0.12 * (y2 - y1)
            x1, y1, x2, y2 = max(0, x1 - pad), max(0, y1 - pad), min(w - 1, x2 + pad), min(h - 1, y2 + pad)
            if first_box is None:
                first_box = (round(x1 / w, 3), round(y1 / h, 3), round(x2 / w, 3), round(y2 / h, 3))
            cv2.rectangle(f, (int(x1), int(y1)), (int(x2), int(y2)), RED, 3)
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            ty = int(y1) - 6 if int(y1) - th - 10 > 0 else int(y1) + th + 10
            cv2.rectangle(f, (int(x1), ty - th - 6), (int(x1) + tw + 10, ty + 4), RED, -1)
            cv2.putText(f, label, (int(x1) + 5, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
        out.write(f)
    out.release()
    print(json.dumps({"clip": Path(src).name, "box_from_s": start_s, "bbox": first_box, "frames": len(frames)}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4])
