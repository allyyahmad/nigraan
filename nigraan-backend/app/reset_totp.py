"""Console authenticator reset. FR-M01-12's "local console command that does
not itself require a working login".

    make reset-totp EMAIL=admin@nigraan.example
    docker compose run --rm api python -m app.reset_totp <email>

For a lost or replaced phone when no other administrator can reset it from the
accounts screen, which an administrator cannot do for their own account. The
next sign-in sets a new authenticator up. Ends the account's sessions, since
whoever has the phone may have the account. Shell access to the server is the
authorisation, as for the console unlock (`app/unlock.py`).
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import func, select

from app.auth.revocation import revoke_sessions
from app.db.session import SessionLocal
from app.models.user import User
from app.utils import redis_client as redis_module
from app.utils.audit import audit_log
from app.utils.redis_client import close_redis, init_redis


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
            had = user.totp_enabled
            user.totp_secret_encrypted = None
            user.totp_enabled_at = None
            user.totp_recovery_hashes = []
            # Through the module: its `redis_client` is bound by `init_redis()`.
            await revoke_sessions(
                session,
                redis_module.redis_client,
                target_user_id=user.user_id,
                reason="authenticator_reset_console",
            )
            await audit_log(
                session,
                action="TOTP_RESET_VIA_CONSOLE",
                user_id=user.user_id,
                details={"email": user.email, "had_authenticator": had},
            )
            await session.commit()
        print(
            f"Authenticator reset for {user.email}. They set a new one up at their next sign-in."
            if had
            else f"{user.email} had no authenticator; nothing to reset."
        )
        return 0
    finally:
        await close_redis()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Forget an account's authenticator without needing to sign in (FR-M01-12).",
    )
    parser.add_argument("email", help="account whose authenticator to reset")
    raise SystemExit(asyncio.run(_reset(parser.parse_args().email)))


if __name__ == "__main__":
    main()
