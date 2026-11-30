"""The held-out UCF-Crime split of EVAL_PLAN.md section 2.1, shared by both training notebooks.

The 290 annotated UCF-Crime videos are partitioned once: about 70 % UCF-train, about 30 %
UCF-eval, stratified by class. **Nothing is ever trained on UCF-eval**, in either tier.

The split is a pure function of the video ids and a seed, so both notebooks compute the same
one from the same annotation CSV, whatever the row order. It is written to `ucf_split.csv`;
commit that file and attach it to later runs, where it is loaded and never redrawn.

**Limit.** The unit is the source video. UCF-Crime does not say which videos share a camera,
so two videos of one scene can still fall on different sides.

This file is pasted into the notebooks by their builders, so it imports only the standard
library and pandas.
"""

from __future__ import annotations

import hashlib
import re

import pandas as pd

EVAL_FRACTION = 0.30
SPLIT_SEED = 2026

_VIDEO_KEY = re.compile(r"([A-Za-z]+?)_?(\d{3})")


def video_key(video_id: str) -> str:
    """`'robbery014_x264'` -> `'Robbery014'`. The one spelling both notebooks join on."""
    found = _VIDEO_KEY.search(str(video_id))
    if not found:
        raise ValueError(f"not a UCF-Crime video id: {video_id!r}")
    return found.group(1).capitalize() + found.group(2)


def annotated_videos(annotation_csv: str) -> list[str]:
    """Every video with at least one `annotated` row, sorted, in `video_key` spelling."""
    rows = pd.read_csv(annotation_csv)
    rows.columns = [c.strip().lower() for c in rows.columns]
    rows = rows[rows["status"].astype(str).str.strip().str.lower() == "annotated"]
    return sorted({video_key(v) for v in rows["video_id"]})


def make_split(
    videos: list[str], eval_fraction: float = EVAL_FRACTION, seed: int = SPLIT_SEED
) -> dict[str, str]:
    """`{video: 'train' | 'eval'}`, stratified by the class in the video's name."""
    by_class: dict[str, list[str]] = {}
    for video in sorted(set(videos)):
        by_class.setdefault(video[:-3], []).append(video)
    split: dict[str, str] = {}
    for _, members in sorted(by_class.items()):
        # A hash order, not `random`: identical on every machine and library version.
        ordered = sorted(members, key=lambda v: hashlib.sha256(f"{seed}:{v}".encode()).hexdigest())
        n_eval = max(1, round(len(ordered) * eval_fraction)) if len(ordered) > 1 else 0
        for i, video in enumerate(ordered):
            split[video] = "eval" if i < n_eval else "train"
    return split


def fingerprint(split: dict[str, str]) -> str:
    """Twelve hex characters naming a split. Two runs that print the same one agree."""
    text = ";".join(f"{v}={s}" for v, s in sorted(split.items()))
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def load_or_make_split(
    annotation_csv: str, frozen_csv: str | None = None, out_csv: str | None = None
) -> dict[str, str]:
    """The frozen split if one is attached, otherwise a fresh one. Written to `out_csv`.

    A frozen split is authoritative. A video annotated *after* it was drawn goes to
    `train`: adding it to `eval` would change the test set between two models.
    """
    videos = annotated_videos(annotation_csv)
    if frozen_csv:
        frozen = pd.read_csv(frozen_csv)
        split = dict(zip(frozen["video"], frozen["split"], strict=True))
        new = [v for v in videos if v not in split]
        if new:
            print(f"NOTE: {len(new)} videos are newer than the frozen split; added to train.")
        split.update({v: "train" for v in new})
        print(f"UCF split: loaded {frozen_csv}")
    else:
        split = make_split(videos)
        print("UCF split: drawn now (attach ucf_split.csv to later runs to freeze it)")
    counts: dict[tuple[str, str], int] = {}
    for video, side in split.items():
        counts[(video[:-3], side)] = counts.get((video[:-3], side), 0) + 1
    for name in sorted({c for c, _ in counts}):
        print(
            f"   {name:10s} train {counts.get((name, 'train'), 0):4d}   "
            f"eval {counts.get((name, 'eval'), 0):4d}"
        )
    frozen_part = {v: s for v, s in split.items() if s == "eval"}
    print(f"   eval-set fingerprint: {fingerprint(frozen_part)} (must match in both notebooks)")
    if out_csv:
        pd.DataFrame(sorted(split.items()), columns=["video", "split"]).to_csv(out_csv, index=False)
        print(f"   saved {out_csv}")
    return split
