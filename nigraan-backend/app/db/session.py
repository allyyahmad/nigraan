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

import logging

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

# `pool_pre_ping`: a connection dropped while idle (a Docker or WSL restart, a
# network blip) is replaced, rather than failing whoever draws it next with a 500.
engine = create_async_engine(settings.DATABASE_URL, echo=settings.DEBUG, pool_pre_ping=True)

SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


#: FR-M12-06's engine. Falls back to the application role when unset, **and
#: says so loudly** — an unconfigured read-only DSN is a silently missing
#: security layer, which is exactly the failure this project keeps finding.
#: The fallback exists so a clean clone still runs; it is not a safe default.
if settings.READONLY_DATABASE_URL:
    readonly_engine = create_async_engine(settings.READONLY_DATABASE_URL, echo=settings.DEBUG)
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
