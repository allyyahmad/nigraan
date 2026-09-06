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

from app.core.config import settings

celery_app = Celery(
    "nigraan",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    # Task modules land here as they are written: app.evidence.tasks (Phase 4),
    # app.notifications.tasks (Phase 4), app.analytics.tasks (Phase 6).
    include=["app.tasks.escalation_tasks"],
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
}


@celery_app.task(name="nigraan.ping")
def ping() -> str:
    """Liveness probe.

    Exists so the worker container has something real to execute before any
    domain task is written — `make demo` can prove the broker round-trips
    rather than only that a process started.
    """
    return "pong"
