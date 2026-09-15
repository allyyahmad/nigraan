"""The on-device narrator — FR-M12-05, task 6.3.

FR-M12-05 asks for four things and only one of them is generation. The other
three are restraint, because `TECH_STACK_REVIEW` §10.3 is blunt that a ~2 GB Q4
model on the edge CPU competes with eight cameras of decoding (risk **R15**):
generation is restricted to scheduled or explicitly-requested operations, it
shows an expected-duration indicator, and it does not support interactive chat.

*"A stated constraint is a strength; a discovered one is a defect."*

So most of these test refusals: that a second concurrent generation is turned
away rather than queued, that a model failure degrades to correct text rather
than an error, and that the query skill never reaches a model at all. None of
them need the real weights — a fake `llama_cpp` exercises the behaviour that
would otherwise only be observable on a machine with 2 GB of model on it.
"""

from __future__ import annotations

import sys
import threading
import types
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.assistant import local_model
from app.assistant.local_model import (
    FALLBACK_LIMITATION,
    LocalModelNarrator,
    build_narrator,
    expected_seconds,
    model_available,
)
from app.assistant.narrate import Narrator, PlainNarrator
from app.assistant.payloads import BriefingPayload, NarrationPayload

NOW = datetime(2026, 9, 15, 6, 0, tzinfo=timezone.utc)


def narration() -> NarrationPayload:
    return NarrationPayload(
        incident_id=uuid.uuid4(),
        crime_class="Fighting",
        source="MODEL",
        priority="HIGH",
        status="RESOLVED",
        confidence=0.9,
        weapon_signal=False,
        detected_at=NOW,
        onset_at=None,
        camera_name="Main gate",
        zone_name=None,
    )


def briefing() -> BriefingPayload:
    return BriefingPayload(
        generated_at=NOW,
        window_start=NOW - timedelta(hours=12),
        window_end=NOW,
        by_class={"Fighting": 2},
        by_priority={"HIGH": 2},
        total=2,
        dismissed=0,
        resolved=1,
        camera_health={"HEALTHY": 8},
        trailing_7day_average=3.0,
    )


class FakeLlama:
    """Stands in for `llama_cpp.Llama`. Records what it was asked."""

    def __init__(self, *, reply: str = "A rewritten line.", delay: float = 0.0, boom: bool = False):
        self.reply, self.delay, self.boom = reply, delay, boom
        self.prompts: list[str] = []

    def create_chat_completion(self, *, messages, **_kwargs):
        self.prompts.append(messages[-1]["content"])
        if self.delay:
            import time

            time.sleep(self.delay)
        if self.boom:
            raise RuntimeError("model exploded")
        return {"choices": [{"message": {"content": self.reply}}]}


@pytest.fixture
def fake_llama(monkeypatch):
    """Install a fake `llama_cpp` so the module's lazy import finds one."""
    module = types.ModuleType("llama_cpp")
    holder: dict[str, FakeLlama] = {}

    def make(**kwargs):  # noqa: ARG001 — the real one takes model_path etc.
        return holder["instance"]

    module.Llama = make
    monkeypatch.setitem(sys.modules, "llama_cpp", module)
    return holder


def narrator_with(fake_llama, llm: FakeLlama) -> LocalModelNarrator:
    fake_llama["instance"] = llm
    return LocalModelNarrator(model_path="/nowhere/model.gguf")


# ── degrading honestly when there is no model ─────────────────────────────────


def test_without_the_binding_the_factory_returns_the_rule_based_narrator():
    """No weights, no failure. Unlike the face blurrer — which returns `None`
    because a stub would be a privacy breach — a plainer briefing is a correct
    briefing."""
    narrator, reason = build_narrator()
    assert isinstance(narrator, PlainNarrator)
    assert reason


def test_the_factory_says_which_thing_is_missing():
    """ "No model is installed" and "the model failed" read identically on a
    screen otherwise, and they call for different actions."""
    available, reason = model_available()
    assert not available
    assert "llama-cpp-python" in reason or "no local model at" in reason


def test_the_local_narrator_satisfies_the_same_protocol():
    assert isinstance(LocalModelNarrator(), Narrator)


def test_the_local_narrator_takes_a_payload_and_nothing_else():
    """FR-M12-03's bound applies to *this* implementation as much as the plain
    one — it is the implementation that would most plausibly want to look
    something up."""
    import inspect

    for method in (LocalModelNarrator.narrate, LocalModelNarrator.brief):
        assert list(inspect.signature(method).parameters) == ["self", "payload"]


# ── the model, when there is one ──────────────────────────────────────────────


def test_the_model_is_asked_to_improve_the_deterministic_text(fake_llama):
    """**The plain narrator is the prompt.** The model cannot omit a fact the
    rules included, because it is handed the finished text rather than the
    payload."""
    llm = FakeLlama(reply="Two people fought at the main gate. It is resolved.")
    narrator = narrator_with(fake_llama, llm)

    out = narrator.narrate(narration())

    assert out == "Two people fought at the main gate. It is resolved."
    assert "Main gate" in llm.prompts[0], "the model should receive the plain draft"


def test_a_model_failure_degrades_to_correct_text_rather_than_an_error(fake_llama):
    """A briefing that fails to generate is worse than a plain one."""
    narrator = narrator_with(fake_llama, FakeLlama(boom=True))
    out = narrator.brief(briefing())
    assert "2 incidents were raised" in out


def test_an_empty_answer_is_treated_as_a_failure(fake_llama):
    """A truncated or empty generation is a failure that looks like success, and
    an empty briefing is the one output nobody would question."""
    narrator = narrator_with(fake_llama, FakeLlama(reply="   "))
    out = narrator.brief(briefing())
    assert "2 incidents were raised" in out


def test_the_model_is_loaded_once_and_reused(fake_llama):
    narrator = narrator_with(fake_llama, FakeLlama())
    narrator.narrate(narration())
    first = narrator._llm
    narrator.narrate(narration())
    assert narrator._llm is first, "a 2 GB model must not be reloaded per call"


# ── R15: the refusals ─────────────────────────────────────────────────────────


def test_a_second_concurrent_generation_is_refused_not_queued(fake_llama):
    """**The R15 test.** Two generations running together each take twice as
    long and steal twice as much from the detection pipeline. The second caller
    gets correct text now instead of better text later.
    """
    llm = FakeLlama(delay=0.4, reply="rewritten")
    narrator = narrator_with(fake_llama, llm)
    results: list[str] = []

    def run():
        results.append(narrator.brief(briefing()))

    first = threading.Thread(target=run)
    first.start()
    threading.Event().wait(0.1)  # let the first take the slot
    run()  # the second, on this thread
    first.join()

    assert "rewritten" in results, "one call should have reached the model"
    assert any("2 incidents were raised" in r for r in results), (
        "the refused call should have returned the plain text"
    )
    assert len(llm.prompts) == 1, "the model must have been invoked exactly once"


def test_the_slot_is_released_even_when_generation_raises(fake_llama):
    """A semaphore leaked on the error path would refuse every generation for
    the life of the process — and the symptom, plain briefings, looks exactly
    like no model being installed."""
    narrator = narrator_with(fake_llama, FakeLlama(boom=True))
    narrator.brief(briefing())

    assert local_model._GENERATION_SLOT.acquire(blocking=False), "the slot leaked"
    local_model._GENERATION_SLOT.release()


# ── FR-M12-05's disclosures ───────────────────────────────────────────────────


def test_there_is_always_a_duration_estimate_to_show():
    """The indicator is displayed *before* generation starts, so it has to exist
    before anything has been measured."""
    assert expected_seconds() > 0


def test_the_estimate_becomes_the_last_measured_run(fake_llama):
    """A number that never moves is a guess wearing a measurement's clothes."""
    narrator = narrator_with(fake_llama, FakeLlama(delay=0.3))
    narrator.brief(briefing())
    assert 0.2 <= expected_seconds() <= 5.0, "the estimate should reflect a real run"


def test_the_limitation_names_the_constraint_and_the_reason():
    """FR-M12-05: *"stated in the UI"*. Somewhere central, so every surface
    quotes the same sentence rather than paraphrasing it differently."""
    assert "processor" in FALLBACK_LIMITATION or "shares" in FALLBACK_LIMITATION
    assert "conversation" in FALLBACK_LIMITATION


def test_the_query_skill_never_reaches_a_model():
    """FR-M12-05: templated queries execute *"with no model involvement at
    all"*. Asserted structurally — the query path does not import the narrator,
    so it cannot invoke one however the code is edited later.
    """
    import ast
    import pathlib

    source = pathlib.Path("app/assistant/service.py").read_text(encoding="utf-8")
    imported = {
        node.module
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert not any("local_model" in m or "narrate" in m for m in imported), (
        "the query path must not be able to reach a narrator"
    )
