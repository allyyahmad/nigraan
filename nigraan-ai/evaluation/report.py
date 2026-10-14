"""The three-test-set report — SC-1, FR-M10-04, task 5.7.

`EVAL_PLAN.md` §2 defines three held-out sets that answer different questions:

| | Set | Question |
|---|---|---|
| **T1** | UCF-Crime held-out | Does it work on the corpus the field benchmarks on? |
| **T2** | Campus deployment proxy | Does it work on fixed-camera campus surveillance? |
| **T3** | Own staged set | Does it work on *our* cameras, mounting heights, lighting, people? |

**There is deliberately no combined figure, and that is the whole design of this
module.** §2 says it plainly:

> They answer different questions and **a single averaged number across them
> would hide exactly what they exist to expose**.

So `ThreeSetReport` has no `overall_f1`, no `mean`, no `combined`. Anyone who
wants one has to write the averaging themselves and will have to justify it —
which is the point. A test asserts no such attribute exists, because the
tempting thing to add when a supervisor asks *"so what's the F1?"* is exactly
the number the protocol forbids.

**T2 is the number that predicts deployment**, and FR-M03-14 names it
specifically: *"event-level weighted-average F1 ≥ 0.70 … on the campus
deployment-proxy test set"*. T1 is reported for comparability with published
baselines and T3 for the deployment environment, but SC-1's threshold is judged
on T2.

**A gap between T1 and T2 is a finding, not a failure.** T1 is heterogeneous
web-sourced video and T2 is fixed-camera; the report prints the gap rather than
smoothing it away.
"""

from __future__ import annotations

from dataclasses import dataclass

from evaluation.matching import MatchReport

#: FR-M03-14 and SC-1's threshold, judged on T2.
F1_TARGET = 0.70

#: `EVAL_PLAN.md` §2. The order is the order they are reported in.
SET_NAMES = ("T1", "T2", "T3")

#: What each set is for, printed with the numbers so a reader of the report does
#: not have to have `EVAL_PLAN.md` open to interpret them.
SET_PURPOSE = {
    "T1": "UCF-Crime held-out (UCF-eval) — comparability with published baselines",
    "T2": "Campus deployment proxy — the number that predicts deployment (FR-M03-14)",
    "T3": "Own staged set — our cameras, mounting, lighting, people",
}


@dataclass(slots=True, frozen=True)
class SetResult:
    """One test set's matching outcome."""

    name: str
    report: MatchReport

    @property
    def weighted_f1(self) -> float:
        return self.report.weighted_f1

    @property
    def support(self) -> int:
        return self.report.support


@dataclass(slots=True)
class ThreeSetReport:
    """SC-1's deliverable: three sets, reported separately and never averaged.

    **No combined number exists on this class by design** — see the module note.
    """

    results: dict[str, SetResult]

    def __post_init__(self) -> None:
        unknown = set(self.results) - set(SET_NAMES)
        if unknown:
            raise ValueError(f"unknown test set(s): {sorted(unknown)}; expected {SET_NAMES}")

    @property
    def deployment_f1(self) -> float | None:
        """T2's weighted F1 — the figure FR-M03-14 sets a threshold on.

        `None` when T2 has not been run, rather than 0.0: *"not measured"* and
        *"measured and bad"* are different claims, and only one of them should
        stop a deployment.
        """
        result = self.results.get("T2")
        return result.weighted_f1 if result else None

    @property
    def meets_sc1(self) -> bool | None:
        """Whether T2 clears 0.70. `None` when T2 is absent — see above."""
        f1 = self.deployment_f1
        return None if f1 is None else f1 >= F1_TARGET

    @property
    def t1_t2_gap(self) -> float | None:
        """T1 minus T2. **A finding, not a failure** — §2 expects a gap, because
        T1 is heterogeneous web video and T2 is fixed-camera. It is printed so
        it gets discussed rather than averaged away."""
        first, second = self.results.get("T1"), self.results.get("T2")
        if first is None or second is None:
            return None
        return first.weighted_f1 - second.weighted_f1

    def render(self) -> str:
        lines = ["Event-level evaluation — SRS §9.1 matching, ±5 s, one-to-one", ""]

        for name in SET_NAMES:
            result = self.results.get(name)
            lines.append(f"── {name}: {SET_PURPOSE[name]}")
            if result is None:
                lines.append("   not run")
                lines.append("")
                continue
            lines.append("   " + result.report.table().replace("\n", "\n   "))
            lines.append("")

        gap = self.t1_t2_gap
        if gap is not None:
            lines.append(
                f"T1 − T2 gap: {gap:+.3f} — expected, and a finding to discuss "
                "rather than average away (EVAL_PLAN §2)."
            )

        verdict = self.meets_sc1
        if verdict is None:
            lines.append("SC-1: T2 has not been run, so the criterion is unmeasured.")
        else:
            lines.append(
                f"SC-1 (weighted F1 ≥ {F1_TARGET:.2f} on T2): "
                f"{self.deployment_f1:.3f} — {'met' if verdict else 'NOT met'}."
            )
        return "\n".join(lines)


__all__ = ["F1_TARGET", "SET_NAMES", "SET_PURPOSE", "SetResult", "ThreeSetReport"]
