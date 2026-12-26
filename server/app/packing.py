"""Orders, as the people who pack them see them."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app import (
    letters,
    models,
    order_view,
    orders,
    refunds,
    returns,
    schemas,
    staff_schemas,
    team,
)
from app.models import OrderStatus, RefundStatus, ReturnStatus, Role
from app.problems import ShopperError

PAGE = 50
STEPS = [
    OrderStatus.PAID,
    OrderStatus.PACKED,
    OrderStatus.SENT,
    OrderStatus.DELIVERED,
]
STEP_NAMES = {
    OrderStatus.PAID: "to pack",
    OrderStatus.PACKED: "packed",
    OrderStatus.SENT: "sent",
    OrderStatus.DELIVERED: "delivered",
}
# Orders that someone paid for and that we still have.
HERE = {OrderStatus.PAID, OrderStatus.PACKED}


def was_paid() -> object:
    """Match every order that staff may need to look at."""
    return models.Order.payment.has(models.Payment.paid_at.is_not(None))


def step(status: OrderStatus, by: int) -> OrderStatus | None:
    """Return the state before or after. Mistakes need a way back."""
    if status not in STEPS:
        return None
    place = STEPS.index(status) + by
    return STEPS[place] if 0 <= place < len(STEPS) else None


def shelf(
    session: Session, status: OrderStatus, find: str, page: int
) -> staff_schemas.StaffOrderPage:
    """List orders in one state, or the one whose number was typed."""
    order = models.Order
    query = select(order).options(selectinload(order.lines))
    find = find.strip().upper().removeprefix("DT-")
    if find:
        query = query.where(
            order.number.startswith(f"DT-{find}", autoescape=True),
            was_paid(),
        ).order_by(order.id.desc())
    else:
        # The oldest waits at the top while there is work to do.
        waits = status in {OrderStatus.PAID, OrderStatus.PACKED}
        query = query.where(order.status == status).order_by(
            order.id if waits else order.id.desc()
        )
    rows = session.scalars(
        query.offset((page - 1) * PAGE).limit(PAGE + 1)
    ).all()
    return staff_schemas.StaffOrderPage(
        orders=[
            staff_schemas.StaffOrderCard(
                number=row.number,
                status=row.status,
                placed_at=row.created_at,
                delivery=row.delivery,
                region=row.region,
                pieces=sum(line.quantity for line in row.lines),
            )
            for row in rows[:PAGE]
        ],
        more=len(rows) > PAGE,
    )


def counts(session: Session) -> dict[OrderStatus, int]:
    rows = session.execute(
        select(models.Order.status, func.count())
        .where(models.Order.status.in_(STEPS))
        .group_by(models.Order.status)
    )
    return {status: count for status, count in rows}


def find_order(session: Session, number: str) -> models.Order:
    order = session.scalar(
        select(models.Order).where(
            models.Order.number == number,
            was_paid(),
        )
    )
    if order is None:
        raise ShopperError("form", "There is no such order.", 404)
    return order


def read(
    session: Session, me: models.Account, number: str
) -> staff_schemas.StaffOrder:
    """Show an order, with the address only while someone needs it."""
    order = find_order(session, number)
    skus = dict(
        session.execute(
            select(models.Variant.id, models.Variant.sku).where(
                models.Variant.id.in_([ln.variant_id for ln in order.lines])
            )
        ).all()
    )
    hidden = None
    if not order.full_name:
        hidden = "account_deleted"
    elif (
        order.status not in {*HERE, OrderStatus.SENT}
        # A return that we agreed to has to be collected.
        and all(one.status != ReturnStatus.AGREED for one in order.returns)
        and team.role_of(session, me) != Role.OWNER
    ):
        hidden = "not_needed"
    forward = step(order.status, 1)
    # A parcel that has left can still arrive.
    if hidden == "account_deleted" and order.status in HERE:
        forward = None
    back = None if order.returns else step(order.status, -1)
    return staff_schemas.StaffOrder(
        number=order.number,
        status=order.status,
        placed_at=order.created_at,
        lines=[
            staff_schemas.StaffLine(
                sku=skus[line.variant_id],
                **order_view.line_out(line).model_dump(),
            )
            for line in order.lines
        ],
        delivery=order.delivery,
        total=order.total_pesewas,
        address=None
        if hidden
        else schemas.PostalAddress.model_validate(order, from_attributes=True),
        no_address=hidden,
        forward=forward,
        back=back,
        can_cancel=order.status in HERE,
        steps=order_view.steps(order),
        courier=order.courier,
        tracking=order.tracking,
        refunds=refunds.listed(order),
        left=refunds.left(session, order),
        returns=[returns.out(one) for one in order.returns],
    )


def move(
    session: Session,
    me: models.Account,
    number: str,
    form: staff_schemas.Move,
) -> None:
    """Move an order one step, if it is still where the page said.

    When two people press the same button, the second one waits for the
    lock, and then finds the order somewhere else.
    """
    order = orders.lock(session, find_order(session, number).id)
    if form.to not in {step(form.seen, 1), step(form.seen, -1)}:
        raise ShopperError("form", "An order moves one step at a time.")
    if form.seen in HERE and form.to == step(form.seen, 1):
        if not order.full_name:
            raise ShopperError("form", "There is no address to send this to.")
    if order.status != form.seen:
        session.rollback()
        raise ShopperError(
            "form", "Someone else has moved this order. Look at it again."
        )
    if form.to == step(form.seen, -1) and order.returns:
        raise ShopperError("form", "The shopper has asked for a return.")
    order.status = form.to
    note_step(session, order, form)
    team.log(
        session,
        me,
        number,
        f"/staff/orders/{number}",
        f"Marked as {STEP_NAMES[form.to]}"
        if form.to == step(form.seen, 1)
        else f"Moved back to “{STEP_NAMES[form.to]}”",
    )
    session.commit()


def note_step(
    session: Session, order: models.Order, form: staff_schemas.Move
) -> None:
    """Keep a step's time and tell the shopper, or undo both."""
    goes_on = form.to == step(form.seen, 1)
    done = form.to if goes_on else form.seen
    setattr(order, f"{done.value}_at", func.now() if goes_on else None)
    if done == OrderStatus.SENT:
        order.courier = form.courier if goes_on else ""
        order.tracking = form.tracking if goes_on else ""
    if not goes_on:
        letters.take_back(session, order, done.value)
    elif done == OrderStatus.SENT:
        letters.sent(session, order)
    elif done == OrderStatus.DELIVERED:
        letters.delivered(session, order, returns.DAYS)


def cancel(
    session: Session,
    me: models.Account,
    number: str,
    form: staff_schemas.CancelOrder,
) -> None:
    """Cancel an order that has not left, and refund all of it."""
    order = orders.lock(session, find_order(session, number).id)
    if order.status not in HERE:
        raise ShopperError(
            "form", "Only an order that is still here can be cancelled."
        )
    amount = orders.call_off(session, order, form.reason)
    letters.cancelled(session, order, amount, form.reason)
    team.log(
        session,
        me,
        number,
        f"/staff/orders/{number}",
        f"Cancelled the order, refund {letters.cedis(amount)}",
    )
    session.commit()


def refund(
    session: Session,
    me: models.Account,
    number: str,
    form: staff_schemas.GiveBack,
) -> None:
    """Give back a part of what was paid, without a return."""
    order = orders.lock(session, find_order(session, number).id)
    left = refunds.left(session, order)
    if left != form.seen:
        raise ShopperError(
            "form", "Another refund was made just now. Look at it again."
        )
    if form.amount > left:
        raise ShopperError(
            "amount", f"At most {letters.cedis(left)} is left to refund."
        )
    refunds.owe(session, order, form.amount, form.reason)
    letters.refunded(session, order, form.amount, form.reason)
    team.log(
        session,
        me,
        number,
        f"/staff/orders/{number}",
        f"Refunded {letters.cedis(form.amount)}",
    )
    session.commit()


def refund_again(
    session: Session, me: models.Account, number: str, refund_id: int
) -> None:
    """Try a refund again that Paystack could not make.

    Paystack remembers the old reference as failed, so this needs a new
    one. A refund that may still arrive is left alone.
    """
    order = orders.lock(session, find_order(session, number).id)
    row = session.get(models.Refund, refund_id, populate_existing=True)
    if (
        row is None
        or row.payment_id != order.payment.id
        or row.status != RefundStatus.FAILED
    ):
        raise ShopperError("form", "This refund did not fail.")
    row.reference = refunds.new_reference(number)
    row.status = RefundStatus.WAITING
    row.tries = 0
    row.tried_at = None
    team.log(
        session,
        me,
        number,
        f"/staff/orders/{number}",
        f"Tried a refund of {letters.cedis(row.amount_pesewas)} again",
    )
    session.commit()


def refunds_to_look_at(
    session: Session,
) -> list[staff_schemas.StuckRefund]:
    rows = session.scalars(
        select(models.Refund)
        .where(refunds.needs_a_look())
        .options(
            joinedload(models.Refund.payment).joinedload(models.Payment.order)
        )
        .order_by(models.Refund.id)
        .limit(100)
    )
    return [
        staff_schemas.StuckRefund(
            number=row.payment.order.number,
            amount=row.amount_pesewas,
            failed=row.status == RefundStatus.FAILED,
        )
        for row in rows
    ]
