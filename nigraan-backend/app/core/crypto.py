"""Camera credential encryption at rest — FR-M02-05.

    python -m app.core.crypto ensure    # generate the key if it is absent

**What is actually being protected.** A camera's RTSP URL is not a URL, it is a
credential: `rtsp://admin:hunter2@192.168.1.40/Streaming/Channels/101`. In a
housing society the same password is usually set on every camera on the estate,
so one row is the whole estate's video. A Postgres dump, a backup on a USB
stick, or a stray `SELECT * FROM cameras` in a screen-share is enough.

**Fernet, not raw AES.** Fernet is AES-128-CBC with an HMAC-SHA256 tag and a
random IV per message, which is exactly the authenticated-encryption envelope
this needs and is very easy to get wrong by hand. The requirement says
"AES-256 (Fernet)" — Fernet's 32-byte key is *split* into a 16-byte AES key and
a 16-byte signing key, so no Fernet construction is AES-256; the 256 refers to
the key material. Implementing a bespoke AES-256-GCM scheme to satisfy the
number literally would trade a reviewed primitive for an unreviewed one, which
is the wrong trade.

**Key handling follows `app/auth/keys.py` exactly** — same `/run/secrets/`
mount, same generate-if-absent bootstrap, same "no shipped default". A default
key in the repository is not encryption; it is obfuscation with a public key.

**Decryption is deliberately tolerant of plaintext.** Rows seeded before this
existed carry an `enc::` prefix that was never encryption, and a deployment
mid-migration will hold both. `decrypt_url` accepts either and logs when it
meets the legacy form, so the migration is observable rather than a silent
mixed state. `encrypt_url` only ever writes the real thing.
"""

from __future__ import annotations

import logging
import stat
import sys
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

log = logging.getLogger(__name__)

#: What the pre-encryption seed wrote. Not a cipher — a marker that the field
#: was known to need one. Kept so those rows can be recognised and upgraded.
LEGACY_PREFIX = "enc::"


def ensure_key() -> bool:
    """Generate the Fernet key if absent. True if one was created.

    Idempotent: this runs on every `make demo`. **Never regenerates** — a new
    key does not fail to decrypt loudly so much as it makes every camera in the
    database unreachable at once, which looks like a network fault.
    """
    path = Path(settings.CAMERA_KEY_PATH)
    if path.exists():
        return False

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(Fernet.generate_key())
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return True


@lru_cache(maxsize=1)
def _cipher() -> Fernet:
    path = Path(settings.CAMERA_KEY_PATH)
    if not path.exists():
        raise RuntimeError(
            f"Camera encryption key not found at {path}. In development, "
            f"`make keys` generates one; in production, mount it as a Docker secret."
        )
    return Fernet(path.read_bytes().strip())


def encrypt_url(plaintext: str) -> str:
    """Ciphertext for storage in `cameras.rtsp_url_encrypted`."""
    return _cipher().encrypt(plaintext.encode()).decode()


def decrypt_url(stored: str) -> str:
    """The usable RTSP URL, from either the current or the legacy form.

    Raises `InvalidToken` on ciphertext this key cannot open — which is a real
    fault (wrong key, corrupted row) and must not be softened into returning
    the ciphertext as if it were a URL. That would hand a connection attempt a
    120-character base64 string and report it as a camera being unreachable.
    """
    if stored.startswith(LEGACY_PREFIX):
        log.warning(
            "camera URL is stored unencrypted (legacy %r prefix); "
            "run `python -m app.core.crypto migrate` to upgrade it",
            LEGACY_PREFIX,
        )
        return stored[len(LEGACY_PREFIX) :]
    return _cipher().decrypt(stored.encode()).decode()


def is_encrypted(stored: str) -> bool:
    """Whether a stored value is real ciphertext this key can open."""
    if stored.startswith(LEGACY_PREFIX):
        return False
    try:
        _cipher().decrypt(stored.encode())
    except (InvalidToken, ValueError):
        return False
    return True


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] != "ensure":
        print("usage: python -m app.core.crypto ensure", file=sys.stderr)
        raise SystemExit(2)

    where = settings.CAMERA_KEY_PATH
    if ensure_key():
        print(f"Generated a Fernet key for camera credentials at {where}")
        print("Development key. Production must mount a real Docker secret at this path.")
    else:
        print(f"Camera key already present at {where} — leaving it alone")


if __name__ == "__main__":
    main()
