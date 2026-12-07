"""Reaching the system from outside: the public address, the caller's IP, and
evidence links over HTTPS (deploy/README.md)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.core.config import allowed_origins, settings
from app.evidence.storage import public_endpoint
from app.utils.audit import client_ip


def a_request(headers: dict[str, str], peer: str = "172.18.0.9"):
    return SimpleNamespace(headers=headers, client=SimpleNamespace(host=peer))


# ── the public address is an allowed origin, for REST and the socket alike ────


def test_without_a_public_address_only_the_local_origins_are_allowed(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_URL", "")
    assert allowed_origins(settings) == list(settings.ALLOWED_ORIGINS)


@pytest.mark.parametrize(
    "public",
    [
        "https://app.nigraan.example",
        "https://app.nigraan.example/",
        "https://app.nigraan.example/api/v1",
    ],
)
def test_the_public_address_is_allowed_as_its_origin(monkeypatch, public):
    """A path or a trailing slash is not part of an origin; the browser sends
    scheme and host only, so that is what must be on the list."""
    monkeypatch.setattr(settings, "PUBLIC_URL", public)
    origins = allowed_origins(settings)
    assert "https://app.nigraan.example" in origins
    assert origins.count("https://app.nigraan.example") == 1


# ── the caller's address, which the sign-in rate limit is keyed on ────────────


def test_on_the_lan_the_forwarded_address_is_used(monkeypatch):
    monkeypatch.setattr(settings, "CLIENT_IP_HEADER", "")
    assert client_ip(a_request({"X-Forwarded-For": "192.168.1.40, 10.0.0.1"})) == "192.168.1.40"
    assert client_ip(a_request({})) == "172.18.0.9"


def test_behind_the_tunnel_only_cloudflares_header_counts(monkeypatch):
    """Behind Cloudflare a caller can write `X-Forwarded-For` themselves and
    would get a fresh rate-limit budget on every request; `CF-Connecting-IP`
    is overwritten at Cloudflare's edge."""
    monkeypatch.setattr(settings, "CLIENT_IP_HEADER", "CF-Connecting-IP")
    spoofed = a_request({"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "1.2.3.4"})
    assert client_ip(spoofed) == "203.0.113.7"


def test_behind_the_tunnel_a_missing_header_falls_back_to_the_peer_not_the_forged_one(
    monkeypatch,
):
    monkeypatch.setattr(settings, "CLIENT_IP_HEADER", "CF-Connecting-IP")
    assert client_ip(a_request({"X-Forwarded-For": "1.2.3.4"})) == "172.18.0.9"


# ── evidence links over HTTPS ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("setting", "expected"),
    [
        ("https://app.nigraan.example", ("app.nigraan.example", True)),
        ("https://abc-def.trycloudflare.com/", ("abc-def.trycloudflare.com", True)),
        ("http://192.168.1.20:9000", ("192.168.1.20:9000", False)),
        ("localhost:9000", ("localhost:9000", False)),
        ("", ("", False)),
    ],
)
def test_the_public_evidence_address_takes_a_scheme(setting, expected):
    """The MinIO client takes a bare host; an `https://` value made it refuse
    to start, so evidence over the public tunnel never had a working link."""
    assert public_endpoint(setting) == expected


def test_an_https_public_address_signs_https_links(monkeypatch):
    from app.evidence import storage

    monkeypatch.setattr(settings, "MINIO_PUBLIC_ENDPOINT", "https://abc-def.trycloudflare.com")
    client = storage._signing_client(fallback=None)
    url = client.presigned_get_object(settings.MINIO_BUCKET, "evidence/x/clip.mp4")
    assert url.startswith(f"https://abc-def.trycloudflare.com/{settings.MINIO_BUCKET}/")
