"""The laptop's address on the Wi-Fi, for demo mode (`make demo-up`).

    python scripts/lan_address.py --write .env.lan

Writes `DEMO_LAN_ADDRESS=<ip>` to the file, which demo mode reads, so evidence
links are signed for an address the phones can reach, and prints the server
address to type into the guard app. A hotspot hands out a new address on each
connection, which is why this runs on every start rather than living in
`.env.demo`.

**How the address is found.** A UDP socket "connected" to a public address
sends nothing, but makes the system choose the interface it would route
through, and that interface's address is the one the phones share a network
with. Docker's and WSL's virtual adapters are never the default route, so they
are not picked. With no network at all it falls back to 127.0.0.1, and the
laptop's own browser still works.
"""

from __future__ import annotations

import argparse
import socket
import sys
from pathlib import Path


def lan_address() -> str:
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("8.8.8.8", 80))
        address = probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()
    return address if address and not address.startswith("0.") else "127.0.0.1"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--write", type=Path, help="the env file to write DEMO_LAN_ADDRESS to")
    args = parser.parse_args()
    address = lan_address()
    if args.write:
        args.write.write_text(f"DEMO_LAN_ADDRESS={address}\n", encoding="utf-8", newline="\n")
    if address == "127.0.0.1":
        print("No Wi-Fi address found: the phones cannot reach this laptop until it joins one.")
    else:
        print(f"Phones, Settings > Server: {address}:8080   (the app adds http:// and /api/v1)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
