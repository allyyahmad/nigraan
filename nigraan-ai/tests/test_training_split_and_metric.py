"""The held-out split and the Tier-1 metric that the training notebooks are built on."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

# CI installs pytest and ruff only; the numeric tests run wherever the training stack is.
pd = pytest.importorskip("pandas")
pytest.importorskip("numpy")

from training import escalation as esc  # noqa: E402
from training.ucf_split import fingerprint, load_or_make_split, make_split, video_key  # noqa: E402

VIDEOS = [f"{c}{n:03d}" for c in ("Fighting", "Robbery", "Shooting") for n in range(1, 41)]


# ── the split ────────────────────────────────────────────────────────────────


def test_every_class_appears_on_both_sides_at_about_seventy_thirty():
    split = make_split(VIDEOS)
    for cls in ("Fighting", "Robbery", "Shooting"):
        sides = [split[v] for v in VIDEOS if v.startswith(cls)]
        assert sides.count("eval") == 12 and sides.count("train") == 28


def test_the_split_does_not_depend_on_row_order_or_duplicates():
    assert make_split(VIDEOS) == make_split(list(reversed(VIDEOS)) + VIDEOS[:5])


def test_a_different_seed_draws_a_different_test_set():
    assert make_split(VIDEOS, seed=1) != make_split(VIDEOS, seed=2)


@pytest.mark.parametrize("raw", ["Robbery014", "robbery014_x264", "Robbery014_x264.mp4"])
def test_every_spelling_of_a_video_is_one_key(raw):
    assert video_key(raw) == "Robbery014"


def _csv(path: Path, videos: list[str]) -> str:
    rows = [{"class": v[:-3], "video_id": v, "status": "annotated"} for v in videos]
    rows.append({"class": "Robbery", "video_id": "Robbery999", "status": "excluded"})
    pd.DataFrame(rows).to_csv(path, index=False)
    return str(path)


def test_a_frozen_split_is_never_redrawn_and_new_videos_go_to_train(tmp_path):
    first = load_or_make_split(_csv(tmp_path / "a.csv", VIDEOS), out_csv=tmp_path / "s.csv")
    assert "Robbery999" not in first  # only annotated rows
    more = VIDEOS + ["Robbery101", "Robbery102"]
    second = load_or_make_split(_csv(tmp_path / "b.csv", more), str(tmp_path / "s.csv"))

    def held(split):
        return {v for v, side in split.items() if side == "eval"}

    assert held(second) == held(first)
    assert second["Robbery101"] == second["Robbery102"] == "train"
    assert fingerprint({v: "eval" for v in held(first)}) == fingerprint(
        {v: "eval" for v in held(second)}
    )


# ── escalation, as the backend does it ───────────────────────────────────────


def test_three_of_five_escalates_once_and_clears():
    times = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]
    assert esc.escalations(times, [0.9] * 6, 0.5) == [1.0, 2.5]


def test_two_of_five_never_escalates():
    scores = [0.9, 0.1, 0.1, 0.9, 0.1, 0.1]
    assert esc.escalations([i * 0.5 for i in range(6)], scores, 0.5) == []


def test_samples_older_than_the_window_do_not_count():
    assert esc.escalations([0.0, 10.0, 30.0], [0.9, 0.9, 0.9], 0.5) == []


def _frame(group, labels, scores, start=0.0, scored=None):
    n = len(labels)
    return pd.DataFrame(
        {
            "group": group,
            "t": [start + i * 0.5 for i in range(n)],
            "label": labels,
            "scored": scored or [1] * n,
            "p": scores,
        }
    )


def test_a_detected_event_and_a_quiet_camera():
    event = _frame("a", [1] * 6, [0.9] * 6, start=100.0)
    quiet = _frame("b", [0] * 240, [0.1] * 240)  # two ordinary minutes
    videos = esc.prepare(pd.concat([event, quiet]))
    result = esc.evaluate(videos, {"a": [("e1", "Robbery", 100.0, 103.0)]}, 0.5, 0.5)
    assert result["event_recall"] == 1.0
    assert result["ordinary_minutes"] == 2
    assert result["ordinary_minutes_escalated"] == 0.0


def test_false_alarms_are_counted_in_minutes():
    noisy = _frame("b", [0] * 240, [0.9] * 6 + [0.1] * 234)
    result = esc.evaluate(esc.prepare(noisy), {}, 0.5, 0.5)
    assert result["ordinary_minutes_escalated"] == 0.5
    assert result["false_escalations_per_hour"] > 0


def test_an_event_the_gates_drop_is_reported_as_the_ceiling_not_as_a_model_miss():
    seen = _frame("a", [1] * 6, [0.9] * 6)
    dropped = _frame("b", [1] * 6, [0.0] * 6, scored=[0] * 6)
    events = {"a": [("e1", "Robbery", 0.0, 3.0)], "b": [("e2", "Shooting", 0.0, 3.0)]}
    result = esc.evaluate(esc.prepare(pd.concat([seen, dropped])), events, 0.5, 0.5)
    assert result["gate_ceiling"] == 0.5
    assert result["event_recall"] == 0.5
    assert result["reachable_recall"] == 1.0


def test_the_threshold_is_the_highest_that_keeps_the_recall():
    event = _frame("a", [1] * 6, [0.62] * 6)
    result = esc.choose_threshold(esc.prepare(event), {"a": [("e", "Robbery", 0.0, 3.0)]}, 0.5)
    assert result["target_met"] and result["threshold"] == pytest.approx(0.62)


def test_ranking_prefers_meeting_recall_then_waking_tier2_less():
    met = {"target_met": True, "ordinary_minutes_escalated": 0.4, "false_escalations_per_hour": 9}
    quieter = {**met, "ordinary_minutes_escalated": 0.2}
    missed = {
        **met,
        "target_met": False,
        "reachable_recall": 0.9,
        "ordinary_minutes_escalated": 0.0,
    }
    assert esc.rank(quieter) < esc.rank(met) < esc.rank(missed)


# ── the generated notebooks ──────────────────────────────────────────────────

NOTEBOOKS = Path(__file__).resolve().parents[1] / "notebooks"


def _code(pattern: str) -> str:
    # A glob: the copy kept after a Kaggle run may be named `tier-1` rather than `tier1`.
    found = sorted(NOTEBOOKS.glob(pattern))
    assert found, f"no notebook matches {pattern}"
    cells = json.loads(found[-1].read_text(encoding="utf-8"))["cells"]
    return "\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")


@pytest.mark.parametrize(
    "name", ["nigraan-tier*1-training-v4.ipynb", "nigraan-tier2-training-v6.ipynb"]
)
def test_both_notebooks_carry_the_same_split_code(name):
    module = (NOTEBOOKS.parent / "training" / "ucf_split.py").read_text(encoding="utf-8")
    body = module[module.index("EVAL_FRACTION =") :].strip()
    assert body in _code(name), "rebuild the notebooks after editing training/ucf_split.py"
