"""Replay a video file through the deployed cascade — SC-4, SC-1, task 5.12.

    python -m app.pipeline.replay clip.mp4 --low-light off --out off.jsonl
    python -m app.pipeline.replay clip.mp4 --low-light on  --out on.jsonl

**The production classes, not a copy of them.** The frames go through the same
`Gatekeeper` (low-light enhancement included), `LearnedPath`, `Tier2Budget` and
trained models the pipeline runs, built by the same factories — so a number
measured here is the deployed system's number. What differs is only the
plumbing around them: frames come from a file at their recorded timestamps
instead of an RTSP reader, and every escalation is **written to a JSONL file
instead of the `detection` stream**. Nothing is published, nothing reaches an
operator, and no incident is created.

**Each line is one predicted event** on the file's own clock:

    {"video": "clip.mp4", "label": "Fighting", "start": 12.4, "end": 15.1,
     "confidence": 0.71, "unavailable": null, "low_light": "off"}

`start` is FR-M03-05a's onset, `end` the moment Tier-2 answered — the interval
`nigraan-ai/evaluation/matching.py` matches against ground truth (±5 s,
one-to-one, EVAL_PLAN §1). `nigraan-ai/evaluation/lowlight.py` turns an off/on
pair of these into SC-4's relative F1 lift.

**Needs Redis**, because the K-of-N window is Redis-backed and replaying it
through anything else would be measuring a different aggregator. Each run uses
a fresh camera id, so replays cannot share a window with each other or with a
live pipeline.

**Zone rules are not replayed.** Intrusion needs the site's polygons and
schedules, and SC-1/SC-4 are measured on the learned classes.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import redis.asyncio as aioredis

from app.core.config import settings
from app.pipeline.ai_config import AIConfigSnapshot
from app.pipeline.factory import build_classifier, build_screener
from app.pipeline.gatekeeper.bouncer2_person import build_person_detector
from app.pipeline.gatekeeper.cascade import Gatekeeper
from app.pipeline.gatekeeper.metrics import GatekeeperCounters
from app.pipeline.learned_path import LearnedPath, Tier2Budget

log = logging.getLogger("replay")

#: A fixed origin for the file's clock, so `at - EPOCH` is the video time.
EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)


async def replay(
    video: Path,
    *,
    low_light: bool,
    out,
    frame_skip: int = 3,
    redis_url: str | None = None,
) -> dict:
    """Run one file; write one JSONL line per escalation. Returns a summary."""
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise FileNotFoundError(f"cannot open {video}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 25.0

    config = AIConfigSnapshot.defaults()
    gatekeeper = Gatekeeper(build_person_detector(), frame_skip=frame_skip)
    gatekeeper.retune(
        frame_skip=frame_skip, **{**config.gatekeeper, "low_light_enabled": low_light}
    )

    camera = uuid.uuid4()
    redis = aioredis.from_url(redis_url or settings.REDIS_URL)
    counters = GatekeeperCounters(camera)
    written = 0
    enhanced = 0

    def record(verdict, outcome, at):
        nonlocal written
        onset = verdict.onset or at
        line = {
            "video": video.name,
            "label": outcome.crime_class.value,
            "model_label": outcome.label,
            "start": round((onset - EPOCH).total_seconds(), 3),
            "end": round((at - EPOCH).total_seconds(), 3),
            "confidence": round(outcome.confidence, 4),
            "unavailable": outcome.unavailable,
            "low_light": "on" if low_light else "off",
        }
        out.write(json.dumps(line) + "\n")
        written += 1

    path = LearnedPath(
        camera,
        redis=redis,
        screener=build_screener(),
        tier2=Tier2Budget(build_classifier()),
        counters=counters,
        config=config,
        publish_mode="never",
        on_outcome=record,
        # Every escalation classified: this measures, it does not ration.
        cooldown_s=0,
    )

    index = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            at = EPOCH + timedelta(seconds=index / fps)
            result = await asyncio.to_thread(gatekeeper.process, frame)
            counters.record(result)
            enhanced += result.low_light
            await path.observe(frame, result, at=at)
            index += 1
        if path._inflight is not None:
            await path._inflight
    finally:
        capture.release()
        await path.stop()
        await redis.aclose()

    return {
        "video": video.name,
        "frames": index,
        "seconds": round(index / fps, 1),
        "low_light": low_light,
        "frames_enhanced": enhanced,
        "events": written,
        "funnel": {s.value: v for s, v in counters.snapshot().items()},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("videos", nargs="+", type=Path)
    parser.add_argument("--low-light", choices=("on", "off"), required=True)
    parser.add_argument("--out", type=Path, required=True, help="predictions JSONL")
    parser.add_argument("--frame-skip", type=int, default=3)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    with args.out.open("w", encoding="utf-8") as out:
        for video in args.videos:
            summary = asyncio.run(
                replay(
                    video,
                    low_light=args.low_light == "on",
                    out=out,
                    frame_skip=args.frame_skip,
                )
            )
            print(json.dumps(summary), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
