"""LAN service discovery — BDR-009, FR-M06-09a, plan task 2.7 (backend half).

BDR-009 exists because the one actor standing inside the perimeter had their
notification path running through Google's cloud: on a partition the operator
verified, command dispatched, and the guard was never told. The fix is a LAN
Socket.IO connection — which only works if the phone can find the server.

The assertions that matter here are the ones about **refusing to advertise an
unreachable address**. A service record that resolves to a Docker bridge address
looks completely healthy and makes every phone that follows it time out, and the
client stops looking because it believes it found the server.
"""

from __future__ import annotations

import os

import httpx
import pytest

from app.core.config import settings
from app.realtime.discovery import (
    API_BASE,
    DISCOVERY_VERSION,
    SERVICE_TYPE,
    SOCKET_PATH,
    LanAdvertiser,
    _validate_advertised_host,
    discovery_document,
    service_properties,
)

# ── The discovery document ────────────────────────────────────────────────────


def test_the_document_says_what_kind_of_server_this_is():
    """`role: edge` distinguishes the on-premises server from a cloud instance.
    BDR-009's whole point is that the guard talks to the former."""
    doc = discovery_document()
    assert doc["service"] == "nigraan"
    assert doc["role"] == "edge"


def test_the_document_carries_the_paths_a_client_cannot_guess():
    doc = discovery_document()
    assert doc["api_base"] == API_BASE
    assert doc["socket_path"] == SOCKET_PATH


def test_the_document_names_the_socket_auth_mechanism():
    """The handshake accepts exactly one shape (FR-M01-08). Telling the client
    which is cheaper than letting it try three and fail two."""
    assert discovery_document()["socket_auth"] == "handshake-auth-token"


def test_the_document_is_versioned():
    """So a client can refuse a server it does not understand, rather than
    reading fields that have moved."""
    assert discovery_document()["discovery_version"] == DISCOVERY_VERSION


def test_the_document_carries_a_server_clock():
    """The guard app stamps offline actions and shows timestamps to somebody
    standing in front of an incident; a badly wrong phone clock is worth
    detecting before it matters."""
    from datetime import datetime

    stamp = discovery_document()["server_time"]
    assert datetime.fromisoformat(stamp).tzinfo is not None


def test_the_document_leaks_nothing_useful_to_a_stranger():
    """**Unauthenticated by necessity** — the app reads this before it can log
    in — and therefore readable by anyone on the LAN. It must say what kind of
    server this is and where its endpoints are, and nothing else.
    """
    doc = discovery_document()
    allowed = {
        "service",
        "discovery_version",
        "role",
        "site",
        "api_base",
        "socket_path",
        "socket_auth",
        "server_time",
        # "email" or "administrator": how a forgotten password is reset here.
        # About the server, never about an account.
        "password_reset",
    }
    assert set(doc) == allowed, f"unexpected fields: {set(doc) - allowed}"

    # `socket_auth` names a *mechanism* — "handshake-auth-token" — so a blunt
    # search for "token" flags it. Scan the values that carry free-form content
    # instead, and look for the shapes a real leak would take.
    free_text = " ".join(
        str(v) for k, v in doc.items() if k not in {"socket_auth", "discovery_version"}
    ).lower()
    for leak in ("password", "secret", "postgres://", "redis://", "@", "bearer ", "-----begin"):
        assert leak not in free_text, f"the discovery document may leak {leak!r}"

    # And nothing that looks like a credential: no long opaque strings.
    for key, value in doc.items():
        if key == "server_time":
            continue
        assert len(str(value)) < 64, f"{key} carries {len(str(value))} characters"


def test_the_site_name_is_not_a_real_society_by_default():
    """It is readable by anyone on the LAN, so the shipped default should not be
    somebody's legal name."""
    assert settings.SITE_NAME == "Nigraan edge server"


# ── mDNS: refusing to advertise something unreachable ─────────────────────────


def test_advertising_requires_an_explicit_host():
    """There is nothing sensible to guess, and the container's own address is
    exactly the wrong answer."""
    with pytest.raises(ValueError, match="LAN_HOST is empty"):
        _validate_advertised_host("")


def test_loopback_is_refused():
    """`127.0.0.1` resolves, looks healthy, and no other device can reach it."""
    with pytest.raises(ValueError, match="loopback"):
        _validate_advertised_host("127.0.0.1")


def test_a_non_address_is_refused():
    with pytest.raises(ValueError):
        _validate_advertised_host("edge.local")


def test_a_docker_bridge_address_is_flagged(caplog):
    """**The failure this check exists for.**

    A record pointing at 172.18.x.x is worse than no record: it resolves, the
    client believes it found the server, and every connection times out.
    """
    import logging

    with caplog.at_level(logging.WARNING):
        _validate_advertised_host("172.18.0.7")
    assert any("Docker" in r.message for r in caplog.records)


def test_a_real_lan_address_is_accepted():
    assert _validate_advertised_host("192.168.1.40") == "192.168.1.40"


def test_mdns_is_off_by_default():
    """Not caution. On Docker's bridge network the advertisement reaches the
    bridge and nothing else, so enabling it by default would ship a broken
    record to every development stack."""
    assert settings.MDNS_ENABLED is False


def test_a_disabled_advertiser_registers_nothing():
    advertiser = LanAdvertiser()
    assert advertiser.start() is False
    assert advertiser.active is False
    advertiser.stop()  # must be safe even though nothing started


def test_stopping_an_unstarted_advertiser_is_safe():
    """An advertiser that half-registered on a hostile network should leave
    nothing behind."""
    LanAdvertiser().stop()


def test_the_service_type_is_specific_to_this_system():
    """`_http._tcp` would find every web server on the society's network."""
    assert SERVICE_TYPE == "_nigraan._tcp.local."


def test_the_txt_records_carry_no_clock():
    """TXT records are cached by resolvers, so nothing that changes every second
    belongs in them."""
    props = service_properties()
    assert b"server_time" not in props
    assert props[b"api_base"] == API_BASE.encode()


def test_the_advertiser_builds_a_record_for_a_real_address(monkeypatch):
    """Exercises the record construction without touching the network."""
    monkeypatch.setattr(settings, "LAN_HOST", "192.168.1.40")
    monkeypatch.setattr(settings, "LAN_PORT", 8000)
    info = LanAdvertiser().build_service_info()
    assert info.port == 8000
    assert info.type == SERVICE_TYPE


# ── Live ──────────────────────────────────────────────────────────────────────

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
BASE = E2E_URL.replace("/api/v1", "")


def _reachable() -> bool:
    try:
        return httpx.get(f"{BASE}/health", timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {BASE}")


@live
def test_the_well_known_document_is_served_without_a_token():
    """The app reads this before it has credentials. If it needed one, the
    configured-host path could never bootstrap."""
    r = httpx.get(f"{BASE}/.well-known/nigraan.json", timeout=10.0)
    assert r.status_code == 200
    assert r.json()["service"] == "nigraan"


@live
def test_the_advertised_paths_actually_work():
    """A discovery document that points at the wrong paths is worse than none —
    it is confidently wrong, and the client has no reason to doubt it.
    """
    doc = httpx.get(f"{BASE}/.well-known/nigraan.json", timeout=10.0).json()

    login = httpx.post(
        f"{BASE}{doc['api_base']}/auth/login",
        json={"email": "operator@nigraan.example", "password": "nigraan-dev-1234"},
        timeout=10.0,
    )
    assert login.status_code == 200, "api_base from the discovery document does not work"

    socket_probe = httpx.get(f"{BASE}{doc['socket_path']}/?EIO=4&transport=polling", timeout=10.0)
    assert socket_probe.status_code == 200, "socket_path from the document does not work"
