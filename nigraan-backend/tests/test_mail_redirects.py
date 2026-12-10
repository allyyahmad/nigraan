"""Where an email really goes: a login address redirected to a real inbox, a placeholder refused."""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.mail import sender


@pytest.fixture
def real_relay(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(
        settings,
        "MAIL_REDIRECTS",
        " command@nigraan.example = boss@inbox.pk , manager@nigraan.example=manager@inbox.pk",
    )


def test_a_redirected_login_address_goes_to_its_real_inbox(real_relay):
    assert sender.deliver_to("command@nigraan.example") == "boss@inbox.pk"
    assert sender.deliver_to("Manager@Nigraan.Example") == "manager@inbox.pk"


def test_a_real_address_goes_where_it_says(real_relay):
    assert sender.deliver_to("someone@inbox.pk") == "someone@inbox.pk"


@pytest.mark.parametrize(
    "address", ["guard@nigraan.example", "a@example.com", "b@site.test", "c@x.invalid"]
)
def test_a_placeholder_is_refused_on_a_real_relay_rather_than_bounced(real_relay, address):
    with pytest.raises(sender.MailError, match="placeholder"):
        sender.deliver_to(address)


def test_mailpit_still_catches_placeholders_for_the_tests(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "mailpit")
    monkeypatch.setattr(settings, "MAIL_REDIRECTS", "")
    assert sender.deliver_to("guard@nigraan.example") == "guard@nigraan.example"
