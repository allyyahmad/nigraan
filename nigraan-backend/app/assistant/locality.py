"""Where generation happens, and what may leave the site — FR-M12-12/13, **D21**.

`IDEA.md` §4's position is that resident data does not leave the premises.
FR-M12-12 applies that to the assistant in a way that is easy to agree with and
easy to quietly break:

> Result phrasing, narration and briefing generation SHALL use the **local model
> by default, in connected mode as well as partitioned**. Sending *"three
> robberies at the Block-C gate last Tuesday at 02:00"* to a foreign LLM on
> every query contradicts that, even though no video is involved.

**D21 was assumed covered by task 6.3, and it is not.** 6.3 answers *"does
generation still work when the link is down"*. This answers *"where does
generation happen when the link is up"*, and the honest default for that is the
same either way. A system that quietly uses a cloud model whenever it can reach
one satisfies 6.3 perfectly and breaks the promise the project is built on.

**Two policies, not one, and FR-M12-13 is explicit about why.** Intent
classification and slot extraction see only *the user's own question* — "how many
fights last week" contains nothing about the estate — so they may use a cloud
model regardless of the setting. Generation sees the **answer**, which is the
estate's incident record, and may not. Collapsing the two into one switch would
either forbid something harmless or permit something the requirement forbids.

**The redaction is enumerative, not subtractive.** `for_cloud` builds a new
structure containing only counts and classes rather than copying a payload and
deleting the sensitive fields. A subtractive redactor leaks every field somebody
adds later and forgets to remove; this one leaks nothing by construction,
because a field that is not written is not sent.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.assistant.payloads import BriefingPayload, NarrationPayload


class Destination(str, Enum):
    """Where a piece of work may run."""

    LOCAL = "LOCAL"
    CLOUD = "CLOUD"


class Operation(str, Enum):
    """What is being asked for — the two halves FR-M12-13 separates."""

    #: Reads the user's question only. No estate data.
    CLASSIFICATION = "CLASSIFICATION"
    #: Reads the answer: incidents, cameras, zones, times.
    GENERATION = "GENERATION"


@dataclass(frozen=True, slots=True)
class GenerationPolicy:
    """Where each operation runs, given the admin's setting.

    Frozen: a policy read at the start of a request must not change underneath
    it, and a mutable one shared across requests is how "off by default" becomes
    "off until something flipped it".
    """

    #: FR-M12-13's admin-controlled switch. **Off unless somebody turned it on.**
    cloud_generation_enabled: bool = False
    #: Whether a cloud model is reachable and configured at all. Distinct from
    #: the permission above: "not allowed" and "not available" are different
    #: facts and an operator asking why should be told which one applies.
    cloud_configured: bool = False

    def destination(self, operation: Operation) -> Destination:
        """Where this operation runs. The whole decision, in one place."""
        if operation is Operation.CLASSIFICATION:
            # FR-M12-13: classification sees only the user's own question, so
            # the estate's data is not at stake and the cloud is permitted
            # "regardless of this setting" — but still only if one exists.
            return Destination.CLOUD if self.cloud_configured else Destination.LOCAL

        # Generation. Requires both the permission and the capability.
        if self.cloud_generation_enabled and self.cloud_configured:
            return Destination.CLOUD
        return Destination.LOCAL

    def explain(self) -> str:
        """FR-M12-13: *"state in plain language exactly what is transmitted."*

        **Derived from the policy rather than written beside it.** A sentence
        maintained by hand next to a boolean drifts from it, and this is
        precisely the sentence nobody should discover was out of date.
        """
        if self.destination(Operation.GENERATION) is Destination.LOCAL:
            local = (
                "Nothing about incidents leaves this site. Questions are answered "
                "from the local database and written up by a model running on this "
                "machine."
            )
            if self.cloud_generation_enabled and not self.cloud_configured:
                # **The third case, and the one that confuses people.** An admin
                # who turns the switch on and reads "nothing leaves this site"
                # is owed the reason: the permission is granted and there is no
                # cloud model to use it. Saying only that generation is local
                # would be true and would look like the switch did nothing.
                return (
                    local + " Cloud generation is switched on but no cloud model "
                    "is configured, so it is not being used."
                )
            return local
        return (
            "Incident wording is generated by a cloud model. What is sent: counts "
            "of incidents by type and priority, and the dismissal rate. What is "
            "never sent: camera names, zone names, incident identifiers, times, "
            "and anything that identifies a person or a place."
        )


#: The keys a cloud-bound payload may contain. Written down so the test can
#: assert the *whole* shape rather than checking that a few known-bad fields are
#: absent — the fields that leak are the ones nobody thought to check.
CLOUD_SAFE_KEYS = frozenset(
    {"kind", "counts_by_class", "counts_by_priority", "total", "dismissal_rate"}
)


def for_cloud(payload: NarrationPayload | BriefingPayload) -> dict[str, object]:
    """The only structure permitted to leave the premises — FR-M12-13.

    *"Counts and classes only."* Built by enumeration: everything below is
    written deliberately, so a field added to `NarrationPayload` tomorrow does
    not silently start being transmitted.

    **A narration payload reduces to almost nothing, and that is correct.** One
    incident's narrative is inherently about a specific place at a specific
    time; strip those and there is no narrative left. The honest consequence is
    that cloud narration cannot say much — which is a reason to leave generation
    local, not a reason to send more.
    """
    if isinstance(payload, NarrationPayload):
        return {
            "kind": "incident",
            "counts_by_class": {payload.crime_class: 1},
            "counts_by_priority": {payload.priority: 1},
            "total": 1,
            "dismissal_rate": 0.0,
        }

    return {
        "kind": "briefing",
        "counts_by_class": dict(payload.by_class),
        "counts_by_priority": dict(payload.by_priority),
        "total": payload.total,
        "dismissal_rate": round(payload.dismissal_rate, 3),
    }


__all__ = [
    "CLOUD_SAFE_KEYS",
    "Destination",
    "GenerationPolicy",
    "Operation",
    "for_cloud",
]
