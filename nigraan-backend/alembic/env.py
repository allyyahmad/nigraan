"""
Alembic async env.py — works with SQLAlchemy 2.x asyncpg engine.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

import app.models  # noqa: F401 — side-effect: registers all ORM classes
from alembic import context
from app.core.config import settings

# Make all models visible to Alembic auto-generate
from app.db.base import Base  # noqa: F401 — required to populate metadata

# ---------------------------------------------------------------------------
# Alembic Config object (access to values in alembic.ini)
# ---------------------------------------------------------------------------
config = context.config

# Override the sqlalchemy.url with value from pydantic settings.
#
# **`MIGRATION_DATABASE_URL` first, and it is not optional in a real
# deployment.** Since migration 017 the application connects as `nigraan_app`,
# a role with DML and no DDL — which is the entire point, because a role that
# can create and drop tables is a role row-level security cannot constrain.
# Alembic must therefore connect as the owner. Without this line `make migrate`
# fails on the first `CREATE TABLE` with a permission error that reads like a
# broken migration rather than a missing credential.
config.set_main_option(
    "sqlalchemy.url", settings.OWNER_DATABASE_URL or settings.DATABASE_URL
)

# Interpret the config file for Python logging (if present)
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Metadata for autogenerate support
target_metadata = Base.metadata


# ---------------------------------------------------------------------------
# Offline migrations (no live DB connection)
# ---------------------------------------------------------------------------
def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------------------------------------------------
# Online migrations (async)
# ---------------------------------------------------------------------------
def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
