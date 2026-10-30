"""Password rules — FR-M01-18, B21.

Nothing running is needed: the rules are a function and a list shipped with the
server, so the check works with the internet link down.
"""

from app.auth.password_policy import MAX_BYTES, MIN_CHARACTERS, _common, password_problem


def test_twelve_characters_at_least():
    assert "12 characters" in password_problem("eleven-char")
    assert password_problem("kite-river-07") is None


def test_no_more_than_bcrypt_reads():
    # Thirty-seven Urdu letters: long enough by count, too long in bytes, and
    # bcrypt would silently ignore the tail.
    long_in_bytes = "ب" * 37
    assert len(long_in_bytes) >= MIN_CHARACTERS
    assert len(long_in_bytes.encode("utf-8")) > MAX_BYTES
    assert "72 bytes" in password_problem(long_in_bytes)


def test_common_passwords_are_refused_whatever_their_case():
    assert "commonly used" in password_problem("Password1234")
    assert "commonly used" in password_problem("PAKISTANZINDABAD")


def test_the_published_development_password_cannot_be_given_to_a_real_account():
    assert "commonly used" in password_problem("nigraan-dev-1234")


def test_every_listed_password_is_one_length_alone_would_let_through():
    """A shorter entry is dead weight: the length rule refuses it first."""
    listed = _common()
    assert len(listed) > 50
    assert all(len(p) >= MIN_CHARACTERS for p in listed), sorted(p for p in listed if len(p) < 12)
