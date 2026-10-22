"""Password hashing.

A regression guard for a bug that made **every** call to `hash_password` raise,
which meant login, user creation and the seed script were all non-functional:
`passlib` 1.7.4 (its final release, 2020) probes its bcrypt backend at import
with a deliberately over-long password, and `bcrypt` 5.x raises instead of
truncating. Nothing here caught it because nothing tested it.

`app/auth/service.py` now uses the pyca `bcrypt` library directly.
"""

import asyncio
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.auth import router as auth_router
from app.auth.service import hash_password, verify_password
from app.core.config import settings
from app.models.user import UserRole
from app.schemas.auth import LoginRequest


def test_a_password_can_be_hashed_and_verified():
    """The case that was completely broken."""
    hashed = hash_password("correct horse battery staple")
    assert verify_password("correct horse battery staple", hashed) is True


def test_a_wrong_password_does_not_verify():
    assert verify_password("wrong", hash_password("right")) is False


def test_cost_factor_meets_nfr_sec_1():
    """NFR-SEC-1 requires cost >= 12. It is encoded in the hash itself."""
    cost = int(hash_password("x").split("$")[2])
    assert cost >= 12
    assert cost == settings.BCRYPT_ROUNDS


def test_hashes_are_salted():
    """Two hashes of the same password must differ, or the salt is not working."""
    assert hash_password("same") != hash_password("same")


def test_a_malformed_stored_hash_is_a_failed_verification_not_a_crash():
    """A corrupted row must not become a 500.

    Otherwise the response distinguishes a damaged record from a wrong
    password, which tells an attacker something about the account.
    """
    for junk in ["", "not-a-hash", "$2b$12$tooshort", "null"]:
        assert verify_password("anything", junk) is False


def test_over_length_passwords_are_rejected_rather_than_truncated():
    """bcrypt ignores everything past 72 bytes.

    Silently hashing only the prefix would let two different passwords share a
    hash, with the user unaware which part actually protects the account.
    """
    with pytest.raises(ValueError, match="72 bytes"):
        hash_password("a" * 73)


def test_a_72_byte_password_is_still_accepted():
    """The boundary is inclusive — 72 is fine, 73 is not."""
    assert verify_password("a" * 72, hash_password("a" * 72)) is True


def test_over_length_verification_returns_false_without_raising():
    """No stored hash can have come from one, so it cannot match."""
    assert verify_password("a" * 200, hash_password("short")) is False


def test_multibyte_passwords_are_measured_in_bytes_not_characters():
    """The bcrypt limit is 72 *bytes*.

    A three-byte character means the ceiling is 24 of them, and counting
    characters instead would let an over-long password through to the very
    error this guard exists to prevent.
    """
    assert len("م" * 30) == 30
    assert len(("م" * 30).encode("utf-8")) == 60
    assert verify_password("م" * 30, hash_password("م" * 30)) is True

    with pytest.raises(ValueError, match="72 bytes"):
        hash_password("م" * 40)  # 80 bytes


async def test_the_sign_in_check_runs_off_the_event_loop(monkeypatch):
    """A sign-in must not stall every other request while bcrypt works.

    The check ran inline in the async handler, so for the whole hash, a quarter
    of a second idle and 1.1 s measured under the demo pipeline's load, the API
    answered nothing: no request, no socket handshake, no live alert to any
    console. Found when two browser tests signing in at once timed out on the
    socket. bcrypt releases the GIL, so a worker thread frees the loop.
    """
    ran_on = []

    def check(plain: str, hashed: str) -> bool:
        try:
            asyncio.get_running_loop()
            ran_on.append("event loop")
        except RuntimeError:
            ran_on.append("worker thread")
        return True

    monkeypatch.setattr(auth_router, "verify_password", check)

    stored, typed = "unused", "anything"
    user = SimpleNamespace(
        user_id=uuid.uuid4(),
        password_hash=stored,
        locked_until=None,
        locked_by_admin_at=None,
        is_active=True,
        role=UserRole.OPERATOR,
        failed_attempts=0,
        last_login=None,
    )

    class Result:
        def scalar_one_or_none(self):
            return user

    class Db:
        async def execute(self, statement):
            return Result()

    body = LoginRequest(email="operator@nigraan.example", password=typed)
    assert await auth_router._check_credentials(body, "10.0.0.1", Db(), None) is user
    assert ran_on == ["worker thread"]


async def test_an_unknown_email_costs_a_password_check_too(monkeypatch):
    """O-29: the refusal for an unknown email must cost what a wrong password does.

    It returned at once, without a bcrypt check, so the response time alone
    told an attacker which emails have accounts: 171 ms for an unknown email
    against a full cost-12 check for a real one, behind the same message.
    """
    checked = []

    def check(plain: str, hashed: str) -> bool:
        checked.append(hashed)
        return False

    async def no_audit(*args, **kwargs) -> None:
        return None

    monkeypatch.setattr(auth_router, "verify_password", check)
    monkeypatch.setattr(auth_router, "_stand_in_hash", lambda: "stand-in")
    monkeypatch.setattr(auth_router, "audit_log", no_audit)

    class Result:
        def scalar_one_or_none(self):
            return None

    class Db:
        async def execute(self, statement):
            return Result()

        async def commit(self):
            return None

    typed = "anything"
    body = LoginRequest(email="nobody@nigraan.example", password=typed)
    with pytest.raises(HTTPException) as refused:
        await auth_router._check_credentials(body, "10.0.0.1", Db(), None)
    assert refused.value.status_code == 401
    assert refused.value.detail == "Invalid credentials"
    assert checked == ["stand-in"]


def test_the_stand_in_hash_costs_what_a_real_one_does():
    stand_in = auth_router._stand_in_hash()
    assert int(stand_in.split("$")[2]) == settings.BCRYPT_ROUNDS
    assert verify_password("nigraan-dev-1234", stand_in) is False
    assert auth_router._stand_in_hash() == stand_in, "made once, not per request"
