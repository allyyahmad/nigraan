"""`python -m app.shadow_report` — read a shadow run's SC-9 numbers.

FR-M10-06 asks for the false-alarm rate to be *reported*, and `EVAL_PLAN.md`
measures SC-9 over a pilot dry-run week. This is the tool that reads it.

**A CLI rather than an endpoint, for now.** Measuring SC-9 is an evaluation
activity performed by whoever is running the dry run, not something an operator
does — and M13's status page (task 6.6) is where it belongs once that exists.
Putting it behind an admin route today would mean building the surface twice.

    make shadow-report                    # the last 8 hours
    python -m app.shadow_report --hours 168          # the dry-run week
    python -m app.shadow_report --config baseline    # one candidate config

Exits non-zero when SC-9 is not met, so a dry run can be checked by a script
rather than by reading a table.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.logging import configure
from app.pipeline.shadow import SC9_ALERTS_PER_SHIFT, measure


async def _report(hours: int, config: str | None):
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    until = datetime.now(timezone.utc)
    try:
        async with factory() as db:
            return await measure(
                db, since=until - timedelta(hours=hours), until=until, config_label=config
            )
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=int, default=8, help="window to measure (default: 8)")
    parser.add_argument("--config", default=None, help="only this config_label")
    args = parser.parse_args(argv)

    configure("shadow-report")
    report = asyncio.run(_report(args.hours, args.config))

    print(f"shadow report — {args.hours}h" + (f", config {args.config}" if args.config else ""))
    print("-" * 72)
    if not report.cameras:
        # **Not a pass.** An empty dry-run week reporting SC-9 as met would be
        # the worst possible outcome, so this says so and exits non-zero.
        print("No shadow alerts in this window. Nothing was measured.")
        print("Is the pipeline running with PIPELINE_SHADOW_MODE=true?")
        return 1

    for camera in sorted(report.cameras, key=lambda c: -c.per_shift):
        mark = "ok  " if camera.passes_sc9 else "FAIL"
        observed = (
            f"{camera.observed_hours:5.1f}h observed" if camera.measurable else "  blind, no rate"
        )
        print(
            f"  [{mark}] {camera.camera_id}  {camera.alerts:4d} alerts  "
            f"{observed}  {camera.per_shift:6.2f}/shift"
        )

    print("-" * 72)
    print(report.summary())
    print(f"SC-9 threshold: {SC9_ALERTS_PER_SHIFT} unverified alerts per camera per 8-hour shift")
    return 0 if report.passes_sc9 else 1


if __name__ == "__main__":
    raise SystemExit(main())
