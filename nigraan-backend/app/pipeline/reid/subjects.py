"""Who to follow, chosen by the system — a person of interest, not a verdict.

FR-M04-04a had the operator choose the subject, because "the suspect" is not well
defined in a frame of several people. That choice cost the operator time at the
moment time matters most (find the person in a row of crops, click, wait), so the
system now proposes one, and the operator corrects it only if it is wrong.

**What this can and cannot say.** The model sees positions, not intent. It cannot
tell an attacker from the person being attacked, and nothing here claims to. What
it can see is *who was involved at all*: in a fight, a robbery or a struggle the
people concerned are in contact with one another, while bystanders and passers-by
are not. So the people proposed are **the ones in contact with other people when the
alert was raised**, most-in-contact first, and the reason is stored and shown with
each. They are persons of interest in the incident. Never a label of guilt, and the
operator can still pick anyone else.

When nobody is in contact (a lone person: a shooting, a theft) there is nothing to
separate people by, so the one nearest the camera is proposed, with that as its
reason; a single person is a weak suggestion and says so.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import hypot
from typing import Protocol


class _Sighting(Protocol):
    bbox: list | None


@dataclass(slots=True, frozen=True)
class Suggestion:
    sighting: object
    rank: int
    #: How many other people were in contact with this one.
    contacts: int
    reason: str


#: Two people are in contact when their centres are closer than this many heights
#: of the taller of the two: shoulder to shoulder, or one over the other.
CONTACT_HEIGHTS = 1.2


def _centre(box: list) -> tuple[float, float]:
    x, y, w, h = box[:4]
    return x + w / 2, y + h / 2


def contacts_of(people: Sequence[_Sighting]) -> list[int]:
    """For each person, how many of the others are in contact with them."""
    counts = [0] * len(people)
    for i, a in enumerate(people):
        if not a.bbox:
            continue
        ax, ay = _centre(a.bbox)
        for j, b in enumerate(people):
            if i == j or not b.bbox:
                continue
            bx, by = _centre(b.bbox)
            reach = CONTACT_HEIGHTS * max(a.bbox[3], b.bbox[3])
            if reach > 0 and hypot(ax - bx, ay - by) <= reach:
                counts[i] += 1
    return counts


def suggest_subjects(people: Sequence[_Sighting], limit: int = 3) -> list[Suggestion]:
    """The people to follow automatically, best first. Empty when nobody was seen."""
    people = list(people)
    if not people:
        return []

    counts = contacts_of(people)
    involved = [i for i, c in enumerate(counts) if c > 0]

    if not involved:
        # Nobody in contact: the person nearest the camera (the biggest box) is the
        # clearest one to follow, and the only honest reason there is.
        def area(p: _Sighting) -> float:
            return (p.bbox[2] * p.bbox[3]) if p.bbox else 0.0

        best = max(range(len(people)), key=lambda i: area(people[i]))
        only = len(people) == 1
        return [
            Suggestion(
                sighting=people[best],
                rank=1,
                contacts=0,
                reason=(
                    "The only person in frame"
                    if only
                    else "Nobody was in contact with anyone; this is the person nearest the camera"
                ),
            )
        ]

    # The middle of the group in contact, so ties go to whoever is nearest the action.
    centres = [_centre(people[i].bbox) for i in involved]
    mx = sum(c[0] for c in centres) / len(centres)
    my = sum(c[1] for c in centres) / len(centres)

    def key(i: int) -> tuple[int, float]:
        cx, cy = _centre(people[i].bbox)
        return (-counts[i], hypot(cx - mx, cy - my))

    ranked = sorted(involved, key=key)[: max(1, limit)]
    return [
        Suggestion(
            sighting=people[i],
            rank=n,
            contacts=counts[i],
            reason=(
                f"In contact with {counts[i]} other "
                f"{'person' if counts[i] == 1 else 'people'} when the alert was raised"
            ),
        )
        for n, i in enumerate(ranked, start=1)
    ]
