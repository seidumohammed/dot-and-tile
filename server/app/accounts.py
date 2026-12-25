"""Accounts, passwords and signed-in browsers."""

import hashlib
import secrets
from datetime import timedelta
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app import baskets, mail, models, orders
from app.problems import ShopperError

STAY_SIGNED_IN = timedelta(days=30)
RESET_LINK_LASTS = timedelta(hours=1)
CONFIRM_LINK_LASTS = timedelta(days=1)

QUARTER, HOUR, DAY = (
    timedelta(minutes=15),
    timedelta(hours=1),
    timedelta(days=1),
)
WAIT = {QUARTER: "15 minutes", HOUR: "an hour", DAY: "a day"}

# The smallest setting OWASP recommends for Argon2id. Each hash needs 19
# MB, and the server has 512 MB, so only a few may run at the same time.
hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)
few_at_once = BoundedSemaphore(3)
# Checked when an email is unknown, so both answers take as long.
NOBODY = hasher.hash(secrets.token_urlsafe())


def new_key() -> str:
    """Make a secret that cannot be guessed, for a cookie."""
    return secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    """Hash a cookie's secret before it is stored or looked up.

    A fast hash is enough. The secret is long and random, so nobody can
    find it by trying likely ones, as they can with a password.
    """
    return hashlib.sha256(key.encode()).hexdigest()


def hash_password(password: str) -> str:
    with few_at_once:
        return hasher.hash(password)


def is_password(password_hash: str, password: str) -> bool:
    with few_at_once:
        try:
            return hasher.verify(password_hash, password)
        except VerifyMismatchError:
            return False


def count_attempt(
    session: Session, what: str, most: int, within: timedelta
) -> None:
    """Record a try, and refuse when there have been too many.

    The try is saved before it is judged, so many tries sent at the same
    moment are all counted.
    """
    session.execute(
        delete(models.Attempt).where(models.Attempt.at < func.now() - DAY)
    )
    session.add(models.Attempt(what=what))
    session.commit()
    tries = session.scalar(
        select(func.count()).where(
            models.Attempt.what == what,
            models.Attempt.at > func.now() - within,
        )
    )
    # Give the connection back. Checking a password is slow.
    session.commit()
    if tries > most:
        raise ShopperError(
            "form", f"Too many tries. Wait {WAIT[within]}.", 429
        )


def forget_attempts(session: Session, what: str) -> None:
    session.execute(delete(models.Attempt).where(models.Attempt.what == what))


def start_sign_in(session: Session, account: models.Account) -> str:
    """Remember this browser and return the key for its cookie."""
    session.execute(
        delete(models.SignIn).where(models.SignIn.expires_at < func.now())
    )
    key = new_key()
    session.add(
        models.SignIn(
            account_id=account.id,
            key_hash=hash_key(key),
            expires_at=func.now() + STAY_SIGNED_IN,
        )
    )
    return key


def sign_up(
    session: Session, email: str, password: str, basket_key: str | None
) -> str:
    # Protects the small free database from a flood of new accounts.
    count_attempt(session, "sign-up", 60, QUARTER)
    account = models.Account(
        email=email, password_hash=hash_password(password)
    )
    try:
        with session.begin_nested():
            session.add(account)
    except IntegrityError:
        raise ShopperError(
            "email", "There is already an account with this email."
        ) from None
    session.add(models.Basket(account_id=account.id))
    session.flush()
    baskets.join(session, account, basket_key)
    key = start_sign_in(session, account)
    session.commit()
    return key


def sign_in(
    session: Session, email: str, password: str, basket_key: str | None
) -> str:
    what = f"sign-in:{hash_key(email)}"
    count_attempt(session, what, 10, QUARTER)
    account = session.scalar(
        select(models.Account).where(models.Account.email == email)
    )
    account_hash = account.password_hash if account else NOBODY
    session.commit()
    if not is_password(account_hash, password) or account is None:
        # The same words for both, so nobody learns who has an account.
        raise ShopperError(
            "form", "That email and password do not match.", 401
        )
    forget_attempts(session, what)
    if hasher.check_needs_rehash(account_hash):
        account.password_hash = hash_password(password)
    baskets.join(session, account, basket_key)
    key = start_sign_in(session, account)
    session.commit()
    return key


def account_for(session: Session, key: str | None) -> models.Account | None:
    if not key:
        return None
    found = session.scalar(
        select(models.SignIn)
        .where(
            models.SignIn.key_hash == hash_key(key),
            models.SignIn.expires_at > func.now(),
        )
        .options(
            joinedload(models.SignIn.account).joinedload(models.Account.staff)
        )
    )
    return found.account if found else None


def sign_out(session: Session, key: str | None) -> None:
    if key:
        session.execute(
            delete(models.SignIn).where(
                models.SignIn.key_hash == hash_key(key)
            )
        )
        session.commit()


def check_own_password(
    session: Session, account: models.Account, password: str, field: str
) -> None:
    """Ask again before something that cannot be undone."""
    what = f"password:{account.id}"
    count_attempt(session, what, 10, QUARTER)
    account_hash = account.password_hash
    session.commit()
    if not is_password(account_hash, password):
        raise ShopperError(field, "That is not your current password.", 403)
    forget_attempts(session, what)


def set_password(
    session: Session, account: models.Account, password: str
) -> str:
    """Set the password, and end every sign-in and unused reset link.

    Returns a new key, so the browser that asked is signed in.
    """
    account.password_hash = hash_password(password)
    for table in (models.SignIn, models.PasswordReset):
        session.execute(delete(table).where(table.account_id == account.id))
    return start_sign_in(session, account)


def change_password(
    session: Session, account: models.Account, current: str, new: str
) -> str:
    check_own_password(session, account, current, "current")
    key = set_password(session, account, new)
    session.commit()
    return key


def check_mail() -> None:
    if not mail.can_send():
        raise ShopperError(
            "form", "We cannot send email just now. Try again later.", 503
        )


def start_confirm(session: Session, account: models.Account) -> str | None:
    """Make a key for a confirmation link, unless it is not needed.

    Its daily limit is apart from the one for resets, so a flood of new
    accounts cannot stop people resetting a password. Together they stay
    under the 300 emails a day that Brevo's free plan allows.
    """
    if account.confirmed_at:
        return None
    check_mail()
    count_attempt(session, f"confirm:{account.id}", 3, HOUR)
    count_attempt(session, "confirm", 80, DAY)
    key = new_key()
    account.confirm_key_hash = hash_key(key)
    account.confirm_until = func.now() + CONFIRM_LINK_LASTS
    session.commit()
    return key


def confirm_email(session: Session, account: models.Account, key: str) -> None:
    """Use a confirmation link, for the account that is signed in.

    Someone may sign up with another person's email. If the link alone
    were enough, that person could confirm the stranger's account by
    clicking it.
    """
    if account.confirmed_at:
        return
    # One update, so a link that was replaced just now cannot be used.
    done = session.execute(
        update(models.Account)
        .where(
            models.Account.id == account.id,
            models.Account.confirm_key_hash == hash_key(key),
            models.Account.confirm_until > func.now(),
        )
        .values(
            confirmed_at=func.now(), confirm_key_hash=None, confirm_until=None
        )
    )
    session.commit()
    if not done.rowcount:
        raise ShopperError(
            "form",
            "This link is too old or is for another account. "
            "Ask for a new one on your account page.",
        )


def start_reset(session: Session, email: str) -> str | None:
    """Make a key for a reset link, or nothing if nobody has the email.

    The page says the same either way. The limits stop someone filling
    another person's inbox or using up the day's emails.
    """
    check_mail()
    count_attempt(session, f"reset:{hash_key(email)}", 3, HOUR)
    count_attempt(session, "reset", 200, DAY)
    account = session.scalar(
        select(models.Account).where(models.Account.email == email)
    )
    if account is None:
        return None
    session.execute(
        delete(models.PasswordReset).where(
            models.PasswordReset.expires_at < func.now()
        )
    )
    key = new_key()
    session.add(
        models.PasswordReset(
            account_id=account.id,
            key_hash=hash_key(key),
            expires_at=func.now() + RESET_LINK_LASTS,
        )
    )
    session.commit()
    return key


def reset_password(
    session: Session, key: str, new: str, basket_key: str | None
) -> str:
    """Use a reset link. The lock makes sure that it works only once."""
    reset = session.scalar(
        select(models.PasswordReset)
        .where(
            models.PasswordReset.key_hash == hash_key(key),
            models.PasswordReset.expires_at > func.now(),
        )
        .with_for_update()
    )
    if reset is None:
        raise ShopperError(
            "form", "This link is too old or was used. Ask for a new one."
        )
    account = reset.account
    session_key = set_password(session, account, new)
    # Only the owner could open the email.
    account.confirmed_at = account.confirmed_at or func.now()
    # The owner has proved who they are, so forget earlier guesses.
    forget_attempts(session, f"sign-in:{hash_key(account.email)}")
    baskets.join(session, account, basket_key)
    session.commit()
    return session_key


def delete_account(
    session: Session, account: models.Account, password: str
) -> None:
    """Delete the account and everything that says who it was.

    The database deletes what the account owns. Orders stay without a
    name, because they explain where stock and money went.
    """
    if account.staff:
        raise ShopperError(
            "form", "Ask an owner to take you off the team first."
        )
    check_own_password(session, account, password, "password")
    orders.forget(session, account)
    session.execute(
        delete(models.Account).where(models.Account.id == account.id)
    )
    session.commit()
