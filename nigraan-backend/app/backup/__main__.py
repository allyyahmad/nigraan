"""`python -m app.backup` — run a backup or a restore drill by hand.

**A separate entrypoint module rather than an `if __name__ == "__main__"` block
in `service.py`.** Task 6.8 lost an afternoon to a helper defined *below* such a
guard: imports reached the definition so every test passed, and the service died
on a `NameError` the moment it ran for real. A package `__main__` has nowhere to
put that mistake.

    docker compose exec worker python -m app.backup run     # take a snapshot now
    docker compose exec worker python -m app.backup drill   # restore and play a clip
    docker compose exec worker python -m app.backup list    # what is on the disk
"""

from __future__ import annotations

import json
import sys

from app.backup.restore import drill
from app.backup.service import age_of_newest, run_backup, snapshots
from app.core.logging import configure


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    command = args[0] if args else "list"
    configure("backup")

    if command == "run":
        result = run_backup()
        print(json.dumps(result.summary(), indent=2))
        return 0 if result.ok else 1

    if command == "drill":
        outcome = drill(args[1] if len(args) > 1 else None)
        print(outcome.render())
        return 0 if outcome.ok else 1

    if command == "list":
        found = snapshots()
        age = age_of_newest()
        print(f"{len(found)} snapshot(s); newest is {age.days}d old" if age else "no snapshots")
        for name in found:
            print(f"  {name}")
        return 0

    print(f"unknown command {command!r}; expected run, drill or list", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
