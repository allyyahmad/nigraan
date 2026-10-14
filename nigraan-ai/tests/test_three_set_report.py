"""The three-test-set report — SC-1, FR-M10-04, task 5.7.

The test that matters most asserts something **does not exist**: there is no
combined figure across the three sets, because `EVAL_PLAN.md` §2 says a single
averaged number *"would hide exactly what they exist to expose"*.

That is the hardest kind of rule to keep, because the pressure to break it is
social rather than technical — somebody asks "so what's the F1?" and one line
of code answers them. A test is what makes the answer require a justification.
"""

from __future__ import annotations

import pytest

from evaluation.matching import Event, match
from evaluation.report import F1_TARGET, SET_NAMES, SetResult, ThreeSetReport


def perfect(label: str = "Fighting", count: int = 10) -> SetResult:
    events = [Event(label, i * 100, i * 100 + 10) for i in range(count)]
    return SetResult(name="T1", report=match(events, events))


def scored(name: str, f1_ish: float) -> SetResult:
    """A set whose weighted F1 is approximately `f1_ish`, via missed events."""
    truth = [Event("Fighting", i * 100, i * 100 + 10) for i in range(10)]
    found = int(round(f1_ish * 10))
    return SetResult(name=name, report=match(truth[:found], truth))


# ── the prohibition ───────────────────────────────────────────────────────────


def test_there_is_no_combined_figure_across_the_sets():
    """**`EVAL_PLAN.md` §2's prohibition, made structural.**

    *"A single averaged number across them would hide exactly what they exist
    to expose."* T1 is heterogeneous web video, T2 is fixed-camera campus, T3
    is our own cameras — averaging them produces a number that describes no
    deployment anybody will ever run.
    """
    report = ThreeSetReport(results={"T1": scored("T1", 0.9), "T2": scored("T2", 0.5)})

    for forbidden in ("overall_f1", "combined_f1", "mean_f1", "average_f1", "total_f1"):
        assert not hasattr(report, forbidden), (
            f"{forbidden} averages across sets, which EVAL_PLAN §2 forbids"
        )


def test_an_unknown_set_name_is_refused():
    """A fourth set silently appearing in the dict would be averaged into
    nothing and reported by nothing — it would simply vanish."""
    with pytest.raises(ValueError, match="unknown test set"):
        ThreeSetReport(results={"T4": scored("T4", 0.9)})


# ── T2 is the number that decides ─────────────────────────────────────────────


def test_sc1_is_judged_on_t2_not_on_the_best_set():
    """FR-M03-14 names the campus deployment proxy specifically. A model that
    scores 0.95 on UCF-Crime and 0.40 on fixed-camera footage has not met SC-1
    — it has demonstrated the gap §2 exists to expose."""
    report = ThreeSetReport(results={"T1": scored("T1", 1.0), "T2": scored("T2", 0.4)})

    assert report.deployment_f1 == pytest.approx(scored("T2", 0.4).weighted_f1)
    assert report.meets_sc1 is False


def test_sc1_is_met_when_t2_clears_the_threshold():
    report = ThreeSetReport(results={"T2": scored("T2", 0.8)})
    assert report.meets_sc1 is True
    assert report.deployment_f1 >= F1_TARGET


def test_an_unrun_t2_is_none_rather_than_zero():
    """**"Not measured" and "measured and bad" are different claims**, and only
    one of them should stop a deployment. Returning 0.0 would report an
    unmeasured criterion as a catastrophic failure."""
    report = ThreeSetReport(results={"T1": scored("T1", 0.9)})
    assert report.deployment_f1 is None
    assert report.meets_sc1 is None
    assert "not been run" in report.render()


# ── the gap is reported, not smoothed ─────────────────────────────────────────


def test_the_t1_t2_gap_is_reported():
    """§2: *"A gap between T1 and T2 is a finding, not a failure"* — it is
    expected, because T1 is web-sourced and T2 is fixed-camera."""
    report = ThreeSetReport(results={"T1": scored("T1", 1.0), "T2": scored("T2", 0.6)})
    assert report.t1_t2_gap > 0
    assert "gap" in report.render()


def test_the_gap_is_none_when_either_set_is_missing():
    assert ThreeSetReport(results={"T1": scored("T1", 0.9)}).t1_t2_gap is None


# ── what the report says ──────────────────────────────────────────────────────


def test_every_set_is_named_with_its_purpose():
    """A reader should not need `EVAL_PLAN.md` open to know what T2 means."""
    rendered = ThreeSetReport(results={"T2": scored("T2", 0.8)}).render()
    for name in SET_NAMES:
        assert name in rendered
    assert "predicts deployment" in rendered


def test_an_unrun_set_says_so_rather_than_being_omitted():
    """A missing set silently absent from the report reads as a set that
    passed. SC-1 asks for three."""
    rendered = ThreeSetReport(results={"T2": scored("T2", 0.8)}).render()
    assert rendered.count("not run") == 2


def test_the_per_class_breakdown_appears():
    """SC-1: *"reported per class on three held-out sets"*."""
    assert "Fighting" in ThreeSetReport(results={"T1": perfect()}).render()


def test_a_class_absent_from_a_set_reads_as_not_applicable():
    """`EVAL_PLAN.md` §1.5: *"a class that cannot appear cannot be failed"*.

    Here `Shooting` has no ground-truth events and one spurious prediction. Its
    F1 must read `n/a`, not `0.000`, and the false positive must still show.
    """
    truth = [Event("Fighting", 0, 10)]
    predictions = [Event("Fighting", 0, 10), Event("Shooting", 500, 510)]
    rendered = ThreeSetReport(
        results={"T2": SetResult(name="T2", report=match(predictions, truth))}
    ).render()

    shooting = next(line for line in rendered.splitlines() if "Shooting" in line)
    assert "n/a" in shooting
    assert "0.000" not in shooting


def test_a_class_with_no_ground_truth_does_not_drag_the_weighted_average_down():
    """The same rule, checked as arithmetic rather than as formatting."""
    truth = [Event("Fighting", i * 100, i * 100 + 10) for i in range(5)]
    predictions = [*truth, Event("Shooting", 9000, 9010)]

    report = match(predictions, truth)
    assert report.weighted_f1 == pytest.approx(1.0), (
        "Fighting was found perfectly; a Shooting class that cannot appear "
        "must not pull the headline number down"
    )
