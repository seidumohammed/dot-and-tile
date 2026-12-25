"""Taking payments and giving them back.

Three things can tell the shop that a payment arrived: Paystack's own
message, the shopper coming back, and our own regular check. All of them
only name the order. settle then asks Paystack, and does the work once.
No lock and no connection is held while we wait for Paystack.
"""

import logging
from contextlib import suppress
from datetime import timedelta

from sqlalchemy import extract, func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app import accounts, baskets, models, orders, paystack, schemas
from app.models import OrderStatus, RefundStatus
from app.problems import ShopperError
from app.settings import get_settings

# A payment page has no end time, so someone can pay long after leaving.
KEEP_ASKING = timedelta(days=3)

log = logging.getLogger("uvicorn.error")


def start(
    session: Session, account: models.Account, form: schemas.OrderIn
) -> schemas.OrderStarted:
    """Place the order, then open its payment."""
    if not paystack.is_open():
        raise ShopperError("form", "The checkout is not open yet.")
    if account.confirmed_at is None:
        raise ShopperError("form", "Confirm your email first.", 403)
    # Placing orders again and again would keep items from other people.
    accounts.count_attempt(
        session, f"checkout:{account.id}", 20, accounts.HOUR
    )
    refuse_if_just_paid(session, account)
    order = orders.place(session, account, form)
    number, email = order.number, account.email
    amount = order.total_pesewas
    session.commit()
    back_to = f"{get_settings().site_url}/orders/{number}"
    try:
        pay_url = paystack.start(email, amount, number, back_to)
    except (OSError, KeyError) as error:
        log.error("Paystack did not open a payment: %s", error)
        orders.cancel(session, account, number)
        raise ShopperError(
            "form",
            "Our payment service is not answering. You have not paid "
            "anything. Wait a minute, then try again.",
            503,
        ) from error
    order.payment.pay_url = pay_url
    session.commit()
    return schemas.OrderStarted(number=number, pay_url=pay_url)


def refuse_if_just_paid(session: Session, account: models.Account) -> None:
    """Stop someone from paying twice when the news arrives late."""
    waiting = session.scalar(
        select(models.Order.number)
        .join(models.Payment)
        .where(
            models.Order.account_id == account.id,
            models.Order.status == OrderStatus.AWAITING_PAYMENT,
            models.Payment.pay_url.is_not(None),
        )
    )
    if waiting is None:
        return
    with suppress(OSError):
        settle(session, waiting)
    if orders.own(session, account, waiting).status == OrderStatus.PAID:
        raise ShopperError(
            "form", f"You have already paid. See order {waiting}."
        )


def settle(session: Session, number: str) -> None:
    """Ask Paystack about an order's payment and act on the answer.

    Safe to call at any time, as often as you like and at the same
    moment. Raises OSError when Paystack does not answer.
    """
    row = session.execute(
        select(models.Order.id, models.Order.account_id)
        .join(models.Payment)
        .where(models.Order.number == number, models.Payment.paid_at.is_(None))
    ).one_or_none()
    session.commit()
    if row is None:
        return
    found = paystack.look_up(number)
    session.execute(
        update(models.Payment)
        .where(models.Payment.order_id == row.id)
        .values(asked_at=func.now())
    )
    session.commit()
    if not found or found.get("status") != "success":
        return

    account = row.account_id and session.get(models.Account, row.account_id)
    basket = baskets.find(session, account, None) if account else None
    order = session.scalar(
        select(models.Order)
        .where(models.Order.id == row.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    payment = session.scalar(
        select(models.Payment)
        .where(models.Payment.order_id == order.id)
        .execution_options(populate_existing=True)
    )
    if payment.paid_at:
        # Someone else settled it while we waited for the lock.
        session.commit()
        return
    payment.paid_at = func.now()
    payment.paid_pesewas = found["amount"]
    reason = None
    if (found["amount"], found.get("currency")) != (
        order.total_pesewas,
        paystack.CURRENCY,
    ):
        log.error("Order %s was paid with the wrong amount", number)
        reason = "The amount was wrong"
    elif order.status == OrderStatus.CANCELLED:
        reason = "The order was cancelled"
    elif not orders.sell(session, order):
        reason = "The items sold out before the payment arrived"
    if reason is None:
        order.status = OrderStatus.PAID
        orders.take_from_basket(session, basket, order)
    else:
        if order.status == OrderStatus.AWAITING_PAYMENT:
            order.status = OrderStatus.EXPIRED
        session.add(
            models.Refund(
                payment_id=payment.id,
                amount_pesewas=found["amount"],
                reason=reason,
                status=RefundStatus.WAITING,
            )
        )
    session.commit()
    if reason:
        send_refunds(session)


def send_refunds(session: Session) -> None:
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
        number, amount = row.payment.order.number, row.amount_pesewas
        session.commit()
        try:
            paystack.refund(number, amount)
        except OSError as error:
            log.error("The refund for %s was not sent: %s", number, error)
            continue
        note_refund(session, number, RefundStatus.SENT)


def note_refund(session: Session, number: str, status: RefundStatus) -> None:
    """Record how a refund is going. A finished one stays finished."""
    before = {
        RefundStatus.SENT: [RefundStatus.WAITING],
        RefundStatus.DONE: [RefundStatus.WAITING, RefundStatus.SENT],
        RefundStatus.FAILED: [RefundStatus.WAITING, RefundStatus.SENT],
    }[status]
    session.execute(
        update(models.Refund)
        .where(
            models.Refund.status.in_(before),
            models.Refund.payment_id.in_(
                select(models.Payment.id)
                .join(models.Order)
                .where(models.Order.number == number)
            ),
        )
        .values(status=status)
    )
    session.commit()


def hear(session: Session, message: dict) -> None:
    """Act on a signed message from Paystack."""
    data = message.get("data")
    if not isinstance(data, dict):
        return
    match message.get("event"):
        case "charge.success":
            settle(session, str(data.get("reference")))
        case "refund.processed":
            note_refund(
                session,
                str(data.get("transaction_reference")),
                RefundStatus.DONE,
            )
        case "refund.failed":
            number = str(data.get("transaction_reference"))
            log.error("Paystack could not refund %s", number)
            note_refund(session, number, RefundStatus.FAILED)


def catch_up(session: Session) -> bool:
    """Do what a lost message left undone. Return whether to come again.

    The free server sleeps, so this may run late. Nothing depends on it
    being on time: an ended hold stops counting by itself.
    """
    session.execute(
        update(models.Order)
        .where(
            models.Order.status == OrderStatus.AWAITING_PAYMENT,
            models.Order.hold_until <= func.now(),
        )
        .values(status=OrderStatus.EXPIRED)
    )
    session.commit()
    payment = models.Payment
    unpaid = (
        payment.paid_at.is_(None)
        & payment.pay_url.is_not(None)
        & (payment.created_at > func.now() - KEEP_ASKING)
    )
    # Ask often about a new payment and seldom about an old one.
    age = extract("epoch", func.now() - payment.created_at)
    quiet = extract("epoch", func.now() - payment.asked_at)
    due = session.scalars(
        select(models.Order.number)
        .join(payment)
        .where(
            unpaid,
            or_(
                payment.asked_at.is_(None),
                quiet > age * 0.3,
            ),
        )
    ).all()
    session.commit()
    for number in due:
        with suppress(OSError):
            settle(session, number)
    send_refunds(session)
    more = session.scalar(
        select(
            select(payment.id).where(unpaid).exists()
            | select(models.Refund.id)
            .where(models.Refund.status == RefundStatus.WAITING)
            .exists()
        )
    )
    session.commit()
    return more
