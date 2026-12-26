"""Check that every order's money and stock add up.

    python -m app.check_money

Exits with an error if anything does not.
"""

import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import models
from app.db import get_engine
from app.models import OrderStatus, ReturnStatus, StockReason

Pieces = dict[int, int]

NOT_SOLD = {
    OrderStatus.AWAITING_PAYMENT,
    OrderStatus.CANCELLED,
    OrderStatus.EXPIRED,
}


def problems_with(
    order: models.Order, moved: dict[StockReason, Pieces]
) -> list[str]:
    """List what is wrong with one order, in words."""
    sold = moved.get(StockReason.SOLD, {})
    back_in = moved.get(StockReason.RETURNED, {})
    found = []
    items = sum(line.price_pesewas * line.quantity for line in order.lines)
    if items != order.items_pesewas:
        found.append("its items do not add up")
    if items + order.delivery_pesewas != order.total_pesewas:
        found.append("its total does not add up")
    payment = order.payment
    paid = payment.paid_pesewas or 0
    back = sum(refund.amount_pesewas for refund in payment.refunds)
    bought = {line.variant_id: line.quantity for line in order.lines}
    if order.status in NOT_SOLD:
        if paid != back:
            found.append("it was paid, but neither sold nor refunded")
        if sold != back_in:
            found.append("it kept stock without being sold")
    else:
        if paid != order.total_pesewas:
            found.append("it was sold, but the money is not its total")
        if back > paid:
            found.append("more was refunded than was paid")
        if sold != bought:
            found.append("the stock it took is not what it sold")
        if back_in != came_back(order):
            found.append("the stock it got back is not what was returned")
        for one in order.returns:
            if one.status == ReturnStatus.RECEIVED:
                worth = sum(
                    (line.good + line.damaged) * line.line.price_pesewas
                    for line in one.lines
                )
                given = one.refund.amount_pesewas if one.refund else 0
                # It may be less, but only once all money is back.
                if given > worth or (given < worth and back != paid):
                    found.append("a return was not refunded in full")
    return found


def came_back(order: models.Order) -> Pieces:
    """Count the pieces that arrived in all of an order's returns."""
    pieces: Pieces = {}
    for one in order.returns:
        for line in one.lines:
            if count := line.good + line.damaged:
                variant_id = line.line.variant_id
                pieces[variant_id] = pieces.get(variant_id, 0) + count
    return pieces


def check(session: Session) -> tuple[int, list[str]]:
    """Return how many orders there are, and every problem found."""
    move = models.StockMovement
    moved: dict[int, dict[StockReason, Pieces]] = {}
    for order_id, reason, variant_id, change in session.execute(
        select(
            move.order_id,
            move.reason,
            move.variant_id,
            func.sum(move.change),
        )
        .where(move.order_id.is_not(None))
        .group_by(move.order_id, move.reason, move.variant_id)
    ):
        reasons = moved.setdefault(order_id, {})
        reasons.setdefault(reason, {})[variant_id] = abs(change)
    orders = session.scalars(
        select(models.Order)
        .options(
            selectinload(models.Order.lines),
            selectinload(models.Order.payment).selectinload(
                models.Payment.refunds
            ),
            selectinload(models.Order.returns).options(
                selectinload(models.Return.refund),
                selectinload(models.Return.lines).selectinload(
                    models.ReturnLine.line
                ),
            ),
        )
        .order_by(models.Order.id)
    ).all()
    return len(orders), [
        f"{order.number}: {problem}"
        for order in orders
        for problem in problems_with(order, moved.get(order.id, {}))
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
