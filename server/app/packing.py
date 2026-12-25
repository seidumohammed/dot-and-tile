"""Orders, as the people who pack them see them."""

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app import models, orders, schemas, staff_schemas, team
from app.models import OrderStatus, Role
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
            order.status.in_(STEPS),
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
            models.Order.status.in_(STEPS),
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
        order.status == OrderStatus.DELIVERED
        and team.role_of(session, me) != Role.OWNER
    ):
        hidden = "not_needed"
    forward = step(order.status, 1)
    if hidden == "account_deleted":
        forward = None
    return staff_schemas.StaffOrder(
        number=order.number,
        status=order.status,
        placed_at=order.created_at,
        lines=[
            staff_schemas.StaffLine(
                sku=skus[line.variant_id], **orders.line_out(line).model_dump()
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
        back=step(order.status, -1),
    )


def move(
    session: Session,
    me: models.Account,
    number: str,
    form: staff_schemas.Move,
) -> None:
    """Move an order one step, if it is still where the page said.

    When two people press the same button, one update finds the order
    and the other finds nothing.
    """
    order = find_order(session, number)
    if form.to not in {step(form.seen, 1), step(form.seen, -1)}:
        raise ShopperError("form", "An order moves one step at a time.")
    if form.to == step(form.seen, 1) and not order.full_name:
        raise ShopperError("form", "There is no address to send this to.")
    moved = session.execute(
        update(models.Order)
        .where(models.Order.id == order.id, models.Order.status == form.seen)
        .values(status=form.to)
    )
    if not moved.rowcount:
        session.rollback()
        raise ShopperError(
            "form", "Someone else has moved this order. Look at it again."
        )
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
