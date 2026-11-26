"""
Shared async Redis client instance, initialised on startup.
"""

import redis.asyncio as aioredis
from redis.asyncio.retry import Retry
from redis.backoff import ExponentialBackoff
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.config import settings

redis_client: aioredis.Redis | None = None


async def init_redis() -> None:
    global redis_client
    redis_client = aioredis.from_url(
        settings.REDIS_URL,
        encoding="utf-8",
        decode_responses=False,
        # A pooled connection that Docker's Windows port forwarding dropped while
        # idle fails on first use ("WinError 64"). Ping idle connections, and retry
        # a command once or twice on a fresh one, rather than answering the user's
        # sign-in with a 500.
        #
        # **Connection errors only, never a timeout.** A reset connection almost
        # always failed before Redis ran the command, so sending it again is
        # safe. A timeout may come *after* Redis ran it, and a write sent twice
        # is then two stream entries (two evidence requests, two incidents) or
        # a counter bumped twice.
        health_check_interval=15,
        socket_keepalive=True,
        retry=Retry(ExponentialBackoff(cap=0.5, base=0.05), 3),
        retry_on_error=[RedisConnectionError, ConnectionResetError],
    )


async def close_redis() -> None:
    global redis_client
    if redis_client:
        await redis_client.aclose()
        redis_client = None


async def get_redis() -> aioredis.Redis:
    """FastAPI dependency — yields the shared Redis client."""
    if redis_client is None:
        raise RuntimeError("Redis not initialised; call init_redis() on startup.")
    return redis_client
