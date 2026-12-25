"""Who works in the shop, what they may do, and what they did.

The role is read from the database on every visit, so a change or a
removal counts from the next click.
"""

from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload

from app import accounts, models, staff_schemas
from app.models import Role
from app.problems import ShopperError
from app.settings import get_settings

Checker = Callable[..., models.Account]

# A shopper stays signed in for 30 days. The staff area shows people's
# addresses, so it asks for the password again after a working day.
PROOF_LASTS = timedelta(hours=12)
PAGE = 50

ROLE_NAMES = {
    Role.OWNER: "owner",
    Role.PACKER: "packer",
    Role.EDITOR: "product editor",
}


def role_of(session: Session, account: models.Account) -> Role | None:
    if account.staff:
        return account.staff.role
    if not account.confirmed_at:
        return None
    if account.email != get_settings().owner_email:
        return None
    return make_first_owner(session, account)


def make_first_owner(session: Session, account: models.Account) -> Role | None:
    """Give a new shop its first owner, named in the settings.

    A confirmed email proves that the account belongs to that person.
    Once there is an owner, only an owner can choose others.
    """
    if session.scalar(
        select(models.Staff.account_id).where(models.Staff.role == Role.OWNER)
    ):
        return None
    made = session.scalar(
        insert(models.Staff)
        .values(account_id=account.id, role=Role.OWNER)
        .on_conflict_do_nothing()
        .returning(models.Staff.account_id)
    )
    if made:
        log(
            session,
            account,
            "Team",
            "/staff/team",
            "Became the first owner, named in the settings",
        )
    session.commit()
    return Role.OWNER


def check(
    session: Session, account: models.Account, key: str, allowed: set[Role]
) -> models.Account:
    """Let someone into part of the staff area, or say why not."""
    role = role_of(session, account)
    if role is None:
        # The same answer as for a page that does not exist.
        raise ShopperError("form", "There is no such page.", 404)
    if role not in allowed:
        raise ShopperError("form", "Your role does not include this.", 403)
    if not has_proof(session, key):
        raise ShopperError("proof", "Enter your password again.", 403)
    return account


def on_the_team(session: Session, account: models.Account) -> models.Account:
    """Let in anyone who works here, before they typed the password."""
    if role_of(session, account) is None:
        raise ShopperError("form", "There is no such page.", 404)
    return account


def has_proof(session: Session, key: str) -> bool:
    return bool(
        session.scalar(
            select(models.SignIn.id).where(
                models.SignIn.key_hash == accounts.hash_key(key),
                models.SignIn.proved_at > func.now() - PROOF_LASTS,
            )
        )
    )


def prove(
    session: Session, account: models.Account, key: str, password: str
) -> None:
    accounts.check_own_password(session, account, password, "password")
    session.execute(
        update(models.SignIn)
        .where(models.SignIn.key_hash == accounts.hash_key(key))
        .values(proved_at=func.now())
    )
    session.commit()


def log(
    session: Session,
    account: models.Account,
    subject: str,
    path: str,
    detail: str,
) -> None:
    """Note a change. The caller saves both together."""
    session.add(
        models.Activity(
            account_id=account.id, subject=subject, path=path, detail=detail
        )
    )


def activity(session: Session, page: int) -> staff_schemas.ActivityPage:
    rows = session.scalars(
        select(models.Activity)
        .options(joinedload(models.Activity.account))
        .order_by(models.Activity.id.desc())
        .offset((page - 1) * PAGE)
        .limit(PAGE + 1)
    ).all()
    return staff_schemas.ActivityPage(
        lines=[
            staff_schemas.ActivityOut(
                who=row.account.email if row.account else None,
                subject=row.subject,
                path=row.path,
                detail=row.detail,
                at=row.at,
            )
            for row in rows[:PAGE]
        ],
        more=len(rows) > PAGE,
    )


def members(
    session: Session, me: models.Account
) -> list[staff_schemas.MemberOut]:
    rows = session.scalars(
        select(models.Staff)
        .options(joinedload(models.Staff.account))
        .order_by(models.Staff.added_at, models.Staff.account_id)
    )
    return [
        staff_schemas.MemberOut(
            id=row.account_id,
            email=row.account.email,
            role=row.role,
            added_at=row.added_at,
            is_me=row.account_id == me.id,
        )
        for row in rows
    ]


def lock_owners(session: Session, me: models.Account) -> set[int]:
    """Lock every owner's row, and check that I am still one of them.

    Two owners may remove each other at the same moment. The second one
    waits here, and then sees what the first one did.
    """
    owners = set(
        session.scalars(
            select(models.Staff.account_id)
            .where(models.Staff.role == Role.OWNER)
            .order_by(models.Staff.account_id)
            .with_for_update()
        )
    )
    if me.id not in owners:
        raise ShopperError("form", "You are no longer an owner.", 403)
    return owners


def add(session: Session, me: models.Account, email: str, role: Role) -> None:
    lock_owners(session, me)
    account = session.scalar(
        select(models.Account).where(models.Account.email == email)
    )
    if account is None or not account.confirmed_at:
        raise ShopperError(
            "email",
            "There is no account with this email, or it is not confirmed. "
            "Ask them to create one and open the link we send.",
        )
    made = session.scalar(
        insert(models.Staff)
        .values(account_id=account.id, role=role)
        .on_conflict_do_nothing()
        .returning(models.Staff.account_id)
    )
    if not made:
        raise ShopperError("email", "They are on the team already.")
    note(session, me, f"Added {email} as {ROLE_NAMES[role]}")
    session.commit()


def change(
    session: Session, me: models.Account, account_id: int, role: Role | None
) -> None:
    """Give someone another role, or take them off the team."""
    owners = lock_owners(session, me)
    row = session.get(
        models.Staff,
        account_id,
        options=[joinedload(models.Staff.account)],
        populate_existing=True,
    )
    if row is None:
        raise ShopperError("form", "They are no longer on the team.", 404)
    if role != Role.OWNER and owners == {account_id}:
        raise ShopperError(
            "form", "The shop needs an owner. Make someone else one first."
        )
    email = row.account.email
    if role is None:
        session.delete(row)
        note(session, me, f"Took {email} off the team")
    elif role != row.role:
        note(
            session,
            me,
            f"Changed {email} from {ROLE_NAMES[row.role]} "
            f"to {ROLE_NAMES[role]}",
        )
        row.role = role
    session.commit()


def note(session: Session, me: models.Account, detail: str) -> None:
    log(session, me, "Team", "/staff/team", detail)
