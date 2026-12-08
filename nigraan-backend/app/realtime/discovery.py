"""LAN service discovery — BDR-009, FR-M06-09a, plan task 2.7 (backend half).

BDR-009 makes the guard's phone hold an authenticated Socket.IO connection to
the edge server **over the local network**, because the previous design ran the
one actor standing inside the perimeter through Google's cloud. On a partition,
detection continued, the operator verified, command dispatched — and the guard
was never told. E2's fallback sentence gave it away: *"the sound in the control
room is what reaches the on-site guard."* The contingency was shouting.

That only works if the phone can **find** the server. BDR-009 permits "mDNS or
configured host", and the two are not equivalent in cost:

- **The discovery document is the load-bearing half**, and it works everywhere.
  Given a host — typed in once, pushed by MDM, or found by mDNS — the app
  fetches `/.well-known/nigraan.json`, confirms it is talking to a Nigraan edge
  server rather than a captive portal or the wrong site, and learns where the
  API and socket live. No guessing at paths, and no silent success against
  something that merely answers on port 8000.

- **mDNS is the convenience half, and it is off by default.** Not caution:
  a container on Docker's bridge network can join the multicast group but only
  reaches the bridge, so it would advertise `172.18.0.x` — an address no phone
  on the real LAN can route to. A record that resolves to somewhere unreachable
  is worse than no record, because the client stops looking. Enabling it needs
  host networking and an explicit `LAN_HOST`; both are deployment decisions for
  the edge box, not defaults a development stack can make.

**The client half is not here.** Holding the connection open through Android
Doze and iOS background suspension is device behaviour that cannot be verified
from a container, and the guard app is rewired at task 4.9 — so it lands there,
against a real handset.
"""

from __future__ import annotations

import logging
import socket
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings
from app.mail import sender as mail_sender

log = logging.getLogger(__name__)

# The service type guards' devices browse for. `_nigraan._tcp` rather than a
# generic `_http._tcp`: a phone should find *this* system, not every web server
# on the society's network.
SERVICE_TYPE = "_nigraan._tcp.local."

# Bumped when the document's shape changes in a way a client must notice. The
# guard app checks it and refuses a server it does not understand, rather than
# reading fields that may have moved.
DISCOVERY_VERSION = 1

API_BASE = "/api/v1"
SOCKET_PATH = "/socket.io"


def discovery_document() -> dict[str, Any]:
    """What `/.well-known/nigraan.json` returns.

    **Unauthenticated, and therefore deliberately dull.** The app has to read
    this before it can log in, so it is readable by anyone on the LAN. It says
    what kind of server this is and where its endpoints are — enough to connect,
    and nothing that helps someone who should not be here. No counts, no
    versions of internals, no names of people.

    `server_time` earns its place: the guard app stamps offline actions with a
    `client_action_id` and shows timestamps to a guard standing in front of an
    incident, so a phone with a badly wrong clock is worth detecting before it
    matters rather than after.
    """
    return {
        "service": "nigraan",
        "discovery_version": DISCOVERY_VERSION,
        # Distinguishes the on-premises server from any future cloud instance.
        # BDR-009's whole point is that the guard talks to the former.
        "role": "edge",
        "site": settings.SITE_NAME,
        "api_base": API_BASE,
        "socket_path": SOCKET_PATH,
        # How to authenticate the socket, so the client does not have to guess
        # between an auth payload, a header and a query parameter. The handshake
        # accepts exactly one of those (FR-M01-08).
        "socket_auth": "handshake-auth-token",
        "server_time": datetime.now(timezone.utc).isoformat(),
        # Whether a forgotten password can be reset by email from the sign-in
        # page, or only by an administrator. Says nothing about any account.
        "password_reset": "email" if mail_sender.configured() else "administrator",
    }


def service_properties() -> dict[bytes, bytes]:
    """TXT records for the mDNS advertisement.

    A subset of the discovery document — enough for a browsing client to pick
    the right service without a round trip, after which it fetches the full
    document over HTTP. TXT records are size-limited and cached by resolvers,
    so nothing that changes often belongs here (`server_time` in particular).
    """
    return {
        b"service": b"nigraan",
        b"role": b"edge",
        b"api_base": API_BASE.encode(),
        b"socket_path": SOCKET_PATH.encode(),
        b"discovery_version": str(DISCOVERY_VERSION).encode(),
    }


def _validate_advertised_host(host: str) -> str:
    """Refuse to advertise an address the LAN cannot reach.

    A Docker bridge address is the failure this exists to catch: it resolves,
    it looks like a working record, and every phone that follows it times out.
    Failing loudly at start-up is much cheaper than a guard whose app says
    "connecting" for an entire shift.
    """
    if not host:
        raise ValueError(
            "MDNS_ENABLED is set but LAN_HOST is empty. Advertise the host's LAN "
            "address explicitly — there is nothing sensible to guess, and the "
            "container's own address is not routable from a guard's phone."
        )
    try:
        packed = socket.inet_aton(host)
    except OSError as err:
        raise ValueError(f"LAN_HOST {host!r} is not an IPv4 address") from err

    first, second = packed[0], packed[1]
    # Docker's default pools. Advertising one of these means the record points
    # at a bridge network that exists only inside this host.
    if first == 172 and 16 <= second <= 31:
        log.warning(
            "LAN_HOST %s is inside Docker's default 172.16/12 range. If this is the "
            "container's address rather than the host's, every client that follows "
            "the mDNS record will time out.",
            host,
        )
    if first == 127:
        raise ValueError(f"LAN_HOST {host!r} is loopback; no other device can reach it")
    return host


class LanAdvertiser:
    """Announces the edge server on the local network over mDNS.

    Wrapped in a class so start-up and shutdown are explicit and the whole thing
    is a no-op when disabled — an advertiser that half-registers on a network
    that blocks multicast should leave nothing behind.
    """

    def __init__(self) -> None:
        self._zeroconf = None
        self._info = None

    @property
    def active(self) -> bool:
        return self._info is not None

    def build_service_info(self):
        """The record that would be published. Separated so it is testable
        without touching the network."""
        from zeroconf import ServiceInfo

        host = _validate_advertised_host(settings.LAN_HOST)
        return ServiceInfo(
            SERVICE_TYPE,
            f"{settings.SITE_NAME}.{SERVICE_TYPE}",
            addresses=[socket.inet_aton(host)],
            port=settings.LAN_PORT,
            properties=service_properties(),
            server="nigraan-edge.local.",
        )

    def start(self) -> bool:
        """Register the service. Returns whether it actually went out."""
        if not settings.MDNS_ENABLED:
            log.info(
                "mDNS advertisement disabled (MDNS_ENABLED=false). Guards reach the "
                "edge server by configured host; see /.well-known/nigraan.json."
            )
            return False

        try:
            from zeroconf import Zeroconf

            self._info = self.build_service_info()
            self._zeroconf = Zeroconf()
            self._zeroconf.register_service(self._info)
            log.info(
                "advertising %s on the LAN at %s:%s",
                SERVICE_TYPE,
                settings.LAN_HOST,
                settings.LAN_PORT,
            )
            return True
        except Exception:
            # A network that blocks multicast, or a misconfigured host, must not
            # stop the API from serving. The configured-host path still works,
            # and that is the one BDR-009 treats as always available.
            log.exception("could not advertise over mDNS; the configured-host path still works")
            self._info = None
            self._zeroconf = None
            return False

    def stop(self) -> None:
        if self._zeroconf is not None:
            try:
                if self._info is not None:
                    self._zeroconf.unregister_service(self._info)
                self._zeroconf.close()
            except Exception:  # noqa: BLE001 — shutting down regardless
                log.debug("mDNS shutdown was not clean", exc_info=True)
        self._info = None
        self._zeroconf = None


advertiser = LanAdvertiser()
