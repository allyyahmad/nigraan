"""What motion ratio do the real streams actually produce?

**Because a warm motion gate passed 0 of 107 frames on the *busy* camera.**
Every funnel measured so far showed the gate passing 16-33 % of what reached
it — but those windows all included warm-up, during which a cold MOG2 model
calls the whole frame foreground and the gate passes everything by design. Once
warm, nothing got through at all.

Two possible explanations, and they have very different consequences:

  1. **The fixture's subject is too small.** A 26x64 overlay on a 640x360 frame
     is 0.72 % of the pixels, and FR-M03-02's floor is 2 %. If so the synthetic
     scenes cannot exercise the pipeline past Bouncer 1 in steady state, which
     is a fixture problem on top of the known one that a flat rectangle is not
     person-shaped.
  2. **The gate is mis-tuned for this resolution.** If a *real* person also
     lands under 2 % at 640x360, then Bouncer 1 discards distant people
     silently and FR-M03-13's "recall >= 0.95 per stage" is not being met.

This measures the ratios instead of arguing about them, and reports what a
person-sized region would need to be to clear the floor.

    docker compose run --rm -e DEBUG=false api python -m tests._probe_motion
"""

from __future__ import annotations

import asyncio
import statistics
import sys
import time

import numpy as np
from sqlalchemy import select

from app.core.crypto import decrypt_url
from app.db.session import SessionLocal
from app.models.camera import Camera
from app.pipeline.gatekeeper.bouncer1_motion import (
    MOG2Bouncer,
    MotionGateConfig,
    MotionVerdict,
)
from app.pipeline.stream_reader import StreamConfig, StreamReader

SAMPLE_FRAMES = 200


async def sample(camera: Camera) -> tuple[list[float], list[MotionVerdict]]:
    config = MotionGateConfig()
    gate = MOG2Bouncer(config)
    reader = StreamReader(camera.camera_id, decrypt_url(camera.rtsp_url_encrypted), StreamConfig())
    reader.start()

    ratios: list[float] = []
    verdicts: list[MotionVerdict] = []
    seen = 0
    last = 0
    deadline = time.monotonic() + 90

    try:
        while seen < SAMPLE_FRAMES and time.monotonic() < deadline:
            frame = reader.latest()
            if frame is None or frame.sequence == last:
                await asyncio.sleep(0.01)
                continue
            last = frame.sequence
            verdict, ratio = gate.evaluate(frame.image)
            seen += 1
            # Only count once the background model is trusted; before that the
            # gate passes everything and the ratio is meaningless.
            if gate.is_warm:
                ratios.append(ratio)
                verdicts.append(verdict)
    finally:
        reader.stop()
    return ratios, verdicts


def report(name: str, ratios: list[float], verdicts: list[MotionVerdict]) -> None:
    config = MotionGateConfig()
    if not ratios:
        print(f"\n  {name}: no warm samples collected")
        return
    passed = sum(1 for v in verdicts if v is MotionVerdict.MOTION)
    print(f"\n  {name}")
    print(f"    warm samples      {len(ratios)}")
    print(
        f"    motion ratio      min {min(ratios) * 100:.3f}%  "
        f"median {statistics.median(ratios) * 100:.3f}%  max {max(ratios) * 100:.3f}%"
    )
    print(f"    floor / ceiling   {config.min_ratio * 100:.1f}% / {config.max_ratio * 100:.1f}%")
    print(
        f"    passed the gate   {passed} of {len(verdicts)} ({100 * passed / len(verdicts):.1f}%)"
    )
    over = sum(1 for r in ratios if r >= config.min_ratio)
    print(f"    at or over floor  {over} of {len(ratios)}")


def geometry_note() -> None:
    width, height = MotionGateConfig().width, MotionGateConfig().height
    total = width * height
    floor = MotionGateConfig().min_ratio
    need = floor * total
    print("\n" + "─" * 78)
    print("What the 2% floor means in pixels at this ingest resolution")
    print("─" * 78)
    print(f"  frame              {width}x{height} = {total:,} px")
    print(f"  2% of the frame    {need:,.0f} px")
    print(f"  as a square        {np.sqrt(need):.0f}x{np.sqrt(need):.0f}")
    # A standing person is roughly 1:2.5 width:height.
    h = np.sqrt(need * 2.5)
    w = need / h
    print(
        f"  as a person (1:2.5) {w:.0f}x{h:.0f} px — about {100 * h / height:.0f}% of frame height"
    )
    print(
        f"\n  the simulator's subject is 26x64 = {26 * 64:,} px = {100 * 26 * 64 / total:.2f}% of the frame"
    )
    print("  so the synthetic scene cannot clear the floor once the gate is warm.")
    print(
        "\n  For a real camera this is the number to check against the pilot footage:\n"
        "  a person must occupy roughly a third of the frame height to clear a 2% floor\n"
        "  at 640x360. Anyone further away is dropped at Bouncer 1, which is a recall\n"
        "  loss FR-M03-13 does not permit and no later stage can recover (risk R11)."
    )


async def main() -> int:
    print("=" * 78)
    print("BOUNCER 1 — measured motion ratios on the live streams")
    print("=" * 78)

    async with SessionLocal() as db:
        cameras = list(
            (
                await db.execute(
                    select(Camera)
                    .where(Camera.name.in_(["North wall — west", "Community hall"]))
                    .order_by(Camera.name)
                )
            )
            .scalars()
            .all()
        )

    for camera in cameras:
        ratios, verdicts = await sample(camera)
        report(camera.name, ratios, verdicts)

    geometry_note()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
