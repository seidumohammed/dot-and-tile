"""Orders, as their shoppers see them."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, orders, refunds, returns, schemas
from app.models import OrderStatus


def line_out(line: models.OrderLine) -> schemas.OrderLineOut:
    return schemas.OrderLineOut(
        id=line.id,
        product=line.product,
        name=line.name,
        size=line.size,
        colour=line.colour,
        picture=line.picture,
        price=line.price_pesewas,
        quantity=line.quantity,
        total=line.price_pesewas * line.quantity,
    )


def steps(order: models.Order) -> schemas.OrderSteps:
    return schemas.OrderSteps(
        paid=order.payment.paid_at,
        packed=order.packed_at,
        sent=order.sent_at,
        delivered=order.delivered_at,
    )


def read(
    session: Session, account: models.Account, number: str
) -> schemas.OrderOut:
    order = orders.own(session, account, number)
    status = orders.status_now(session, order)
    payment = order.payment
    until, free = returns.may_return(session, order)
    return schemas.OrderOut(
        number=order.number,
        status=status.value,
        placed_at=order.created_at,
        hold_until=order.hold_until,
        lines=[line_out(line) for line in order.lines],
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
        can_cancel=status in {OrderStatus.AWAITING_PAYMENT, OrderStatus.PAID},
        steps=steps(order),
        courier=order.courier,
        tracking=order.tracking,
        refunds=refunds.listed(order),
        returns=[returns.out(one) for one in order.returns],
        return_until=until,
        returnable=[
            schemas.Returnable(line=line_id, most=most)
            for line_id, most in free.items()
        ],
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
            status=orders.status_now(session, order).value,
            placed_at=order.created_at,
            total=order.total_pesewas,
        )
        for order in rows
    ]
