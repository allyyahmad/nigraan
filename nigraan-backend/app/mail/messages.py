"""The emails the system sends, each as plain text and a simple HTML version.

**Plain words, one action per email.** An invitation and a reset each carry one
button and the same link written out, for a mail client that shows no HTML.
An alert names what happened, where and when, and links to the incident; it
carries no picture, since evidence is shown only to someone signed in, after
blurring and with the viewing audited (FR-M05).

Times are Pakistan time, which has no daylight saving, so a fixed offset is
exact and needs no time zone database in the image.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

from app.core.config import link_base, settings
from app.mail.sender import Email

PKT = timezone(timedelta(hours=5), "PKT")

_ROLE_NAMES = {
    "OPERATOR": "operator",
    "SECURITY_COMMAND": "security command",
    "FIELD_GUARD": "field guard",
    "ADMIN": "administrator",
    "SOCIETY_MANAGER": "society manager",
}


def _when(moment: datetime) -> str:
    return moment.astimezone(PKT).strftime("%d %b %Y, %H:%M PKT")


def _label(value: str) -> str:
    return value.replace("_", " ").capitalize()


def _site() -> str:
    # The product's name, not `SITE_NAME`: that names the server ("Nigraan edge
    # server"), which is not what an invitation should say you are joining.
    return "Nigraan"


def _html(heading: str, paragraphs: list[str], *, button: tuple[str, str] | None = None) -> str:
    """One card: a heading, a few paragraphs (already escaped) and an optional button."""
    body = "".join(
        f'<p style="margin:0 0 14px;font-size:15px;line-height:1.55;color:#33373d">{p}</p>'
        for p in paragraphs
    )
    action = ""
    if button:
        text, href = button
        action = (
            f'<p style="margin:22px 0 18px"><a href="{escape(href)}" '
            'style="display:inline-block;background:#1f2328;color:#ffffff;text-decoration:none;'
            'font-weight:600;font-size:15px;padding:11px 20px;border-radius:6px">'
            f"{escape(text)}</a></p>"
            '<p style="margin:0 0 14px;font-size:13px;line-height:1.5;color:#6b7078">'
            "If the button does not work, open this address:<br>"
            f'<a href="{escape(href)}" style="color:#33373d;word-break:break-all">{escape(href)}</a>'
            "</p>"
        )
    return (
        '<!doctype html><html><body style="margin:0;padding:24px;background:#f3f4f6;'
        'font-family:Segoe UI,Roboto,Helvetica,Arial,sans-serif">'
        '<div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e2e4e8;'
        'border-radius:10px;padding:28px">'
        f'<p style="margin:0 0 18px;font-size:13px;font-weight:600;letter-spacing:.04em;'
        f'color:#6b7078;text-transform:uppercase">{escape(_site())}</p>'
        f'<h1 style="margin:0 0 16px;font-size:20px;line-height:1.3;color:#1f2328">'
        f"{escape(heading)}</h1>"
        f"{body}{action}"
        '<p style="margin:22px 0 0;padding-top:16px;border-top:1px solid #e2e4e8;font-size:12px;'
        'line-height:1.5;color:#8a8f97">Sent automatically by Nigraan. Replies are not read.</p>'
        "</div></body></html>"
    )


def _text(heading: str, paragraphs: list[str], *, link: str | None = None) -> str:
    lines = [heading, "", *[p + "\n" for p in paragraphs]]
    if link:
        lines += [link, ""]
    lines += ["--", "Sent automatically by Nigraan. Replies are not read."]
    return "\n".join(lines)


def set_password_link(token: str) -> str:
    """The page that takes an invitation or reset link. The token goes after
    `#`, so it never reaches a server log, a proxy or a `Referer` header."""
    return f"{link_base(settings)}/set-password#{token}"


def invitation(*, to: str, name: str, role: str, inviter: str, token: str) -> Email:
    link = set_password_link(token)
    hours = settings.INVITATION_HOURS
    role_name = _ROLE_NAMES.get(role, role.lower())
    heading = f"You have been invited to {_site()}"
    lines = [
        f"Hello {name},",
        f"{inviter} has made you an account as {role_name}. Choose your password to start.",
        f"The link works once, for {hours} hours. After that, ask your administrator for a new one.",
    ]
    if role == "FIELD_GUARD":
        lines.append("Once your password is set, sign in on the Nigraan guard app.")
    html_lines = [escape(line) for line in lines]
    return Email(
        to=to,
        subject=f"Your {_site()} account",
        text=_text(heading, lines, link=link),
        html=_html(heading, html_lines, button=("Choose your password", link)),
    )


def password_reset(*, to: str, name: str, token: str) -> Email:
    link = set_password_link(token)
    minutes = settings.PASSWORD_RESET_MINUTES
    heading = "Choose a new password"
    lines = [
        f"Hello {name},",
        "Someone asked to reset the password of your account. If it was you, choose a new one.",
        f"The link works once, for {minutes} minutes.",
        "If it was not you, ignore this email: your password stays as it is.",
    ]
    return Email(
        to=to,
        subject=f"Reset your {_site()} password",
        text=_text(heading, lines, link=link),
        html=_html(
            heading, [escape(line) for line in lines], button=("Choose a new password", link)
        ),
    )


def password_changed(*, to: str, name: str, when: datetime) -> Email:
    heading = "Your password was changed"
    lines = [
        f"Hello {name},",
        f"The password of your account was changed at {_when(when)}, and every session was signed out.",
        "If you did not do this, tell your administrator now.",
    ]
    return Email(
        to=to,
        subject=f"Your {_site()} password was changed",
        text=_text(heading, lines),
        html=_html(heading, [escape(line) for line in lines]),
    )


def incident_alert(payload: dict[str, Any]) -> Email:
    """An alert email, from the notification's frozen payload (`service.payload_for`)."""
    to = str(payload.get("to", ""))
    crime = _label(str(payload.get("crime_class", "incident")))
    priority = str(payload.get("priority", ""))
    camera = payload.get("camera_name") or "an unnamed camera"
    detected = payload.get("detection_time")
    try:
        when = _when(datetime.fromisoformat(str(detected)))
    except ValueError:
        when = str(detected or "")
    link = f"{link_base(settings)}/incidents/{payload.get('incident_id', '')}"
    heading = f"{priority.capitalize()} incident verified: {crime}"
    lines = [
        f"An operator verified a {crime.lower()} incident on {camera} at {when}.",
        f"Priority: {priority.capitalize()}.",
        "Open the incident to see the evidence and what is being done.",
    ]
    return Email(
        to=to,
        subject=f"[{priority}] {crime} on {camera}",
        text=_text(heading, lines, link=link),
        html=_html(heading, [escape(line) for line in lines], button=("Open the incident", link)),
    )


def briefing(*, to: str, text: str, window_end: datetime) -> Email:
    heading = f"Shift briefing, {window_end.astimezone(PKT).strftime('%d %b %Y')}"
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    link = f"{link_base(settings)}/assistant"
    return Email(
        to=to,
        subject=f"{_site()} shift briefing, {window_end.astimezone(PKT).strftime('%d %b')}",
        text=_text(heading, paragraphs, link=link),
        html=_html(
            heading,
            [escape(p).replace("\n", "<br>") for p in paragraphs],
            button=("Open the assistant", link),
        ),
    )


def setup_check(*, to: str, name: str) -> Email:
    heading = "Email works"
    lines = [
        f"Hello {name},",
        "This is the test you sent from System. Invitations, password resets and alert emails "
        "will reach people the same way.",
    ]
    return Email(
        to=to,
        subject=f"{_site()} test email",
        text=_text(heading, lines),
        html=_html(heading, [escape(line) for line in lines]),
    )
