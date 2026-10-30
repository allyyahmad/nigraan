"""SC-4's arithmetic, on synthetic sequences — EVAL_PLAN §6a.

Synthetic, because the property under test is the arithmetic: per-video
matching, the relative lift, the exclusions, the zero-baseline case. No number
here says anything about the enhancer; plan §9.1 forbids that reading.
"""

from __future__ import annotations

import json

import pytest

from evaluation.lowlight import SC4_TARGET, evaluate


def write(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def ev(video, label, start, end):
    return {"video": video, "label": label, "start": start, "end": end}


@pytest.fixture
def truth(tmp_path):
    return write(
        tmp_path / "truth.jsonl",
        [
            ev("a.mp4", "Fighting", 10, 20),
            ev("a.mp4", "Robbery", 40, 50),
            ev("b.mp4", "Fighting", 5, 15),
            ev("b.mp4", "Shooting", 30, 35),
        ],
    )


def test_a_lift_is_relative_and_judged_against_forty_percent(tmp_path, truth):
    off = write(tmp_path / "off.jsonl", [ev("a.mp4", "Fighting", 12, 18)])  # 1 of 4
    on = write(
        tmp_path / "on.jsonl",
        [ev("a.mp4", "Fighting", 12, 18), ev("b.mp4", "Fighting", 6, 14)],  # 2 of 4
    )
    result = evaluate(truth, off, on)
    assert result.on.weighted_f1 > result.off.weighted_f1
    assert result.lift == pytest.approx(
        (result.on.weighted_f1 - result.off.weighted_f1) / result.off.weighted_f1
    )
    assert result.passes is (result.lift >= SC4_TARGET)


def test_events_in_different_videos_never_match(tmp_path, truth):
    """The same seconds in another file are another moment."""
    off = write(tmp_path / "off.jsonl", [ev("b.mp4", "Robbery", 40, 50)])
    result = evaluate(truth, off, off)
    assert result.off.report.classes["Robbery"].true_positives == 0


def test_a_zero_baseline_has_no_lift_and_does_not_pass(tmp_path, truth):
    off = write(tmp_path / "off.jsonl", [])
    on = write(tmp_path / "on.jsonl", [ev("a.mp4", "Fighting", 12, 18)])
    result = evaluate(truth, off, on)
    assert result.lift is None and result.passes is None
    assert "CANNOT BE COMPUTED" in result.summary()


def test_unclassified_is_excluded_and_counted_separately(tmp_path, truth):
    """EVAL_PLAN §1.3: not a match, but reported as detected-but-unnamed."""
    preds = [ev("a.mp4", "Fighting", 12, 18), ev("a.mp4", "UNCLASSIFIED", 41, 48)]
    path = write(tmp_path / "p.jsonl", preds)
    result = evaluate(truth, path, path)
    assert result.off.unnamed == 1
    assert "UNCLASSIFIED" not in result.off.report.classes


def test_the_merge_is_explicit_and_announced(tmp_path):
    truth = write(tmp_path / "t.jsonl", [ev("a.mp4", "Assault", 10, 20)])
    preds = write(tmp_path / "p.jsonl", [ev("a.mp4", "Fighting", 11, 19)])
    strict = evaluate(truth, preds, preds)
    merged = evaluate(truth, preds, preds, merge=True)
    assert strict.off.weighted_f1 == 0.0
    assert merged.off.weighted_f1 == 1.0
    assert "MERGED" in merged.summary() and "MERGED" not in strict.summary()
