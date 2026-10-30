"""Nigraan Tier-1 v3 screener: CPU inference with onnxruntime.
Feed BGR frames with their timestamps; get P(anomalous) back. Recipe comes from preprocessing.json."""
import json, collections
import numpy as np, cv2, onnxruntime as ort


class Tier1Screener:
    def __init__(self, onnx_path, prep_path, stride_s=0.5, threshold=None, threads=2):
        cfg = json.load(open(prep_path)); r = cfg["recipe"]
        self.fps, self.offsets, self.gain = r["target_fps"], tuple(r["offsets"]), float(r["gain"])
        self.blur, self.pre, self.size = r["blur"], r["pre_size"], r["size"]
        self.threshold = float(cfg["threshold"]) if threshold is None else float(threshold)
        self.stride_s = stride_s
        so = ort.SessionOptions(); so.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(onnx_path, so, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name
        self.reset()

    def reset(self):
        """Call when a camera reconnects or the stream jumps."""
        self.buf = collections.deque(maxlen=max(self.offsets) + 1)
        self.next_k, self.last_t = 0, -1e9

    def prep(self, frame_bgr):
        g = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY) if frame_bgr.ndim == 3 else frame_bgr
        g = cv2.resize(g, (self.pre, self.pre), interpolation=cv2.INTER_AREA)
        g = cv2.resize(g, (self.size, self.size), interpolation=cv2.INTER_LINEAR)
        return cv2.GaussianBlur(g, (self.blur, self.blur), 0) if self.blur else g

    def make_stack(self):
        cur = self.buf[-1].astype(np.int16)
        ch = [np.clip(np.abs(cur - self.buf[-1 - o].astype(np.int16)) * self.gain, 0, 255).astype(np.uint8)
              for o in self.offsets]
        return np.stack(ch, axis=-1)                       # (224, 224, 3) uint8

    def score_stack(self, stack_uint8):
        x = stack_uint8.transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        logit = float(self.sess.run(None, {self.inp: x})[0].reshape(-1)[0])
        return 1.0 / (1.0 + np.exp(-logit))

    def push(self, frame_bgr, t_seconds):
        """Returns P(anomalous) when a decision is due, else None.
        Frames are resampled to target_fps by timestamp, exactly as in training."""
        if t_seconds * self.fps < self.next_k:
            return None                                   # dropped by 10 fps resampling
        self.next_k += 1
        self.buf.append(self.prep(frame_bgr))
        if len(self.buf) < self.buf.maxlen or t_seconds - self.last_t < self.stride_s - 1e-6:
            return None
        self.last_t = t_seconds
        return self.score_stack(self.make_stack())

    def is_anomalous(self, p):
        return p is not None and p >= self.threshold
