"""Camera credentials at rest and in logs — FR-M02-05.

An RTSP URL is a credential: `rtsp://admin:hunter2@192.168.1.40/...`, and on an
estate the same password is usually set on every camera, so one row is the whole
site's video. Two mechanisms protect it and they fail differently — encryption
protects a database dump, the log filter protects the far likelier leak of a
connection error pasted into a chat.

The requirement was unimplemented until task 3.4a: the column was named
`rtsp_url_encrypted` and held `enc::rtsp://...`, a literal prefix, with `Fernet`
appearing only in a comment.
"""

from __future__ import annotations

import io
import logging

import pytest
from cryptography.fernet import Fernet, InvalidToken

from app.core import crypto
from app.core.config import settings
from app.core.log_filter import CREDENTIAL_RE, CredentialFilter, install, scrub

PLAINTEXT = "rtsp://admin:hunter2@192.168.1.40/Streaming/Channels/101"


@pytest.fixture
def key(tmp_path, monkeypatch):
    """A throwaway key, and a cleared cipher cache either side.

    `_cipher` is `lru_cache`d for the life of the process — correct in
    production, where rotation is a restart — so a test that changed the path
    without clearing it would silently use the previous test's key.
    """
    path = tmp_path / "camera_key"
    monkeypatch.setattr(settings, "CAMERA_KEY_PATH", str(path))
    crypto._cipher.cache_clear()
    crypto.ensure_key()
    yield path
    crypto._cipher.cache_clear()


# -- encryption --------------------------------------------------------------


def test_a_url_survives_the_round_trip(key):
    assert crypto.decrypt_url(crypto.encrypt_url(PLAINTEXT)) == PLAINTEXT


def test_the_stored_form_contains_no_part_of_the_credential(key):
    """The whole point. A ciphertext that leaked the host would still tell an
    attacker with a database dump which cameras to go and look at."""
    stored = crypto.encrypt_url(PLAINTEXT)
    for fragment in ("admin", "hunter2", "192.168.1.40", "rtsp", "Streaming"):
        assert fragment not in stored


def test_encrypting_twice_gives_different_ciphertext(key):
    """Fernet uses a random IV per message. Without it, identical URLs would be
    identical rows — so a dump would reveal which cameras share a credential,
    which on an estate is usually all of them."""
    assert crypto.encrypt_url(PLAINTEXT) != crypto.encrypt_url(PLAINTEXT)


def test_ensure_key_is_idempotent_and_never_replaces_a_key(key):
    """**A regenerated key does not fail loudly.** It makes every camera on the
    estate unreadable at once, which looks exactly like a network fault."""
    before = key.read_bytes()
    assert crypto.ensure_key() is False
    assert key.read_bytes() == before


def test_a_missing_key_fails_loudly_rather_than_defaulting(tmp_path, monkeypatch):
    """There is no shipped default, for the same reason there is no default JWT
    signing key: a key in a public repository is obfuscation, not encryption."""
    monkeypatch.setattr(settings, "CAMERA_KEY_PATH", str(tmp_path / "absent"))
    crypto._cipher.cache_clear()
    with pytest.raises(RuntimeError, match="not found"):
        crypto.encrypt_url(PLAINTEXT)
    crypto._cipher.cache_clear()


def test_the_legacy_placeholder_is_read_and_reported(key, caplog):
    """Rows seeded before this existed carry `enc::`, which was never a cipher.
    They must keep working, and must say so — a silent mixed state is how half
    an estate stays in plaintext for a year."""
    with caplog.at_level(logging.WARNING):
        assert crypto.decrypt_url(f"enc::{PLAINTEXT}") == PLAINTEXT
    assert "unencrypted" in caplog.text


def test_ciphertext_from_another_key_raises_rather_than_being_passed_through(key):
    """**Not softened into returning the ciphertext.** Doing so would hand
    `VideoCapture` a base64 string and report the result as a camera being
    unreachable — a key problem diagnosed for days as a network problem."""
    foreign = Fernet(Fernet.generate_key()).encrypt(PLAINTEXT.encode()).decode()
    with pytest.raises(InvalidToken):
        crypto.decrypt_url(foreign)


def test_is_encrypted_distinguishes_the_three_states(key):
    assert crypto.is_encrypted(crypto.encrypt_url(PLAINTEXT)) is True
    assert crypto.is_encrypted(f"enc::{PLAINTEXT}") is False
    assert crypto.is_encrypted(PLAINTEXT) is False


def test_ciphertext_fits_the_column(key):
    """Migration 005 widened this to 2048 because Fernet output runs ~1.4x the
    plaintext plus an envelope, and the old 1024 limit could not hold the
    ciphertext of a URL that fitted it as plaintext."""
    longest = "rtsp://" + "u" * 200 + ":" + "p" * 200 + "@10.0.0.1/" + "a" * 500
    assert len(longest) <= 1024
    assert len(crypto.encrypt_url(longest)) <= 2048


# -- the log filter ----------------------------------------------------------


def test_the_credential_goes_and_the_address_stays():
    """Redacting the whole URL would make every connection failure say only
    'a camera failed', which is unusable for the one job these logs have."""
    assert scrub(PLAINTEXT) == "rtsp://***@192.168.1.40/Streaming/Channels/101"


def test_a_url_without_a_credential_is_untouched():
    clean = "rtsp://10.0.0.4/cam-01"
    assert scrub(clean) == clean


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://nigraan:secret@postgres:5432/nigraan",
        "redis://default:hunter2@redis:6379/0",
        "http://user:pw@minio:9000/bucket",
    ],
)
def test_other_schemes_are_scrubbed_too(url):
    """**Not just RTSP.** The same mistake is available in a Postgres DSN, a
    Redis URL and a MinIO endpoint; a filter catching only the case the
    requirement names leaves three others open."""
    assert "secret" not in scrub(url)
    assert "hunter2" not in scrub(url)
    assert "pw@" not in scrub(url)
    assert "***@" in scrub(url)


def test_lazy_logging_arguments_are_scrubbed():
    """`log.info("opening %s", url)` leaves the URL in `record.args` and only a
    placeholder in `record.msg`, so scrubbing the message alone catches
    nothing — and that is the form the codebase actually uses."""
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "opening %s", (PLAINTEXT,), None)
    CredentialFilter().filter(record)
    assert "hunter2" not in record.getMessage()
    assert "192.168.1.40" in record.getMessage()


def test_interpolated_messages_are_scrubbed():
    """And `log.info(f"opening {url}")` is the form people write by hand."""
    record = logging.LogRecord("x", logging.INFO, __file__, 1, f"opening {PLAINTEXT}", (), None)
    CredentialFilter().filter(record)
    assert "hunter2" not in record.getMessage()


def test_non_string_arguments_keep_their_type():
    """`str()` on every argument would turn an int into a string and change how
    `%d` renders it."""
    record = logging.LogRecord(
        "x", logging.INFO, __file__, 1, "camera %d at %s", (7, PLAINTEXT), None
    )
    CredentialFilter().filter(record)
    assert record.getMessage().startswith("camera 7 at rtsp://***@")


def test_the_filter_never_drops_a_record():
    """A line that would have leaked a password is still the line telling you a
    camera is down."""
    record = logging.LogRecord("x", logging.INFO, __file__, 1, PLAINTEXT, (), None)
    assert CredentialFilter().filter(record) is True


def test_installing_on_the_root_handler_covers_child_loggers():
    """**Handler, not logger.** A filter on a logger is not consulted for
    records propagating up from children, so a filter on `app` would miss
    `app.pipeline.stream_reader` — and every library logger besides."""
    buffer = io.StringIO()
    handler = logging.StreamHandler(buffer)
    root = logging.getLogger()
    root.addHandler(handler)
    previous = root.level
    root.setLevel(logging.INFO)
    try:
        install(handler)
        logging.getLogger("app.pipeline.deeply.nested").info("opening %s", PLAINTEXT)
        logging.getLogger("some.third.party").info("connecting to %s", PLAINTEXT)
    finally:
        root.removeHandler(handler)
        root.setLevel(previous)

    output = buffer.getvalue()
    assert "hunter2" not in output
    assert output.count("***@") == 2


def test_install_is_idempotent():
    handler = logging.StreamHandler(io.StringIO())
    install(handler)
    install(handler)
    assert sum(isinstance(f, CredentialFilter) for f in handler.filters) == 1


def test_the_pattern_does_not_match_a_bare_colon_in_a_path():
    """A false positive here silently corrupts log lines that were fine."""
    assert not CREDENTIAL_RE.search("rtsp://10.0.0.4:8554/cam-01")
    assert not CREDENTIAL_RE.search("see http://example.com/a:b")
