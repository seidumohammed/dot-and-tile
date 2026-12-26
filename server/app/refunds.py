"""Giving money back, all of a payment or a part of it.

Each refund is first written down, in the same transaction as the
decision. Sending it to Paystack comes afterwards and can be repeated.
"""

import logging
import secrets
from datetime import timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app import models, paystack, schemas
from app.models import RefundStatus

# After this many tries, a person should look at it.
STUCK = 5

log = logging.getLogger("uvicorn.error")


def new_reference(number: str) -> str:
    return f"{number}-refund-{secrets.token_hex(4)}"


def left(session: Session, order: models.Order) -> int:
    """Return how much of the payment has not been given back.

    The caller has locked the order. That lock is what stops two refunds
    at the same moment from adding up to more than was paid.
    """
    back = session.scalar(
        select(func.coalesce(func.sum(models.Refund.amount_pesewas), 0)).where(
            models.Refund.payment_id == order.payment.id
        )
    )
    return (order.payment.paid_pesewas or 0) - back


def owe(
    session: Session,
    order: models.Order,
    amount: int,
    reason: str,
    return_id: int | None = None,
) -> None:
    """Write down a refund. The caller saves it with the decision."""
    if amount > 0:
        session.add(
            models.Refund(
                payment_id=order.payment.id,
                reference=new_reference(order.number),
                return_id=return_id,
                amount_pesewas=amount,
                reason=reason,
                status=RefundStatus.WAITING,
            )
        )


def listed(order: models.Order) -> list[schemas.RefundOut]:
    return [
        schemas.RefundOut(
            id=refund.id,
            amount=refund.amount_pesewas,
            reason=refund.reason,
            status=refund.status.value,
            at=refund.created_at,
        )
        for refund in order.payment.refunds
    ]


def needs_a_look() -> object:
    """Match refunds that will not finish without a person."""
    return or_(
        models.Refund.status == RefundStatus.FAILED,
        (models.Refund.status == RefundStatus.WAITING)
        & (models.Refund.tries >= STUCK),
    )


def send_due(session: Session) -> None:
    """Send waiting refunds to Paystack.

    Each one is claimed before it is sent, so two workers do not send
    the same refund. One that fails is tried again, less and less often.
    """
    refund = models.Refund
    due = or_(
        refund.tried_at.is_(None),
        refund.tried_at < func.now() - refund.tries * timedelta(minutes=1),
    )
    claimed = session.scalars(
        update(refund)
        .where(refund.status == RefundStatus.WAITING, due)
        .values(tried_at=func.now(), tries=refund.tries + 1)
        .returning(refund.id)
    ).all()
    session.commit()
    for refund_id in claimed:
        row = session.scalar(
            select(refund)
            .where(refund.id == refund_id)
            .options(
                joinedload(refund.payment).joinedload(models.Payment.order)
            )
        )
        number = row.payment.order.number
        amount, reference = row.amount_pesewas, row.reference
        session.commit()
        try:
            paystack.refund(number, amount, reference)
        except OSError as error:
            log.error("Refund %s was not sent: %s", reference, error)
            continue
        mark(session, refund_id, RefundStatus.SENT)


def mark(session: Session, refund_id: int, status: RefundStatus) -> None:
    """Record how a refund is going. A finished one stays finished."""
    before = [RefundStatus.WAITING]
    if status != RefundStatus.SENT:
        before.append(RefundStatus.SENT)
    session.execute(
        update(models.Refund)
        .where(models.Refund.id == refund_id, models.Refund.status.in_(before))
        .values(status=status)
    )
    session.commit()


def hear(session: Session, data: dict, status: RefundStatus) -> None:
    """Act on Paystack's news about a refund.

    A payment may have several. The message names the payment and the
    amount, and may name the refund. When two open refunds are for the
    same amount, it makes no difference which one is marked first.
    """
    number = str(data.get("transaction_reference"))
    # The payment's order is locked, so two messages take turns and
    # cannot both be about the same refund.
    session.execute(
        select(models.Order.id)
        .where(models.Order.number == number)
        .with_for_update()
    )
    rows = session.scalars(
        select(models.Refund)
        .join(models.Payment)
        .join(models.Order)
        .where(
            models.Order.number == number,
            models.Refund.status.in_(
                [RefundStatus.WAITING, RefundStatus.SENT]
            ),
        )
        .order_by(models.Refund.id)
        .execution_options(populate_existing=True)
    ).all()
    named = [r for r in rows if r.reference == data.get("refund_reference")]
    amount = str(data.get("amount"))
    same = [r for r in rows if str(r.amount_pesewas) == amount]
    match = named or same or (rows if len(rows) == 1 else [])
    if not match:
        log.error("Paystack told us of an unknown refund for %s", number)
        session.commit()
        return
    if status == RefundStatus.FAILED:
        log.error("Paystack could not make refund %s", match[0].reference)
    mark(session, match[0].id, status)
