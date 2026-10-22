"""Console password reset. Closes **FR-M01-05a**.

    make reset-password EMAIL=admin@nigraan.example
    docker compose run --rm api python -m app.reset_password <email>

**Why a command.** An administrator sets a new password for anyone from the
accounts screen, except themselves; so when the only administrator forgets
theirs, nobody can sign in to reset it. As with the console unlock
(`app/unlock.py`, FR-M01-05), shell access to the edge server is the
authorisation, and a stronger one than a password.

It prints a temporary password, four groups of four from characters
that read unambiguously, which the person must replace at their next sign-in
(FR-M01-19), exactly as one an administrator sets. It also lifts any lock or
pause, since a locked-out administrator is the usual reason to be here, and
ends the account's sessions, since a forgotten password may be a stolen one.
"""

from __future__ import annotations

import argparse
import asyncio
import secrets
import sys

from sqlalchemy import func, select

from app.auth.ratelimit import clear_failed_logins
from app.auth.revocation import revoke_sessions
from app.auth.service import hash_password
from app.db.session import SessionLocal
from app.models.user import User
from app.utils import redis_client as redis_module
from app.utils.audit import audit_log
from app.utils.redis_client import close_redis, init_redis

#: As the accounts screen's generator: no 0 and O, no 1, l and I.
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
DIGITS = "23456789"


def temporary_password() -> str:
    """`xxxx-xxxx-xxxx-xxxx`, with at least one digit."""
    while True:
        chars = [secrets.choice(ALPHABET) for _ in range(16)]
        if any(c in DIGITS for c in chars):
            return "-".join("".join(chars[i : i + 4]) for i in range(0, 16, 4))


async def _reset(email: str) -> int:
    await init_redis()
    try:
        async with SessionLocal() as session:
            user = (
                await session.execute(select(User).where(func.lower(User.email) == email.lower()))
            ).scalar_one_or_none()
            if user is None:
                print(f"No account with email {email!r}.", file=sys.stderr)
                return 1
            if not user.is_active:
                print(
                    f"{user.email} is deactivated; reactivate it from the accounts screen first.",
                    file=sys.stderr,
                )
                return 1

            password = temporary_password()
            user.password_hash = await asyncio.to_thread(hash_password, password)
            user.must_change_password = True
            user.failed_attempts = 0
            user.locked_until = None
            user.locked_by_admin_at = None
            # Through the module: its `redis_client` is bound by `init_redis()`, so
            # a copy imported before that stays None.
            await clear_failed_logins(redis_module.redis_client, user.user_id)
            await revoke_sessions(
                session,
                redis_module.redis_client,
                target_user_id=user.user_id,
                reason="password_reset_console",
            )
            # As the console unlock records it: `user_id` is the account acted
            # upon, since whoever ran this has no session to attribute it to.
            await audit_log(
                session,
                action="PASSWORD_RESET_VIA_CONSOLE",
                user_id=user.user_id,
                details={"email": user.email},
            )
            await session.commit()

        print(f"Temporary password for {user.email}:\n\n    {password}\n")
        print("They are asked to choose their own when they sign in with it.")
        return 0
    finally:
        await close_redis()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Set a temporary password without needing to sign in (FR-M01-05a).",
    )
    parser.add_argument("email", help="account whose password to reset")
    raise SystemExit(asyncio.run(_reset(parser.parse_args().email)))


if __name__ == "__main__":
    main()
