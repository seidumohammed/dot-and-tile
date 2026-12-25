"""Check that every order's money and stock add up.

    python -m app.check_money

Exits with an error if anything does not.
"""

import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import models
from app.db import get_engine
from app.models import OrderStatus

NOT_SOLD = {
    OrderStatus.AWAITING_PAYMENT,
    OrderStatus.CANCELLED,
    OrderStatus.EXPIRED,
}


def problems_with(order: models.Order, sold: dict[int, int]) -> list[str]:
    """List what is wrong with one order, in words."""
    found = []
    items = sum(line.price_pesewas * line.quantity for line in order.lines)
    if items != order.items_pesewas:
        found.append("its items do not add up")
    if items + order.delivery_pesewas != order.total_pesewas:
        found.append("its total does not add up")
    payment = order.payment
    paid = payment.paid_pesewas or 0
    back = payment.refund.amount_pesewas if payment.refund else 0
    if order.status in NOT_SOLD:
        if paid != back:
            found.append("it was paid, but neither sold nor refunded")
        if sold:
            found.append("it took stock without being sold")
    else:
        if paid - back != order.total_pesewas:
            found.append("it was sold, but the money is not its total")
        if sold != {line.variant_id: line.quantity for line in order.lines}:
            found.append("the stock it took is not what it sold")
    return found


def check(session: Session) -> tuple[int, list[str]]:
    """Return how many orders there are, and every problem found."""
    move = models.StockMovement
    sold: dict[int, dict[int, int]] = {}
    for order_id, variant_id, change in session.execute(
        select(move.order_id, move.variant_id, func.sum(move.change))
        .where(move.order_id.is_not(None))
        .group_by(move.order_id, move.variant_id)
    ):
        sold.setdefault(order_id, {})[variant_id] = -change
    orders = session.scalars(
        select(models.Order)
        .options(
            selectinload(models.Order.lines),
            selectinload(models.Order.payment).selectinload(
                models.Payment.refund
            ),
        )
        .order_by(models.Order.id)
    ).all()
    return len(orders), [
        f"{order.number}: {problem}"
        for order in orders
        for problem in problems_with(order, sold.get(order.id, {}))
    ]


def main() -> None:
    with Session(get_engine()) as session:
        count, wrong = check(session)
    for line in wrong:
        print(line)
    if wrong:
        sys.exit(1)
    print(f"The money and stock of all {count} orders add up")


if __name__ == "__main__":
    main()
