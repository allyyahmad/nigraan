"""Password rules — FR-M01-18, B21 (SRS v2.6).

One check, used wherever a password is set: an administrator creating an
account or resetting one, and a person choosing their own. A refusal says why,
in words a guard-room operator would use.

- **At least 12 characters.** Length is what makes a password slow to guess;
  with bcrypt at cost 12 (FR-M01-06) every extra character multiplies the work.
- **At most 72 bytes**, because bcrypt reads no further: a longer password would
  look accepted while its tail did nothing (`hash_password` refuses it too).
- **Not a commonly used password**, from a list shipped with the server
  (`common_passwords.txt`), so the check works with the internet link down.

Accounts the seed creates are not passed through this: they are development
accounts with a published password, and the list refuses that password for any
account an administrator makes.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

MIN_CHARACTERS = 12
MAX_BYTES = 72


@cache
def _common() -> frozenset[str]:
    lines = (
        (Path(__file__).with_name("common_passwords.txt")).read_text(encoding="utf-8").splitlines()
    )
    return frozenset(
        line.strip().lower() for line in lines if line.strip() and not line.startswith("#")
    )


def password_problem(password: str) -> str | None:
    """Why this password cannot be used, or None if it can."""
    if len(password) < MIN_CHARACTERS:
        return f"Use at least {MIN_CHARACTERS} characters."
    if len(password.encode("utf-8")) > MAX_BYTES:
        return f"Use at most {MAX_BYTES} bytes; longer passwords are cut short when stored."
    if password.strip().lower() in _common():
        return "That password is one of the most commonly used. Choose another."
    return None
