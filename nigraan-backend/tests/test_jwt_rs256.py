"""JWT signing. Closes drift item **D14**.

The point of RS256 here is not that it is newer than HS256 — it is that the
verifying key cannot mint tokens. Under a shared secret, every component that
checks a token can also forge one, which is what M01-R1 identifies as the risk.
So the assertion that matters most in this file is
`test_the_algorithm_confusion_attack_is_rejected`.
"""

import base64
import hashlib
import hmac
import json
import time
import uuid
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from jose import jwt
from jose.exceptions import JWTError

from app.auth import keys as keys_module
from app.auth.service import create_access_token, verify_access_token
from app.core.config import settings


@pytest.fixture(autouse=True)
def _keypair(tmp_path, monkeypatch):
    """A throwaway keypair per test, so nothing depends on a mounted secret."""
    monkeypatch.setattr(settings, "JWT_PRIVATE_KEY_PATH", str(tmp_path / "priv.pem"))
    monkeypatch.setattr(settings, "JWT_PUBLIC_KEY_PATH", str(tmp_path / "pub.pem"))
    keys_module.private_key_pem.cache_clear()
    keys_module.public_key_pem.cache_clear()
    keys_module.ensure_keypair()
    yield
    keys_module.private_key_pem.cache_clear()
    keys_module.public_key_pem.cache_clear()


def test_a_token_round_trips():
    uid = uuid.uuid4()
    payload = verify_access_token(create_access_token(uid, "OPERATOR"))
    assert payload["sub"] == str(uid)
    assert payload["role"] == "OPERATOR"


def test_tokens_are_actually_rs256():
    """Not merely configured as RS256 — the header says so."""
    assert settings.JWT_ALGORITHM == "RS256"
    assert jwt.get_unverified_header(create_access_token(uuid.uuid4(), "ADMIN"))["alg"] == "RS256"


def test_the_algorithm_confusion_attack_is_rejected():
    """The classic RS256 forgery, and the reason `algorithms` is pinned.

    The attack: take the *public* key — which is not secret — and use it as an
    HMAC secret to sign a token whose header claims `alg: HS256`. A verifier
    that trusts the token's own header will HMAC-verify it with the public key
    it already has, and accept a token the attacker minted.

    The token is assembled by hand here on purpose. `jose.jwt.encode` refuses to
    build it at all ("asymmetric key ... should not be used as an HMAC secret"),
    which is a good guard but is the *library's*, not ours — going through it
    would leave our verifier untested. This constructs the malicious token the
    way an attacker would, with no library cooperation, and asserts that
    `verify_access_token` throws it out.
    """
    public_pem = keys_module.public_key_pem()

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = b64(
        json.dumps(
            {
                "sub": str(uuid.uuid4()),
                "role": "ADMIN",
                "exp": int(time.time()) + 3600,
            }
        ).encode()
    )
    signing_input = f"{header}.{claims}".encode()
    signature = b64(hmac.new(public_pem.encode(), signing_input, hashlib.sha256).digest())

    with pytest.raises(JWTError):
        verify_access_token(f"{header}.{claims}.{signature}")


def test_an_unsigned_alg_none_token_is_rejected():
    """The other half of the same class of attack."""

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    header = b64(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    claims = b64(json.dumps({"sub": str(uuid.uuid4()), "role": "ADMIN"}).encode())

    with pytest.raises(JWTError):
        verify_access_token(f"{header}.{claims}.")


def test_a_token_from_a_different_key_is_rejected():
    """A second, unrelated keypair must not verify against ours."""
    from cryptography.hazmat.primitives.asymmetric import rsa

    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()

    forged = jwt.encode({"sub": str(uuid.uuid4()), "role": "ADMIN"}, other_pem, algorithm="RS256")
    with pytest.raises(JWTError):
        verify_access_token(forged)


def test_a_tampered_payload_is_rejected():
    token = create_access_token(uuid.uuid4(), "FIELD_GUARD")
    header, payload, signature = token.split(".")
    # Same signature, a different payload from a second legitimate token.
    other = create_access_token(uuid.uuid4(), "ADMIN").split(".")[1]
    with pytest.raises(JWTError):
        verify_access_token(f"{header}.{other}.{signature}")


def test_garbage_is_rejected_rather_than_crashing():
    for junk in ["", "not.a.token", "a.b.c"]:
        with pytest.raises(JWTError):
            verify_access_token(junk)


# ── Key material ──────────────────────────────────────────────────────────────


def test_ensure_keypair_is_idempotent():
    """It runs on every `make demo`.

    Regenerating would silently invalidate every access token in flight, so a
    second call must leave the existing key exactly as it is.
    """
    before = Path(settings.JWT_PRIVATE_KEY_PATH).read_bytes()
    assert keys_module.ensure_keypair() is False
    assert Path(settings.JWT_PRIVATE_KEY_PATH).read_bytes() == before


def test_the_public_key_is_derived_when_only_the_private_one_is_mounted():
    """A production deployment may mount the private key alone."""
    Path(settings.JWT_PUBLIC_KEY_PATH).unlink()
    keys_module.public_key_pem.cache_clear()

    derived = keys_module.public_key_pem()
    assert "BEGIN PUBLIC KEY" in derived

    # And it must be the real counterpart, not just well-formed.
    token = create_access_token(uuid.uuid4(), "OPERATOR")
    assert verify_access_token(token)["role"] == "OPERATOR"


def test_a_missing_private_key_fails_loudly():
    """Silence here would mean an unauthenticated system that looks healthy."""
    Path(settings.JWT_PRIVATE_KEY_PATH).unlink()
    Path(settings.JWT_PUBLIC_KEY_PATH).unlink()
    keys_module.private_key_pem.cache_clear()
    keys_module.public_key_pem.cache_clear()

    with pytest.raises(RuntimeError, match="private key not found"):
        keys_module.private_key_pem()


def test_the_generated_private_key_is_a_real_2048_bit_rsa_key():
    key = serialization.load_pem_private_key(
        Path(settings.JWT_PRIVATE_KEY_PATH).read_bytes(), password=None
    )
    assert key.key_size == 2048
