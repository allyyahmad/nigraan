"""Celery application — the worker container's entrypoint.

Invoked as `celery -A app.tasks.celery_app worker`. Deliberately thin: task
modules get added to `include` as they land, and that list is the only thing
this file should need on the way to Phase 6.

**Redis is both broker and result backend.** That is one dependency instead of
two, and BDR-004 already mandates AOF persistence on Redis — durability is the
property a broker needs, so the requirement is satisfied for free rather than
argued for twice.

**Celery queues are not the detection stream.** The `detection` Redis Stream
read by the Triage consumer (BDR-004, FR-M06-01) is a separate mechanism with
separate delivery semantics. Celery carries *deferred* work — evidence
extraction, notification fan-out, the nightly backup, the shift briefing — and
must never become the path a detection event travels, because a busy worker
pool would then add latency to the alert path.
"""

from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging, task_postrun, task_prerun

from app.core.config import settings
from app.core.logging import configure as configure_logging
from app.core.logging import new_correlation_id, set_correlation_id

celery_app = Celery(
    "nigraan",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    # Task modules land here as they are written: app.notifications.tasks
    # (task 4.10), app.analytics.tasks (Phase 6).
    include=[
        "app.tasks.escalation_tasks",
        "app.tasks.retention_tasks",
        "app.tasks.notification_tasks",
        "app.tasks.briefing_tasks",
        "app.tasks.backup_tasks",
        "app.tasks.export_tasks",
        "app.tasks.uplink_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    # Pickle would let a compromised Redis execute arbitrary code in the worker.
    accept_content=["json"],
    # Times are stored and computed in UTC; Asia/Karachi is the display and
    # schedule timezone, which is what Beat's cron entries are written against
    # (a 06:00 shift briefing means 06:00 in Islamabad, not 06:00 UTC).
    timezone="Asia/Karachi",
    enable_utc=True,
    # Acknowledge after completion, not on receipt, and requeue if the worker
    # dies mid-task. Evidence extraction is the case that matters: losing it
    # silently leaves an incident with no clip and nothing to explain why.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Recycle workers periodically. The edge host is memory-constrained and the
    # image carries OpenCV and ONNX Runtime, both of which hold allocations
    # across tasks; a long-lived child grows until it is the reason Postgres
    # gets OOM-killed.
    worker_max_tasks_per_child=200,
    worker_prefetch_multiplier=1,
)


# ── Beat schedule ─────────────────────────────────────────────────────────────
# Run by the **separate `beat` container**, never by `worker -B`. Embedded beat
# is a development convenience whose failure mode here is silent and expensive:
# a second worker would schedule the same sweep, and every escalation would
# notify twice. One container makes the schedule visible in `docker compose ps`
# and keeps that mistake impossible to make by accident.
celery_app.conf.beat_schedule = {
    "escalate-unattended": {
        "task": "nigraan.escalate_unattended",
        "schedule": float(settings.ESCALATION_SWEEP_SECONDS),
    },
    "escalate-undispatched": {
        "task": "nigraan.escalate_undispatched",
        "schedule": float(settings.ESCALATION_SWEEP_SECONDS),
    },
    # B12: is the internet link up? FR-M07-11's partition banner reads it.
    "check-uplink": {
        "task": "nigraan.check_uplink",
        "schedule": float(settings.UPLINK_PROBE_SECONDS),
    },
    # FR-M06-10: "replay automatically within 60 seconds of reconnection".
    # Every 30 s gives two chances inside that window, and a sweep that simply
    # asks what is still owed needs no partition detector to notice the link
    # came back.
    "drain-notifications": {
        "task": "nigraan.drain_notifications",
        "schedule": 30.0,
    },
    # FR-M05-04b. **Daily, and at an hour nobody is watching cameras.** The
    # escalation sweeps chase a sixty-second deadline; this one chases thirty
    # days, so running it more often would only add noise around the one pass
    # a month that finds anything. 03:30 Asia/Karachi — `celery_app` is
    # configured in that timezone, which is what a cron entry here means.
    "purge-expired-originals": {
        "task": "nigraan.purge_expired_originals",
        "schedule": crontab(hour=3, minute=30),
    },
    # FR-M12-04. **06:00 Asia/Karachi, at the shift boundary** — `celery_app` is
    # configured in that timezone, so this means 06:00 in Islamabad rather than
    # 06:00 UTC. It runs *after* the overnight window it reports closes, which
    # is why the window ends at 06:00 too: a briefing generated mid-shift would
    # describe a night that had not finished.
    "shift-briefing": {
        "task": "nigraan.generate_shift_briefing",
        "schedule": crontab(hour=6, minute=0),
    },
    # FR-M13-08. **04:00, half an hour after the retention purge and two before
    # the briefing.** The ordering against `purge-expired-originals` is load
    # bearing rather than tidy: the purge destroys unblurred originals past
    # FR-M05-04b's window, and a backup taken *before* it would carry those
    # originals off-site for another retention cycle. Backing up after, with a
    # mirror that propagates deletions, keeps the guarantee true on both disks.
    "nightly-backup": {
        "task": "nigraan.nightly_backup",
        "schedule": crontab(hour=4, minute=0),
    },
    # FR-M10-09b. **03:00, before the backup at 04:00.** The export reads only
    # the blurred public copies, so the 03:30 retention purge is irrelevant to
    # it — but the backup mirrors whatever is on disk, and an export written
    # after it would wait a full day to be backed up.
    "active-learning-export": {
        "task": "nigraan.build_active_learning_export",
        "schedule": crontab(hour=3, minute=0),
    },
}


@celery_app.task(name="nigraan.ping")
def ping() -> str:
    """Liveness probe.

    Exists so the worker container has something real to execute before any
    domain task is written — `make demo` can prove the broker round-trips
    rather than only that a process started.
    """
    return "pong"


# ── Logging and correlation — NFR-OBS-1/02, task 6.8 ──────────────────────────


@setup_logging.connect
def _configure_celery_logging(**_: object) -> None:
    """Take logging over from Celery entirely.

    Connecting to `setup_logging` **suppresses Celery's own configuration**;
    without it Celery installs its own handlers and the worker emits a second,
    plain-text copy of every line beside the JSON one, which is worse than
    either format alone.

    The service name distinguishes the two processes that share this module:
    `beat` decides *when* something runs and `worker` runs it, and a scheduling
    problem looks nothing like an execution problem in a log.
    """
    import sys

    service = "beat" if any("beat" in arg for arg in sys.argv) else "worker"
    configure_logging(service)


@task_prerun.connect
def _start_task_correlation(task_id: str | None = None, task=None, **_: object) -> None:
    """Every task run gets an id, so its log lines are attributable.

    Derived from Celery's own `task_id` rather than generated: a task that is
    **retried** keeps the same id, and following one delivery across its
    attempts is exactly what this field is for. A fresh id per attempt would
    scatter one problem across three unrelated chains.

    A task that knows a better id — the incident it is notifying about — narrows
    it further with `correlation_scope` inside the task body; this is the
    fallback for everything that does not.
    """
    set_correlation_id((task_id or new_correlation_id()).replace("-", "")[:12])


@task_postrun.connect
def _end_task_correlation(**_: object) -> None:
    """Clear it, so a pooled worker thread does not file the next task's lines
    under the previous task's id."""
    set_correlation_id(None)
