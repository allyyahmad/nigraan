"""Portrait phone clips -> landscape CCTV-shaped clips that keep the people large.

The pipeline shrinks every frame to fit 640x360 (stream_reader.StreamConfig). A 576x1024 portrait clip
becomes 203x360 there, so people end up ~30 px tall: detection, the Re-ID crops and the evidence clip
all suffer. Here a 16:9 window the full width of the clip (576x324) follows the people vertically,
smoothly, like a camera aimed at the scene, and is written at 640x360 - the size the pipeline uses.

    python reframe.py IN.mp4 OUT_raw.avi
"""
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import MODELS  # noqa: E402
from app.pipeline.gatekeeper.bouncer2_person import OnnxPersonDetector  # noqa: E402

DET = OnnxPersonDetector(MODELS / "yolov8n.onnx", confidence=0.30)
OUT_W, OUT_H = 640, 360


def people_xy(frame):
    """Vertical centres (px) and heights of people, detected on overlapping halves for small figures."""
    h, w = frame.shape[:2]
    found = []
    half = h // 2
    for top in (0, half - h // 8, h - half):
        tile = frame[top:top + half]
        for p in DET.detect(tile):
            b = p.box
            y1, y2 = b.y1 * tile.shape[0] + top, b.y2 * tile.shape[0] + top
            found.append(((y1 + y2) / 2, y2 - y1, (b.x1 + b.x2) / 2 * w))
    return found


def smooth(t, a=0.06):
    t = np.array(t, dtype=float); fwd = t.copy()
    for i in range(1, len(t)):
        fwd[i] = fwd[i - 1] + a * (t[i] - fwd[i - 1])
    back = fwd.copy()
    for i in range(len(t) - 2, -1, -1):
        back[i] = back[i + 1] + a * (fwd[i] - back[i + 1])
    return back


def main(src, dst, zoom=1.0):
    cap = cv2.VideoCapture(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(3)), int(cap.get(4))
    win_w = int(round(w / zoom)); band = int(round(win_w * 9 / 16))
    frames, targets, xs = [], [], []
    k = 0
    last, lastx = h / 2, w / 2
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
        if k % 3 == 0:
            ys = people_xy(f)
            if ys:
                # weight bigger (nearer) people more; centre of the group
                ws = np.array([p[1] for p in ys]); cs = np.array([p[0] for p in ys]); cx = np.array([p[2] for p in ys])
                last = float(np.sum(cs * ws) / np.sum(ws)); lastx = float(np.sum(cx * ws) / np.sum(ws))
        targets.append(last); xs.append(lastx)
        k += 1
    back = smooth(targets); backx = smooth(xs)
    out = cv2.VideoWriter(dst, cv2.VideoWriter_fourcc(*"MJPG"), fps, (OUT_W, OUT_H))
    for f, cy, cx in zip(frames, back, backx):
        top = int(min(max(cy - band / 2, 0), h - band))
        left = int(min(max(cx - win_w / 2, 0), w - win_w))
        out.write(cv2.resize(f[top:top + band, left:left + win_w], (OUT_W, OUT_H), interpolation=cv2.INTER_CUBIC))
    out.release()
    print(f"{Path(src).name}: {len(frames)} frames, {w}x{h} -> window {win_w}x{band} (zoom {zoom}) -> {OUT_W}x{OUT_H}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 1.0)
