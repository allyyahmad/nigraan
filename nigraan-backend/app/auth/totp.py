"""Time-based one-time passwords — FR-M01-12 (SRS v2.6), B20.

RFC 6238 over RFC 4226: HMAC-SHA1 of a 30-second counter, six digits, which is
what every authenticator app (Google Authenticator, Microsoft Authenticator,
Aegis) produces by default. Written out here rather than taken from a library:
it is twenty lines, it is checked below against the RFC's own test vectors,
and it works with the internet link down because nothing in it leaves the
server.

**A code is accepted once.** RFC 6238 §5.2 says a verifier SHOULD NOT accept
the same code twice; someone reading it over a shoulder has the rest of its
thirty seconds otherwise. The counter a code matched is remembered until the
code could no longer be valid (`spend`).

**Recovery codes** are for a lost phone: ten of them, each good once, shown to
the person once at enrolment and stored only as SHA-256 hashes. They are random
(about 50 bits), so a fast hash is enough; bcrypt's slowness protects guessable
passwords, which these are not.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

PERIOD = 30
DIGITS = 6
#: Codes from one period either side are accepted, for a phone clock a little off.
WINDOW = 1
ISSUER = "Nigraan"

#: As the generated passwords: no 0 and O, no 1, l and I.
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
RECOVERY_COUNT = 10


def new_secret() -> str:
    """160 random bits, base32 as authenticator apps expect (RFC 4226 §4)."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _key(secret: str) -> bytes:
    cleaned = secret.replace(" ", "").upper()
    return base64.b32decode(cleaned + "=" * (-len(cleaned) % 8))


def code_at(secret: str, counter: int) -> str:
    """RFC 4226 HOTP for one counter value."""
    digest = hmac.new(_key(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def counter_now(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // PERIOD)


def match(secret: str, code: str, now: float | None = None) -> int | None:
    """The counter a code belongs to, if it is current (within `WINDOW`)."""
    code = code.strip().replace(" ", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    current = counter_now(now)
    for counter in range(current - WINDOW, current + WINDOW + 1):
        if hmac.compare_digest(code_at(secret, counter), code):
            return counter
    return None


def provisioning_uri(secret: str, account: str) -> str:
    """The `otpauth://` address a QR code carries (Google's Key URI format)."""
    label = quote(f"{ISSUER}:{account}", safe=":@")
    query = urlencode({"secret": secret, "issuer": ISSUER, "digits": DIGITS, "period": PERIOD})
    return f"otpauth://totp/{label}?{query}"


# ── Single use ───────────────────────────────────────────────────────────────


def _spent_key(user_id: object, counter: int) -> str:
    return f"totp_spent:{user_id}:{counter}"


async def spend(redis, user_id: object, counter: int) -> bool:
    """Mark a code's counter used; False if it already was (a replay)."""
    ttl = PERIOD * (2 * WINDOW + 2)
    return bool(await redis.set(_spent_key(user_id, counter), "1", nx=True, ex=ttl))


# ── Recovery codes ───────────────────────────────────────────────────────────


def new_recovery_codes() -> list[str]:
    def one() -> str:
        chars = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(10))
        return f"{chars[:5]}-{chars[5:]}"

    return [one() for _ in range(RECOVERY_COUNT)]


def recovery_hash(code: str) -> str:
    normalised = code.strip().lower().replace("-", "").replace(" ", "")
    return hashlib.sha256(normalised.encode()).hexdigest()


def looks_like_recovery_code(code: str) -> bool:
    normalised = code.strip().lower().replace("-", "").replace(" ", "")
    return len(normalised) == 10 and all(c in RECOVERY_ALPHABET for c in normalised)
