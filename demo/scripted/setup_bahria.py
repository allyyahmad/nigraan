"""Turn the seeded estate into the Bahria Town demo (DEMO ONLY). Safe to run again.

    (setup_demo.ps1 runs it, after the migrations and the seed)

- four cameras: the seeded cam-01, cam-02, cam-03 and cam-08, renamed to Bahria phases, placed on the map,
  pointed at the demo's video server (rtsp://localhost:8554/...), all other cameras switched off;
- four guards: the seeded Imran Shah (guard@) at Phase 4, plus Ali Raza, Usman Tariq and Hamza Khan;
- one guard post zone on Phase 4, the others switched off.
Every account keeps the development password (nigraan-dev-1234).
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402,F401  (puts the backend on sys.path)

from sqlalchemy import select, update  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.auth.service import hash_password  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.crypto import encrypt_url  # noqa: E402
from app.models.camera import Camera  # noqa: E402
from app.models.user import Language, User, UserRole  # noqa: E402
from app.models.zone import Zone  # noqa: E402
from app.seed import DEV_PASSWORD, sid  # noqa: E402

CAMERAS = {  # seeded key -> (name, area, lat, lng)
    "cam-01": ("Phase 4 – Street 1", "Bahria Town Phase 4", 33.5298, 73.0956),
    "cam-02": ("Phase 5 – Street 10", "Bahria Town Phase 5", 33.5225, 73.1042),
    "cam-03": ("Phase 6 – Main Boulevard", "Bahria Town Phase 6", 33.5120, 73.1105),
    "cam-08": ("Phase 7 – Commercial Market", "Bahria Town Phase 7", 33.5262, 73.1170),
}
GUARDS = [  # key, email, name, badge
    ("guard-phase5", "guard.phase5@nigraan.example", "Ali Raza", "NG-0101"),
    ("guard-phase6", "guard.phase6@nigraan.example", "Usman Tariq", "NG-0102"),
    ("guard-phase7", "guard.phase7@nigraan.example", "Hamza Khan", "NG-0103"),
]


async def main() -> None:
    engine = create_async_engine(settings.OWNER_DATABASE_URL)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as db:
        demo_ids = []
        for key, (name, area, lat, lng) in CAMERAS.items():
            camera = await db.get(Camera, sid("camera", key))
            if camera is None:
                raise SystemExit(f"camera {key} is missing: run the seed first (setup_demo.ps1 does)")
            camera.name, camera.area, camera.gps_lat, camera.gps_lng = name, area, lat, lng
            camera.rtsp_url_encrypted = encrypt_url(f"rtsp://localhost:8554/{key}")
            camera.is_active = True
            demo_ids.append(camera.camera_id)
        await db.execute(update(Camera).where(Camera.camera_id.not_in(demo_ids)).values(is_active=False))

        imran = await db.get(User, sid("user", "guard"))
        if imran is not None:
            imran.full_name = "Imran Shah"
        for key, email, name, badge in GUARDS:
            user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if user is None:
                user = User(user_id=sid("user", key), email=email, password_hash=hash_password(DEV_PASSWORD),
                            role=UserRole.FIELD_GUARD, full_name=name, language=Language.EN)
                db.add(user)
            user.full_name, user.badge_number, user.is_active = name, badge, True

        zones = (await db.execute(select(Zone))).scalars().all()
        post = next((z for z in zones if z.camera_id == sid("camera", "cam-01")), None)
        for z in zones:
            z.is_active = z is post
        if post is not None:
            post.name = "Phase 4 guard post"
        await db.commit()
    await engine.dispose()
    print("Bahria Town demo estate ready: 4 cameras, guards Imran Shah, Ali Raza, Usman Tariq, Hamza Khan.")


if __name__ == "__main__":
    asyncio.run(main())
