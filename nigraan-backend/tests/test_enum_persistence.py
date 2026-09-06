"""Every enum column must persist its values, not its member names.

This is a regression guard for a bug that made the incidents feature
non-functional against a real database. `CrimeClass.FIGHTING = "Fighting"`, and
SQLAlchemy's default is to persist the member *name*, so every insert failed
with:

    invalid input value for enum crimeclass: "FIGHTING"

The Postgres types are created from the values, because SRS_v2 §7.1 and both
frontend type files specify the values — `"Fighting|Assault|Robbery|..."`. So
the values are the contract and `values_callable=enum_values` is what honours
it (see `app/db/base.py`).

The test walks the whole metadata rather than listing columns, so a model added
later is covered without anyone remembering to come back here.
"""

import sqlalchemy as sa

import app.models  # noqa: F401 — populates Base.metadata
from app.db.base import Base
from app.models.incident import CrimeClass


def _enum_columns():
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, sa.Enum) and column.type.enum_class is not None:
                yield table.name, column.name, column.type


def test_every_enum_column_persists_values_not_names():
    wrong = []
    for table_name, column_name, col_type in _enum_columns():
        expected = [member.value for member in col_type.enum_class]
        if list(col_type.enums) != expected:
            wrong.append(f"{table_name}.{column_name}: {list(col_type.enums)} != {expected}")
    assert not wrong, "enum columns persisting names instead of values:\n" + "\n".join(wrong)


def test_the_metadata_walk_actually_found_columns():
    """Guard against the test above passing because it inspected nothing."""
    found = list(_enum_columns())
    assert len(found) >= 9, f"expected at least 9 enum columns, walked {len(found)}"


def test_crimeclass_is_the_case_that_broke():
    """Named explicitly, because it is the only enum where name != value.

    The other enums satisfy the rule by coincidence. If someone 'simplifies'
    CrimeClass to uppercase members, this fails loudly and points at the ERD
    and the two frontend type files that would also need changing.
    """
    # Seven since D18. The four learned classes plus Intrusion keep their
    # dataset-facing casing; the two system sentinels are upper-case. That
    # mixture is exactly why values and names must not be conflated.
    assert [m.value for m in CrimeClass] == [
        "Fighting",
        "Assault",
        "Robbery",
        "Shooting",
        "Intrusion",
        "UNCLASSIFIED",
        "CAMERA_OFFLINE",
    ]
    assert [m.name for m in CrimeClass] != [m.value for m in CrimeClass]

    incidents = Base.metadata.tables["incidents"]
    assert list(incidents.c.crime_class.type.enums) == [m.value for m in CrimeClass]
