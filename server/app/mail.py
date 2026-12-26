"""Sending email.

Render's free plan blocks the usual ports for email, so this uses the
web address of an email service, Brevo, over https.
"""

import json
import logging
import urllib.request

from app.settings import get_settings

BREVO = "https://api.brevo.com/v3/smtp/email"

log = logging.getLogger("uvicorn.error")


def can_send() -> bool:
    settings = get_settings()
    return settings.mail_to_log or bool(
        settings.brevo_api_key and settings.mail_from
    )


def deliver(key: str, sender: str, to: str, subject: str, text: str) -> None:
    """Hand one email to Brevo, or raise OSError."""
    message = {
        "sender": {"name": "Dot & Tile", "email": sender},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }
    request = urllib.request.Request(  # noqa: S310
        BREVO,
        json.dumps(message).encode(),
        {
            "api-key": key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            # Some services turn away Python's usual name for itself.
            "User-Agent": "dot-and-tile",
        },
    )
    with urllib.request.urlopen(request, timeout=10):  # noqa: S310
        pass


def post(to: str, subject: str, text: str) -> None:
    """Send one email, or raise OSError."""
    settings = get_settings()
    if settings.mail_to_log:
        log.info("Email to %s: %s\n%s", to, subject, text)
        return
    deliver(settings.brevo_api_key, settings.mail_from, to, subject, text)


def send(to: str, subject: str, text: str) -> None:
    """Send one email. This runs after the shopper has their answer."""
    try:
        post(to, subject, text)
    except OSError as error:
        # Says what went wrong, but not whose email it was.
        log.error("An email was not sent: %s", error)


def send_confirm(to: str, key: str) -> None:
    link = f"{get_settings().site_url}/confirm-email?key={key}"
    send(
        to,
        "Confirm your email",
        "Someone made a Dot & Tile account with this email.\n\n"
        "If it was you, open this link within a day and sign in:\n"
        f"{link}\n\n"
        "If it was not you, ignore this email.",
    )


def send_reset(to: str, key: str) -> None:
    link = f"{get_settings().site_url}/reset-password?key={key}"
    send(
        to,
        "Choose a new password",
        "Someone asked for a new password for your Dot & Tile account.\n\n"
        f"To choose one, open this link within an hour:\n{link}\n\n"
        "If it was not you, ignore this email. Your password stays the "
        "same.",
    )
