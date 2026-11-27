"""Nigraan Tier-2 crime-type classifier: CPU inference with onnxruntime (VideoMAE v4-merged).

Needs only: numpy, opencv-python, pillow, onnxruntime. Every number comes from tier2_config.json.

    clf = Tier2Classifier("tier2_backend")                  # load once, share between cameras
    res = clf.classify_clip(frames_bgr, timestamps_sec)     # an offline clip (e.g. Tier-1's alert clip)

    stream = Tier2Stream(clf)                               # one per camera (keeps the last few seconds)
    stream.push(frame_bgr, t)                               # every frame
    if tier1_fired: res = stream.classify_now()

res = {"label", "confidence", "uncertain", "probs": {class: p}, "n_windows", "window_probs"}
"uncertain" = confidence below the configured value: the model was trained to give equal probabilities
on ordinary footage, so a low confidence means "nothing clearly criminal" -> show "possible incident".
"""
import json
import os
import collections

import numpy as np
import cv2
from PIL import Image
import onnxruntime as ort


def _session(path, threads):
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])


class PersonDetector:
    """YOLOv8n (ONNX) person boxes, xyxy in the input frame's pixels. Same conf/size as training."""

    def __init__(self, onnx_path, conf=0.30, iou=0.7, threads=1):
        self.sess = _session(onnx_path, threads)
        inp = self.sess.get_inputs()[0]
        self.name, self.size = inp.name, int(inp.shape[2])
        self.conf, self.iou = float(conf), float(iou)

    def __call__(self, bgr):
        h, w = bgr.shape[:2]
        s = self.size
        r = min(s / h, s / w)
        nw, nh = int(round(w * r)), int(round(h * r))
        img = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR) if (nw, nh) != (w, h) else bgr
        dw, dh = (s - nw) / 2, (s - nh) / 2
        top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
        left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
        img = cv2.copyMakeBorder(img, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114))
        x = np.ascontiguousarray(img[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
        out = self.sess.run(None, {self.name: x})[0][0]           # (84, N): cx, cy, w, h, 80 class scores
        if out.shape[0] > out.shape[1]:
            out = out.T
        sc = out[4]                                                # class 0 = person
        keep = sc >= self.conf
        if not keep.any():
            return []
        cx, cy, bw, bh = out[:4, keep]
        sc = sc[keep]
        xywh = np.stack([cx - bw / 2, cy - bh / 2, bw, bh], 1)
        idx = cv2.dnn.NMSBoxes(xywh.tolist(), sc.tolist(), self.conf, self.iou)
        idx = np.array(idx).reshape(-1)
        b = xywh[idx]
        x1 = np.clip((b[:, 0] - left) / r, 0, w)
        y1 = np.clip((b[:, 1] - top) / r, 0, h)
        x2 = np.clip((b[:, 0] + b[:, 2] - left) / r, 0, w)
        y2 = np.clip((b[:, 1] + b[:, 3] - top) / r, 0, h)
        return np.stack([x1, y1, x2, y2], 1).round(1).tolist()


class Tier2Classifier:
    def __init__(self, bundle_dir, model="auto", threads=4, min_confidence=None, detector_threads=1):
        cfg = json.load(open(os.path.join(bundle_dir, "tier2_config.json")))
        p = cfg["preprocessing"]
        self.classes = cfg["classes"]
        self.fps, self.T, self.stride = p["extract_fps"], p["num_frames"], p["frame_stride"]
        self.window_frames = (self.T - 1) * self.stride + 1
        self.store_short, self.size = p["store_short_side"], p["img_size"]
        self.mean = np.array(p["mean"], np.float32)
        self.std = np.array(p["std"], np.float32)
        self.margin, self.min_frac = p["crop_margin"], p["crop_min_frac"]
        self.use_crop = p["person_crop"]
        self.n_eval = p["eval_windows"]
        self.min_conf = float(cfg["uncertain_below"] if min_confidence is None else min_confidence)
        which = cfg["models"]["recommended"] if model == "auto" else model
        self.model_name = which
        self.sess = _session(os.path.join(bundle_dir, cfg["models"][which]), threads)
        self.inp = self.sess.get_inputs()[0].name
        self.detector = PersonDetector(os.path.join(bundle_dir, cfg["models"]["person_detector"]),
                                       conf=p["person_conf"], iou=p["nms_iou"], threads=detector_threads)

    # ---- preprocessing, mirrors the training notebook (Cells 7, 7b, 9) ----------------------------
    def store(self, bgr):
        """Resize so the short side is 256, as the training frames were stored."""
        h, w = bgr.shape[:2]
        s = self.store_short / min(h, w)
        return cv2.resize(bgr, (int(round(w * s)), int(round(h * s))), interpolation=cv2.INTER_AREA)

    def resample(self, frames_bgr, times, t_start=None):
        """Keep frames at 8 fps by timestamp (same rule as the frame extraction, which starts at t_start)."""
        out, next_t = [], float(times[0] if t_start is None else t_start)
        for f, t in zip(frames_bgr, times):
            if t + 1e-9 >= next_t:
                out.append(f)
                next_t += 1.0 / self.fps
        return out

    def eval_starts(self, n, n_windows):
        max_start = max(0, n - self.window_frames)
        if max_start == 0:
            return [0]
        return sorted(set(np.linspace(0, max_start, n_windows).round().astype(int).tolist()))

    def window_indices(self, n, start):
        return [min(start + j * self.stride, n - 1) for j in range(self.T)]

    def window_crop(self, boxes_per_frame, W, H):
        bs = [b for fr in boxes_per_frame for b in fr] if self.use_crop else []
        if not bs:
            return (0.0, 0.0, float(W), float(H))
        b = np.asarray(bs, dtype=np.float32)
        x1, y1, x2, y2 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        side = max(x2 - x1, y2 - y1) * (1 + 2 * self.margin)
        side = max(side, self.min_frac * min(W, H))
        cw, ch = min(side, W), min(side, H)
        x0 = float(np.clip(cx - cw / 2, 0, W - cw))
        y0 = float(np.clip(cy - ch / 2, 0, H - ch))
        return (x0, y0, x0 + cw, y0 + ch)

    def make_input(self, stored16, box):
        x0, y0, x1, y1 = [int(round(v)) for v in box]
        x1, y1 = max(x1, x0 + 1), max(y1, y0 + 1)
        arr = []
        for f in stored16:
            im = Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)).crop((x0, y0, x1, y1))
            arr.append(np.asarray(im.resize((self.size, self.size), Image.BILINEAR), dtype=np.float32) / 255.0)
        x = (np.stack(arr) - self.mean) / self.std
        return np.ascontiguousarray(x.transpose(0, 3, 1, 2), dtype=np.float32)    # (16, 3, 224, 224)

    # ---- inference -----------------------------------------------------------------------------
    def _classify_stored(self, stored, boxes=None):
        """stored: frames already at 8 fps and 256 short side. boxes: optional cache list (same length)."""
        n = len(stored)
        if boxes is None:
            boxes = [None] * n
        H, W = stored[0].shape[:2]
        xs = []
        for s in self.eval_starts(n, self.n_eval):
            idxs = self.window_indices(n, s)
            for j in idxs:
                if boxes[j] is None:
                    boxes[j] = self.detector(stored[j]) if self.use_crop else []
            box = self.window_crop([boxes[j] for j in idxs], W, H)
            xs.append(self.make_input([stored[j] for j in idxs], box))
        z = self.sess.run(None, {self.inp: np.stack(xs)})[0].astype(np.float64)
        p = np.exp(z - z.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        mean = p.mean(0)
        k = int(mean.argmax())
        return {"label": self.classes[k], "confidence": float(mean[k]),
                "uncertain": bool(mean[k] < self.min_conf),
                "probs": {c: float(v) for c, v in zip(self.classes, mean)},
                "n_windows": len(xs), "window_probs": p.round(4).tolist()}

    def classify_clip(self, frames_bgr, timestamps, t_start=None):
        """A clip of raw frames (any size/fps) with their timestamps in seconds. Up to 5 windows, averaged."""
        if len(frames_bgr) == 0:
            raise ValueError("empty clip")
        kept = self.resample(frames_bgr, timestamps, t_start)
        return self._classify_stored([self.store(f) for f in kept])


class Tier2Stream:
    """Per-camera ring buffer of the last `history_sec` seconds at 8 fps, ready for Tier-2 when Tier-1 fires."""

    def __init__(self, clf, history_sec=8.0):
        self.clf = clf
        self.maxlen = max(clf.window_frames, int(round(history_sec * clf.fps)))
        self.reset()

    def reset(self):
        """Call when the camera reconnects or the stream jumps."""
        self.frames = collections.deque(maxlen=self.maxlen)
        self.boxes = collections.deque(maxlen=self.maxlen)
        self.next_t = None

    def push(self, frame_bgr, t):
        if self.next_t is None or t - self.next_t > 1.0:      # first frame, or a gap in the stream
            self.next_t = t
        if t + 1e-9 >= self.next_t:
            self.frames.append(self.clf.store(frame_bgr))
            self.boxes.append(None)                            # person boxes are found lazily, once
            self.next_t += 1.0 / self.clf.fps

    @property
    def ready(self):
        return len(self.frames) >= self.clf.window_frames

    def classify_now(self, last_sec=None):
        """Classify the buffered footage (or only its last `last_sec` seconds; >= 4 s recommended)."""
        if not self.frames:
            return None
        n = len(self.frames) if last_sec is None else min(len(self.frames), max(1, int(round(last_sec * self.clf.fps))))
        stored = list(self.frames)[-n:]
        boxes = list(self.boxes)[-n:]
        res = self.clf._classify_stored(stored, boxes)
        off = len(self.boxes) - n                              # keep the boxes found for reuse
        for j, b in enumerate(boxes):
            self.boxes[off + j] = b
        return res
