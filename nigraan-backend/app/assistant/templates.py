"""The fixed set of parameterised queries — FR-M12-02, BDR-005.

**The whole security argument of M12 lives in this file.** BDR-005 replaced an
NL→SQL agent with a closed set of pre-written statements precisely so that the
SQL-escape class *does not exist* rather than being filtered:

> The model SHALL select one of a fixed set of pre-written parameterised SQL
> templates and supply slot values. **The model SHALL NOT compose, emit, or
> influence SQL syntax.** Slot values SHALL be bound as query parameters, never
> string-interpolated.

Three properties make that true, and all three are enforced by tests rather than
by care:

1. **Every `sql` below is a literal.** No f-string, no `%`, no `+`, no
   `.format()`. `test_assistant_templates.py` walks this module's AST and fails
   on any template whose SQL is not a plain string constant — so "just this once"
   cannot be written here without the suite going red.
2. **Every value is a bind parameter.** The only things a caller controls are
   the slot *values*, and they reach the database through SQLAlchemy's
   `bindparams`. A crime class that is not in the enum is rejected before it
   reaches a query at all.
3. **The identifier is chosen from a closed set.** `TEMPLATES` is a mapping and
   a request names a key. An unknown key is a 422, not a query.

**Why the explicit `CAST`s.** Postgres cannot infer the type of a parameter that
appears only in `IS NULL`, and errors with `AmbiguousParameterError` rather than
guessing — so every optional slot names its type, and the enum columns are
compared as `::text` because the bound value is a string. Found by running the
first query against the live database; the templates were valid SQL and not
valid *parameterised* SQL, which is a distinction no amount of reading catches.

**Why these queries and not others.** BDR-005's reasoning is that open NL→SQL
answers a question a manager asks once, while the recurring painful tasks are
the morning handover, report writing and finding a past event. So the set below
is deliberately small and aimed at those: counts and breakdowns over a window,
the dismissal rate, what is still open, and which camera or hour is busiest.
Adding a template is a code change with a review, which is the point.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType

#: The slots a template may ask for. Anything not in this set cannot be a
#: parameter, which keeps the surface a reviewer has to check finite.
SLOT_NAMES = frozenset({"start", "end", "crime_class", "camera_id", "zone_id", "status", "limit"})


@dataclass(frozen=True, slots=True)
class QueryTemplate:
    """One pre-written statement, its slots, and how to describe it.

    `sql` is a literal in every instance below, and a test enforces that. The
    dataclass is frozen so a template cannot be mutated after import — a
    mutable registry would let any code path rewrite a statement between the
    review that approved it and the execution that runs it.
    """

    template_id: str
    #: Shown to the user when the assistant explains what it did, and in the
    #: capability summary an unrecognised question gets back (FR-M12-01).
    description: str
    sql: str
    #: Slots the statement binds. Every one must appear in `SLOT_NAMES`.
    slots: tuple[str, ...]
    #: Slots without which the statement is meaningless. The rest fall back to
    #: a documented default rather than being silently dropped.
    required: tuple[str, ...] = ()
    examples: tuple[str, ...] = field(default_factory=tuple)


#: **A window is always bounded.** Every template takes `start` and `end`, and
#: the service supplies a default when the question does not name one. An
#: unbounded scan over a table that grows for the life of the estate is the
#: kind of query that is fine in a demo and takes the database out in month six.
_WINDOW = ("start", "end")


_ALL: tuple[QueryTemplate, ...] = (
    QueryTemplate(
        template_id="incident_count",
        description="How many incidents in a period, optionally filtered by class, camera, zone or status",
        sql="""
            SELECT count(*) AS incidents
            FROM incidents
            WHERE detection_time >= :start
              AND detection_time < :end
              AND (CAST(:crime_class AS text) IS NULL OR crime_class::text = CAST(:crime_class AS text))
              AND (CAST(:camera_id AS uuid) IS NULL OR camera_id = CAST(:camera_id AS uuid))
              AND (CAST(:zone_id AS uuid) IS NULL OR zone_id = CAST(:zone_id AS uuid))
              AND (CAST(:status AS text) IS NULL OR status::text = CAST(:status AS text))
        """,
        slots=(*_WINDOW, "crime_class", "camera_id", "zone_id", "status"),
        required=_WINDOW,
        examples=(
            "how many incidents last week",
            "how many fights at the main gate yesterday",
        ),
    ),
    QueryTemplate(
        template_id="incidents_by_class",
        description="Incident counts broken down by crime class",
        sql="""
            SELECT crime_class, count(*) AS incidents
            FROM incidents
            WHERE detection_time >= :start
              AND detection_time < :end
              AND (CAST(:camera_id AS uuid) IS NULL OR camera_id = CAST(:camera_id AS uuid))
            GROUP BY crime_class
            ORDER BY incidents DESC
        """,
        slots=(*_WINDOW, "camera_id"),
        required=_WINDOW,
        examples=("what kinds of incident did we have last month",),
    ),
    QueryTemplate(
        template_id="incidents_by_camera",
        description="Incident counts per camera, busiest first",
        sql="""
            SELECT c.name AS camera, count(i.incident_id) AS incidents
            FROM incidents i
            JOIN cameras c ON c.camera_id = i.camera_id
            WHERE i.detection_time >= :start
              AND i.detection_time < :end
              AND (CAST(:crime_class AS text) IS NULL OR i.crime_class::text = CAST(:crime_class AS text))
            GROUP BY c.name
            ORDER BY incidents DESC
            LIMIT :limit
        """,
        slots=(*_WINDOW, "crime_class", "limit"),
        required=_WINDOW,
        examples=("which camera saw the most incidents last week",),
    ),
    QueryTemplate(
        template_id="busiest_hours",
        description="Incident counts by hour of day, to show when the estate is busiest",
        sql="""
            SELECT EXTRACT(HOUR FROM detection_time)::int AS hour,
                   count(*) AS incidents
            FROM incidents
            WHERE detection_time >= :start
              AND detection_time < :end
              AND (CAST(:camera_id AS uuid) IS NULL OR camera_id = CAST(:camera_id AS uuid))
            GROUP BY hour
            ORDER BY incidents DESC
        """,
        slots=(*_WINDOW, "camera_id"),
        required=_WINDOW,
        examples=("what time of day do we get the most incidents",),
    ),
    QueryTemplate(
        template_id="dismissal_rate",
        description="How many incidents were dismissed against how many were raised — SC-9's companion",
        sql="""
            SELECT count(*) AS raised,
                   count(*) FILTER (WHERE status = 'DISMISSED') AS dismissed,
                   count(*) FILTER (WHERE status = 'RESOLVED') AS resolved
            FROM incidents
            WHERE detection_time >= :start
              AND detection_time < :end
              AND (CAST(:camera_id AS uuid) IS NULL OR camera_id = CAST(:camera_id AS uuid))
        """,
        slots=(*_WINDOW, "camera_id"),
        required=_WINDOW,
        examples=("what is our dismissal rate this month",),
    ),
    QueryTemplate(
        template_id="open_incidents",
        description="Incidents still needing attention, newest first",
        sql="""
            SELECT i.incident_id, i.crime_class, i.priority, i.status,
                   c.name AS camera, i.detection_time
            FROM incidents i
            JOIN cameras c ON c.camera_id = i.camera_id
            WHERE i.status NOT IN ('RESOLVED', 'DISMISSED')
              AND i.detection_time >= :start
              AND i.detection_time < :end
            ORDER BY i.detection_time DESC
            LIMIT :limit
        """,
        slots=(*_WINDOW, "limit"),
        required=_WINDOW,
        examples=("what is still open", "show me unresolved incidents"),
    ),
    QueryTemplate(
        template_id="camera_health",
        description="Cameras grouped by status, to see what is offline or degraded",
        sql="""
            SELECT status, count(*) AS cameras
            FROM cameras
            WHERE is_active IS TRUE
            GROUP BY status
            ORDER BY cameras DESC
        """,
        slots=(),
        examples=("which cameras are down", "camera health"),
    ),
    QueryTemplate(
        template_id="guard_outcomes",
        description="What guards found when they attended — the only ground truth from the field",
        sql="""
            SELECT guard_outcome, count(*) AS incidents
            FROM incidents
            WHERE detection_time >= :start
              AND detection_time < :end
              AND guard_outcome IS NOT NULL
            GROUP BY guard_outcome
            ORDER BY incidents DESC
        """,
        slots=_WINDOW,
        required=_WINDOW,
        examples=("what did guards actually find last week",),
    ),
)

#: Read-only at runtime. A `dict` here would let any import point add a
#: template, which is exactly the review step BDR-005 relies on.
TEMPLATES: MappingProxyType[str, QueryTemplate] = MappingProxyType(
    {template.template_id: template for template in _ALL}
)


def capability_summary() -> list[dict[str, object]]:
    """What the assistant can answer, with examples — FR-M12-01.

    Returned instead of a guess when an intent is not recognised. A system that
    answers an unrecognised question anyway teaches an operator to trust an
    answer it had no basis for.
    """
    return [
        {
            "template_id": template.template_id,
            "description": template.description,
            "examples": list(template.examples),
        }
        for template in _ALL
    ]


__all__ = ["SLOT_NAMES", "TEMPLATES", "QueryTemplate", "capability_summary"]
