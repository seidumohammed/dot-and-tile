"""What an account keeps: addresses and a wish list.

Every function takes the account and looks only at its own rows. Another
person's address is simply not found.
"""

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import catalogue, models, schemas
from app.problems import ShopperError

MOST_ADDRESSES = 10


def lock(session: Session, account: models.Account) -> None:
    """Let one change to an account's addresses happen at a time."""
    session.execute(
        select(models.Account.id)
        .where(models.Account.id == account.id)
        .with_for_update()
    )


def addresses(
    session: Session, account: models.Account
) -> list[schemas.AddressOut]:
    rows = session.scalars(
        select(models.Address)
        .where(models.Address.account_id == account.id)
        .order_by(models.Address.is_usual.desc(), models.Address.id)
    )
    return [
        schemas.AddressOut.model_validate(row, from_attributes=True)
        for row in rows
    ]


def own_address(
    session: Session, account: models.Account, address_id: int
) -> models.Address:
    row = session.scalar(
        select(models.Address).where(
            models.Address.id == address_id,
            models.Address.account_id == account.id,
        )
    )
    if row is None:
        raise ShopperError("form", "There is no such address.", 404)
    return row


def add_address(
    session: Session, account: models.Account, address: schemas.AddressIn
) -> None:
    lock(session, account)
    count = session.scalar(
        select(func.count()).where(models.Address.account_id == account.id)
    )
    if count >= MOST_ADDRESSES:
        raise ShopperError("form", f"You can keep {MOST_ADDRESSES} addresses.")
    session.add(
        models.Address(
            account_id=account.id,
            is_usual=count == 0,
            **address.model_dump(),
        )
    )
    session.commit()


def change_address(
    session: Session,
    account: models.Account,
    address_id: int,
    address: schemas.AddressIn,
) -> None:
    row = own_address(session, account, address_id)
    for name, value in address.model_dump().items():
        setattr(row, name, value)
    session.commit()


def make_usual(
    session: Session, account: models.Account, address_id: int
) -> None:
    lock(session, account)
    row = own_address(session, account, address_id)
    session.execute(
        update(models.Address)
        .where(models.Address.account_id == account.id)
        .values(is_usual=False)
    )
    row.is_usual = True
    session.commit()


def remove_address(
    session: Session, account: models.Account, address_id: int
) -> None:
    lock(session, account)
    row = own_address(session, account, address_id)
    was_usual = row.is_usual
    session.delete(row)
    session.flush()
    if was_usual:
        oldest = session.scalar(
            select(models.Address)
            .where(models.Address.account_id == account.id)
            .order_by(models.Address.id)
            .limit(1)
        )
        if oldest:
            oldest.is_usual = True
    session.commit()


def wished(session: Session, account: models.Account) -> list[str]:
    rows = session.scalars(
        select(models.Product.slug)
        .join(models.Wish, models.Wish.product_id == models.Product.id)
        .where(models.Wish.account_id == account.id)
        .order_by(models.Product.slug)
    )
    return list(rows)


def wish_list(
    session: Session, account: models.Account
) -> list[schemas.ProductCard]:
    """Return saved products, newest first. Hidden ones are left out."""
    return catalogue.cards(
        session.scalars(
            catalogue.listed_products()
            .join(models.Wish, models.Wish.product_id == models.Product.id)
            .where(models.Wish.account_id == account.id)
            .order_by(None)
            .order_by(models.Wish.added_at.desc(), models.Product.id)
        )
    )


def add_wish(session: Session, account: models.Account, slug: str) -> None:
    """Save a product. Saving it twice is not an error."""
    product_id = session.scalar(
        select(models.Product.id).where(
            models.Product.slug == slug, models.Product.is_listed
        )
    )
    if product_id is None:
        raise ShopperError("form", "We do not sell that any more.", 404)
    session.execute(
        insert(models.Wish)
        .values(account_id=account.id, product_id=product_id)
        .on_conflict_do_nothing()
    )
    session.commit()


def remove_wish(session: Session, account: models.Account, slug: str) -> None:
    session.execute(
        delete(models.Wish).where(
            models.Wish.account_id == account.id,
            models.Wish.product_id.in_(
                select(models.Product.id).where(models.Product.slug == slug)
            ),
        )
    )
    session.commit()
