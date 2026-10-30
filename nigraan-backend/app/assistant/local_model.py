"""The on-device narrator — FR-M12-05, task 6.3.

> When the link is unavailable: templated queries SHALL execute and return
> formatted results **with no model involvement at all**; narration and briefing
> SHALL fall back to the local quantised model. Because the local model competes
> for CPU with the detection pipeline, fallback generation is **restricted to
> scheduled or explicitly-requested operations** and SHALL display an
> **expected-duration indicator**. **Interactive conversational use is not
> supported** in fallback mode, and this limitation SHALL be stated in the UI.

Four obligations, and three of them are about *restraint* rather than
generation. `TECH_STACK_REVIEW` §10.3 is blunt about why: a ~2 GB Q4 3B model on
the edge CPU is usable for prose and is competing with eight cameras of
decoding, MOG2 and optical flow (risk **R15**). *"A stated constraint is a
strength; a discovered one is a defect."*

So this module is mostly a set of refusals:

- **One generation at a time.** A semaphore, not a queue — two briefings running
  concurrently would each take twice as long and steal from the pipeline while
  doing it.
- **Explicit or scheduled only.** The query skill never reaches here; FR-M12-05
  says it must not, and it needs nothing from a model anyway.
- **A duration estimate that is measured**, not guessed, and honest about having
  no measurement yet.

**No weights, no failure.** `build_narrator()` returns `PlainNarrator` when the
binding or the model file is absent and says so — the same shape as
`pipeline/factory.py`. Unlike the face blurrer, which returns `None` because a
stub would be a privacy breach, a plainer briefing is a correct briefing: the
honest fallback here is *prose somebody wrote rules for*, not silence.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from app.assistant.narrate import PlainNarrator
from app.assistant.payloads import BriefingPayload, NarrationPayload
from app.core.config import settings

log = logging.getLogger(__name__)

#: **One at a time.** `threading.Semaphore` rather than an asyncio one: the
#: generation call is a blocking C extension that must run in a worker thread,
#: and an asyncio primitive would guard the coroutine while two threads
#: happily ran the model anyway.
_GENERATION_SLOT = threading.Semaphore(1)

#: Seeded from the tech review's expectation for a ~3B Q4 model on this class of
#: CPU, and replaced by the first real measurement. Displayed before generation
#: starts, so it has to exist before anything has been measured.
_ESTIMATE_SECONDS = 25.0
_estimate_lock = threading.Lock()


def expected_seconds() -> float:
    """FR-M12-05's duration indicator.

    Returned rather than rendered so the caller can phrase it; what matters is
    that it is **the last measured run** once there has been one, not a constant
    somebody chose. A number that never moves is a guess wearing a measurement's
    clothes.
    """
    with _estimate_lock:
        return _ESTIMATE_SECONDS


def _record(seconds: float) -> None:
    """Fold a real run into the estimate.

    A rolling mean over the last few runs would be better; a plain replacement
    is honest and has no state to get wrong. The number's job is to set an
    expectation, not to be a benchmark.
    """
    global _ESTIMATE_SECONDS
    with _estimate_lock:
        _ESTIMATE_SECONDS = round(seconds, 1)


def model_available() -> tuple[bool, str]:
    """Whether a local model can actually run, and why not if it cannot.

    Two independent things — the binding and the weights — and an operator
    asking why the briefing reads plainly deserves to know which is missing.
    """
    path = Path(settings.ASSISTANT_MODEL_PATH)
    try:
        import llama_cpp  # noqa: F401
    except ImportError:
        return False, (
            "llama-cpp-python is not installed (the `assistant` extra). "
            "Briefings are written from rules instead."
        )
    if not path.exists():
        return False, (f"no local model at {path}. Briefings are written from rules instead.")
    return True, f"local model at {path}"


class LocalModelNarrator:
    """`llama.cpp` behind the `Narrator` protocol — FR-M12-05.

    **Takes a payload and nothing else**, like every narrator: the signature
    check in `test_assistant_narration.py` is what keeps FR-M12-03's "no
    database access" true for this implementation as much as the plain one.

    **The plain narrator is the prompt.** Rather than describing the payload to
    the model in prose of its own devising, this generates the deterministic
    text first and asks the model to improve it. Three things fall out: the
    model cannot omit a fact the rules include, a failure or a timeout degrades
    to text that was already correct, and the comparison "is the model actually
    better than the rules" is available at every call rather than as a one-off
    judgement.
    """

    def __init__(self, model_path: str | None = None) -> None:
        self._path = Path(model_path or settings.ASSISTANT_MODEL_PATH)
        self._plain = PlainNarrator()
        self._llm = None

    # -- the model itself ----------------------------------------------------

    def _load(self):
        """Loaded on first use, not at import.

        A 2 GB model read into memory by the API process at startup would cost
        every request that never asks for prose, on a host whose memory budget
        `docker-compose.yml` documents to the megabyte.
        """
        if self._llm is None:
            import llama_cpp

            log.info("loading local model from %s", self._path)
            self._llm = llama_cpp.Llama(
                model_path=str(self._path),
                n_ctx=settings.ASSISTANT_MODEL_CONTEXT,
                # Deliberately fewer than the host has. The detection pipeline
                # is the priority and R15 is the risk being managed; a model
                # given every core would make eight cameras stutter while it
                # writes a paragraph nobody is waiting on.
                n_threads=settings.ASSISTANT_MODEL_THREADS,
                verbose=False,
            )
        return self._llm

    def _improve(self, draft: str, instruction: str) -> str:
        """Ask the model to rewrite `draft`. Returns `draft` unchanged on any
        failure — a briefing that fails to generate is worse than a plain one."""
        if not _GENERATION_SLOT.acquire(blocking=False):
            # **Refused rather than queued.** Two concurrent generations halve
            # each other's speed and double the theft from the pipeline; the
            # caller gets correct text now instead of better text later.
            log.info("a generation is already running; returning the plain text")
            return draft

        started = time.monotonic()
        try:
            llm = self._load()
            result = llm.create_chat_completion(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You rewrite security shift notes so they read clearly. "
                            "Use only the facts given. Do not add detail, do not "
                            "speculate about causes, and do not soften what happened."
                        ),
                    },
                    {"role": "user", "content": f"{instruction}\n\n{draft}"},
                ],
                max_tokens=settings.ASSISTANT_MODEL_MAX_TOKENS,
                temperature=0.2,
            )
            text = result["choices"][0]["message"]["content"].strip()
            elapsed = time.monotonic() - started
            _record(elapsed)
            log.info("local model rewrote %d chars in %.1fs", len(draft), elapsed)
            # An empty or truncated answer is a failure that looks like success.
            return text or draft
        except Exception:
            log.exception("local generation failed; falling back to the plain text")
            return draft
        finally:
            _GENERATION_SLOT.release()

    # -- the Narrator protocol ----------------------------------------------

    def narrate(self, payload: NarrationPayload) -> str:
        return self._improve(
            self._plain.narrate(payload),
            "Rewrite this incident note as two or three plain sentences.",
        )

    def brief(self, payload: BriefingPayload) -> str:
        return self._improve(
            self._plain.brief(payload),
            "Rewrite this overnight briefing so a supervisor can read it in under a minute. "
            "Keep every number and every open item.",
        )


def build_narrator() -> tuple[object, str]:
    """The narrator this deployment can actually run, and why.

    Returns the reason as well as the object, for the same purpose
    `pipeline/factory.py` announces its choice: a briefing that reads plainly
    because no model is installed and one that reads plainly because the model
    failed are different situations, and the log should say which.
    """
    available, reason = model_available()
    if not available:
        log.info("assistant narration: %s", reason)
        return PlainNarrator(), reason
    log.info("assistant narration: using the %s", reason)
    return LocalModelNarrator(), reason


#: FR-M12-05's last clause, stated once so every surface quotes the same words.
#: *"Interactive conversational use is not supported in fallback mode, and this
#: limitation SHALL be stated in the UI."*
FALLBACK_LIMITATION = (
    "Narration and briefings are generated on this machine, which shares its "
    "processor with the cameras. Generation is available for a briefing you ask "
    "for or one that is scheduled; it does not hold a back-and-forth conversation."
)


__all__ = [
    "FALLBACK_LIMITATION",
    "LocalModelNarrator",
    "build_narrator",
    "expected_seconds",
    "model_available",
]
