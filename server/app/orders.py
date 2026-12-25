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

from app import baskets, delivery, models, paystack, saved, schemas
from app.models import OrderStatus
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
        .values(status=OrderStatus.CANCELLED)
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
    """Cancel an unpaid order. Its items go back on sale at once.

    If a payment is already on its way, it will be refunded.
    """
    own(session, account, number)
    cancelled = session.execute(
        update(models.Order)
        .where(
            models.Order.number == number,
            models.Order.status == OrderStatus.AWAITING_PAYMENT,
        )
        .values(status=OrderStatus.CANCELLED)
    )
    session.commit()
    if not cancelled.rowcount:
        raise ShopperError("form", "This order can no longer be cancelled.")


def status_now(session: Session, order: models.Order) -> OrderStatus:
    """Return the status, even if nothing has noticed the time."""
    if order.status == OrderStatus.AWAITING_PAYMENT and session.scalar(
        select(models.Order.hold_until <= func.now()).where(
            models.Order.id == order.id
        )
    ):
        return OrderStatus.EXPIRED
    return order.status


def read(
    session: Session, account: models.Account, number: str
) -> schemas.OrderOut:
    order = own(session, account, number)
    status = status_now(session, order)
    payment = order.payment
    return schemas.OrderOut(
        number=order.number,
        status=status.value,
        placed_at=order.created_at,
        hold_until=order.hold_until,
        lines=[
            schemas.OrderLineOut(
                product=line.product,
                name=line.name,
                size=line.size,
                colour=line.colour,
                picture=line.picture,
                price=line.price_pesewas,
                quantity=line.quantity,
                total=line.price_pesewas * line.quantity,
            )
            for line in order.lines
        ],
        items=order.items_pesewas,
        delivery=order.delivery,
        delivery_price=order.delivery_pesewas,
        total=order.total_pesewas,
        address=schemas.PostalAddress.model_validate(
            order, from_attributes=True
        ),
        pay_url=payment.pay_url
        if status == OrderStatus.AWAITING_PAYMENT
        else None,
        refund=payment.refund.status.value if payment.refund else None,
    )


def history(
    session: Session, account: models.Account
) -> list[schemas.OrderCard]:
    rows = session.scalars(
        select(models.Order)
        .where(models.Order.account_id == account.id)
        .order_by(models.Order.id.desc())
        .limit(50)
    ).all()
    return [
        schemas.OrderCard(
            number=order.number,
            status=status_now(session, order).value,
            placed_at=order.created_at,
            total=order.total_pesewas,
        )
        for order in rows
    ]


def forget(session: Session, account: models.Account) -> None:
    """Remove a person from their orders, before the account goes.

    The sale is kept, because the stock and the money must still add up.
    Who bought it is not. An unpaid order is cancelled, and a payment
    that arrives for it later is refunded.
    """
    baskets.find(session, account, None)
    mine = models.Order.account_id == account.id
    session.execute(
        update(models.Order)
        .where(mine, models.Order.status == OrderStatus.AWAITING_PAYMENT)
        .values(status=OrderStatus.CANCELLED)
    )
    session.execute(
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
    )
