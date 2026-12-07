"""Publish the console over HTTPS through a temporary Cloudflare tunnel, or stop.

    python scripts/public_access.py quick      build the console, start the web
                                               server and a quick tunnel, wire its
                                               address into the API, print it
    python scripts/public_access.py stop       stop both, and put the API back
    python scripts/public_access.py quick --no-build    reuse the last build

**A quick tunnel needs no account and no domain**: Cloudflare hands out a random
`https://<words>.trycloudflare.com` address, new every time it starts. That is
enough to try the system from a phone on mobile data before the domain exists.
Because the address is only known once the tunnel is up, this script reads it
from the tunnel's log and recreates the API and the worker with it in three
settings:

- `PUBLIC_URL`, so the browser origin is allowed and emailed links point there;
- `MINIO_PUBLIC_ENDPOINT`, so evidence links are signed for that address;
- `CLIENT_IP_HEADER=CF-Connecting-IP`, so the sign-in rate limit sees callers.

Nothing is written to `.env`: the values exist only in the containers this run
creates. A plain `docker compose up -d` afterwards puts the API back on its
local defaults. The permanent tunnel, for a domain, is set in `.env` instead;
see `deploy/README.md`.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = ["docker", "compose", "--profile", "public", "--profile", "quick-tunnel"]
ADDRESS = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
#: How long to wait for Cloudflare to hand out an address.
WAIT_SECONDS = 90


def run(cmd: list[str], *, env: dict[str, str] | None = None) -> None:
    print("  $", " ".join(cmd))
    # Fixed commands built here, never from outside input.
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)  # noqa: S603


def build_console() -> None:
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        sys.exit("pnpm is not on PATH; build the console with `pnpm -C nigraan-frontend build`")
    print("Building the console (nigraan-frontend/dist) ...")
    run([pnpm, "-C", "nigraan-frontend", "build"])


def tunnel_address() -> str:
    """The quick tunnel's address, read from its log once Cloudflare assigns it."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        logs = subprocess.run(  # noqa: S603
            [*COMPOSE, "logs", "--no-color", "quick-tunnel"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        found = ADDRESS.findall(logs.stdout + logs.stderr)
        if found:
            return found[-1]
        time.sleep(2)
    sys.exit(f"no tunnel address after {WAIT_SECONDS} s; see `docker compose logs quick-tunnel`")


def quick(build: bool) -> None:
    if build:
        build_console()
    elif not (ROOT / "nigraan-frontend" / "dist" / "index.html").exists():
        sys.exit("no build in nigraan-frontend/dist; run without --no-build")

    print("Starting the web server and a quick tunnel ...")
    # Recreated, so a fresh tunnel (and address) replaces any earlier one.
    run([*COMPOSE, "up", "-d", "--force-recreate", "web", "quick-tunnel"])
    address = tunnel_address()

    print(f"Wiring {address} into the API and the worker ...")
    env = {
        **os.environ,
        "PUBLIC_URL": address,
        "MINIO_PUBLIC_ENDPOINT": address,
        "CLIENT_IP_HEADER": "CF-Connecting-IP",
    }
    run([*COMPOSE, "up", "-d", "--no-deps", "api", "worker"], env=env)

    print(
        f"""
Public address:  {address}

  Console:       {address}
  Guard app:     Settings > Server address > {address}/api/v1

The address lasts until the tunnel stops; a new run gives a new one.
Stop with:       python scripts/public_access.py stop
"""
    )


def stop() -> None:
    print("Stopping the quick tunnel and the web server ...")
    run([*COMPOSE, "stop", "quick-tunnel", "web"])
    print("Putting the API and the worker back on their local settings ...")
    run(["docker", "compose", "up", "-d", "--no-deps", "api", "worker"])


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("action", choices=["quick", "stop"])
    parser.add_argument("--no-build", action="store_true", help="reuse nigraan-frontend/dist")
    args = parser.parse_args()
    if args.action == "quick":
        quick(build=not args.no_build)
    else:
        stop()


if __name__ == "__main__":
    main()
