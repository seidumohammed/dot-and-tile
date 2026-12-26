"""Emails about orders.

A letter is saved together with the news it brings, so a crash cannot
lose it and nobody hears of something that did not happen. The worker
sends it. If the server stops between sending a letter and noting that,
the shopper gets it twice, which is better than not at all.
"""

import logging
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, joinedload

from app import mail, models
from app.settings import get_settings

# Packers sometimes press the wrong button and undo it. News about a
# parcel waits this long, and undoing the step takes the letter back.
SECOND_THOUGHTS = timedelta(minutes=5)
# Old news is not worth sending.
TOO_LATE = timedelta(days=3)
MOST_TRIES = 8
BETWEEN_TRIES = timedelta(minutes=5)
# Sent letters are of no use to anyone after this.
KEEP_SENT = timedelta(days=30)

TEST_NOTE = (
    "The shop is still being tested: no money moves and no parcel is sent."
)

log = logging.getLogger("uvicorn.error")


def cedis(pesewas: int) -> str:
    """Show pesewas as the website does: GH₵ 60 or GH₵ 60.50."""
    whole, rest = divmod(pesewas, 100)
    return f"GH₵ {whole:,}.{rest:02}" if rest else f"GH₵ {whole:,}"


def write(
    session: Session,
    order: models.Order,
    about: str,
    subject: str,
    *parts: str,
    wait: timedelta = timedelta(0),
) -> None:
    """Save a letter. The caller commits it with the change."""
    if order.account_id is None:
        return
    link = f"{get_settings().site_url}/orders/{order.number}"
    words = [*(part for part in parts if part), f"See your order:\n{link}"]
    session.add(
        models.Letter(
            account_id=order.account_id,
            order_id=order.id,
            about=about,
            subject=subject,
            words="\n\n".join([*words, TEST_NOTE]),
            due_at=func.now() + wait,
        )
    )


def take_back(session: Session, order: models.Order, about: str) -> None:
    """Drop news that is no longer true, if it has not gone out."""
    session.execute(
        delete(models.Letter).where(
            models.Letter.order_id == order.id,
            models.Letter.about == about,
            models.Letter.sent_at.is_(None),
        )
    )


def paid(session: Session, order: models.Order) -> None:
    lines = [
        f"{line.quantity} x {line.name}, "
        + ", ".join(filter(None, [line.colour, line.size]))
        + f": {cedis(line.price_pesewas * line.quantity)}"
        for line in order.lines
    ]
    write(
        session,
        order,
        "paid",
        f"We have your order {order.number}",
        "Thank you. Your payment arrived, and we will pack your order next.",
        "\n".join(
            [
                *lines,
                f"{order.delivery}: {cedis(order.delivery_pesewas)}",
                f"Total: {cedis(order.total_pesewas)}",
            ]
        ),
        "You can cancel it on its page until we have packed it.",
    )


def sent(session: Session, order: models.Order) -> None:
    write(
        session,
        order,
        "sent",
        f"Your order {order.number} is on its way",
        "Your parcel has left us. The rider will call your number.",
        f"Carried by: {order.courier}" if order.courier else "",
        f"Tracking number: {order.tracking}" if order.tracking else "",
        wait=SECOND_THOUGHTS,
    )


def delivered(session: Session, order: models.Order, days: int) -> None:
    write(
        session,
        order,
        "delivered",
        f"Your order {order.number} was delivered",
        "We hope you like it.",
        f"If something is not right, you have {days} days to ask for a "
        "return on the order's page.",
        wait=SECOND_THOUGHTS,
    )


def cancelled(
    session: Session, order: models.Order, amount: int, reason: str
) -> None:
    write(
        session,
        order,
        "cancelled",
        f"Your order {order.number} is cancelled",
        reason or "You cancelled this order.",
        f"We are giving you back {cedis(amount)}. It goes to the card or "
        "mobile money account you paid with."
        if amount
        else "",
    )


def not_possible(
    session: Session, order: models.Order, amount: int, reason: str
) -> None:
    write(
        session,
        order,
        "not_possible",
        f"We are refunding your order {order.number}",
        f"Your payment arrived, but the order could not go ahead. {reason}.",
        f"We are giving you back all of it: {cedis(amount)}.",
    )


def refunded(
    session: Session, order: models.Order, amount: int, reason: str
) -> None:
    write(
        session,
        order,
        "refunded",
        f"A refund for your order {order.number}",
        f"We are giving you back {cedis(amount)}. It goes to the card or "
        "mobile money account you paid with.",
        f"Why: {reason}",
    )


def return_answered(
    session: Session, order: models.Order, agreed: bool, answer: str
) -> None:
    write(
        session,
        order,
        "return",
        f"Your return for order {order.number}",
        "You can return the items."
        if agreed
        else "We cannot take these items back.",
        answer,
        "We will call the number on the order to collect them, and refund "
        "you once they are here."
        if agreed
        else "",
    )


def return_received(
    session: Session, order: models.Order, amount: int
) -> None:
    write(
        session,
        order,
        "return",
        f"Your return for order {order.number} has arrived",
        "Thank you, the items are back with us.",
        f"We are giving you back {cedis(amount)}. It goes to the card or "
        "mobile money account you paid with."
        if amount
        else "",
    )


def send_due(session: Session) -> bool:
    """Send letters whose time has come. Return whether any still wait.

    A letter is claimed before it is sent, by moving its next try into
    the future, so two workers do not send the same one.
    """
    if not mail.can_send():
        return False
    letter = models.Letter
    session.execute(
        delete(letter).where(letter.created_at < func.now() - KEEP_SENT)
    )
    waiting = (
        letter.sent_at.is_(None)
        & (letter.tries < MOST_TRIES)
        & (letter.created_at > func.now() - TOO_LATE)
    )
    claimed = session.scalars(
        update(letter)
        .where(waiting, letter.due_at <= func.now())
        .values(
            tries=letter.tries + 1,
            due_at=func.now() + (letter.tries + 1) * BETWEEN_TRIES,
        )
        .returning(letter.id)
    ).all()
    session.commit()
    for letter_id in sorted(claimed):
        row = session.scalar(
            select(letter)
            .where(letter.id == letter_id)
            .options(joinedload(letter.account))
        )
        if row is None:
            # The account was deleted a moment ago.
            continue
        to, subject, words = row.account.email, row.subject, row.words
        session.commit()
        try:
            mail.post(to, subject, words)
        except OSError as error:
            # Says what went wrong, but not whose email it was.
            log.error("Letter %s was not sent: %s", letter_id, error)
            continue
        session.execute(
            update(letter)
            .where(letter.id == letter_id)
            .values(sent_at=func.now())
        )
        session.commit()
    more = session.scalar(select(select(letter.id).where(waiting).exists()))
    session.commit()
    return bool(more)
