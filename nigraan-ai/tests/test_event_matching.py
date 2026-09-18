"""Event-level matching — SRS Chapter 9.1, task 5.7.

**Every accuracy figure this project reports is computed by the code under
test**, so these are written as a reader of `EVAL_PLAN.md` would check them:
small, hand-checkable cases where the right answer can be worked out from the
timestamps without running anything.

The two tests that matter most are the one-to-one ones. Without that clause a
model that emits twenty overlapping predictions across a single fight scores
twenty true positives and perfect recall — while an operator experiences one
event and twenty alerts.
"""

from __future__ import annotations

import pytest

from evaluation.matching import TOLERANCE_SECONDS, Event, match


def e(label: str, start: float, end: float) -> Event:
    return Event(label=label, start=start, end=end)


# ── the tolerance ─────────────────────────────────────────────────────────────


def test_an_exact_overlap_is_a_true_positive():
    report = match([e("Fighting", 10, 20)], [e("Fighting", 10, 20)])
    assert report.classes["Fighting"].true_positives == 1


def test_a_prediction_within_the_tolerance_still_matches():
    """±5 s. A prediction starting four seconds late is a detection, not a
    miss — the model is being asked to find an event, not to time it."""
    report = match([e("Fighting", 14, 24)], [e("Fighting", 10, 20)])
    assert report.classes["Fighting"].true_positives == 1


def test_a_prediction_outside_the_tolerance_does_not_match():
    """Twenty seconds after the event ended is a different event."""
    report = match([e("Fighting", 40, 50)], [e("Fighting", 10, 20)])
    score = report.classes["Fighting"]
    assert (score.true_positives, score.false_positives, score.false_negatives) == (0, 1, 1)


def test_the_tolerance_boundary_is_inclusive():
    """Exactly 5 s apart matches; the rule says *within* ±5 s."""
    assert match([e("Robbery", 25, 30)], [e("Robbery", 10, 20)]).classes["Robbery"].true_positives
    assert match([e("Robbery", 26, 30)], [e("Robbery", 10, 20)]).classes["Robbery"].false_positives


def test_the_documented_tolerance_is_five_seconds():
    assert TOLERANCE_SECONDS == 5.0


# ── one-to-one: the clause that stops the number being gamed ──────────────────


def test_twenty_predictions_over_one_event_score_one_true_positive():
    """**The test this rule exists for.**

    A model that fires repeatedly through a single fight would otherwise score
    twenty true positives and perfect recall. One matches; the other nineteen
    are false positives — which is what an operator actually experiences: one
    event, twenty alerts.
    """
    spam = [e("Fighting", 10 + i * 0.5, 20 + i * 0.5) for i in range(20)]
    score = match(spam, [e("Fighting", 10, 20)]).classes["Fighting"]

    assert score.true_positives == 1
    assert score.false_positives == 19
    assert score.recall == 1.0, "the event was found"
    assert score.precision == pytest.approx(0.05), "and the model cried wolf nineteen times"


def test_one_prediction_cannot_match_two_ground_truth_events():
    """A single long prediction spanning two real events detects one of them,
    not both. The other is a false negative — it was missed as an event even
    though its seconds were covered."""
    score = match([e("Fighting", 0, 100)], [e("Fighting", 10, 20), e("Fighting", 60, 70)]).classes[
        "Fighting"
    ]
    assert score.true_positives == 1
    assert score.false_negatives == 1


def test_two_predictions_match_two_events_one_each():
    score = match(
        [e("Fighting", 10, 20), e("Fighting", 60, 70)],
        [e("Fighting", 10, 20), e("Fighting", 60, 70)],
    ).classes["Fighting"]
    assert (score.true_positives, score.false_positives, score.false_negatives) == (2, 0, 0)


# ── classes do not cross ──────────────────────────────────────────────────────


def test_a_prediction_of_the_wrong_class_does_not_match():
    """Naming a robbery a fight is not a detection. It is both a false positive
    for `Fighting` and a false negative for `Robbery` — the number has to show
    both halves of one mistake."""
    report = match([e("Fighting", 10, 20)], [e("Robbery", 10, 20)])
    assert report.classes["Fighting"].false_positives == 1
    assert report.classes["Robbery"].false_negatives == 1


# ── determinism, because a metric must be reproducible ────────────────────────


def test_the_result_does_not_depend_on_input_order():
    """**A number two runs disagree about is not falsifiable.** Ties are broken
    by start, then end, then label, so shuffling the inputs cannot change the
    score."""
    truth = [e("Fighting", 10, 20), e("Fighting", 12, 22), e("Assault", 50, 60)]
    predictions = [e("Fighting", 11, 21), e("Assault", 51, 61), e("Fighting", 13, 23)]

    first = match(predictions, truth)
    second = match(list(reversed(predictions)), list(reversed(truth)))

    assert first.weighted_f1 == second.weighted_f1
    assert {c: s.true_positives for c, s in first.classes.items()} == {
        c: s.true_positives for c, s in second.classes.items()
    }


# ── the weighted average SC-1 reports ─────────────────────────────────────────


def test_f1_is_weighted_by_ground_truth_count_not_macro_averaged():
    """**Weighted, not macro**, and the difference is not cosmetic.

    Here `Fighting` has 10 events and is found perfectly; `Shooting` has 1 and
    is missed. A macro average reports 0.5 — as if half the system were broken.
    Weighted reports ~0.95, which is what actually happened.
    """
    truth = [e("Fighting", i * 100, i * 100 + 10) for i in range(10)] + [e("Shooting", 5000, 5010)]
    predictions = [e("Fighting", i * 100, i * 100 + 10) for i in range(10)]

    report = match(predictions, truth)
    macro = sum(s.f1 for s in report.classes.values()) / len(report.classes)

    assert report.weighted_f1 == pytest.approx(10 / 11, abs=0.01)
    assert macro == pytest.approx(0.5, abs=0.01)
    assert report.weighted_f1 > macro


def test_an_empty_prediction_set_scores_zero_rather_than_dividing():
    """A model that predicts nothing has recall 0, not an exception — and
    certainly not a perfect precision from an empty denominator."""
    report = match([], [e("Fighting", 10, 20)])
    assert report.weighted_f1 == 0.0
    assert report.classes["Fighting"].precision == 0.0


def test_no_events_at_all_is_zero_not_a_crash():
    assert match([], []).weighted_f1 == 0.0


# ── auditability ──────────────────────────────────────────────────────────────


def test_the_matched_pairs_are_returned_for_checking():
    """*"Stated so that every number reported is falsifiable"* — which means
    somebody must be able to see **which** prediction matched **which** event,
    not only the count."""
    truth = [e("Fighting", 10, 20)]
    report = match([e("Fighting", 12, 22)], truth)

    assert len(report.pairs) == 1
    prediction, actual = report.pairs[0]
    assert prediction.start == 12
    assert actual is truth[0]


def test_the_table_reports_each_class_separately():
    """SC-1 asks for F1 *"reported per class on three held-out sets"*."""
    report = match(
        [e("Fighting", 10, 20), e("Robbery", 50, 60)],
        [e("Fighting", 10, 20), e("Robbery", 50, 60)],
    )
    table = report.table()
    assert "Fighting" in table and "Robbery" in table and "weighted" in table


def test_an_event_cannot_end_before_it_starts():
    """A malformed row in a ground-truth CSV should fail loudly at load, not
    silently match nothing."""
    with pytest.raises(ValueError, match="ends before"):
        Event(label="Fighting", start=20, end=10)
