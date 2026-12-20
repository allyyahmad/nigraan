"""Tier-1 measured by what it costs Tier-2 (review items 2.3 and 3.8).

A mixed-dataset AUC does not say how often Tier-2 is woken for nothing. This does: it replays
the backend's K-of-N window over each video's scores and reports

- **event recall**: events with at least one escalation while they happen (or just after);
- **ordinary minutes escalated**: the share of minutes of ordinary footage that woke Tier-2;
- **false escalations per camera hour**.

The threshold is the highest one that keeps the target recall *of the events the gates let
through*; events the gates drop before Tier-1 are reported separately as its ceiling.

The window mirrors `nigraan-backend/app/pipeline/tier1/aggregator.py` with the default
K=3, N=5 inside 15 s, cleared on escalation. Pasted into the Tier-1 notebook by its builder.
"""

from __future__ import annotations

from collections import deque

import numpy as np
import pandas as pd

K, N = 3, 5
WINDOW_S = 15.0
EVENT_GRACE_S = 5.0  # an escalation this soon after an event still counts for it
TARGET_EVENT_RECALL = 0.95


def escalations(times, scores, threshold: float, k: int = K, n: int = N) -> list[float]:
    """The moments the aggregator would escalate, for one camera's scores in time order."""
    window: deque = deque()
    out: list[float] = []
    for t, p in zip(times, scores, strict=True):
        window.append((t, p >= threshold))
        while window and (len(window) > n or t - window[0][0] > WINDOW_S):
            window.popleft()
        if sum(anomalous for _, anomalous in window) >= k:
            out.append(float(t))
            window.clear()
    return out


def prepare(frame: pd.DataFrame) -> list[tuple]:
    """Per video: sorted arrays, once, so a threshold sweep does not regroup every time.

    Needs `group`, `t`, `label` (1 event, 0 ordinary, -1 too close to an event to call),
    `scored` (passed the gates) and `p` (score; ignored where not scored).
    """
    videos = []
    for group, rows in frame.groupby("group", sort=True):
        rows = rows.sort_values("t")
        scored = rows["scored"].to_numpy(bool)
        videos.append(
            (
                group,
                rows["t"].to_numpy(float),
                rows["label"].to_numpy(int),
                rows["t"].to_numpy(float)[scored],
                rows["p"].to_numpy(float)[scored],
            )
        )
    return videos


def evaluate(videos: list[tuple], events: dict, threshold: float, stride_s: float) -> dict:
    """`events` is `{group: [(event_id, class, start_s, end_s), ...]}`."""
    found, reachable, per_class = 0, 0, {}
    total = 0
    minutes, hit_minutes = 0, 0
    false_alarms, ordinary_seconds = 0, 0.0
    flagged, ordinary_scored = 0, 0
    for group, t_all, labels, t_scored, p_scored in videos:
        fired = escalations(t_scored, p_scored, threshold)
        for _, cls, start, end in events.get(group, []):
            total += 1
            can = int(((t_scored >= start) & (t_scored <= end + EVENT_GRACE_S)).sum()) >= K
            hit = any(start <= t <= end + EVENT_GRACE_S for t in fired)
            reachable += can
            found += hit and can
            row = per_class.setdefault(cls, [0, 0, 0])
            row[0] += 1
            row[1] += can
            row[2] += hit
        ordinary = t_all[labels == 0]
        if len(ordinary):
            spans = set((ordinary // 60).astype(int).tolist())
            minutes += len(spans)
            ordinary_set = set(np.round(ordinary, 2).tolist())
            false_here = [t for t in fired if round(t, 2) in ordinary_set]
            false_alarms += len(false_here)
            hit_minutes += len({int(t // 60) for t in false_here} & spans)
            ordinary_seconds += len(ordinary) * stride_s
            mask = np.isin(np.round(t_scored, 2), np.round(ordinary, 2))
            ordinary_scored += int(mask.sum())
            flagged += int((p_scored[mask] >= threshold).sum())
    return {
        "threshold": float(threshold),
        "events": total,
        "events_reachable": reachable,
        "gate_ceiling": reachable / total if total else float("nan"),
        "event_recall": sum(r[2] for r in per_class.values()) / total if total else float("nan"),
        "reachable_recall": found / reachable if reachable else float("nan"),
        "ordinary_minutes": minutes,
        "ordinary_minutes_escalated": hit_minutes / minutes if minutes else float("nan"),
        "false_escalations_per_hour": (
            false_alarms / (ordinary_seconds / 3600) if ordinary_seconds else float("nan")
        ),
        "ordinary_stacks_flagged": flagged / ordinary_scored if ordinary_scored else float("nan"),
        "per_class": {
            c: {"events": r[0], "reachable": r[1], "detected": r[2]} for c, r in per_class.items()
        },
    }


THRESHOLDS = np.round(np.concatenate([np.arange(0.99, 0.009, -0.01), [0.005, 0.002, 0.001]]), 3)


def choose_threshold(
    videos: list[tuple], events: dict, stride_s: float, target: float = TARGET_EVENT_RECALL
) -> dict:
    """The highest threshold that keeps `target` recall of the reachable events.

    When none does, the one with the best recall, marked `target_met: False`.
    """
    best = None
    for threshold in THRESHOLDS:
        result = evaluate(videos, events, threshold, stride_s)
        if result["reachable_recall"] >= target:
            return {**result, "target_met": True}
        if best is None or result["reachable_recall"] > best["reachable_recall"]:
            best = result
    return {**best, "target_met": False}


def rank(result: dict) -> tuple:
    """Smaller is better: meet the recall target first, then wake Tier-2 least."""
    if not result["target_met"]:
        return (1, -result["reachable_recall"], result["ordinary_minutes_escalated"])
    return (0, result["ordinary_minutes_escalated"], result["false_escalations_per_hour"])


def describe(title: str, result: dict) -> str:
    lines = [
        f"=== {title} (threshold {result['threshold']:.3f}, K={K} of N={N}) ===",
        f"  events: {result['events']}, reachable through the gates: {result['events_reachable']}"
        f" ({result['gate_ceiling']:.1%})",
        f"  event recall {result['event_recall']:.1%} of all | "
        f"{result['reachable_recall']:.1%} of reachable",
        f"  ORDINARY MINUTES ESCALATED: {result['ordinary_minutes_escalated']:.1%} "
        f"of {result['ordinary_minutes']} minutes",
        f"  false escalations per camera hour: {result['false_escalations_per_hour']:.1f}",
        f"  ordinary stacks over threshold: {result['ordinary_stacks_flagged']:.1%}",
    ]
    for cls, row in sorted(result["per_class"].items()):
        lines.append(
            f"    {cls:10s} detected {row['detected']:3d} of {row['events']:3d} "
            f"(reachable {row['reachable']})"
        )
    return "\n".join(lines)
