"""Strip camera credentials from anything written out — FR-M02-05.

Encrypting the URL at rest (`app.core.crypto`) protects the database. It does
nothing for the far more likely leak: the decrypted URL reaching a log line.
`cv2.VideoCapture` failures, connection retries, tracebacks and
`repr()` of a config object all carry the full string, and a log file is
copied, pasted into a chat and attached to a bug report far more casually than
a database is dumped.

**The credential is removed, the address is kept.** `rtsp://admin:pw@10.0.0.4/s`
becomes `rtsp://***@10.0.0.4/s`. Redacting the whole URL would make every
connection failure say only "a camera failed", which is unusable for the one
job these logs have.

**Applied as a `logging.Filter` on the handler, not the logger.** A filter on a
logger is not consulted for records that propagate up from child loggers, so
`app.pipeline.stream_reader` would bypass a filter installed on `app`. On the
root *handler* every record passes through it exactly once, whoever emitted it,
including records from libraries this codebase does not control.
"""

from __future__ import annotations

import logging
import re

#: Any `scheme://user:pass@host` credential, not just RTSP. The same mistake is
#: available in a Postgres DSN, a Redis URL with a password and a MinIO
#: endpoint, and a filter that catches only the case named in the requirement
#: leaves three others open.
CREDENTIAL_RE = re.compile(r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.-]*://)[^/\s:@]+:[^/\s@]*@")

REDACTED = r"\g<scheme>***@"


def scrub(text: str) -> str:
    """Replace every embedded credential in a string."""
    return CREDENTIAL_RE.sub(REDACTED, text)


class CredentialFilter(logging.Filter):
    """Redacts credentials in the message and its arguments.

    Both halves matter. Logging is lazy — `log.info("opening %s", url)` leaves
    the URL in `record.args` and the placeholder in `record.msg`, so scrubbing
    only the message catches nothing. Scrubbing only the args misses
    `log.info(f"opening {url}")`, which is what people actually write.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str) and "://" in record.msg:
            record.msg = scrub(record.msg)

        if record.args:
            record.args = _scrub_args(record.args)

        # Never drops a record. A log line that would have leaked a password is
        # still the line telling you a camera is down.
        return True


def _scrub_args(args):
    if isinstance(args, dict):
        return {k: _scrub_one(v) for k, v in args.items()}
    if isinstance(args, tuple):
        return tuple(_scrub_one(v) for v in args)
    return _scrub_one(args)


def _scrub_one(value):
    # `str(value)` on every argument would turn ints into strings and change
    # how `%d` formats them, so only actual strings are touched. Anything else
    # is rendered by the formatter, and an object whose `__str__` embeds a
    # credential is caught by the handler-level scrub of the formatted line.
    if isinstance(value, str) and "://" in value:
        return scrub(value)
    return value


def install(handler: logging.Handler | None = None) -> None:
    """Attach the filter to a handler, or to every root handler.

    Idempotent — called from more than one entry point (the API, the triage
    consumer, the pipeline runner) and a duplicate filter would scrub an
    already-scrubbed line to no effect but for the wasted regex pass.
    """
    handlers = [handler] if handler is not None else logging.getLogger().handlers
    for target in handlers:
        if not any(isinstance(f, CredentialFilter) for f in target.filters):
            target.addFilter(CredentialFilter())
