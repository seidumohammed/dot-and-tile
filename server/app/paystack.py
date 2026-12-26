"""Talking to Paystack.

Only test keys are accepted, so this shop cannot move real money by
accident. Every function raises OSError when Paystack does not answer.
"""

import hashlib
import hmac
import json
import urllib.error
import urllib.parse
import urllib.request

from app.settings import get_settings

CURRENCY = "GHS"


def is_open() -> bool:
    return get_settings().paystack_secret_key.startswith("sk_test_")


def ask(path: str, body: dict[str, object] | None = None) -> dict:
    """Send one request. A body makes it a POST."""
    settings = get_settings()
    request = urllib.request.Request(  # noqa: S310
        settings.paystack_url + path,
        json.dumps(body).encode() if body else None,
        {
            "Authorization": f"Bearer {settings.paystack_secret_key}",
            "Content-Type": "application/json",
            # Some services turn away Python's usual name for itself.
            "User-Agent": "dot-and-tile",
        },
    )
    with urllib.request.urlopen(request, timeout=8) as answer:  # noqa: S310
        try:
            return json.load(answer)["data"]
        except (ValueError, KeyError, TypeError) as error:
            raise OSError("Paystack sent something unexpected") from error


def start(email: str, amount: int, reference: str, back_to: str) -> str:
    """Open a payment and return the page where it is paid."""
    data = ask(
        "/transaction/initialize",
        {
            "email": email,
            "amount": amount,
            "currency": CURRENCY,
            "reference": reference,
            "callback_url": back_to,
        },
    )
    return data["authorization_url"]


def look_up(reference: str) -> dict | None:
    """Return what Paystack knows about a payment, if anything."""
    try:
        return ask(f"/transaction/verify/{urllib.parse.quote(reference)}")
    except urllib.error.HTTPError as error:
        if error.code in {400, 404}:
            return None
        raise


def refund(payment: str, amount: int, reference: str) -> None:
    """Give back a payment, or a part of it.

    The refund has a fixed reference of its own. If an earlier try got
    through and we never heard, Paystack answers 409 and pays once.
    """
    try:
        ask(
            "/refund",
            {
                "transaction": payment,
                "amount": amount,
                "currency": CURRENCY,
                "reference": reference,
            },
        )
    except urllib.error.HTTPError as error:
        if error.code == 409:
            return
        found = look_up(payment)
        if not found or found.get("status") != "reversed":
            raise


def is_signed(body: bytes, signature: str) -> bool:
    """Check that a message came from someone who has our secret key."""
    key = get_settings().paystack_secret_key
    if not key:
        return False
    wanted = hmac.new(key.encode(), body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(wanted.encode(), signature.encode())
