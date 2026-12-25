"""Send one real email, to check the email service before going live.

It asks for the key and does not save or show it.
"""

import sys
from getpass import getpass
from urllib.error import HTTPError

from app import mail


def main() -> None:
    key = getpass("Brevo API key (nothing shows as you paste): ").strip()
    sender = input("Sender address that Brevo has verified: ").strip()
    to = input("Send the test to: ").strip()
    try:
        mail.deliver(
            key,
            sender,
            to,
            "Dot & Tile test email",
            "If you can read this, the shop can send email.",
        )
    except HTTPError as error:
        reason = error.read().decode(errors="replace")
        sys.exit(f"Brevo refused it ({error.code}): {reason}")
    except OSError as error:
        sys.exit(f"Could not reach Brevo: {error}")
    print("Brevo accepted it. Check the inbox, and the spam folder too.")


if __name__ == "__main__":
    main()
