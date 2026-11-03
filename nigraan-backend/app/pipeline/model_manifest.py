"""The trained models' own configuration files — tasks 5.2/5.3/5.4.

**Each Kaggle export ships the recipe it was trained with**, and this module
reads it rather than assuming one:

    models/tier1/tier1_v3.onnx              + preprocessing.json
    models/tier2/tier2_videomae_fp32.onnx   + tier2_config.json

An `.onnx` graph records tensor shapes and nothing about what to put in them —
which frame rate the motion stack was built at, which temporal offsets, which
gain, whether normalisation is inside the graph, which output index is
`Robbery`. Every one of those, guessed wrong, gives a model that loads, runs,
returns confident numbers and is wrong on every frame. So the numbers come from
the files the training notebooks wrote, and the reference implementations they
shipped beside them (`nigraan-ai/tier1_backend/tier1_infer.py`,
`nigraan-ai/tier2_backend/tier2_infer.py`) are what
`tests/test_model_parity.py` checks this package's preprocessing against,
array for array.

**What is refused at load.** A Tier-2 label that does not map to one of the
four learned classes — `Intrusion` above all (BDR-003), or `Normal` — or a
Tier-1 recipe with no offsets. The factory then keeps the stub and says why.

**`Fight/Assault` is mapped to `Fighting`** — drift **D61**. The v4 model
merges two of FR-M03-06's four classes into one output; the incident records
`Fighting` and the event's `modality` carries the model's own label, so
nothing about the merge is hidden.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

#: FR-M03-06's learned classes, as the stored `CrimeClass` values.
LEARNED_CLASSES = ("Fighting", "Assault", "Robbery", "Shooting")

#: How a model's own label becomes one of `LEARNED_CLASSES`. Identity for the
#: four, plus the merged label the v4 Tier-2 emits (D61).
LABEL_MAP = {
    **{name: name for name in LEARNED_CLASSES},
    "Fight/Assault": "Fighting",
}

#: **Tier-2 v5's fourth output: nothing criminal is happening.** Not a crime
#: class and never an incident class, so it maps to no `CrimeClass`: the
#: classifier reports it, the learned path logs it as "normal", and nobody is
#: alerted (D66). A v4 bundle without it loads unchanged.
NORMAL_LABEL = "Normal"

TIER1_CONFIG_NAME = "preprocessing.json"
TIER2_CONFIG_NAME = "tier2_config.json"


@dataclass(frozen=True, slots=True)
class Tier1Recipe:
    """How the Tier-1 motion stack is built — `preprocessing.json["recipe"]`.

    Each channel is `clip(|g_t − g_(t−o)| × gain, 0, 255)` for one offset `o`,
    where `g` is a greyscale frame resampled to `target_fps` by timestamp,
    resized to `pre_size` (area), then to `size` (linear), then blurred.
    """

    target_fps: float
    offsets: tuple[int, ...]
    gain: float
    blur: int
    pre_size: int
    size: int
    #: The calibrated operating point: the highest threshold reaching recall
    #: ≥ 0.95 on validation (FR-M03-13). Reported at boot against
    #: `ai_config.tier1_confidence`, which is what the pipeline applies.
    threshold: float
    #: Seconds between scores. The reference screener scores at most every
    #: 0.5 s; the validation numbers were measured that way.
    stride_s: float = 0.5
    model: str = "unversioned"
    #: ImageNet normalisation is inside the v3 graph, so input is `/255` only.
    normalised_in_graph: bool = True

    def __post_init__(self) -> None:
        if not self.offsets or min(self.offsets) < 1:
            raise ValueError(f"Tier-1 recipe needs positive frame offsets, got {self.offsets}")
        if self.target_fps <= 0:
            raise ValueError(f"target_fps must be positive, got {self.target_fps}")
        if len(self.offsets) != 3:
            raise ValueError(f"the stack has three channels; recipe lists {self.offsets}")

    @property
    def history(self) -> int:
        """Frames held: the largest offset, plus the current one."""
        return max(self.offsets) + 1


@dataclass(frozen=True, slots=True)
class Tier2Config:
    """How Tier-2 sees a clip — `tier2_config.json`."""

    labels: tuple[str, ...]
    #: `labels` mapped through `LABEL_MAP`, index for index.
    classes: tuple[str, ...]
    extract_fps: float
    num_frames: int
    frame_stride: int
    store_short_side: int
    img_size: int
    mean: tuple[float, float, float]
    std: tuple[float, float, float]
    person_crop: bool
    crop_margin: float
    crop_min_frac: float
    person_conf: float
    eval_windows: int
    #: Below this mean top-class probability the model is saying "nothing
    #: clearly criminal" — published as `UNCLASSIFIED` (FR-M03-17).
    uncertain_below: float
    model: str = "unversioned"

    @property
    def window_frames(self) -> int:
        """Stored frames one window spans: 16 at stride 2 is 31, ~3.9 s at 8 fps."""
        return (self.num_frames - 1) * self.frame_stride + 1


def config_beside(weights: Path, name: str) -> Path:
    return weights.parent / name


def load_tier1_recipe(weights: Path) -> Tier1Recipe:
    path = config_beside(weights, TIER1_CONFIG_NAME)
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} is missing — Tier-1's motion-stack recipe is model-specific, and a "
            "stack built any other way is a different input to the one it was trained on"
        )
    raw = json.loads(path.read_text(encoding="utf-8"))
    recipe = raw.get("recipe") or {}
    try:
        return Tier1Recipe(
            target_fps=float(recipe["target_fps"]),
            offsets=tuple(int(o) for o in recipe["offsets"]),
            gain=float(recipe["gain"]),
            blur=int(recipe.get("blur", 0)),
            pre_size=int(recipe.get("pre_size", recipe["size"])),
            size=int(recipe["size"]),
            threshold=float(raw["threshold"]),
            stride_s=float(raw.get("stride_s", 0.5)),
            model=str(raw.get("model", "unversioned")),
        )
    except KeyError as missing:
        raise ValueError(f"{path} has no {missing} — cannot rebuild the training input") from None


def load_tier2_config(weights: Path) -> Tier2Config:
    path = config_beside(weights, TIER2_CONFIG_NAME)
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing — Tier-2's preprocessing is model-specific")
    raw = json.loads(path.read_text(encoding="utf-8"))
    labels = tuple(str(c) for c in raw["classes"])

    unknown = [label for label in labels if label not in LABEL_MAP and label != NORMAL_LABEL]
    if unknown:
        # BDR-003: Intrusion is a rule, never a model output. Anything else
        # unmapped would be a class the incident table cannot hold.
        raise ValueError(
            f"Tier-2 labels {unknown} map to none of {LEARNED_CLASSES} (FR-M03-06, BDR-003)"
        )
    classes = tuple(LABEL_MAP.get(label, NORMAL_LABEL) for label in labels)
    if len(set(classes)) != len(classes):
        raise ValueError(f"two Tier-2 outputs map to the same class: {labels} → {classes}")

    p = raw["preprocessing"]
    return Tier2Config(
        labels=labels,
        classes=classes,
        extract_fps=float(p["extract_fps"]),
        num_frames=int(p["num_frames"]),
        frame_stride=int(p["frame_stride"]),
        store_short_side=int(p["store_short_side"]),
        img_size=int(p["img_size"]),
        mean=tuple(float(v) for v in p["mean"]),  # type: ignore[arg-type]
        std=tuple(float(v) for v in p["std"]),  # type: ignore[arg-type]
        person_crop=bool(p.get("person_crop", False)),
        crop_margin=float(p.get("crop_margin", 0.0)),
        crop_min_frac=float(p.get("crop_min_frac", 0.0)),
        person_conf=float(p.get("person_conf", 0.0)),
        eval_windows=int(p.get("eval_windows", 1)),
        uncertain_below=float(raw.get("uncertain_below", 0.0)),
        model=str(raw.get("model", "unversioned")),
    )


__all__ = [
    "LABEL_MAP",
    "NORMAL_LABEL",
    "LEARNED_CLASSES",
    "TIER1_CONFIG_NAME",
    "TIER2_CONFIG_NAME",
    "Tier1Recipe",
    "Tier2Config",
    "load_tier1_recipe",
    "load_tier2_config",
]
