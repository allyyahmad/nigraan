"""A Celery app that exists only to be pinged — closes **O-13**.

The worker's healthcheck probes the *round trip*, not the process, because a
worker that is running with a dropped broker connection is a real and quiet
failure. That part was right. What was wrong is what the probe had to load to
do it.

`celery -A app.tasks.celery_app inspect ping` is a fresh CLI process, and
`app.tasks.celery_app` imports every task module, and through them the models
and SQLAlchemy. **Measured in this container: 9.7 s of imports before a single
byte reaches Redis** (the item recorded 5.7 s; a loaded host makes it worse).
Add a broadcast round trip while the pipeline is decoding eight cameras and the
probe took 14–23 s while exiting 0. Docker killed it at a 10 s timeout, three
times, and condemned a working worker — on exactly the load SC-2 specifies.

The mitigation was to raise the timeout to 30 s, which bought headroom and left
the probe expensive. **This is the fix: `inspect ping` never needed the task
registry.** It opens a broker connection, broadcasts to a named destination and
waits for a reply. The registry matters to a worker executing a task, not to a
control message asking whether anyone is home. So this module declares a Celery
app with the same broker and *no* task imports, and the probe targets it.

**`os.environ`, not `app.core.config`.** Reading the DSN through settings would
import pydantic-settings and the configuration module, which is most of what
this file exists to avoid. The broker URL is one environment variable that
every worker already has; taking it directly keeps the import graph at
`celery` and nothing else.

Not used by anything that runs work. If this module ever needs an import from
the rest of `app`, that is the signal it has stopped being a health probe.
"""

from __future__ import annotations

import os

from celery import Celery

#: **The same default `app.core.config` uses — and for a while it was not.**
#:
#: This said `redis://redis:6379/0` beneath a comment claiming it matched the
#: app, which defaults to `redis://localhost:6379/0`. Inside the stack nobody
#: could tell: every container sets `REDIS_URL`, so both read the variable and
#: `test_the_probe_and_the_real_app_share_a_broker` passed. CI sets nothing, so
#: it was the first place the two defaults were ever compared — and the test,
#: correctly, failed.
#:
#: Copied rather than imported, because importing `app.core.config` is most of
#: what this module exists to avoid. That test is what keeps the copy honest.
BROKER = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

#: The name matters: `inspect ping -d celery@<host>` addresses a worker node,
#: and nodes are discovered over the broker rather than through this object.
#: An app with no tasks can still ask.
app = Celery("nigraan-healthprobe", broker=BROKER)

# Keep the control replies short-lived. A probe's reply queue that outlives the
# probe is litter in Redis, once every 30 seconds, forever.
app.conf.broker_connection_retry_on_startup = False
app.conf.result_backend = None
