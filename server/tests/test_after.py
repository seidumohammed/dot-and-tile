"""After the sale: emails, cancellations, returns and refunds."""

# Fixtures borrowed from other tests look like names defined twice.
# ruff: noqa: F811

import time
from datetime import timedelta

import pytest
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from app import (
    check_money,
    check_stock,
    letters,
    mail,
    models,
    orders,
    packing,
    payments,
    refunds,
    worker,
)
from app.models import OrderStatus
from app.staff_schemas import GiveBack
from tests.test_accounts import PASSWORD, join_up  # noqa: F401
from tests.test_orders import (  # noqa: F401
    MUG,
    adds_up,
    bank,
    buy,
    crowd,
    given_back,
    on_hand,
    shopper,
    slowly,
    tell,
    together,
)
from tests.test_staff import go, hire, paid, problems  # noqa: F401

# Two mugs at 60, as the sample shop sells them.
PRICE = 6000
WHY = "The parcel was late"


@pytest.fixture(autouse=True)
def at_work(session, monkeypatch):
    """Send refunds whenever a request wakes the worker."""
    monkeypatch.setattr(worker.wake, "set", lambda: refunds.send_due(session))


@pytest.fixture
def post(monkeypatch):
    """Catch emails about orders instead of sending them."""
    sent = []

    def catch(to: str, subject: str, text: str) -> None:
        # New accounts made during a test are emailed too.
        if "order" in subject:
            sent.append((to, subject, text))

    monkeypatch.setattr(mail, "post", catch)
    return sent


def subjects(session) -> list[str]:
    return list(
        session.scalars(
            select(models.Letter.subject).order_by(models.Letter.id)
        )
    )


def make_due(session) -> None:
    session.execute(update(models.Letter).values(due_at=func.now()))


def deliver(packer, number: str) -> None:
    for seen, to in (
        ("paid", "packed"),
        ("packed", "sent"),
        ("sent", "delivered"),
    ):
        answer = go(packer, number, seen, to)
        assert answer.is_success, answer.text


@pytest.fixture
def delivered(paid, hire):
    person, number = paid
    packer = hire("packer")
    deliver(packer, number)
    return person, number, packer


def ask(person, number: str, quantity: int = 2, **more: object):
    line = person.see(number)["lines"][0]["id"]
    form = {
        "reason": "damaged",
        "note": "A crack down one side.",
        "lines": [{"line": line, "quantity": quantity}],
        **more,
    }
    return person.post(f"/orders/{number}/returns", **form)


def answer_return(worker, number: str, agree: bool = True):
    (one,) = worker.get(f"/orders/{number}")["returns"][-1:]
    return worker.do(
        "POST",
        f"/orders/{number}/returns/{one['id']}/answer",
        agree=agree,
        answer="Thank you for telling us.",
    )


def arrived(worker, number: str, good: int, damaged: int):
    one = worker.get(f"/orders/{number}")["returns"][-1]
    line = one["lines"][0]["line"]
    return worker.do(
        "POST",
        f"/orders/{number}/returns/{one['id']}/arrived",
        lines=[{"line": line, "good": good, "damaged": damaged}],
    )


def give_back(owner, number: str, amount: int, seen: int | None = None):
    if seen is None:
        seen = owner.get(f"/orders/{number}")["left"]
    return owner.do(
        "POST",
        f"/orders/{number}/refunds",
        amount=amount,
        reason=WHY,
        seen=seen,
    )


def statuses(person, number: str) -> list[str]:
    return [refund["status"] for refund in person.see(number)["refunds"]]


# Emails


def test_a_paid_order_is_confirmed_by_email_once(paid, session, post):
    _, number = paid
    assert subjects(session) == [f"We have your order {number}"]
    assert not post
    assert letters.send_due(session) is False
    ((to, subject, words),) = post
    assert to == "kofi@example.com" and number in subject
    assert "2 x Mug in Night Bus" in words
    assert f"/orders/{number}" in words
    assert "no money moves" in words
    letters.send_due(session)
    assert len(post) == 1


def test_an_email_that_fails_is_sent_later(paid, session, monkeypatch):
    def fail(*_):
        raise OSError("no answer")

    monkeypatch.setattr(mail, "post", fail)
    assert letters.send_due(session) is True
    sent = []
    monkeypatch.setattr(mail, "post", lambda *email: sent.append(email))
    # Not at once, so a broken service is not hammered.
    assert letters.send_due(session) is True and not sent
    make_due(session)
    assert letters.send_due(session) is False and len(sent) == 1


def test_emails_are_given_up_and_cleared_in_time(paid, session, post):
    session.execute(
        update(models.Letter).values(
            created_at=func.now() - letters.TOO_LATE - timedelta(hours=1)
        )
    )
    assert letters.send_due(session) is False and not post
    session.execute(
        update(models.Letter).values(
            created_at=func.now() - letters.KEEP_SENT - timedelta(hours=1)
        )
    )
    letters.send_due(session)
    assert subjects(session) == []


def test_nothing_is_tried_without_a_way_to_send(paid, session, monkeypatch):
    monkeypatch.setattr(mail, "can_send", lambda: False)
    assert letters.send_due(session) is False
    assert session.scalar(select(models.Letter.tries)) == 0


def test_the_parcel_can_be_followed(paid, hire, session, post):
    person, number = paid
    packer = hire("packer")
    go(packer, number, "paid", "packed")
    sent = packer.do(
        "POST",
        f"/orders/{number}/move",
        seen="packed",
        to="sent",
        courier="Kwik Riders",
        tracking="KR-1",
    )
    assert sent.is_success, sent.text
    order = person.see(number)
    assert (order["courier"], order["tracking"]) == ("Kwik Riders", "KR-1")
    assert order["steps"]["sent"] and not order["steps"]["delivered"]
    # News of a parcel waits, in case the step was a mistake.
    letters.send_due(session)
    assert [subject for _, subject, _ in post] == [
        f"We have your order {number}"
    ]
    assert go(packer, number, "sent", "packed").is_success
    order = person.see(number)
    assert order["courier"] == "" and order["steps"]["sent"] is None
    assert subjects(session) == [f"We have your order {number}"]


def test_news_goes_out_after_the_wait(delivered, session, post):
    _, number, _ = delivered
    make_due(session)
    letters.send_due(session)
    assert [subject for _, subject, _ in post] == [
        f"We have your order {number}",
        f"Your order {number} is on its way",
        f"Your order {number} was delivered",
    ]


# Cancelling


def test_a_shopper_cancels_before_packing(paid, session, bank):
    person, number = paid
    stock = on_hand(session)
    assert person.see(number)["can_cancel"]
    assert person.post(f"/orders/{number}/cancel").status_code == 204
    order = person.see(number)
    assert order["status"] == "cancelled" and not order["can_cancel"]
    assert on_hand(session) == stock + 2
    assert given_back(bank, number) == [order["total"]]
    assert statuses(person, number) == ["sent"]
    assert f"Your order {number} is cancelled" in subjects(session)
    assert person.post(f"/orders/{number}/cancel").status_code == 409
    assert adds_up(session) and check_stock.differences(session) == []


def test_a_packed_order_is_past_cancelling(paid, hire, session):
    person, number = paid
    go(hire("packer"), number, "paid", "packed")
    assert not person.see(number)["can_cancel"]
    refused = person.post(f"/orders/{number}/cancel")
    assert refused.status_code == 409


def test_an_owner_calls_an_order_off(paid, hire, session, bank):
    person, number = paid
    owner = hire("owner")
    go(owner, number, "paid", "packed")
    path = f"/orders/{number}/cancel"
    assert owner.do("POST", path, reason="no").status_code == 422
    answer = owner.do("POST", path, reason="The printer broke down")
    assert answer.status_code == 204, answer.text
    order = owner.get(f"/orders/{number}")
    assert (order["status"], order["left"]) == ("cancelled", 0)
    assert person.see(number)["refunds"][0]["reason"] == (
        "The printer broke down"
    )
    assert adds_up(session)


# Part refunds


def test_parts_add_up_to_no_more_than_was_paid(
    delivered,
    hire,
    session,
    bank,
):
    person, number, _ = delivered
    owner = hire("owner")
    total = person.see(number)["total"]
    assert give_back(owner, number, 500).status_code == 204
    assert give_back(owner, number, 500).status_code == 204
    assert given_back(bank, number) == [500, 500]
    assert len(set(bank.refunds)) == 2
    too_much = give_back(owner, number, total - 999)
    assert "At most" in problems(too_much)["amount"]
    # An old page must not refund twice.
    stale = give_back(owner, number, 500, seen=total)
    assert "Another refund" in problems(stale)["form"]
    assert give_back(owner, number, total - 1000).status_code == 204
    assert owner.get(f"/orders/{number}")["left"] == 0
    assert adds_up(session)


def test_the_message_marks_the_right_refund(
    delivered,
    hire,
    client,
    session,
    bank,
):
    person, number, _ = delivered
    owner = hire("owner")
    give_back(owner, number, 500)
    give_back(owner, number, 500)
    first, second = bank.refunds
    news = {"transaction_reference": number, "amount": 500}
    tell(client, "refund.processed", refund_reference=second, **news)
    assert statuses(person, number) == ["sent", "done"]
    # Without a name, the amount has to do, and twice is once.
    tell(client, "refund.processed", **news)
    tell(client, "refund.processed", **news)
    assert statuses(person, number) == ["done", "done"]


def test_a_failed_refund_is_tried_again_under_a_new_name(
    delivered,
    hire,
    client,
    session,
    bank,
):
    person, number, _ = delivered
    owner = hire("owner")
    give_back(owner, number, 500)
    (first,) = bank.refunds
    tell(
        client,
        "refund.failed",
        transaction_reference=number,
        refund_reference=first,
        amount=500,
    )
    assert statuses(person, number) == ["failed"]
    assert owner.get("/home")["refunds_stuck"] == 1
    assert owner.get("/refunds") == [
        {"number": number, "amount": 500, "failed": True}
    ]
    refund_id = owner.get(f"/orders/{number}")["refunds"][0]["id"]
    again = f"/orders/{number}/refunds/{refund_id}/again"
    # The stand-in remembers the first, so give it room for another.
    assert owner.do("POST", again).status_code == 204
    assert owner.do("POST", again).status_code == 409
    assert len(bank.refunds) == 2
    assert statuses(person, number) == ["sent"]
    assert owner.get("/refunds") == []


def test_a_refund_nobody_answers_is_shown_to_the_owner(
    paid,
    hire,
    session,
    monkeypatch,
):
    person, number = paid
    owner = hire("owner")

    def fail(*_):
        raise OSError("no answer")

    monkeypatch.setattr(refunds.paystack, "refund", fail)
    person.post(f"/orders/{number}/cancel")
    assert statuses(person, number) == ["waiting"]
    session.execute(update(models.Refund).values(tries=refunds.STUCK))
    assert owner.get("/refunds")[0]["failed"] is False


# Returns


def test_a_return_from_asking_to_refund(delivered, session, bank):
    person, number, packer = delivered
    order = person.see(number)
    assert order["returnable"] == [
        {"line": order["lines"][0]["id"], "most": 2}
    ]
    stock = on_hand(session)
    assert ask(person, number).status_code == 204
    assert person.see(number)["returnable"] == []
    assert ask(person, number, 1).status_code == 409
    assert packer.get("/home")["returns_asked"] == 1
    assert packer.get("/returns")["returns"][0]["number"] == number
    # Nothing is refunded or restocked for a promise.
    assert arrived(packer, number, 2, 0).status_code == 409
    assert answer_return(packer, number).status_code == 204
    assert answer_return(packer, number).status_code == 409
    assert packer.get(f"/orders/{number}")["address"]
    assert given_back(bank, number) == []
    assert "more" in problems(arrived(packer, number, 2, 1))["form"]
    assert arrived(packer, number, 1, 1).status_code == 204
    assert arrived(packer, number, 1, 1).status_code == 409
    assert on_hand(session) == stock + 1
    assert given_back(bank, number) == [2 * PRICE]
    history = [
        (move.reason.value, move.change)
        for move in session.scalars(
            select(models.StockMovement)
            .where(models.StockMovement.order_id.is_not(None))
            .order_by(models.StockMovement.id)
        )
    ]
    assert history == [("sold", -2), ("returned", 2), ("damaged", -1)]
    assert adds_up(session) and check_stock.differences(session) == []
    assert person.see(number)["returnable"] == []
    assert packer.get("/home")["returns_coming"] == 0


def test_only_what_is_left_can_be_returned_next(delivered, session):
    person, number, packer = delivered
    ask(person, number, 1, reason="changed_mind", note="")
    answer_return(packer, number)
    arrived(packer, number, 1, 0)
    assert person.see(number)["returnable"][0]["most"] == 1
    assert ask(person, number, 2).status_code == 409
    assert ask(person, number, 1).status_code == 204


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"note": "  "}, "note"),
        ({"lines": []}, "lines"),
        ({"lines": [{"line": 0, "quantity": 1}]}, "lines"),
        ({"reason": "bored"}, "reason"),
    ],
)
def test_a_return_must_make_sense(delivered, changes, field):
    person, number, _ = delivered
    answer = ask(person, number, **changes)
    assert field in problems(answer), answer.text


def test_more_than_was_bought_cannot_come_back(delivered):
    person, number, _ = delivered
    assert "more than" in problems(ask(person, number, 3))["lines"]


def test_returns_end_after_two_weeks(delivered, session):
    person, number, _ = delivered
    session.execute(
        update(models.Order).values(
            delivered_at=func.now() - timedelta(days=15)
        )
    )
    assert person.see(number)["return_until"] is None
    assert ask(person, number).status_code == 409


def test_nothing_returns_before_it_arrives(paid):
    person, number = paid
    assert person.see(number)["returnable"] == []
    assert ask(person, number).status_code == 409


def test_a_refused_or_withdrawn_return_can_be_asked_again(delivered):
    person, number, packer = delivered
    ask(person, number)
    assert answer_return(packer, number, agree=False).status_code == 204
    order = person.see(number)
    assert order["returns"][0]["status"] == "refused"
    assert order["returns"][0]["answer"] == "Thank you for telling us."
    assert ask(person, number).status_code == 204
    one = person.see(number)["returns"][-1]["id"]
    withdraw = f"/orders/{number}/returns/{one}/withdraw"
    assert person.post(withdraw).status_code == 204
    assert person.post(withdraw).status_code == 409
    assert ask(person, number).status_code == 204


def test_a_delivery_with_a_return_is_not_undone(delivered):
    person, number, packer = delivered
    ask(person, number)
    assert packer.get(f"/orders/{number}")["back"] is None
    assert go(packer, number, "delivered", "sent").status_code == 409


def test_a_return_never_refunds_more_than_is_left(
    delivered,
    hire,
    session,
    bank,
):
    person, number, packer = delivered
    owner = hire("owner")
    total = person.see(number)["total"]
    give_back(owner, number, total - PRICE)
    ask(person, number)
    answer_return(packer, number)
    assert arrived(packer, number, 2, 0).status_code == 204
    assert given_back(bank, number) == [total - PRICE, PRICE]
    assert adds_up(session)


def test_strangers_cannot_touch_a_return(delivered, shopper):
    person, number, _ = delivered
    ask(person, number)
    one = person.see(number)["returns"][0]["id"]
    other = shopper("esi")
    path = f"/orders/{number}/returns"
    assert other.post(f"{path}/{one}/withdraw").status_code == 404
    form = {"reason": "changed_mind", "lines": []}
    assert other.post(path, **form).status_code == 404
    # Nor can one be moved to another order.
    mine = other.start()
    wrong = f"/orders/{mine}/returns/{one}/withdraw"
    assert other.post(wrong).status_code == 404


def test_deleting_the_account_takes_the_words_too(delivered, session):
    person, number, packer = delivered
    ask(person, number)
    assert person.post("/account/delete", password=PASSWORD).is_success
    session.expire_all()
    one = session.scalars(select(models.Return)).one()
    assert (one.status.value, one.note) == ("withdrawn", "")
    assert subjects(session) == []
    assert adds_up(session)


def test_the_money_check_sees_a_missing_return_refund(delivered, session):
    person, number, packer = delivered
    ask(person, number)
    answer_return(packer, number)
    arrived(packer, number, 2, 0)
    session.execute(delete(models.Refund))
    session.expire_all()
    assert check_money.check(session)[1] == [
        f"{number}: a return was not refunded in full"
    ]


# These use real connections at the same moment.


def bought(engine, account_id: int, bank) -> str:
    with Session(engine) as session:
        number = buy(session, account_id)
        bank.pay(number)
        payments.settle(session, number)
    return number


def test_two_refunds_at_the_same_moment_become_one(
    engine,
    crowd,
    bank,
    monkeypatch,
):
    number = bought(engine, crowd[0], bank)
    lock = orders.lock

    def lock_and_wait(*about):
        order = lock(*about)
        # Without the lock, both would now see the same money left.
        time.sleep(0.1)
        return order

    monkeypatch.setattr(orders, "lock", lock_and_wait)
    with Session(engine) as session:
        total = session.scalar(select(models.Order.total_pesewas))
    form = GiveBack(amount=total, reason=WHY, seen=total)

    def refund(session, _) -> bool:
        me = session.get(models.Account, crowd[1])
        packing.refund(session, me, number, form)
        return True

    try:
        assert sorted(together(engine, refund, [1, 2, 3, 4]), key=bool) == [
            None,
            None,
            None,
            True,
        ]
        with Session(engine) as session:
            assert adds_up(session)
    finally:
        tidy_log(engine)


def test_cancelling_and_packing_cannot_both_win(
    engine,
    crowd,
    bank,
    monkeypatch,
):
    number = bought(engine, crowd[0], bank)
    lock = orders.lock

    def lock_and_wait(*about):
        order = lock(*about)
        time.sleep(0.1)
        return order

    monkeypatch.setattr(orders, "lock", lock_and_wait)

    def act(session, who: str) -> str:
        if who == "shopper":
            account = session.get(models.Account, crowd[0])
            orders.cancel(session, account, number)
        else:
            me = session.get(models.Account, crowd[1])
            form = packing.staff_schemas.Move(seen="paid", to="packed")
            packing.move(session, me, number, form)
        return who

    try:
        (winner,) = filter(None, together(engine, act, ["shopper", "staff"]))
        with Session(engine) as session:
            status = session.scalar(select(models.Order.status))
            assert (
                status
                == {
                    "shopper": OrderStatus.CANCELLED,
                    "staff": OrderStatus.PACKED,
                }[winner]
            )
            assert adds_up(session)
    finally:
        tidy_log(engine)


def tidy_log(engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE activity"))
