from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.realtime import socket_asgi_app, start_reauth_sweep, stop_reauth_sweep
from app.utils.redis_client import close_redis, init_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_redis()
    # FR-M01-14. Started here rather than at import so it belongs to the running
    # loop and is cancelled cleanly on shutdown.
    start_reauth_sweep()
    yield
    # Shutdown
    await stop_reauth_sweep()
    await close_redis()


app = FastAPI(
    title="Nigraan API",
    version="0.1.0",
    docs_url="/docs" if settings.DEBUG else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────────────
from app.auth.router import router as auth_router  # noqa: E402
from app.cameras.router import router as cameras_router  # noqa: E402
from app.incidents.router import router as incidents_router  # noqa: E402

API_PREFIX = "/api/v1"

app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(incidents_router, prefix=API_PREFIX)
app.include_router(cameras_router, prefix=API_PREFIX)

# ── Real-time ──────────────────────────────────────────────────────────────────
# Mounted rather than wrapped. `socketio.ASGIApp(sio, other_asgi_app=app)` is the
# more commonly shown pattern, but it replaces the exported `app` with something
# that is no longer a FastAPI instance — which breaks `TestClient(app)` and every
# `app.include_router` after it. Mounting keeps `app` a FastAPI application and
# puts the socket transport exactly where clients already look for it.
app.mount("/socket.io", socket_asgi_app)


# ── Health ─────────────────────────────────────────────────────────────────────


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok", "version": app.version}
