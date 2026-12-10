"""Sending one email over SMTP.

**Plain SMTP, from the standard library**, rather than a provider's SDK: the
same code talks to Mailpit while developing and to Brevo, or any relay, in a
deployment, and changing provider is four settings. It runs in a worker thread
because `smtplib` blocks, and a slow relay must not hold up the event loop that
serves every console's live alerts.

**A failure is raised, never swallowed.** The caller decides what it means: an
invitation reports it to the administrator who sent it, a notification is
retried by the outbox, and a password reset logs it (the person asking is not
told whether an account exists, so not whether its email went either).
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from dataclasses import dataclass, replace
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from app.core.config import settings

log = logging.getLogger(__name__)

#: Seconds to wait for the relay. A relay that does not answer in this long is
#: down, and a person waiting on an invitation dialog should hear so.
TIMEOUT_SECONDS = 15


class MailError(Exception):
    """The relay refused the message or could not be reached."""


#: Domains that never have a mailbox (RFC 2606, RFC 6761).
_PLACEHOLDER_SUFFIXES = (".example", ".test", ".invalid", ".localhost")
_PLACEHOLDER_DOMAINS = {"example.com", "example.net", "example.org"}


def _redirects() -> dict[str, str]:
    pairs = (item.split("=", 1) for item in settings.MAIL_REDIRECTS.split(",") if "=" in item)
    return {a.strip().lower(): b.strip() for a, b in pairs if a.strip() and b.strip()}


def _placeholder(address: str) -> bool:
    domain = address.rpartition("@")[2].strip().lower()
    return domain in _PLACEHOLDER_DOMAINS or domain.endswith(_PLACEHOLDER_SUFFIXES)


def _local_catcher() -> bool:
    """Mailpit catches every address, placeholders included: that is what the tests read."""
    return settings.SMTP_HOST.strip().lower() in {"mailpit", "localhost", "127.0.0.1"}


def deliver_to(address: str) -> str:
    """Where this address's email really goes: a redirect, or the address itself.

    **A placeholder address is refused, not sent,** when the relay is a real one:
    a real relay bounces it back to the team's inbox, and a sender that keeps
    mailing dead domains is the kind Gmail restricts.
    """
    target = _redirects().get(address.strip().lower(), address.strip())
    if _placeholder(target) and not _local_catcher():
        raise MailError(f"{address} is a placeholder address with no mailbox, so nothing was sent.")
    return target


@dataclass(frozen=True, slots=True)
class Email:
    to: str
    subject: str
    text: str
    html: str | None = None


def configured() -> bool:
    """Email is on once there is a relay to send through and a sender to send as."""
    return bool(settings.SMTP_HOST.strip() and settings.MAIL_FROM.strip())


def describe() -> dict[str, object]:
    """What an administrator needs to see to check the setup. Never the password."""
    return {
        "configured": configured(),
        "host": settings.SMTP_HOST or None,
        "port": settings.SMTP_PORT,
        "security": settings.SMTP_SECURITY,
        "sender": formataddr((settings.MAIL_FROM_NAME, settings.MAIL_FROM))
        if settings.MAIL_FROM
        else None,
    }


def build(email: Email) -> EmailMessage:
    message = EmailMessage()
    message["From"] = formataddr((settings.MAIL_FROM_NAME, settings.MAIL_FROM))
    message["To"] = email.to
    message["Subject"] = email.subject
    message["Date"] = formatdate(localtime=False)
    domain = settings.MAIL_FROM.rpartition("@")[2] or None
    message["Message-ID"] = make_msgid(domain=domain)
    # Not a reply address anyone reads; a person who replies is told so in
    # the message itself.
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(email.text)
    if email.html:
        message.add_alternative(email.html, subtype="html")
    return message


def send_now(email: Email) -> None:
    """Send, blocking. Raises `MailError` with a short reason."""
    if not configured():
        raise MailError("Email is not set up on this server.")
    email = replace(email, to=deliver_to(email.to))
    message = build(email)
    security = settings.SMTP_SECURITY.strip().lower()
    try:
        if security == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.SMTP_HOST,
                settings.SMTP_PORT,
                timeout=TIMEOUT_SECONDS,
                context=ssl.create_default_context(),
            )
        else:
            client = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=TIMEOUT_SECONDS)
        with client:
            if security == "starttls":
                client.starttls(context=ssl.create_default_context())
            if settings.SMTP_USERNAME:
                client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            client.send_message(message)
    except smtplib.SMTPAuthenticationError as err:
        raise MailError("The mail server refused the username or password.") from err
    except smtplib.SMTPRecipientsRefused as err:
        raise MailError(f"The mail server refused the address {email.to}.") from err
    except smtplib.SMTPSenderRefused as err:
        raise MailError(
            f"The mail server will not send as {settings.MAIL_FROM}; verify the sender with it."
        ) from err
    except (smtplib.SMTPException, OSError) as err:
        raise MailError(
            f"Could not reach the mail server at {settings.SMTP_HOST}:{settings.SMTP_PORT} ({err})."[
                :300
            ]
        ) from err
    log.info("email sent to %s: %s", email.to, email.subject)


async def send(email: Email) -> None:
    await asyncio.to_thread(send_now, email)
