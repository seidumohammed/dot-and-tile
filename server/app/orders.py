"""Orders, and the stock they hold or take.

Rows are always locked in the same order, so two shoppers can never each
wait for the other: the basket, then the order, then the variants by
number.
"""

import secrets
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app import (
    baskets,
    delivery,
    letters,
    models,
    paystack,
    refunds,
    saved,
    schemas,
)
from app.models import OrderStatus, ReturnStatus
from app.problems import ShopperError

HOLD = timedelta(minutes=15)
# Without 0, O, 1, I and L, which look alike when read out.
LETTERS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def new_number() -> str:
    return "DT-" + "".join(secrets.choice(LETTERS) for _ in range(8))


def lock_stock(
    session: Session, variant_ids: Iterable[int], order_id: int | None = None
) -> dict[int, int]:
    """Lock variants and return how many of each are free.

    Items held by the given order count as free for that order. The sum
    has to be a second query. The first one may have waited for another
    shopper, and it would still show how things were before the wait.
    """
    ids = sorted(variant_ids)
    session.execute(
        select(models.Variant.id)
        .where(models.Variant.id.in_(ids))
        .order_by(models.Variant.id)
        .with_for_update()
    )
    held = (
        select(func.coalesce(func.sum(models.OrderLine.quantity), 0))
        .join(models.Order, models.Order.id == models.OrderLine.order_id)
        .where(
            models.OrderLine.variant_id == models.Variant.id,
            models.Order.status == OrderStatus.AWAITING_PAYMENT,
            models.Order.hold_until > func.now(),
            models.Order.id.is_distinct_from(order_id),
        )
        .correlate(models.Variant)
        .scalar_subquery()
    )
    rows = session.execute(
        select(models.Variant.id, models.Variant.on_hand - held).where(
            models.Variant.id.in_(ids)
        )
    )
    return {variant_id: free for variant_id, free in rows}


def quote(
    session: Session,
    account: models.Account,
    address_id: int | None,
    chosen: str | None,
) -> schemas.CheckoutOut:
    """Work out what the checkout page shows."""
    basket = baskets.read(session, account, None)
    addresses = saved.addresses(session, account)
    # The usual address comes first.
    address = next(
        (a for a in addresses if a.id == address_id),
        addresses[0] if addresses else None,
    )
    ways = delivery.ways(address.region) if address else []
    way = next(
        (w for w in ways if w.slug == chosen), ways[0] if ways else None
    )
    return schemas.CheckoutOut(
        open=paystack.is_open(),
        confirmed=account.confirmed_at is not None,
        basket=basket,
        addresses=addresses,
        address_id=address.id if address else None,
        ways=[
            schemas.DeliveryWay(slug=w.slug, name=w.name, price=w.price)
            for w in ways
        ],
        delivery=way.slug if way else None,
        delivery_price=way.price if way else 0,
        total=basket.subtotal + (way.price if way else 0),
    )


def place(
    session: Session, account: models.Account, form: schemas.OrderIn
) -> models.Order:
    """Turn the basket into an order and hold its items.

    Everything happens in one transaction. An order that cannot have all
    of its items holds none of them.
    """
    address = saved.own_address(session, account, form.address_id)
    way = next(
        (w for w in delivery.ways(address.region) if w.slug == form.delivery),
        None,
    )
    if way is None:
        raise ShopperError("delivery", "Choose how we should deliver.")
    basket = baskets.find(session, account, None)
    # Only one order at a time may hold stock for an account.
    session.execute(
        update(models.Order)
        .where(
            models.Order.account_id == account.id,
            models.Order.status == OrderStatus.AWAITING_PAYMENT,
        )
        .values(status=OrderStatus.CANCELLED, cancelled_at=func.now())
    )
    wanted = {
        line.variant_id: line.quantity
        for line in (basket.lines if basket else [])
    }
    if not wanted:
        raise ShopperError("form", "Your basket is empty.")
    free = lock_stock(session, wanted)
    variants = session.scalars(
        select(models.Variant)
        .where(models.Variant.id.in_(wanted))
        .order_by(models.Variant.id)
        .options(
            joinedload(models.Variant.colour),
            joinedload(models.Variant.product).options(
                joinedload(models.Product.kind),
                joinedload(models.Product.pattern),
                selectinload(models.Product.pictures),
            ),
        )
        .execution_options(populate_existing=True)
    ).all()
    for variant in variants:
        if (
            not variant.product.is_listed
            or free[variant.id] < wanted[variant.id]
        ):
            raise ShopperError(
                "basket", f"{variant.product.name} is no longer available."
            )
    items = sum(v.price_pesewas * wanted[v.id] for v in variants)
    if items + way.price != form.total:
        raise ShopperError(
            "form", "The total has changed. Check it, then pay again."
        )
    order = models.Order(
        number=new_number(),
        account_id=account.id,
        status=OrderStatus.AWAITING_PAYMENT,
        hold_until=func.now() + HOLD,
        items_pesewas=items,
        delivery_pesewas=way.price,
        total_pesewas=items + way.price,
        delivery=way.name,
        full_name=address.full_name,
        phone=address.phone,
        street=address.street,
        area=address.area,
        town=address.town,
        region=address.region,
        digital_address=address.digital_address,
        lines=[line_for(v, wanted[v.id]) for v in variants],
        payment=models.Payment(),
    )
    session.add(order)
    session.commit()
    return order


def line_for(variant: models.Variant, quantity: int) -> models.OrderLine:
    product = variant.product
    return models.OrderLine(
        variant_id=variant.id,
        product=product.slug,
        name=product.name,
        size=variant.size,
        colour=variant.colour.name if variant.colour else "",
        picture=baskets.picture_of(variant).name,
        price_pesewas=variant.price_pesewas,
        quantity=quantity,
    )


def sell(session: Session, order: models.Order) -> bool:
    """Take an order's items out of stock, all of them or none.

    This looks at the stock again even when the hold has time left. If
    the hold ended a moment ago, someone else may have the items now.
    """
    free = lock_stock(
        session, [line.variant_id for line in order.lines], order.id
    )
    if any(free[line.variant_id] < line.quantity for line in order.lines):
        return False
    session.add_all(
        models.StockMovement(
            variant_id=line.variant_id,
            change=-line.quantity,
            reason=models.StockReason.SOLD,
            note=f"Order {order.number}",
            order_id=order.id,
        )
        for line in order.lines
    )
    return True


def take_from_basket(
    session: Session, basket: models.Basket | None, order: models.Order
) -> None:
    """Take out what was bought, and leave anything added since."""
    bought = {line.variant_id: line.quantity for line in order.lines}
    for line in list(basket.lines) if basket else []:
        left = line.quantity - bought.get(line.variant_id, 0)
        if left > 0:
            line.quantity = left
        else:
            session.delete(line)


def own(
    session: Session, account: models.Account, number: str
) -> models.Order:
    order = session.scalar(
        select(models.Order).where(
            models.Order.number == number,
            models.Order.account_id == account.id,
        )
    )
    if order is None:
        raise ShopperError("form", "There is no such order.", 404)
    return order


def cancel(session: Session, account: models.Account, number: str) -> None:
    """Cancel an order that nobody has packed yet.

    Its items go back on sale at once. A paid one is refunded in full,
    and so is a payment that arrives after an unpaid one is cancelled.
    """
    order = lock(session, own(session, account, number).id)
    if order.status == OrderStatus.AWAITING_PAYMENT:
        order.status = OrderStatus.CANCELLED
        order.cancelled_at = func.now()
    elif order.status == OrderStatus.PAID:
        amount = call_off(session, order, "You cancelled the order")
        letters.cancelled(session, order, amount, "")
    else:
        session.rollback()
        raise ShopperError("form", "This order can no longer be cancelled.")
    session.commit()


def lock(session: Session, order_id: int) -> models.Order:
    """Lock an order, and read it as it is after any wait."""
    return session.scalars(
        select(models.Order)
        .where(models.Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()


def call_off(session: Session, order: models.Order, reason: str) -> int:
    """Stop a paid order that is still here. Return what we owe.

    The caller has locked the order, and saves everything together.
    """
    lock_stock(session, [line.variant_id for line in order.lines])
    session.add_all(
        models.StockMovement(
            variant_id=line.variant_id,
            change=line.quantity,
            reason=models.StockReason.RETURNED,
            note=f"Order {order.number} was cancelled",
            order_id=order.id,
        )
        for line in order.lines
    )
    order.status = OrderStatus.CANCELLED
    order.cancelled_at = func.now()
    amount = refunds.left(session, order)
    refunds.owe(session, order, amount, reason)
    return amount


def status_now(session: Session, order: models.Order) -> OrderStatus:
    """Return the status, even if nothing has noticed the time."""
    if order.status == OrderStatus.AWAITING_PAYMENT and session.scalar(
        select(models.Order.hold_until <= func.now()).where(
            models.Order.id == order.id
        )
    ):
        return OrderStatus.EXPIRED
    return order.status


def forget(session: Session, account: models.Account) -> None:
    """Remove a person from their orders, before the account goes.

    The sale is kept, because the stock and the money must still add up.
    Who bought it is not. An unpaid order is cancelled, and a payment
    that arrives for it later is refunded. A paid order that is still
    here is cancelled too, because there is nowhere to send it.
    """
    baskets.find(session, account, None)
    mine = models.Order.account_id == account.id
    session.execute(
        update(models.Order)
        .where(mine, models.Order.status == OrderStatus.AWAITING_PAYMENT)
        .values(status=OrderStatus.CANCELLED, cancelled_at=func.now())
    )
    here = session.scalars(
        select(models.Order)
        .where(
            mine,
            models.Order.status.in_([OrderStatus.PAID, OrderStatus.PACKED]),
        )
        .order_by(models.Order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    # All at once, so the variants are locked in order.
    lock_stock(session, {ln.variant_id for o in here for ln in o.lines})
    for order in here:
        call_off(session, order, "The account was deleted")
    gone = session.scalars(
        update(models.Order)
        .where(mine)
        .values(
            account_id=None,
            full_name="",
            phone="",
            street="",
            area="",
            town="",
            digital_address="",
        )
        .returning(models.Order.id)
    )
    forget_words(session, list(gone))


def forget_words(session: Session, order_ids: list[int]) -> None:
    """Take a person's words out of their returns.

    A return that nobody has answered ends. One that we agreed to may be
    on its way, so it stays open.
    """
    theirs = models.Return.order_id.in_(order_ids)
    session.execute(
        update(models.Return)
        .where(theirs, models.Return.status == ReturnStatus.ASKED)
        .values(status=ReturnStatus.WITHDRAWN)
    )
    session.execute(
        update(models.Return).where(theirs).values(note="", answer="")
    )
