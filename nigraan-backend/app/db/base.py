import enum

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base for all SQLAlchemy models."""

    pass


def enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    """Persist a Python enum by its **values**, not its member names.

    Pass as `values_callable` to every `sa.Enum` column:

        Enum(CrimeClass, name="crimeclass", values_callable=enum_values)

    **Why this is not optional.** SQLAlchemy's default is to persist member
    *names*, so `CrimeClass.FIGHTING = "Fighting"` is written to Postgres as
    `'FIGHTING'`. `001_initial` created the `crimeclass` type from the values —
    `'Fighting'`, `'Assault'`, … — as SRS_v2 §7.1 and both frontend type files
    specify. The result was that **every incident insert failed** with
    `invalid input value for enum crimeclass: "FIGHTING"`, and the incidents
    feature was non-functional against a real database.

    It is applied to every enum column, not only the ones where name and value
    differ. Today `CrimeClass` is the only such enum and the rest are safe by
    coincidence; the next enum with a display-cased value would silently
    reintroduce the same bug in whichever column forgot this.
    """
    return [member.value for member in enum_cls]
