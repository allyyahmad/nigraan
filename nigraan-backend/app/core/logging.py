"""Structured logging and correlation — NFR-OBS-1 and NFR-OBS-2, task 6.8.

    NFR-OBS-1  every service emits JSON with level, timestamp, service and
               correlation_id
    NFR-OBS-2  one correlation_id is traceable from the originating frame batch
               through detection, incident creation, evidence capture and
               notification delivery

Five processes write these logs — `api`, `pipeline`, `triage`, `worker`,
`beat` — and before this they wrote four different plain-text formats with no
service name and no correlation id in any of them. `correlation_id` existed as a
*column* and travelled correctly through the data; none of it reached a log
line, so the one question the field exists to answer — *"show me everything that
happened to this event"* — could not be asked.

**The id travels in a `ContextVar`, not a parameter.** Threading it through every
function that might log is the obvious approach and it does not survive contact
with the code: the interesting log lines come from `stream_reader`, from
SQLAlchemy, from a library three frames down. A context variable is read by the
filter at emit time, so a function that knows nothing about correlation still
logs the right id. `ContextVar` rather than a global because these processes are
async and interleave several events at once — a global would attribute one
camera's log line to another camera's incident, which is worse than no id.

**Scrubbing still comes first.** `CredentialFilter` (FR-M02-05) is installed
ahead of everything here, and the JSON formatter renders `record.getMessage()`
*after* it has run. Extra fields are scrubbed here too — a filter that cleans the
message and then lets a credential out through `extra={"url": ...}` would be
worse than no filter, because it would look like one.
"""

from __future__ import annotations

import contextvars
import datetime as _dt
import json
import logging
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from app.core.log_filter import CredentialFilter, scrub

#: The current event's id, or `None` outside any event. Read by
#: `CorrelationFilter` at emit time.
_CORRELATION: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "correlation_id", default=None
)

#: Header the API reads and echoes, so a correlation started in a browser or by
#: a probe continues into the server rather than being replaced.
CORRELATION_HEADER = "X-Correlation-ID"

#: Longer than eight characters collides too often across a shift; a full uuid4
#: is 36 characters in every line of every service and makes logs unreadable.
#: Twelve hex characters is ~2.8e14 values, which is ample for a day's events on
#: one estate and still short enough to read off a screen and grep for.
_ID_LENGTH = 12

#: Attributes the standard library puts on every record. Anything else was put
#: there by a caller's `extra=` and is worth keeping.
_STANDARD = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
        "correlation_id",
    }
)


def new_correlation_id() -> str:
    return uuid.uuid4().hex[:_ID_LENGTH]


def get_correlation_id() -> str | None:
    return _CORRELATION.get()


def set_correlation_id(value: str | None) -> contextvars.Token:
    """Set it for the current context. Returns a token for `reset`."""
    return _CORRELATION.set(value)


@contextmanager
def correlation_scope(value: str | None = None) -> Iterator[str]:
    """Run a block under one correlation id, restoring whatever came before.

    **Restores rather than clears.** A consumer handling message B inside a
    context that was already handling A must not leave B's id behind — the next
    unrelated line would be filed under the wrong event, which is the failure
    mode that makes a correlation id worse than none.
    """
    cid = value or new_correlation_id()
    token = _CORRELATION.set(cid)
    try:
        yield cid
    finally:
        _CORRELATION.reset(token)


class CorrelationFilter(logging.Filter):
    """Attach the current correlation id to every record.

    A filter rather than a formatter concern: `record.correlation_id` is then
    available to *any* formatter, including the plain-text one used in local
    development, so the two formats carry the same information.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "correlation_id"):
            record.correlation_id = _CORRELATION.get()
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line — NFR-OBS-1's four required fields, plus extras."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            # RFC 3339 in UTC. Local time in a log shipped off a box in Karachi
            # and read anywhere else is a timestamp nobody can order events by.
            "timestamp": _dt.datetime.fromtimestamp(record.created, tz=_dt.timezone.utc).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "service": self.service,
            "correlation_id": getattr(record, "correlation_id", None),
            "logger": record.name,
            "message": scrub(record.getMessage()),
        }

        if record.exc_info:
            payload["exception"] = scrub(self.formatException(record.exc_info))
        if record.stack_info:
            payload["stack"] = scrub(self.formatStack(record.stack_info))

        for key, value in record.__dict__.items():
            if key in _STANDARD or key in payload or key.startswith("_"):
                continue
            payload[key] = scrub(value) if isinstance(value, str) else value

        # `default=str` rather than letting a UUID or a datetime raise: a log
        # line that cannot serialise is a log line that does not exist, and the
        # moment it matters is the moment something is already wrong.
        return json.dumps(payload, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """Human-readable, for a developer tailing one service.

    Carries the correlation id too, in brackets — the formats differ in shape,
    not in what they know.
    """

    def __init__(self, service: str) -> None:
        super().__init__("%(asctime)s %(levelname)-7s %(name)s %(message)s")
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        cid = getattr(record, "correlation_id", None)
        return f"{base}  [{self.service}{'/' + cid if cid else ''}]"


#: Loggers that install handlers of their own. Left with handlers attached they
#: emit a second, unstructured copy of every line — so they are emptied and made
#: to propagate to the root handler configured here.
_NOISY = ("uvicorn", "uvicorn.error", "uvicorn.access", "celery", "celery.app.trace")


def configure(service: str, *, level: int | None = None, json_output: bool | None = None) -> None:
    """Install the root handler for this process. Idempotent.

    `service` is what NFR-OBS-1 calls the service field — the name a reader uses
    to tell five containers apart in one aggregated file.
    """
    if json_output is None:
        json_output = os.getenv("LOG_FORMAT", "json").lower() != "text"
    if level is None:
        level = getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)

    formatter = JsonFormatter(service) if json_output else TextFormatter(service)

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    # **Order matters.** Credentials are scrubbed before the correlation id is
    # attached and before anything is rendered; reversing these would format a
    # line and then scrub a string nobody reads.
    handler.addFilter(CredentialFilter())
    handler.addFilter(CorrelationFilter())

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)

    for name in _NOISY:
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True

    logging.getLogger(__name__).debug("logging configured for %s", service)


__all__ = [
    "CORRELATION_HEADER",
    "CorrelationFilter",
    "JsonFormatter",
    "TextFormatter",
    "configure",
    "correlation_scope",
    "get_correlation_id",
    "new_correlation_id",
    "set_correlation_id",
]
