import enum

from sqlalchemy.orm import DeclarativeBase

from app.db.rls import install as _install_rls

# **Installed here because this is the only import every session shares.**
#
# FR-M01-02's policies read `app.role` and `app.user_id`, which a listener has
# to stamp on each transaction (`app/db/rls.py` has the measurements for why
# per-transaction). Fourteen modules build their own session factory — the
# Celery tasks and the pipeline each need an engine bound to their own event
# loop — so `app/db/session.py` is not a chokepoint and registering there
# alone would leave background transactions unstamped.
#
# Every one of those modules queries the ORM, so every one imports a model, and
# every model imports `Base`. Registering here covers them without each having
# to know this exists. `install()` is idempotent, and `session.py` calls it too
# so that the intent is visible in the obvious place as well as the reliable
# one. `test_rls.py` imports each of the fourteen and asserts the listener is
# registered, rather than trusting this paragraph.
_install_rls()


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
