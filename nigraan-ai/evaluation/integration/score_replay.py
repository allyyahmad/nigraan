"""Score a pipeline replay against the demo clips' ground truth.

    cd nigraan-backend
    python -m app.pipeline.replay ../nigraan-ai/testing-vedios/test*.mp4 --low-light on --out replay.jsonl
    python ../nigraan-ai/evaluation/integration/score_replay.py replay.jsonl [more.jsonl ...]

Each replay line is one escalation with Tier-2's answer (`app/pipeline/replay.py`).
"""

from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ground_truth import GROUND_TRUTH, truth_for  # noqa: E402


def score(path: str) -> None:
    events = [json.loads(line) for line in open(path, encoding="utf-8")]
    tally: collections.Counter[str] = collections.Counter()
    per_event: dict[tuple, list[str]] = {}
    for e in events:
        video = e["video"].removesuffix(".mp4")
        hit = truth_for(video, e["start"], e["end"])
        if hit is None:
            tally["false alarm"] += 1
            continue
        per_event.setdefault((video, hit), []).append(e["label"])
        if e["label"] == hit[2]:
            tally["correct"] += 1
        elif e["label"] == "UNCLASSIFIED":
            tally["unclassified"] += 1
        else:
            tally["wrong class"] += 1

    n_crimes = sum(len(v) for v in GROUND_TRUTH.values())
    named = {
        k: collections.Counter(label for label in labels if label != "UNCLASSIFIED").most_common(1)
        for k, labels in per_event.items()
    }
    right = sum(1 for (_, g), m in named.items() if m and m[0][0] == g[2])
    during = tally["correct"] + tally["wrong class"] + tally["unclassified"]
    print(f"\n{Path(path).name}")
    print(
        f"  crimes detected {len(per_event)}/{n_crimes}; most common named class right {right}/{n_crimes}"
    )
    print(
        f"  alerts during crimes {during}: correct {tally['correct']}, wrong class {tally['wrong class']}, "
        f"unclassified {tally['unclassified']}"
    )
    print(f"  alerts on normal footage: {tally['false alarm']}")
    for (video, g), m in sorted(named.items()):
        print(f"    {video} truth {g[2]:9} -> {m[0][0] if m else 'only unclassified'}")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        score(arg)
