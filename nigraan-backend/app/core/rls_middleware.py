"""Every request starts with no database identity — FR-M01-02, task O-23.

Migration **019** puts policies on `incidents` that read `app.role` and
`app.user_id`, and `app/db/rls.py` stamps those onto every transaction from a
`contextvars` actor. This middleware sets that actor to `ANONYMOUS` at the
start of each request; `get_current_user` upgrades it once a user is resolved.

**The direction matters, and it is the opposite of the background default.**
Outside a request the actor defaults to `SYSTEM`, because a worker is not a
person and fourteen modules build their own sessions. Inside a request that
default would be a hole: a handler that reads `incidents` without resolving a
user would inherit full access from a process-wide default. Stamping
`ANONYMOUS` first means such a handler gets **zero rows** instead, and an
insert is refused by the policy rather than by a code review.

**Pure ASGI, not `BaseHTTPMiddleware`, for the reason `CorrelationMiddleware`
already documents**: `BaseHTTPMiddleware` runs the endpoint in a separate task,
so a `ContextVar` set in the middleware is invisible to the endpoint. The
actor would be `ANONYMOUS` in the middleware's own frame and `SYSTEM` — the
process default — everywhere the queries actually run. It would look like it
worked, and it would be the exact failure this whole item exists to prevent:
a policy that is populated and unenforced.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Receive, Scope, Send

from app.db.rls import as_anonymous


class RLSActorMiddleware:
    """Pure ASGI. Marks the request unauthenticated until proven otherwise."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            # No token reset, for the reason `CorrelationMiddleware` gives: an
            # ASGI app runs each request in its own task and therefore its own
            # context copy, so this cannot leak into another request.
            as_anonymous()
        await self.app(scope, receive, send)
