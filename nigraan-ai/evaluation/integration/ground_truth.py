"""Ground truth for the eight demo clips in `nigraan-ai/testing-vedios/`.

Read off the videos by eye (frame strips every 1-7 s, close-ups where it was
ambiguous), on 2026-10-31. It is a demo-clip truth, not an evaluation set:
eight clips, one annotator, intervals to the nearest second. See
`MODEL_INTEGRATION.md` §6 for how each was decided.
"""

#: Crime intervals per clip, `(start_s, end_s, class)`; an empty list is normal footage only.
GROUND_TRUTH: dict[str, list[tuple[float, float, str]]] = {
    "test1": [(9, 31, "Robbery")],  # motorcycle robbery with a knife at a gate
    "test2": [(34, 48, "Robbery")],  # bag-snatch from a motorcycle; the rest a quiet road
    "test3": [(68, 115, "Fighting")],  # night market, normal until ~65 s, then a street fight
    "test4": [],  # normal traffic only
    "test5": [],  # normal pedestrians at dusk
    "test6": [(18, 50, "Shooting")],  # attack at a bus stop (after a 6 s warning card)
    "test7": [(32, 38, "Shooting")],  # a group scatters and runs: probable shooting out of view
    "test8": [(6, 36, "Fighting")],  # assault, two real camera angles (after a 4 s warning card)
}

#: Seconds of normal footage per clip (warning cards excluded), for "alerts per minute of normal".
NORMAL_SECONDS: dict[str, float] = {
    "test1": 15,
    "test2": 166,
    "test3": 81,
    "test4": 140,
    "test5": 16,
    "test6": 38,
    "test7": 34,
    "test8": 47,
}

#: An alert matches a crime if its [start, end] overlaps the interval within this slack (EVAL_PLAN §1: ±5 s).
SLACK_S = 5.0


def truth_for(video: str, start: float, end: float) -> tuple[float, float, str] | None:
    """The crime interval an alert at `[start, end]` falls in, or `None` (normal footage)."""
    for interval in GROUND_TRUTH[video]:
        if start <= interval[1] + SLACK_S and end >= interval[0] - SLACK_S:
            return interval
    return None
