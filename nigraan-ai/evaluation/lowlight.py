"""SC-4 — does low-light enhancement lift F1 on genuinely dark footage by ≥ 40 %?

    python -m evaluation.lowlight --truth dark_truth.jsonl \
        --off pred_off.jsonl --on pred_on.jsonl [--merge-fight-assault]

**The protocol is `EVAL_PLAN.md` §6a**, pre-registered before any low-light
result existed. This module is its arithmetic, and nothing else:

1. Both prediction sets come from `nigraan-backend`'s replay tool
   (`python -m app.pipeline.replay ... --low-light off|on`), the deployed
   cascade on the same files with the toggle the only difference.
2. Each set is matched against the same ground truth with §1's rule —
   `matching.match`, ±5 s, one-to-one, greedy by start — **per video**, since
   two videos' clocks are unrelated and an event in one cannot match the other.
   Per-class counts are then summed across videos.
3. The headline is §1.5's weighted F1 for each, and SC-4's figure is the
   **relative** lift `(F1_on − F1_off) / F1_off`. Target ≥ 0.40.

**`UNCLASSIFIED`, `Intrusion` and `CAMERA_OFFLINE` are excluded** exactly as §1.3
excludes them, and `UNCLASSIFIED` predictions are reported separately as
*detected-but-unnamed* — enhancement that turns misses into unnamed alerts is a
real effect, and the strict F1 alone would hide it.

**`--merge-fight-assault`** scores Fighting and Assault as one class, which is
what the deployed Tier-2 v4 can actually distinguish (drift D61). It is a flag,
not a default, and the report says when it was used: a number computed under a
merged label set is not comparable to one that was not.

**An F1_off of zero has no relative lift.** It is reported as `undefined`,
never as infinity or as a pass — a baseline that detects nothing in the dark is
a finding in itself, and SC-4's ratio cannot be computed from it.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from evaluation.matching import ClassScore, Event, MatchReport, match

SC4_TARGET = 0.40

#: §1.3's exclusions.
EXCLUDED = {"Intrusion", "CAMERA_OFFLINE", "UNCLASSIFIED"}


@dataclass(slots=True)
class SetScore:
    report: MatchReport
    unnamed: int = 0
    videos: int = 0

    @property
    def weighted_f1(self) -> float:
        return self.report.weighted_f1


@dataclass(slots=True)
class LowLightResult:
    off: SetScore
    on: SetScore
    merged_fight_assault: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def lift(self) -> float | None:
        """Relative F1 lift, or `None` when the baseline is zero."""
        base = self.off.weighted_f1
        if base == 0:
            return None
        return (self.on.weighted_f1 - base) / base

    @property
    def passes(self) -> bool | None:
        lift = self.lift
        return None if lift is None else lift >= SC4_TARGET

    def summary(self) -> str:
        lift = self.lift
        lines = [
            "SC-4 low-light lift (EVAL_PLAN §6a)"
            + (" — Fighting and Assault MERGED (D61)" if self.merged_fight_assault else ""),
            f"  videos: {self.off.videos}   ground-truth events: {self.off.report.support}",
            f"  weighted F1, enhancement off: {self.off.weighted_f1:.3f}"
            f"   (detected-but-unnamed: {self.off.unnamed})",
            f"  weighted F1, enhancement on:  {self.on.weighted_f1:.3f}"
            f"   (detected-but-unnamed: {self.on.unnamed})",
            "  relative lift: "
            + ("undefined — the baseline scores 0" if lift is None else f"{lift:+.1%}")
            + f"   target ≥ {SC4_TARGET:.0%}  →  "
            + {None: "CANNOT BE COMPUTED", True: "PASS", False: "MISS"}[self.passes],
        ]
        lines += [f"  note: {n}" for n in self.notes]
        return "\n".join(lines)


def _label(raw: str, merge: bool) -> str:
    return "Fighting" if merge and raw == "Assault" else raw


def load_events(path: Path, *, merge: bool) -> dict[str, list[tuple[Event, str]]]:
    """JSONL → per-video lists of (event, original label)."""
    by_video: dict[str, list[tuple[Event, str]]] = defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        label = _label(str(row["label"]), merge)
        by_video[str(row["video"])].append(
            (Event(label, float(row["start"]), float(row["end"])), str(row["label"]))
        )
    return by_video


def score(
    predictions: dict[str, list[tuple[Event, str]]],
    truth: dict[str, list[tuple[Event, str]]],
) -> SetScore:
    totals: dict[str, ClassScore] = {}
    pairs = []
    unnamed = 0
    for video in sorted(set(truth) | set(predictions)):
        preds = [e for e, _ in predictions.get(video, [])]
        unnamed += sum(1 for e in preds if e.label == "UNCLASSIFIED")
        preds = [e for e in preds if e.label not in EXCLUDED]
        actual = [e for e, _ in truth.get(video, []) if e.label not in EXCLUDED]
        report = match(preds, actual)
        pairs += report.pairs
        for label, c in report.classes.items():
            t = totals.setdefault(label, ClassScore(label=label))
            t.true_positives += c.true_positives
            t.false_positives += c.false_positives
            t.false_negatives += c.false_negatives
    return SetScore(
        report=MatchReport(classes=totals, pairs=pairs), unnamed=unnamed, videos=len(truth)
    )


def evaluate(truth: Path, off: Path, on: Path, *, merge: bool = False) -> LowLightResult:
    gt = load_events(truth, merge=merge)
    result = LowLightResult(
        off=score(load_events(off, merge=merge), gt),
        on=score(load_events(on, merge=merge), gt),
        merged_fight_assault=merge,
    )
    unknown = set(load_events(off, merge=merge)) - set(gt)
    if unknown:
        result.notes.append(
            f"{len(unknown)} video(s) predicted on have no ground truth — their predictions "
            "count as false positives"
        )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SC-4 low-light F1 lift")
    parser.add_argument("--truth", type=Path, required=True)
    parser.add_argument("--off", type=Path, required=True)
    parser.add_argument("--on", type=Path, required=True)
    parser.add_argument("--merge-fight-assault", action="store_true")
    args = parser.parse_args(argv)
    result = evaluate(args.truth, args.off, args.on, merge=args.merge_fight_assault)
    print(result.summary())
    print("\nenhancement off\n" + result.off.report.table())
    print("\nenhancement on\n" + result.on.report.table())
    return 0 if result.passes else 1


if __name__ == "__main__":
    raise SystemExit(main())
