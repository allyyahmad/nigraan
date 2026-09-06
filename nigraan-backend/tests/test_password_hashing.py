"""Password hashing.

A regression guard for a bug that made **every** call to `hash_password` raise,
which meant login, user creation and the seed script were all non-functional:
`passlib` 1.7.4 (its final release, 2020) probes its bcrypt backend at import
with a deliberately over-long password, and `bcrypt` 5.x raises instead of
truncating. Nothing here caught it because nothing tested it.

`app/auth/service.py` now uses the pyca `bcrypt` library directly.
"""

import pytest

from app.auth.service import hash_password, verify_password
from app.core.config import settings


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
