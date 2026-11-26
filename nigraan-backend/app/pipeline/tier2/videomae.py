"""`VideoMAEClassifier` — the trained Tier-2 temporal classifier (v4), task 5.4.

    clip (8 fps, short side 256, person boxes)  →  (ModelCrimeClass, confidence)

**VideoMAE-base, fine-tuned, exported to ONNX** (FR-M03-06). It runs only on
escalations — the windows the K-of-N aggregator lets through — which is what
makes a transformer affordable on a CPU-only edge box at all.

**A line-for-line port of `nigraan-ai/tier2_backend/tier2_infer.py`**, the
reference the training notebook shipped: `eval_starts`, `window_indices`,
`window_crop` and `make_input` are the same arithmetic, including PIL's
bilinear resize — which antialiases on downscale where OpenCV's does not, so
swapping it for `cv2.resize` would hand the model differently blurred crops.
`tests/test_model_parity.py` asserts the tensors match the reference's.

**Three outputs, not four — drift D61.** The v4 head merges Fighting and
Assault into `Fight/Assault`; `model_manifest.LABEL_MAP` maps it to `Fighting`
and the model's own label travels in the event's `modality`.

**Uncertain is not a class.** The model was trained to spread probability evenly
on ordinary footage, so a top-class probability below `uncertain_below` means
"nothing clearly criminal". `Tier2Budget` publishes that as `UNCLASSIFIED`
(FR-M03-17) — the operator sees *"Unclassified anomaly — review footage"*,
which is exactly what the model is saying.

**Timeouts are the caller's.** An ONNX Runtime `run()` cannot be interrupted,
so FR-M03-17's budget is enforced by `Tier2Budget` around `classify()`.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.core.config import settings
from app.pipeline.model_manifest import NORMAL_LABEL, Tier2Config, load_tier2_config
from app.pipeline.tier2.base import ModelCrimeClass
from app.pipeline.tier2.clip_buffer import ResampledClipBuffer, Tier2Clip

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Tier2Result:
    #: `None` when the winning output is v5's Normal: nothing criminal.
    crime_class: ModelCrimeClass | None
    #: The model's own label for the winning output — `Fight/Assault`, say.
    label: str
    confidence: float
    uncertain: bool
    probs: dict[str, float]
    n_windows: int


class VideoMAEClassifier:
    """The `Tier2Classifier` backed by the exported VideoMAE fine-tune.

    One per process, shared across cameras behind `Tier2Budget`'s lock.
    """

    #: Tells `LearnedPath` to feed this classifier's buffer Bouncer 2's boxes.
    uses_person_boxes = True

    def __init__(self, weights: Path, *, config: Tier2Config | None = None) -> None:
        import onnxruntime as ort

        self.config = config or load_tier2_config(weights)
        # `None` for v5's Normal output, which is no crime class (NORMAL_LABEL).
        self._classes = tuple(
            None if c == NORMAL_LABEL else ModelCrimeClass(c) for c in self.config.classes
        )
        self._mean = np.asarray(self.config.mean, np.float32)
        self._std = np.asarray(self.config.std, np.float32)
        self.eval_windows = max(1, settings.TIER2_EVAL_WINDOWS)

        options = ort.SessionOptions()
        options.intra_op_num_threads = settings.TIER2_INTRA_OP_THREADS
        # Sleep between jobs: idle spinning took cores from Tier-2 (D67).
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )
        model_input = self._session.get_inputs()[0]
        self._input_name = model_input.name
        shape = model_input.shape
        if len(shape) != 5 or shape[1] != self.config.num_frames or shape[2] != 3:
            raise ValueError(
                f"Tier-2 expects (N, {self.config.num_frames}, 3, H, W); the graph takes {shape}"
            )
        outputs = self._session.get_outputs()[0].shape
        if isinstance(outputs[-1], int) and outputs[-1] != len(self._classes):
            raise ValueError(
                f"the graph has {outputs[-1]} outputs but the config lists "
                f"{len(self._classes)} classes"
            )

        # One inference now, so the first real escalation after a start does not
        # pay ONNX Runtime's first-run cost inside its budget (D71).
        warm = time.monotonic()
        self._session.run(
            None,
            {
                self._input_name: np.zeros(
                    (1, self.config.num_frames, 3, self.config.img_size, self.config.img_size),
                    np.float32,
                )
            },
        )
        log.info("Tier-2 warmed up in %.0f ms", (time.monotonic() - warm) * 1000)

        log.info(
            "IMPL=videomae — Tier-2 %s loaded from %s (%d frames at stride %d, %g fps, "
            "%d window(s), labels %s → %s, uncertain below %.3f)",
            self.config.model,
            weights.name,
            self.config.num_frames,
            self.config.frame_stride,
            self.config.extract_fps,
            self.eval_windows,
            list(self.config.labels),
            list(self.config.classes),
            self.config.uncertain_below,
        )
        if self.eval_windows != self.config.eval_windows:
            log.warning(
                "Tier-2 evaluates %d window(s) per escalation; validation averaged %d. "
                "Fewer windows fit the latency budget and are not what was measured (D62)",
                self.eval_windows,
                self.config.eval_windows,
            )

    @property
    def impl_name(self) -> str:
        return "videomae"

    @property
    def model_version(self) -> str:
        return self.config.model

    @property
    def uncertain_below(self) -> float:
        return self.config.uncertain_below

    def make_clip_buffer(self) -> ResampledClipBuffer:
        """A per-camera buffer holding exactly what `eval_windows` windows need."""
        cfg = self.config
        # Each extra window needs more history; spacing them like the reference
        # does over its 8 s buffer means one window per ~second of extra footage.
        history = cfg.window_frames + (self.eval_windows - 1) * int(round(cfg.extract_fps))
        return ResampledClipBuffer(cfg, history_frames=history)

    def classify(
        self, clip: Tier2Clip, clip_key: str | None = None
    ) -> tuple[ModelCrimeClass, float]:
        """The Protocol's view: winning class and its mean probability."""
        result = self.classify_detailed(clip)
        return result.crime_class, result.confidence

    def classify_detailed(self, clip: Tier2Clip) -> Tier2Result:
        """`tier2_infer.Tier2Classifier._classify_stored`, on a pipeline clip."""
        if not isinstance(clip, Tier2Clip) or len(clip) == 0:
            raise ValueError("VideoMAEClassifier needs a non-empty Tier2Clip")
        tensor = build_batch(clip, self.config, self.eval_windows)
        z = self._session.run(None, {self._input_name: tensor})[0].astype(np.float64)
        p = np.exp(z - z.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        mean = p.mean(0)
        k = int(mean.argmax())
        return Tier2Result(
            crime_class=self._classes[k],
            label=self.config.labels[k],
            confidence=float(mean[k]),
            uncertain=bool(mean[k] < self.config.uncertain_below),
            probs={label: float(v) for label, v in zip(self.config.labels, mean, strict=True)},
            n_windows=int(tensor.shape[0]),
        )


# ── the reference's preprocessing, as free functions ──────────────────────────


def eval_starts(n: int, n_windows: int, window_frames: int) -> list[int]:
    max_start = max(0, n - window_frames)
    if max_start == 0:
        return [0]
    return sorted(set(np.linspace(0, max_start, n_windows).round().astype(int).tolist()))


def window_indices(n: int, start: int, num_frames: int, stride: int) -> list[int]:
    return [min(start + j * stride, n - 1) for j in range(num_frames)]


def window_crop(boxes_per_frame, width: int, height: int, cfg: Tier2Config):
    """The square around every person in the window, with margin — or the frame."""
    bs = [b for fr in boxes_per_frame if fr for b in fr] if cfg.person_crop else []
    if not bs:
        return (0.0, 0.0, float(width), float(height))
    b = np.asarray(bs, dtype=np.float32)
    x1, y1, x2, y2 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    side = max(x2 - x1, y2 - y1) * (1 + 2 * cfg.crop_margin)
    side = max(side, cfg.crop_min_frac * min(width, height))
    cw, ch = min(side, width), min(side, height)
    x0 = float(np.clip(cx - cw / 2, 0, width - cw))
    y0 = float(np.clip(cy - ch / 2, 0, height - ch))
    return (x0, y0, x0 + cw, y0 + ch)


def make_input(stored16, box, cfg: Tier2Config) -> np.ndarray:
    """(16, 3, 224, 224) float32: BGR → RGB, crop, PIL bilinear, ImageNet norm."""
    from PIL import Image

    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x1, y1 = max(x1, x0 + 1), max(y1, y0 + 1)
    size = cfg.img_size
    arr = []
    for f in stored16:
        im = Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)).crop((x0, y0, x1, y1))
        arr.append(np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0)
    mean = np.asarray(cfg.mean, np.float32)
    std = np.asarray(cfg.std, np.float32)
    x = (np.stack(arr) - mean) / std
    return np.ascontiguousarray(x.transpose(0, 3, 1, 2), dtype=np.float32)


def build_batch(clip: Tier2Clip, cfg: Tier2Config, n_windows: int) -> np.ndarray:
    """One (16, 3, 224, 224) input per evaluation window, stacked."""
    n = len(clip)
    height, width = clip.frames[0].shape[:2]
    xs = []
    for start in eval_starts(n, n_windows, cfg.window_frames):
        idxs = window_indices(n, start, cfg.num_frames, cfg.frame_stride)
        box = window_crop([clip.boxes[j] for j in idxs], width, height, cfg)
        xs.append(make_input([clip.frames[j] for j in idxs], box, cfg))
    return np.stack(xs)


__all__ = [
    "Tier2Result",
    "VideoMAEClassifier",
    "build_batch",
    "eval_starts",
    "make_input",
    "window_crop",
    "window_indices",
]
