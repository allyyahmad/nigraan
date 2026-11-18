"""Database sessions — one for the application, one that cannot write.

**Two engines, and the second is FR-M12-06.**

> Execute all queries through a PostgreSQL role holding **`GRANT SELECT` only**,
> as defence in depth.

BDR-005 already removes the injection class the read-only role guards against:
the assistant never composes SQL, it picks one of eight fixed templates, and an
AST test proves the SQL cannot be built. The requirement calls this *defence in
depth*, and defence in depth only means anything when the second layer holds
after the first has failed. A `GRANT SELECT`-only role is that layer — it is
what stands between a future bug in template selection and a `DELETE`.

**Neither engine is a superuser, and that is what makes any of this real.**
Migration 017 records the measurement: as a superuser, a deny-all RLS policy
returned every row and an `UPDATE` succeeded after `REVOKE`. The roles came
first because without them the grants are decorative.
"""

import asyncio
import logging

import asyncpg
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.rls import install as install_rls

log = logging.getLogger(__name__)

#: FR-M01-02. Stamps `app.role` and `app.user_id` on every transaction so a
#: policy can act on them — see `app/db/rls.py` for why it is per-transaction
#: and not a variable set once. Idempotent; `app/db/base.py` calls it too,
#: because that is the import every session-creating module actually shares.
install_rls()

#: How many times a brand-new connection is tried before the request fails.
CONNECT_ATTEMPTS = 3


def _retrying_connect(url: str):
    """A connection factory that tries again when the first attempt is reset.

    `pool_pre_ping` replaces a connection that dropped while idle, but cannot help a
    *new* connection that is reset during its handshake. That is what Docker Desktop's
    Windows port forwarding does under load ("WinError 64: the specified network name
    is no longer available"), and without a retry it reaches the user as a 500 on
    sign-in. Three tries 0.2 s apart cost nothing when the first succeeds. A database
    that is really down still fails, after about a second, with the last error.
    """
    dsn = url.replace("postgresql+asyncpg://", "postgresql://", 1)

    async def connect():
        last: Exception | None = None
        for attempt in range(1, CONNECT_ATTEMPTS + 1):
            try:
                return await asyncpg.connect(dsn, timeout=10)
            except (OSError, asyncio.TimeoutError, asyncpg.PostgresConnectionError) as err:
                last = err
                log.warning("database connection attempt %d failed: %s", attempt, err)
                if attempt < CONNECT_ATTEMPTS:
                    await asyncio.sleep(0.2 * attempt)
        raise last  # type: ignore[misc]

    return connect


def _engine(url: str, **options):
    # A URL with options of its own (`?ssl=...`) is left to the driver's own parser.
    if "?" in url or not url.startswith("postgresql+asyncpg://"):
        return create_async_engine(url, **options)
    return create_async_engine(url, async_creator=_retrying_connect(url), **options)


# `pool_pre_ping`: a connection dropped while idle (a Docker or WSL restart, a
# network blip) is replaced, rather than failing whoever draws it next with a 500.
engine = _engine(settings.DATABASE_URL, echo=settings.DEBUG, pool_pre_ping=True)

SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


#: FR-M12-06's engine. Falls back to the application role when unset, **and
#: says so loudly** — an unconfigured read-only DSN is a silently missing
#: security layer, which is exactly the failure this project keeps finding.
#: The fallback exists so a clean clone still runs; it is not a safe default.
if settings.READONLY_DATABASE_URL:
    readonly_engine = _engine(settings.READONLY_DATABASE_URL, echo=settings.DEBUG)
else:
    log.warning(
        "READONLY_DATABASE_URL is unset — the assistant will query through the "
        "application role instead of a SELECT-only one (FR-M12-06 unmet)"
    )
    readonly_engine = engine

ReadOnlySessionLocal = sessionmaker(readonly_engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    async with SessionLocal() as session:
        yield session


async def get_readonly_db():
    """A session that the database itself will not let write — FR-M12-06.

    Used by the assistant's query path only. The *audit* row recording what was
    asked is written through `get_db`, because recording the question is not
    part of answering it and a read-only role must not be able to.
    """
    async with ReadOnlySessionLocal() as session:
        yield session
