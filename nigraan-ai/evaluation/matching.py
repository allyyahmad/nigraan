"""Event-level matching — SRS Chapter 9.1, task 5.7.

> A predicted event is a **true positive** if its time interval overlaps a
> ground-truth event of the same class within a **±5-second tolerance**,
> matched **one-to-one**, greedily by start time. A ground-truth event may be
> matched by at most one prediction, and a prediction may match at most one
> ground-truth event. Unmatched predictions are **false positives**; unmatched
> ground-truth events are **false negatives**. Precision, recall and F1 are
> computed per class and reported weighted by ground-truth event count.

**Every accuracy figure in this project is computed here.** FR-M10-05 makes it
a MUST — *"not a frame-level accuracy"* — and states why in §9: crimes are
temporal events spanning hundreds of frames, so frame-level accuracy rewards a
model for being right about the quiet middle of a long clip and says almost
nothing about whether it caught the event.

**One-to-one is the clause that stops the number being gamed**, and it is the
one an implementation is most likely to get wrong by accident. Without it, a
model that emits twenty overlapping predictions across a single fight scores
twenty true positives and perfect recall. With it, one matches and the other
nineteen are false positives — which is what an operator experiences: one
event, twenty alerts.

**Greedy by start time is a choice the SRS makes, not the optimal one.** A
Hungarian assignment would maximise total matches and score marginally better;
the SRS specifies greedy-by-start because it is deterministic, reproducible by
hand from a table of timestamps, and cannot be accused of having been tuned.
This module implements the stated rule and not the better one — a metric nobody
can recompute is not falsifiable.

Pure Python, no dependencies. It is run by the evaluation harness and by
anybody checking a reported number against a CSV of timestamps.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: SRS §9.1. Not a tunable: changing it changes every number this project has
#: ever reported, so it is a constant here and a decision-log entry if it ever
#: moves.
TOLERANCE_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class Event:
    """One event on one camera: a class and a time interval, in seconds."""

    label: str
    start: float
    end: float

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f"event ends before it starts: {self.start} → {self.end}")

    def overlaps(self, other: Event, tolerance: float = TOLERANCE_SECONDS) -> bool:
        """Whether the intervals overlap once each is widened by `tolerance`.

        **Widening both ends, not just comparing start times.** A prediction
        that begins four seconds late but runs through the whole event is a
        detection; one that begins at the same moment and lasts a tenth of a
        second is arguably not. The SRS says *"its time interval overlaps"*,
        so the interval is what is compared.
        """
        return (self.start - tolerance) <= other.end and (self.end + tolerance) >= other.start


@dataclass(slots=True)
class ClassScore:
    """Precision, recall and F1 for one class."""

    label: str
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0

    @property
    def support(self) -> int:
        """Ground-truth event count — the weight §9.1 asks for."""
        return self.true_positives + self.false_negatives

    @property
    def precision(self) -> float:
        predicted = self.true_positives + self.false_positives
        return self.true_positives / predicted if predicted else 0.0

    @property
    def recall(self) -> float:
        return self.true_positives / self.support if self.support else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return (2 * p * r / (p + r)) if (p + r) else 0.0


@dataclass(slots=True)
class MatchReport:
    """The result of matching one prediction set against one ground truth."""

    classes: dict[str, ClassScore] = field(default_factory=dict)
    pairs: list[tuple[Event, Event]] = field(default_factory=list)
    tolerance: float = TOLERANCE_SECONDS

    @property
    def support(self) -> int:
        return sum(c.support for c in self.classes.values())

    @property
    def weighted_f1(self) -> float:
        """SC-1's headline number: F1 weighted by ground-truth event count.

        **Weighted, not macro.** A macro average gives a class with three
        examples the same say as one with three hundred, which on this dataset
        would let `Shooting` — rare and hard — dominate a figure meant to
        describe overall behaviour. §9.1 says weighted; this is that.
        """
        total = self.support
        if not total:
            return 0.0
        # Zero-support classes contribute nothing to either side of this sum,
        # so §1.5's "omitted from that set's weighted average" holds by
        # construction rather than by a filter somebody could forget.
        return sum(c.f1 * c.support for c in self.classes.values()) / total

    def table(self) -> str:
        """Per-class rows, because SC-1 asks for them reported per class.

        **A class with no ground-truth events reads `n/a`, never `0.000`** —
        `EVAL_PLAN.md` §1.5: *"a class that cannot appear cannot be failed"*.
        Printing zero puts a failing-looking number against a class the test
        set never contained, and somebody eventually averages it in. Its
        false positives are still shown: predicting a class that is not in
        the set is a real error, just not a recall failure.
        """
        rows = [f"{'class':<16}{'P':>8}{'R':>8}{'F1':>8}{'support':>9}{'FP':>6}"]
        for label in sorted(self.classes):
            score = self.classes[label]
            if score.support == 0:
                rows.append(
                    f"{label:<16}{'n/a':>8}{'n/a':>8}{'n/a':>8}"
                    f"{0:>9d}{score.false_positives:>6d}"
                )
                continue
            rows.append(
                f"{label:<16}{score.precision:>8.3f}{score.recall:>8.3f}"
                f"{score.f1:>8.3f}{score.support:>9d}{score.false_positives:>6d}"
            )
        rows.append(
            f"{'weighted':<16}{'':>8}{'':>8}{self.weighted_f1:>8.3f}{self.support:>9d}"
        )
        return "\n".join(rows)


def match(
    predictions: list[Event],
    truth: list[Event],
    *,
    tolerance: float = TOLERANCE_SECONDS,
) -> MatchReport:
    """Apply §9.1's rule. Returns per-class counts and the matched pairs.

    The pairs are returned as well as the counts because a number nobody can
    audit is not falsifiable: *which* prediction matched *which* ground-truth
    event is what somebody checking a reported F1 needs to see.
    """
    report = MatchReport(tolerance=tolerance)

    def score_for(label: str) -> ClassScore:
        return report.classes.setdefault(label, ClassScore(label=label))

    # Greedy by start time, per §9.1. Ties broken by end time then label so the
    # result is deterministic regardless of input order — two runs over the same
    # data must report the same number or the metric is not reproducible.
    ordered = sorted(predictions, key=lambda e: (e.start, e.end, e.label))
    remaining = sorted(truth, key=lambda e: (e.start, e.end, e.label))
    taken: set[int] = set()

    for prediction in ordered:
        chosen = None
        for index, actual in enumerate(remaining):
            if index in taken or actual.label != prediction.label:
                continue
            if prediction.overlaps(actual, tolerance):
                chosen = index
                break

        if chosen is None:
            score_for(prediction.label).false_positives += 1
        else:
            taken.add(chosen)
            score_for(prediction.label).true_positives += 1
            report.pairs.append((prediction, remaining[chosen]))

    for index, actual in enumerate(remaining):
        if index not in taken:
            score_for(actual.label).false_negatives += 1

    return report


__all__ = ["TOLERANCE_SECONDS", "ClassScore", "Event", "MatchReport", "match"]
