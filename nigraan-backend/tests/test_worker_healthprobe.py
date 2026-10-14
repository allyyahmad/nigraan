"""The worker health probe must stay cheap — **O-13**.

`app/tasks/healthprobe.py` exists because the probe was loading the whole
application to ask a worker whether it was alive. `celery -A app.tasks.celery_app
inspect ping` imports every task module, and through them the models and
SQLAlchemy, before a byte reaches Redis. Docker killed it at a 10 s timeout
three times and condemned a working worker, on exactly the load SC-2 specifies.

**The way this regresses is one import.** Somebody needs a setting, writes
`from app.core.config import settings`, and the probe quietly costs what it
used to — with nothing failing, because the probe still works. So this is
asserted structurally, against the module's own AST, in the same way
`test_reid_embedder.py` proves no path can fabricate an embedding.

**What the measurement actually showed, recorded here because it contradicts
the obvious guess.** `import celery` is cheap (~1.1 s in this container, over a
0.9 s bare interpreter); `import redis` is *not* (~6.2 s); and constructing a
`Celery` app is where the rest goes. So a probe written with `redis-py` instead
would have been slower than the one it replaced. Five interleaved runs each:
worst case **14.9 s** against **19.7 s**, median **10.9 s** against **12.2 s**.
That is a 25 % cut in the number a timeout trips on, not a cheap probe — the
remaining cost is the interpreter, the app construction and the round trip.
Getting under a second means the worker reporting its own liveness into Redis
and the probe reading it over a raw socket, which is recorded against O-13
rather than half-built here.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

PROBE = pathlib.Path("app/tasks/healthprobe.py")

#: Every module the probe is allowed to import. `celery` is the point of it;
#: `os` reads one environment variable. Nothing from `app` — that is the rule.
ALLOWED_ROOTS = {"celery", "os", "__future__"}


def _imports(tree: ast.Module) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found


def test_the_probe_imports_nothing_from_the_application():
    """**The assertion that keeps O-13 closed.**

    A single `from app.…` import restores the cost the module was written to
    remove, and does it without breaking anything, so no behavioural test could
    notice.
    """
    tree = ast.parse(PROBE.read_text(encoding="utf-8"))
    offenders = sorted(_imports(tree) - ALLOWED_ROOTS)
    assert not offenders, (
        "the worker health probe must not import the application; found: "
        + ", ".join(offenders)
        + ". Reading a setting costs what this module exists to avoid"
    )


def test_it_reads_the_broker_from_the_environment():
    """Not from `app.core.config`, which is most of what it avoids importing."""
    source = PROBE.read_text(encoding="utf-8")
    assert "os.environ" in source
    assert "app.core.config" not in source.replace("`app.core.config`", "")


def test_it_declares_a_celery_app_the_cli_can_address():
    """`celery -A app.tasks.healthprobe` needs a module-level `app`.

    Imported rather than parsed, because a typo here is a probe that fails on
    every interval with `Unable to load celery application` — which reads as a
    broken worker.
    """
    from celery import Celery

    from app.tasks import healthprobe

    assert isinstance(healthprobe.app, Celery)
    assert healthprobe.app.conf.broker_url, "a probe with no broker cannot ping"


def test_the_probe_and_the_real_app_share_a_broker():
    """A probe pointed at a different Redis would answer about nothing.

    This is the failure that looks like success: `inspect ping` against an empty
    broker reports no nodes, the healthcheck fails, and the worker gets
    restarted forever for being healthy.
    """
    from app.tasks import celery_app, healthprobe

    assert healthprobe.app.conf.broker_url == celery_app.celery_app.conf.broker_url


@pytest.mark.parametrize("forbidden", ["sqlalchemy", "pydantic", "app"])
def test_named_heavyweights_are_absent(forbidden):
    """Spelled out as well as excluded by the allow-list, so a failure names
    the thing that went wrong rather than the rule that caught it."""
    tree = ast.parse(PROBE.read_text(encoding="utf-8"))
    assert forbidden not in _imports(tree)
