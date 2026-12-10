"""Keeps the on-duty guards at their Bahria Town posts (REAL-model demo), every 5 s.

The guard app sends the browser's own location, which on a laptop is wherever the laptop is; the demo's
guards stand at their phase gates so "nearest guard" means something on the estate map.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402,F401

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from app.core.config import settings  # noqa: E402

POSTS = {
    "guard@nigraan.example": (33.5305, 73.0945),          # Imran Shah, Phase 4 entrance
    "guard.phase5@nigraan.example": (33.5232, 73.1030),   # Ali Raza, Phase 5 gate
    "guard.phase6@nigraan.example": (33.5128, 73.1095),   # Usman Tariq, Phase 6 gate
    "guard.phase7@nigraan.example": (33.5270, 73.1182),   # Hamza Khan, Phase 7 gate
}


async def main() -> None:
    engine = create_async_engine(settings.OWNER_DATABASE_URL)
    while True:
        try:
            async with engine.begin() as conn:
                for email, (lat, lng) in POSTS.items():
                    await conn.execute(text("update users set last_lat = :a, last_lng = :b, last_position_at = now() "
                                            "where email = :e and duty_status in ('ON_DUTY','ON_SCENE')"),
                                       {"a": lat, "b": lng, "e": email})
        except Exception as error:   # the database restarting: try again next round
            print("guard positions:", type(error).__name__, flush=True)
        await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())
