"""Per-IP rate limiting and failed-login accounting. Closes **D31**.

FR-M01-04 asks for three things, in this order:

1. **Per-IP rate limiting on every `/auth/*` endpoint, evaluated before any
   per-account lockout is considered.**
2. **Progressive delay** rather than immediate hard lockout for `OPERATOR`.
3. Hard lockout after 5 consecutive failures **within a 10-minute window** for
   every other role.

The ordering in (1) is the whole point, and it is what the previous
implementation had backwards. Counting failures per *account* and locking the
account is not a brute-force defence — it is a **denial-of-service tool handed
to the attacker**. M01-R3 names the scenario: fail five logins against each
operator account and the night shift cannot sign in. The limiter has to bite the
source of the traffic first, so an attacker exhausts their own budget before
they can lock anybody out.

**Why the window lives in Redis.** `users.failed_attempts` is a column, but a
column cannot expire. The previous code incremented it forever and never
consulted `FAILED_WINDOW_MINUTES`, so four failures last month plus one typo
today locked the account. A Redis key with a TTL *is* the sliding window: it
disappears on its own after ten quiet minutes, and the column is kept in step
so the ERD's field still means what it says.
"""

from __future__ import annotations

from fastapi import HTTPException, status
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.config import settings

_IP_KEY = "ratelimit:auth:{ip}"
_FAIL_KEY = "authfail:{user_id}"


async def enforce_ip_rate_limit(redis, ip: str | None) -> None:
    """Raise 429 when an address exceeds its per-minute budget on `/auth/*`.

    Called before credentials are examined, so a flood costs the attacker their
    budget rather than costing a legitimate user their account.

    A missing address does not bypass the limit silently — it means the request
    arrived without one, which on this deployment should not happen; it is
    allowed through rather than blocking every caller if the proxy is
    misconfigured, and the audit row still records the attempt.
    """
    if ip is None or redis is None:
        return

    key = _IP_KEY.format(ip=ip)
    try:
        count = await redis.incr(key)
    except RedisConnectionError:
        # A pooled connection that Docker Desktop reset while idle fails once;
        # the next attempt opens a fresh one. Without this the user's first
        # sign-in after a stall is a 500 and they see no way forward. A second
        # failure is real and still propagates (fail closed, never skip the limit).
        count = await redis.incr(key)
    if count == 1:
        # Only the first request in a window sets the expiry. Refreshing it on
        # every request would let a steady stream hold the key open forever and
        # never reset the count.
        await redis.expire(key, 60)

    if count > settings.AUTH_RATE_LIMIT_PER_MINUTE:
        retry_after = await redis.ttl(key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts from this address",
            headers={"Retry-After": str(max(retry_after, 1))},
        )


async def record_failed_login(redis, user_id) -> int:
    """Count a failure inside the rolling window and return the running total.

    The key's TTL is the window. Ten quiet minutes and the count is gone, which
    is what "5 consecutive failures within a 10-minute window" actually means.
    """
    if redis is None:
        return 1

    key = _FAIL_KEY.format(user_id=user_id)
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, settings.FAILED_WINDOW_MINUTES * 60)
    return int(count)


async def clear_failed_logins(redis, user_id) -> None:
    """Forget an account's failures. Called on a successful sign-in and unlock."""
    if redis is not None:
        await redis.delete(_FAIL_KEY.format(user_id=user_id))


def progressive_delay_seconds(attempts: int) -> int:
    """Backoff for an OPERATOR, in seconds. Never a hard lock.

    An operator is the one role that must not be lockable, because locking one
    is indistinguishable from attacking the control room (M01-R3). They get a
    delay that doubles instead:

        1-2 failures  no delay      — typing a password wrong twice is normal
        3             2 s
        4             4 s
        5             8 s
        6             16 s
        7             32 s
        8+            60 s (capped)

    Capped, because an unbounded delay is a lock wearing a different hat. Sixty
    seconds still costs an attacker roughly a minute per guess, which against a
    bcrypt-cost-12 hash makes brute force hopeless, while an operator who has
    fumbled their password waits a minute rather than losing their shift.
    """
    if attempts < 3:
        return 0
    return min(2 ** (attempts - 2), 60)
