import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import allowed_origins, settings
from app.core.correlation_middleware import CorrelationMiddleware
from app.core.logging import configure as configure_logging
from app.core.rls_middleware import RLSActorMiddleware
from app.realtime import socket_asgi_app, start_reauth_sweep, stop_reauth_sweep
from app.realtime.discovery import advertiser, discovery_document
from app.utils.redis_client import close_redis, init_redis

# NFR-OBS-1, before anything else can log. Uvicorn's own loggers are emptied
# and made to propagate here, so access lines are JSON too rather than a second
# unstructured format interleaved with this one.
configure_logging("api")


def _warm_reid_verifier() -> None:
    try:
        import numpy as np

        from app.pipeline.reid.verify import get_verifier

        verifier = get_verifier()
        if verifier is not None:
            verifier.embed(np.zeros((256, 128, 3), np.uint8))
    except Exception:  # an aid to the trail; never a reason not to serve
        logging.getLogger(__name__).exception("could not warm the Re-ID verifier")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_redis()
    # FR-M01-14. Started here rather than at import so it belongs to the running
    # loop and is cancelled cleanly on shutdown.
    start_reauth_sweep()
    # BDR-009. A no-op unless MDNS_ENABLED, and it never raises — a network that
    # blocks multicast must not stop the API from serving, because the
    # configured-host path does not depend on it.
    advertiser.start()
    # D71: load the trail's second-check model now, off the event loop, so the
    # first trail an operator opens does not wait for it (it waited ~50 s).
    asyncio.get_running_loop().run_in_executor(None, _warm_reid_verifier)
    yield
    # Shutdown
    advertiser.stop()
    await stop_reauth_sweep()
    await close_redis()


app = FastAPI(
    title="Nigraan API",
    version="0.1.0",
    # **NFR-SEC-13, and `openapi_url` is the half that was missed.** Gating
    # `docs_url` alone hides Swagger's page while `/openapi.json` keeps serving
    # the same information in a more convenient form — every route, every
    # parameter, every schema. Anyone reading the requirement as "turn the docs
    # off" would call it satisfied; the endpoint it protects was still open.
    # Recorded as O-20(b) in the 2026-09-16 audit.
    #
    # `redoc_url` for the same reason: it renders from the same schema.
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
)

# **Outermost, so the id exists before any other middleware logs.** Middleware
# added later wraps earlier ones, so this is added first to run first.
app.add_middleware(CorrelationMiddleware)

# FR-M01-02. Marks every request `ANONYMOUS` for the database until
# `get_current_user` resolves a user, so a handler that reads `incidents`
# without authenticating gets zero rows rather than inheriting the process-wide
# `SYSTEM` default. See `app/core/rls_middleware.py` and migration 019.
app.add_middleware(RLSActorMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(settings),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────────────
from app.admin.accounts import router as accounts_router  # noqa: E402
from app.admin.ai_config import router as ai_config_router  # noqa: E402
from app.admin.audit import router as audit_router  # noqa: E402
from app.admin.backups import router as backups_router  # noqa: E402
from app.admin.email import router as email_admin_router  # noqa: E402
from app.admin.exports import router as exports_router  # noqa: E402
from app.admin.health import router as health_router  # noqa: E402
from app.analytics import review as _analytics_review  # noqa: E402, F401  (B6, B9: its routes)
from app.analytics import summary as _analytics_summary  # noqa: E402, F401  (headline figures)
from app.analytics.router import router as analytics_router  # noqa: E402
from app.assistant.router import router as assistant_router  # noqa: E402
from app.auth.links_router import router as auth_links_router  # noqa: E402
from app.auth.router import router as auth_router  # noqa: E402
from app.cameras.coverage import router as coverage_router  # noqa: E402
from app.cameras.router import router as cameras_router  # noqa: E402
from app.evidence.router import router as evidence_router  # noqa: E402
from app.guards.incidents import router as guard_incidents_router  # noqa: E402
from app.guards.router import router as guards_router  # noqa: E402
from app.incidents.router import router as incidents_router  # noqa: E402
from app.missed.router import router as missed_router  # noqa: E402
from app.reid.lookout import guards_router as lookout_guards_router  # noqa: E402
from app.reid.lookout import incidents_router as lookout_incidents_router  # noqa: E402
from app.reid.router import router as reid_router  # noqa: E402
from app.system.router import router as system_router  # noqa: E402
from app.zones.router import router as zones_router  # noqa: E402

API_PREFIX = "/api/v1"

app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(auth_links_router, prefix=API_PREFIX)
app.include_router(accounts_router, prefix=API_PREFIX)
app.include_router(email_admin_router, prefix=API_PREFIX)
app.include_router(audit_router, prefix=API_PREFIX)
app.include_router(health_router, prefix=API_PREFIX)
app.include_router(incidents_router, prefix=API_PREFIX)
app.include_router(cameras_router, prefix=API_PREFIX)
app.include_router(coverage_router, prefix=API_PREFIX)
app.include_router(zones_router, prefix=API_PREFIX)
app.include_router(analytics_router, prefix=API_PREFIX)
# Same `/incidents` prefix as the incidents router: evidence is addressed by
# the incident it belongs to, and FastAPI merges the two cleanly.
app.include_router(evidence_router, prefix=API_PREFIX)
app.include_router(missed_router, prefix=API_PREFIX)
app.include_router(guards_router, prefix=API_PREFIX)
app.include_router(system_router, prefix=API_PREFIX)
app.include_router(guard_incidents_router, prefix=API_PREFIX)
# M13's first surface. FR-M13-05's AI configuration, closing D39.
app.include_router(ai_config_router, prefix=API_PREFIX)
# FR-M13-08 — read-only: how old the newest backup is. Nothing here can write
# to the secondary disk, and the volume is mounted :ro behind it as well.
app.include_router(backups_router, prefix=API_PREFIX)
# FR-M10-09b — the active-learning export's size. Retention bounds it in time;
# only this bounds it in bytes, and a full disk stops Postgres writing.
app.include_router(exports_router, prefix=API_PREFIX)
# M12's templated-query skill. The model never composes SQL (BDR-005).
app.include_router(assistant_router, prefix=API_PREFIX)
# M04's suspect trail. Read-only: nothing here writes `incidents.person_id`,
# because linking an incident to a person is an assertion that belongs behind a
# deliberate, audited action rather than a dashboard's page load.
app.include_router(reid_router, prefix=API_PREFIX)
app.include_router(lookout_incidents_router, prefix=API_PREFIX)
app.include_router(lookout_guards_router, prefix=API_PREFIX)
# DEMO ONLY (local): the scripted demo's state and Start / Reset, only when DEMO_MODE is on.
if settings.DEMO_MODE:
    from app.demo.router import router as demo_router  # noqa: E402

    app.include_router(demo_router, prefix=API_PREFIX)
if settings.DEMO_MODE or settings.RECORDING_MODE:
    from app.demo.router import recording_router  # noqa: E402

    app.include_router(recording_router, prefix=API_PREFIX)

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


@app.get("/.well-known/nigraan.json", tags=["meta"])
async def discovery():
    """How a guard's phone confirms what it has found — BDR-009, FR-M06-09a.

    **Unauthenticated by necessity**: the app reads this *before* it can log in.
    A well-known URI rather than a path under `/api/v1` for the same reason —
    the client does not yet know where the API lives, which is one of the things
    this tells it.

    Without this, "configured host" means typing an address and hoping: a
    captive portal, the wrong site's server, or a router's admin page all answer
    on port 8000 and none of them say so.
    """
    return discovery_document()
