"""RSA keypair for JWT signing. Closes drift item **D14**.

    python -m app.auth.keys ensure     # generate the pair if it is absent

**Why asymmetric at all.** With HS256 the same secret signs and verifies, so
every component that needs to *check* a token can also *mint* one. Under RS256
only the private key signs; the triage consumer, a future socket gateway or
anything else that merely validates gets the public key and cannot forge a
token with it. That is the whole of M01-R1's mitigation, and the docs specify it
in six places.

**Where the keys come from.** `/run/secrets/` is Docker's own mount point for
secrets, so the same path works in both worlds: in development a named volume
holds a generated pair, and in production real Docker secrets are mounted over
it with no code or configuration change.

**Rotation is cheap here, which is not generally true of JWT.** Refresh tokens
in this system are opaque random strings in Redis rather than JWTs, so replacing
the keypair invalidates only *access* tokens — at most 15 minutes of them
(`ACCESS_TOKEN_EXPIRE_MINUTES`). Every session survives, because each client
simply refreshes and receives a token signed by the new key. Nobody is logged
out. See the rotation procedure in `nigraan-backend/README.md`.
"""

from __future__ import annotations

import stat
import sys
from functools import lru_cache
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import settings

# 2048, not 4096. NIST considers 2048-bit RSA adequate past 2030, and every
# login signs a token — 4096 roughly quadruples signing cost for headroom this
# system will never need, on a mini-PC that is also running inference.
KEY_SIZE = 2048
PUBLIC_EXPONENT = 65537


def _write_private(path: Path, key: rsa.RSAPrivateKey) -> None:
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        # Unencrypted: the file is already protected as a Docker secret, and a
        # passphrase would have to live somewhere to be usable unattended —
        # which only moves the problem and adds a step to every restart.
        encryption_algorithm=serialization.NoEncryption(),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pem)
    # 0600 before anything else can read it. Docker secrets arrive 0444, but a
    # generated development key has no such guarantee.
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)


def _write_public(path: Path, key: rsa.RSAPrivateKey) -> None:
    pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pem)


def ensure_keypair() -> bool:
    """Generate the keypair if the private key is absent.

    Returns True if a key was generated, False if one already existed.

    Idempotent, because it runs on every `make demo`. It keys off the *private*
    key only: a deployment that mounts just the private key as a secret is
    valid, and the public half is derived from it at load time.
    """
    private_path = Path(settings.JWT_PRIVATE_KEY_PATH)
    public_path = Path(settings.JWT_PUBLIC_KEY_PATH)

    if private_path.exists():
        # Backfill a missing public half rather than regenerating: regenerating
        # would silently invalidate every access token in flight.
        if not public_path.exists():
            existing = serialization.load_pem_private_key(private_path.read_bytes(), password=None)
            _write_public(public_path, existing)
        return False

    key = rsa.generate_private_key(public_exponent=PUBLIC_EXPONENT, key_size=KEY_SIZE)
    _write_private(private_path, key)
    _write_public(public_path, key)
    return True


@lru_cache(maxsize=1)
def private_key_pem() -> str:
    """The signing key.

    Cached for the life of the process: this is read on every token issue, and
    rotation is a restart (see the module docstring), so re-reading the file per
    request would buy nothing.
    """
    path = Path(settings.JWT_PRIVATE_KEY_PATH)
    if not path.exists():
        raise RuntimeError(
            f"JWT private key not found at {path}. In development, "
            f"`make keys` generates one; in production, mount it as a Docker secret."
        )
    return path.read_text()


@lru_cache(maxsize=1)
def public_key_pem() -> str:
    """The verification key, derived from the private key if not supplied.

    A verify-only deployment can mount the public key alone; one that signs
    needs only the private key and gets this for free.
    """
    path = Path(settings.JWT_PUBLIC_KEY_PATH)
    if path.exists():
        return path.read_text()

    key = serialization.load_pem_private_key(private_key_pem().encode(), password=None)
    return (
        key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode()
    )


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] != "ensure":
        print("usage: python -m app.auth.keys ensure", file=sys.stderr)
        raise SystemExit(2)

    created = ensure_keypair()
    where = settings.JWT_PRIVATE_KEY_PATH
    if created:
        print(f"Generated a {KEY_SIZE}-bit RSA keypair at {where}")
        print("Development key. Production must mount a real Docker secret at this path.")
    else:
        print(f"JWT keypair already present at {where} — leaving it alone")


if __name__ == "__main__":
    main()
