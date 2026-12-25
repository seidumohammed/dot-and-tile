"""Baskets, for guests and for accounts.

A basket never holds stock. It only remembers what someone wants, so
every reading looks up today's price and stock.
"""

from datetime import timedelta

from sqlalchemy import Select, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app import accounts, catalogue, models, paystack, schemas
from app.problems import ShopperError

KEEP_GUEST_BASKET = timedelta(days=60)

# The same number at which the shop starts to show how many are left. A
# higher limit would let anyone find our stock by asking for more.
MOST_OF_EACH = catalogue.LOW_STOCK


def owned_by(
    account: models.Account | None, key: str | None
) -> Select[tuple[models.Basket]] | None:
    """Select the visitor's own basket. An account comes first."""
    if account:
        return select(models.Basket).where(
            models.Basket.account_id == account.id
        )
    if key:
        return select(models.Basket).where(
            models.Basket.guest_key_hash == accounts.hash_key(key),
            models.Basket.changed_at > func.now() - KEEP_GUEST_BASKET,
        )
    return None


def find(
    session: Session, account: models.Account | None, key: str | None
) -> models.Basket | None:
    """Find the basket and lock it, so changes happen one at a time."""
    query = owned_by(account, key)
    return None if query is None else session.scalar(query.with_for_update())


def start_guest_basket(session: Session) -> tuple[models.Basket, str]:
    session.execute(
        delete(models.Basket).where(
            models.Basket.guest_key_hash.is_not(None),
            models.Basket.changed_at <= func.now() - KEEP_GUEST_BASKET,
        )
    )
    key = accounts.new_key()
    basket = models.Basket(guest_key_hash=accounts.hash_key(key))
    session.add(basket)
    session.flush()
    return basket, key


def own_holds(
    session: Session, account: models.Account | None
) -> dict[int, int]:
    """Return what the shopper's own unpaid order is holding.

    Those items are free to the shopper, though to nobody else. Without
    this, going back from the payment page would show them as sold out.
    """
    if account is None:
        return {}
    rows = session.execute(
        select(models.OrderLine.variant_id, models.OrderLine.quantity)
        .join(models.Order, models.Order.id == models.OrderLine.order_id)
        .where(
            models.Order.account_id == account.id,
            models.Order.status == models.OrderStatus.AWAITING_PAYMENT,
            models.Order.hold_until > func.now(),
        )
    )
    return {variant_id: quantity for variant_id, quantity in rows}


def free_for(variant: models.Variant, holds: dict[int, int]) -> int:
    return max(variant.on_hand - variant.held + holds.get(variant.id, 0), 0)


def variant_on_sale(
    session: Session, account: models.Account | None, sku: str
) -> tuple[models.Variant, int]:
    """Return a variant and how many of it this shopper could buy."""
    variant = session.scalar(
        select(models.Variant)
        .join(models.Variant.product)
        .where(models.Variant.sku == sku, models.Product.is_listed)
    )
    if variant is None:
        raise ShopperError("sku", "We do not sell that any more.")
    free = free_for(variant, own_holds(session, account))
    if free == 0:
        raise ShopperError("sku", "Sorry, that has just sold out.")
    return variant, free


def limit(free: int, wanted: int) -> tuple[int, str | None]:
    """Return how many someone may have, and why if it is fewer."""
    if wanted > free and free < MOST_OF_EACH:
        return free, f"We only have {free} left."
    if wanted > MOST_OF_EACH:
        return MOST_OF_EACH, f"You can buy up to {MOST_OF_EACH} of each."
    return wanted, None


def add(
    session: Session,
    account: models.Account | None,
    key: str | None,
    sku: str,
    quantity: int,
) -> schemas.BasketChange:
    variant, free = variant_on_sale(session, account, sku)
    basket, new_key = find(session, account, key), None
    if basket is None:
        basket, new_key = start_guest_basket(session)
    line = session.get(models.BasketLine, (basket.id, variant.id))
    already = line.quantity if line else 0
    allowed, message = limit(free, already + quantity)
    if line is None:
        line = models.BasketLine(basket_id=basket.id, variant_id=variant.id)
        session.add(line)
    # Never take away what is already there. The page explains it.
    line.quantity = max(already, allowed)
    line.price_seen = variant.price_pesewas
    basket.changed_at = func.now()
    session.commit()
    return schemas.BasketChange(message=message, new_key=new_key)


def change(
    session: Session,
    account: models.Account | None,
    key: str | None,
    sku: str,
    quantity: int,
) -> schemas.BasketChange:
    variant, free = variant_on_sale(session, account, sku)
    basket = find(session, account, key)
    line = basket and session.get(models.BasketLine, (basket.id, variant.id))
    if not line:
        raise ShopperError("sku", "That is not in your basket.", 404)
    line.quantity, message = limit(free, quantity)
    line.price_seen = variant.price_pesewas
    basket.changed_at = func.now()
    session.commit()
    return schemas.BasketChange(message=message, new_key=None)


def remove(
    session: Session, account: models.Account | None, key: str | None, sku: str
) -> None:
    """Take a line out. Doing it twice is not an error."""
    basket = find(session, account, key)
    if basket is None:
        return
    session.execute(
        delete(models.BasketLine).where(
            models.BasketLine.basket_id == basket.id,
            models.BasketLine.variant_id.in_(
                select(models.Variant.id).where(models.Variant.sku == sku)
            ),
        )
    )
    basket.changed_at = func.now()
    session.commit()


def join(session: Session, account: models.Account, key: str | None) -> None:
    """Move a guest's basket into the account's basket.

    When both have the same item, the larger quantity stays. Adding them
    together would surprise someone who chose the same mug on two
    devices. The caller saves everything in one transaction, so a basket
    is joined completely or not at all.
    """
    guest = find(session, None, key)
    own = find(session, account, None)
    if guest is None or own is None:
        return
    line = models.BasketLine
    moved = insert(line).from_select(
        ["basket_id", "variant_id", "quantity", "price_seen", "added_at"],
        select(
            own.id,
            line.variant_id,
            line.quantity,
            line.price_seen,
            line.added_at,
        ).where(line.basket_id == guest.id),
    )
    session.execute(
        moved.on_conflict_do_update(
            index_elements=["basket_id", "variant_id"],
            set_={
                "quantity": func.greatest(
                    line.quantity, moved.excluded.quantity
                )
            },
        )
    )
    own.changed_at = func.now()
    session.delete(guest)
    session.flush()


def count(
    session: Session, account: models.Account | None, key: str | None
) -> int:
    query = owned_by(account, key)
    if query is None:
        return 0
    return session.scalar(
        select(func.coalesce(func.sum(models.BasketLine.quantity), 0)).where(
            models.BasketLine.basket_id.in_(
                query.with_only_columns(models.Basket.id)
            )
        )
    )


def read(
    session: Session, account: models.Account | None, key: str | None
) -> schemas.BasketOut:
    query = owned_by(account, key)
    variant = selectinload(models.Basket.lines).joinedload(
        models.BasketLine.variant
    )
    product = variant.joinedload(models.Variant.product)
    basket = query is not None and session.scalar(
        query.options(
            variant.joinedload(models.Variant.colour),
            product.joinedload(models.Product.kind),
            product.joinedload(models.Product.pattern),
            product.selectinload(models.Product.pictures),
        )
    )
    holds = own_holds(session, account) if basket else {}
    lines = [
        line_out(line, free_for(line.variant, holds))
        for line in (basket.lines if basket else [])
    ]
    return schemas.BasketOut(
        lines=lines,
        subtotal=sum(
            line.total
            for line in lines
            if line.problem not in {"gone", "sold_out"}
        ),
        ready=bool(lines) and not any(line.problem for line in lines),
        can_check_out=paystack.is_open(),
    )


def picture_of(variant: models.Variant) -> models.Picture:
    pictures = variant.product.pictures
    return next(
        (p for p in pictures if p.colour_id == variant.colour_id), pictures[0]
    )


def line_out(line: models.BasketLine, free: int) -> schemas.BasketLineOut:
    variant, product = line.variant, line.variant.product
    problem = None
    if not product.is_listed:
        problem = "gone"
    elif free == 0:
        problem = "sold_out"
    elif free < line.quantity:
        problem = "fewer"
    state = catalogue.availability(free)
    price = variant.price_pesewas
    return schemas.BasketLineOut(
        sku=variant.sku,
        product=product.slug,
        name=product.name,
        size=variant.size,
        colour=catalogue.colour_out(variant.colour)
        if variant.colour
        else None,
        picture=picture_of(variant).name,
        price=price,
        old_price=line.price_seen if line.price_seen != price else None,
        quantity=line.quantity,
        most=min(MOST_OF_EACH, free),
        total=price * line.quantity,
        problem=problem,
        left=free if state == "low" else None,
    )
