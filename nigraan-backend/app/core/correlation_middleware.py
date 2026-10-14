"""Every HTTP request runs under a correlation id — NFR-OBS-1/02, task 6.8.

The API is one of two places a traceable chain begins. The other is a frame
batch in the pipeline; this is the one where an operator verifies an incident,
a guard acknowledges a dispatch, or an admin changes a threshold — and each of
those fans out into socket emissions, Redis publishes and Celery tasks whose log
lines are otherwise impossible to tie back to the click that caused them.

**An inbound header wins.** A client that already has an id — a probe, a browser
that started one, another service calling in — keeps it, so the chain crosses
the boundary instead of restarting at it. Only a request without one gets a new
id.

**The id is echoed on the response.** Without that, a caller looking at a failed
request has no way to name it when asking what happened, which is most of the
value of having one.

**`BaseHTTPMiddleware` is deliberately not used.** It runs the endpoint in a
separate task, and `ContextVar` values set in the middleware are not visible to
code running in that task — the id would be attached to the middleware's own log
lines and to nothing else, which looks like it works until you read the logs.
A pure-ASGI middleware sets the context in the same task the endpoint runs in.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import CORRELATION_HEADER, new_correlation_id, set_correlation_id

_HEADER_BYTES = CORRELATION_HEADER.lower().encode()

#: An id from outside is untrusted input and ends up in every log line for the
#: request. Bounded and restricted to characters that cannot break a JSON log
#: line, a grep, or a terminal — a header carrying a newline could otherwise
#: forge log entries.
_MAX_LENGTH = 64


def _clean(raw: bytes | None) -> str | None:
    if not raw:
        return None
    try:
        value = raw.decode("ascii", errors="strict").strip()
    except UnicodeDecodeError:
        return None
    if not value or len(value) > _MAX_LENGTH:
        return None
    if not all(c.isalnum() or c in "-_" for c in value):
        return None
    return value


class CorrelationMiddleware:
    """Pure ASGI. Sets the correlation context for the life of the request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        inbound = None
        for key, value in scope.get("headers", ()):
            if key.lower() == _HEADER_BYTES:
                inbound = _clean(value)
                break

        correlation_id = inbound or new_correlation_id()
        # No token reset: an ASGI app runs each request in its own task, and
        # therefore its own context copy, so this cannot leak into another
        # request. Resetting would matter only if requests shared a context,
        # and if they did, `set` would already have been the wrong tool.
        set_correlation_id(correlation_id)

        if scope["type"] == "websocket":
            await self.app(scope, receive, send)
            return

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                headers.append((_HEADER_BYTES, correlation_id.encode()))
            await send(message)

        await self.app(scope, receive, send_with_header)


__all__ = ["CorrelationMiddleware"]
