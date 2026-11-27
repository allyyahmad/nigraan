"""What different alert rules would have shown, on a pipeline replay's escalations.

    python alert_policy.py replay.jsonl

The basis of decision D66 (`docs/IMPLEMENTATION_PLAN.md`): Tier-2's confidence
on right answers against wrong ones, and the effect of the alert / HIGH
thresholds on crimes caught and alerts on normal footage. **Tuned on the same
eight clips it is checked on**, so an operating point to confirm, not a result.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ground_truth import GROUND_TRUTH, NORMAL_SECONDS, truth_for  # noqa: E402


def quantile(xs: list[float], q: float) -> float:
    return xs[int(q * (len(xs) - 1))] if xs else float("nan")


def main(path: str) -> None:
    events = [json.loads(line) for line in open(path, encoding="utf-8")]
    for e in events:
        e["v"] = e["video"].removesuffix(".mp4")
        e["truth"] = truth_for(e["v"], e["start"], e["end"])

    def named(e):
        return e["label"] != "UNCLASSIFIED"

    right = sorted(e["confidence"] for e in events if e["truth"] and e["label"] == e["truth"][2])
    wrong = sorted(
        e["confidence"]
        for e in events
        if named(e) and (e["truth"] is None or e["label"] != e["truth"][2])
    )
    print(
        f"right class: n={len(right)} median {quantile(right, 0.5):.2f}, 25th percentile {quantile(right, 0.25):.2f}"
    )
    print(
        f"wrong / normal: n={len(wrong)} median {quantile(wrong, 0.5):.2f}, 75th percentile {quantile(wrong, 0.75):.2f}"
    )

    n = sum(len(g) for g in GROUND_TRUTH.values())
    minutes = sum(NORMAL_SECONDS.values()) / 60

    def run(name, shown, high):
        crimes, false_alarms, false_high = {}, 0, 0
        for e in events:
            if not shown(e):
                continue
            if e["truth"] is None:
                false_alarms += 1
                false_high += bool(high(e))
                continue
            c = crimes.setdefault((e["v"], e["truth"]), {"right": False, "high": False})
            ok = e["label"] == e["truth"][2]
            c["right"] |= ok
            c["high"] |= ok and bool(high(e))
        print(
            f"{name:52} named right {sum(c['right'] for c in crimes.values())}/{n}, "
            f"HIGH & right {sum(c['high'] for c in crimes.values())}/{n} | on normal footage "
            f"{false_alarms} ({false_alarms / minutes:.1f}/min), {false_high} of them HIGH"
        )

    run(
        "SRS FR-M06-02: everything shown, HIGH >= 0.90",
        lambda e: e["confidence"] >= 0.60 or not named(e),
        lambda e: named(e) and e["confidence"] >= 0.90,
    )
    for alert, high in ((0.60, 0.80), (0.65, 0.80), (0.65, 0.85), (0.70, 0.85), (0.75, 0.85)):
        run(
            f"D66-style: named only, alert >= {alert:.2f}, HIGH >= {high:.2f}",
            lambda e, a=alert: named(e) and e["confidence"] >= a,
            lambda e, h=high: e["confidence"] >= h,
        )


if __name__ == "__main__":
    main(sys.argv[1])
