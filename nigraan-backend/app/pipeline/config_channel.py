"""`config:pipeline` — configuration changes reaching M03 — task 3.7.

FR-M07-09 and FR-M13-04 both give the same budget: **within 5 seconds, without
a restart.** An operator draws a zone, sets it active, and walks into frame; if
the rule engine is still holding the configuration it loaded at boot, nothing
fires and the feature looks broken.

**Pub/sub, not a stream, and BDR-004 already drew this line.** Detections go on
a durable stream because losing one loses an incident. A configuration change is
worthless if stale: a pipeline process that was not running has nothing to
reload, and when it starts it reads the current configuration from the database
anyway. "Delivered to whoever is listening now" is exactly right here, and it is
the same reasoning that keeps revocation on pub/sub.

**The message carries no configuration.** It says *something changed*, and the
subscriber re-reads from Postgres. Sending the new zone would mean two sources
of truth racing — a subscriber that missed one message would hold a stale
polygon forever, where a re-read is always current. It also keeps the channel
small enough not to care about payload limits.
"""

from __future__ import annotations

import logging
from typing import Literal

import redis.asyncio as aioredis

log = logging.getLogger(__name__)

CONFIG_CHANNEL = "config:pipeline"

#: What changed. The subscriber may reload selectively; today it reloads zones.
ConfigTopic = Literal["zones", "pipeline", "cameras"]


async def publish_config_change(redis: aioredis.Redis, topic: ConfigTopic) -> int:
    """Tell every pipeline process that `topic` changed. Returns subscriber count.

    The count is returned rather than discarded so a caller can log that nothing
    was listening — on a single-node deployment that means the pipeline is down,
    which is worth knowing at the moment somebody edits a zone and expects it to
    take effect.
    """
    receivers = await redis.publish(CONFIG_CHANNEL, topic)
    if receivers == 0:
        log.info(
            "config change '%s' published with no pipeline listening; "
            "it will be picked up when one starts and reads the database",
            topic,
        )
    return receivers


async def watch_config(redis: aioredis.Redis, on_change) -> None:
    """Call `on_change(topic)` whenever configuration changes. Runs forever.

    Retries rather than exits. A subscriber that dies on a transient Redis blip
    takes the 5-second guarantee with it silently: zones would keep working with
    whatever configuration was loaded at boot, and every edit after that would
    appear to do nothing.
    """
    import asyncio

    backoff = 1.0
    while True:
        pubsub = redis.pubsub(ignore_subscribe_messages=True)
        try:
            await pubsub.subscribe(CONFIG_CHANNEL)
            log.info("watching %s for configuration changes", CONFIG_CHANNEL)
            backoff = 1.0
            async for message in pubsub.listen():
                raw = message.get("data")
                topic = raw.decode() if isinstance(raw, bytes) else raw
                if not topic:
                    continue
                try:
                    await on_change(topic)
                except Exception:
                    # One bad reload must not stop the watcher. The next change
                    # gets another attempt, and a stuck subscriber is worse than
                    # a failed reload.
                    log.exception("reloading after '%s' failed", topic)
        except asyncio.CancelledError:
            raise
        except Exception as err:
            log.warning("config watcher lost Redis (%s); retrying in %.0fs", err, backoff)
        finally:
            try:
                await pubsub.aclose()
            except Exception as close_err:  # noqa: BLE001 — already failing
                log.debug("could not close the config pubsub: %s", close_err)

        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30.0)
