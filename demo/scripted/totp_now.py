"""The current 6-digit sign-in code of a seeded account with an authenticator (DEMO ONLY, read-only).

    ..\\..\\nigraan-backend\\.venv\\Scripts\\python.exe totp_now.py admin@nigraan.example
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import WORK  # noqa: E402

os.environ.setdefault("CAMERA_KEY_PATH", str(WORK / "keys" / "camera_key"))
from app.auth import totp  # noqa: E402
from app.core.crypto import decrypt_url  # noqa: E402

email = sys.argv[1] if len(sys.argv) > 1 else "admin@nigraan.example"
stored = subprocess.run(["docker", "exec", "nigraan-postgres-1", "psql", "-U", "nigraan", "-d", "nigraan", "-tAc",
                         f"select totp_secret_encrypted from users where email = '{email}'"],
                        capture_output=True, text=True).stdout.strip()
print(totp.code_at(decrypt_url(stored), totp.counter_now()))
