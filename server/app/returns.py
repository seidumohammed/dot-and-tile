"""Sending things back.

A shopper asks, someone in the shop agrees or refuses, and the refund
follows once the items are here. Its amount is what those items cost, so
nobody types it.
"""

from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app import (
    letters,
    models,
    orders,
    refunds,
    schemas,
    staff_schemas,
    team,
)
from app.models import OrderStatus, ReturnStatus
from app.problems import ShopperError

DAYS = 14
OPEN = [ReturnStatus.ASKED, ReturnStatus.AGREED]
PAGE = 50


def taken(order: models.Order) -> Counter[int]:
    """Count what is coming back, or came back, of each line."""
    count: Counter[int] = Counter()
    for one in order.returns:
        for line in one.lines:
            if one.status in OPEN:
                count[line.order_line_id] += line.quantity
            elif one.status == ReturnStatus.RECEIVED:
                count[line.order_line_id] += line.good + line.damaged
    return count


def may_return(
    session: Session, order: models.Order
) -> tuple[datetime | None, dict[int, int]]:
    """Return until when, and how many of each line, can come back."""
    if order.status != OrderStatus.DELIVERED or not order.delivered_at:
        return None, {}
    until = order.delivered_at + timedelta(days=DAYS)
    if session.scalar(select(func.now())) > until:
        return None, {}
    if any(one.status in OPEN for one in order.returns):
        return None, {}
    gone = taken(order)
    free = {
        line.id: line.quantity - gone[line.id]
        for line in order.lines
        if line.quantity > gone[line.id]
    }
    return (until if free else None), free


def out(one: models.Return) -> schemas.ReturnOut:
    return schemas.ReturnOut(
        id=one.id,
        status=one.status,
        reason=one.reason,
        note=one.note,
        answer=one.answer,
        lines=[
            schemas.ReturnLineOut(
                line=line.order_line_id,
                quantity=line.quantity,
                good=line.good,
                damaged=line.damaged,
            )
            for line in one.lines
        ],
        at=one.created_at,
    )


def ask(
    session: Session,
    account: models.Account,
    number: str,
    form: schemas.ReturnIn,
) -> None:
    order = orders.lock(session, orders.own(session, account, number).id)
    until, free = may_return(session, order)
    if until is None:
        raise ShopperError("form", "This order cannot be returned now.")
    if not form.lines:
        raise ShopperError("lines", "Choose what you want to send back.")
    wanted = {line.line: line.quantity for line in form.lines}
    if len(wanted) != len(form.lines) or any(
        count > free.get(line_id, 0) for line_id, count in wanted.items()
    ):
        raise ShopperError("lines", "That is more than you can send back.")
    note = " ".join(form.note.split())
    if form.reason != models.ReturnReason.CHANGED_MIND and not note:
        raise ShopperError("note", "Tell us what is wrong.")
    session.add(
        models.Return(
            order_id=order.id,
            status=ReturnStatus.ASKED,
            reason=form.reason,
            note=note,
            lines=[
                models.ReturnLine(order_line_id=line_id, quantity=count)
                for line_id, count in wanted.items()
            ],
        )
    )
    session.commit()


def find(session: Session, number: str, return_id: int) -> models.Return:
    """Lock an order and return the wanted request, as it is now."""
    order_id = session.scalar(
        select(models.Order.id)
        .join(models.Return)
        .where(models.Order.number == number, models.Return.id == return_id)
    )
    if order_id is None:
        raise ShopperError("form", "There is no such return.", 404)
    orders.lock(session, order_id)
    return session.get(models.Return, return_id, populate_existing=True)


def withdraw(
    session: Session, account: models.Account, number: str, return_id: int
) -> None:
    orders.own(session, account, number)
    one = find(session, number, return_id)
    if one.status not in OPEN:
        raise ShopperError("form", "This return is already finished.")
    one.status = ReturnStatus.WITHDRAWN
    session.commit()


def decide(
    session: Session,
    me: models.Account,
    number: str,
    return_id: int,
    form: staff_schemas.ReturnAnswer,
) -> None:
    """Agree to a return, or refuse it, with words for the shopper."""
    one = find(session, number, return_id)
    # What we agreed to can still end without a parcel.
    allowed = [ReturnStatus.ASKED] if form.agree else OPEN
    if one.status not in allowed:
        raise ShopperError(
            "form", "Someone has already answered this. Look at it again."
        )
    one.status = ReturnStatus.AGREED if form.agree else ReturnStatus.REFUSED
    one.answer = form.answer
    letters.return_answered(session, one.order, form.agree, form.answer)
    note(
        session,
        me,
        number,
        "Agreed to a return" if form.agree else "Refused a return",
    )
    session.commit()


def receive(
    session: Session,
    me: models.Account,
    number: str,
    return_id: int,
    form: staff_schemas.Arrived,
) -> None:
    """Count what arrived, put it in stock, and refund it."""
    one = find(session, number, return_id)
    if one.status != ReturnStatus.AGREED:
        raise ShopperError(
            "form", "This return is not on its way. Look at it again."
        )
    counts = {line.line: line for line in form.lines}
    amount = 0
    for line in one.lines:
        count = counts.pop(line.order_line_id, None)
        if count is None:
            continue
        if count.good + count.damaged > line.quantity:
            raise ShopperError(
                "form", "That is more than the shopper is sending back."
            )
        line.good, line.damaged = count.good, count.damaged
        amount += (count.good + count.damaged) * line.line.price_pesewas
    if counts:
        raise ShopperError("form", "One of these is not in the return.")
    if not amount:
        raise ShopperError("form", "Enter how many arrived.")
    back_in_stock(session, one)
    one.status = ReturnStatus.RECEIVED
    order = one.order
    # An earlier refund may leave less than the items cost.
    amount = min(amount, refunds.left(session, order))
    refunds.owe(session, order, amount, "Items you sent back", one.id)
    letters.return_received(session, order, amount)
    note(
        session,
        me,
        number,
        f"A return arrived, refund {letters.cedis(amount)}",
    )
    session.commit()


def back_in_stock(session: Session, one: models.Return) -> None:
    """Write what arrived in the stock history.

    A damaged item comes in and goes out again, so the history shows
    both and the count does not change.
    """
    order = one.order
    orders.lock_stock(session, [line.line.variant_id for line in one.lines])

    def lines(reason: models.StockReason, counts: dict[int, int]) -> None:
        session.add_all(
            models.StockMovement(
                variant_id=variant_id,
                change=change,
                reason=reason,
                note=f"Return of order {order.number}",
                order_id=order.id,
            )
            for variant_id, change in counts.items()
            if change
        )
        session.flush()

    lines(
        models.StockReason.RETURNED,
        {ln.line.variant_id: ln.good + ln.damaged for ln in one.lines},
    )
    lines(
        models.StockReason.DAMAGED,
        {ln.line.variant_id: -ln.damaged for ln in one.lines},
    )


def note(
    session: Session, me: models.Account, number: str, words: str
) -> None:
    team.log(session, me, number, f"/staff/orders/{number}", words)


def shelf(
    session: Session, status: ReturnStatus, page: int
) -> staff_schemas.ReturnPage:
    """List returns in one state, the oldest first while they wait."""
    row = models.Return
    rows = session.scalars(
        select(row)
        .where(row.status == status)
        .options(selectinload(row.lines), selectinload(row.order))
        .order_by(row.id if status in OPEN else row.id.desc())
        .offset((page - 1) * PAGE)
        .limit(PAGE + 1)
    ).all()
    return staff_schemas.ReturnPage(
        returns=[
            staff_schemas.ReturnCard(
                id=one.id,
                number=one.order.number,
                reason=one.reason,
                pieces=sum(line.quantity for line in one.lines),
                at=one.created_at,
            )
            for one in rows[:PAGE]
        ],
        more=len(rows) > PAGE,
    )
