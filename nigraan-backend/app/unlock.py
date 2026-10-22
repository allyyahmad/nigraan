"""Console unlock. Closes **FR-M01-05**.

    make unlock EMAIL=operator@nigraan.example
    docker compose run --rm api python -m app.unlock <email>
    docker compose run --rm api python -m app.unlock --list

**Why this exists as a command and not an endpoint.** FR-M01-05 requires "an
administrator unlock path that does not itself require a working login". An
admin-only `POST /users/{id}/unlock` fails exactly when it is needed: if the
control room is locked out, so is the administrator, and the recovery path is
behind the thing that is broken. This needs shell access to the edge server —
which is the authorisation, and a stronger one than a password.

It clears the Redis failure counter as well as the column. Clearing only the
column would leave the count intact inside its ten-minute window, so the next
typo would re-lock the account immediately and the unlock would look broken.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import or_, select

from app.auth.ratelimit import clear_failed_logins
from app.db.session import SessionLocal
from app.models.user import User
from app.utils import redis_client as redis_module
from app.utils.audit import audit_log
from app.utils.redis_client import close_redis, init_redis


async def _list_locked() -> int:
    async with SessionLocal() as session:
        rows = (
            (
                await session.execute(
                    select(User).where(
                        or_(User.locked_until.isnot(None), User.locked_by_admin_at.isnot(None))
                    )
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            print("No accounts are locked or delayed.")
            return 0
        print(f"{len(rows)} account(s) with an active lock or delay:\n")
        for u in rows:
            state = (
                "locked by an administrator"
                if u.locked_by_admin_at is not None
                else f"until {u.locked_until.isoformat()}"
            )
            print(f"  {u.email:32} {u.role.value:18} {state}")
    return 0


async def _unlock(email: str) -> int:
    await init_redis()
    try:
        async with SessionLocal() as session:
            user = (
                await session.execute(select(User).where(User.email == email))
            ).scalar_one_or_none()

            if user is None:
                print(f"No account with email {email!r}.", file=sys.stderr)
                return 1

            was_locked = (
                user.locked_until is not None
                or user.failed_attempts
                or user.locked_by_admin_at is not None
            )

            user.failed_attempts = 0
            user.locked_until = None
            # An administrator's lock too (B2): the night every administrator is
            # locked out is the night this command exists for.
            user.locked_by_admin_at = None
            # Through the module: its `redis_client` is bound by `init_redis()`, so
            # a copy imported before that stays None and nothing was cleared.
            await clear_failed_logins(redis_module.redis_client, user.user_id)

            # Recorded like any other privileged action. `user_id` is the
            # account acted upon rather than an actor: whoever ran this had
            # shell access, and there is no session to attribute it to.
            await audit_log(
                session,
                action="ACCOUNT_UNLOCKED_VIA_CONSOLE",
                user_id=user.user_id,
                details={"email": email, "was_locked": bool(was_locked)},
            )
            await session.commit()

        print(
            f"Unlocked {email}."
            if was_locked
            else f"{email} was not locked; counters cleared anyway."
        )
        return 0
    finally:
        await close_redis()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clear an account lockout without needing to log in (FR-M01-05).",
    )
    parser.add_argument("email", nargs="?", help="account to unlock")
    parser.add_argument(
        "--list", action="store_true", help="show every account currently locked or delayed"
    )
    args = parser.parse_args()

    if args.list:
        raise SystemExit(asyncio.run(_list_locked()))
    if not args.email:
        parser.error("give an email address, or --list")
    raise SystemExit(asyncio.run(_unlock(args.email)))


if __name__ == "__main__":
    main()
