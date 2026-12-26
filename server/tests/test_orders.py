"""The checkout: orders, held stock, payments and refunds.

Paystack is played by scripts/fake_paystack.py, over real HTTP, so the
code that talks to it runs too.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Thread

import pytest
from scripts.fake_paystack import KEY, Paystack, sign
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import (
    check_money,
    models,
    orders,
    payments,
    paystack,
    refunds,
    saved,
    schemas,
)
from app.models import OrderStatus
from app.problems import ShopperError
from app.settings import get_settings
from tests.test_accounts import ADDRESS, PASSWORD, join_up  # noqa: F401
from tests.test_api import set_stock

MUG, BIG_MUG = "MUG-NIGHT-BUS-300ML", "MUG-NIGHT-BUS-450ML"


@pytest.fixture
def bank(monkeypatch):
    server = Paystack()
    Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    monkeypatch.setattr(get_settings(), "paystack_secret_key", KEY)
    monkeypatch.setattr(get_settings(), "paystack_url", server.url)
    monkeypatch.setattr(get_settings(), "mail_to_log", True)
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def shopper(client, session, bank, join_up):  # noqa: F811
    """Return a function that makes a shopper who is ready to pay."""

    def make(name: str = "ama", **wanted: int) -> "Shopper":
        person = Shopper(client, join_up(name))
        session.execute(update(models.Account).values(confirmed_at=func.now()))
        client.post("/api/addresses", json=ADDRESS, headers=person.headers)
        person.add(MUG, wanted.get("mugs", 1))
        return person

    set_stock(session, MUG, 5)
    set_stock(session, BIG_MUG, 5)
    return make


class Shopper:
    def __init__(self, client, headers) -> None:
        self.client = client
        self.headers = headers

    def get(self, path: str):
        return self.client.get(f"/api{path}", headers=self.headers)

    def post(self, path: str, **body: object):
        return self.client.post(f"/api{path}", json=body, headers=self.headers)

    def add(self, sku: str, quantity: int = 1) -> None:
        answer = self.post("/basket/lines", sku=sku, quantity=quantity)
        assert answer.is_success, answer.text

    def order(self, **changes: object):
        page = self.get("/checkout").json()
        form = {
            "address_id": page["address_id"],
            "delivery": page["delivery"],
            "total": page["total"],
            **changes,
        }
        return self.post("/orders", **form)

    def start(self) -> str:
        answer = self.order()
        assert answer.status_code == 201, answer.text
        return answer.json()["number"]

    def see(self, number: str) -> dict:
        return self.get(f"/orders/{number}").json()

    def lines(self) -> dict[str, int]:
        lines = self.get("/basket").json()["lines"]
        return {line["sku"]: line["quantity"] for line in lines}


def on_hand(session, sku: str = MUG) -> int:
    session.expire_all()
    return session.scalar(
        select(models.Variant.on_hand).where(models.Variant.sku == sku)
    )


def end_hold(session) -> None:
    session.execute(
        update(models.Order).values(
            hold_until=func.now() - timedelta(seconds=1)
        )
    )
    session.expire_all()


def problem(answer) -> str:
    return next(iter(answer.json()["problems"].values()))


def state(order: dict) -> str:
    """Return how an order's only refund is going."""
    (refund,) = order["refunds"]
    return refund["status"]


def given_back(bank, number: str) -> list[int]:
    return [
        refund["amount"]
        for refund in bank.refunds.values()
        if refund["transaction"] == number
    ]


def adds_up(session) -> bool:
    session.expire_all()
    return check_money.check(session)[1] == []


def tell(
    client, event: str, signature: str | bytes | None = None, **data: object
):
    body = json.dumps({"event": event, "data": data}).encode()
    return client.post(
        "/api/paystack",
        content=body,
        headers={"X-Paystack-Signature": signature or sign(body)},
    )


def test_a_whole_purchase(shopper, session, bank):
    ama = shopper(mugs=2)
    number = ama.start()
    order = ama.see(number)
    assert order["status"] == "awaiting_payment"
    assert order["pay_url"] == f"{bank.url}/pay/{number}"
    assert on_hand(session) == 5
    assert ama.lines() == {MUG: 2}

    ama.add(BIG_MUG)
    bank.pay(number)
    order = ama.see(number)
    assert order["status"] == "paid"
    assert order["pay_url"] is None
    assert order["total"] == order["items"] + order["delivery_price"]
    assert on_hand(session) == 3
    # The big mug was added after paying, so it stays.
    assert ama.lines() == {BIG_MUG: 1}
    assert [o["number"] for o in ama.get("/orders").json()] == [number]
    assert adds_up(session)


def test_paystack_is_told_the_real_amount(shopper, bank):
    ama = shopper(mugs=2)
    number = ama.start()
    sent = bank.payments[number]
    assert sent["amount"] == ama.see(number)["total"]
    assert sent["currency"] == "GHS"
    assert sent["callback_url"].endswith(f"/orders/{number}")


def test_a_hold_keeps_items_from_other_shoppers(shopper, session):
    ama, kofi = shopper("ama", mugs=4), shopper("kofi", mugs=1)
    ama.start()
    # Ama still sees her own four as free. Kofi can have one.
    assert ama.get("/basket").json()["ready"]
    assert kofi.get("/basket").json()["ready"]
    more = kofi.post("/basket/lines", sku=MUG, quantity=3).json()
    assert more["message"] == "We only have 1 left."
    page = kofi.get("/products/mug-night-bus").json()
    assert [v["left"] for v in page["variants"] if v["sku"] == MUG] == [1]

    end_hold(session)
    assert kofi.post("/basket/lines", sku=MUG, quantity=3).json() == {
        "message": None,
        "new_key": None,
    }


def test_the_last_one_goes_to_one_shopper(shopper, session):
    ama, kofi = shopper("ama"), shopper("kofi")
    set_stock(session, MUG, 1)
    ama.start()
    refused = kofi.order()
    assert refused.status_code == 409
    assert "no longer available" in problem(refused)


def test_the_page_cannot_choose_the_price(shopper, session):
    ama = shopper()
    refused = ama.order(total=1)
    assert refused.status_code == 409
    assert "total has changed" in problem(refused)
    assert session.scalar(select(func.count(models.Order.id))) == 0
    assert "deliver" in problem(ama.order(delivery="by-moon"))


def test_delivery_depends_on_the_region(shopper):
    ama = shopper()
    page = ama.get("/checkout").json()
    assert [w["slug"] for w in page["ways"]] == ["standard", "next-day"]
    ama.post("/addresses", **{**ADDRESS, "region": "Volta"})
    far = page["addresses"][0]["id"] + 1
    page = ama.get(f"/checkout?address_id={far}&delivery=next-day").json()
    assert [w["price"] for w in page["ways"]] == [3500]
    assert page["total"] == page["basket"]["subtotal"] + 3500
    refused = ama.order(address_id=far, delivery="next-day")
    assert refused.status_code == 409


def test_an_order_needs_a_confirmed_email(shopper, session):
    ama = shopper()
    session.execute(update(models.Account).values(confirmed_at=None))
    session.expire_all()
    refused = ama.order()
    assert refused.status_code == 403
    assert problem(refused) == "Confirm your email first."


@pytest.mark.parametrize("key", ["", "sk_live_real_money", "pk_test_x"])
def test_only_a_test_key_opens_the_checkout(shopper, monkeypatch, key):
    ama = shopper()
    monkeypatch.setattr(get_settings(), "paystack_secret_key", key)
    assert ama.get("/checkout").json()["open"] is False
    assert problem(ama.order()) == "The checkout is not open yet."


def test_nobody_reaches_another_persons_order(shopper, client):
    ama, kofi = shopper("ama"), shopper("kofi")
    number = ama.start()
    assert kofi.get(f"/orders/{number}").status_code == 404
    assert kofi.post(f"/orders/{number}/cancel").status_code == 404
    assert kofi.get("/orders").json() == []
    theirs = ama.get("/checkout").json()["address_id"]
    assert kofi.order(address_id=theirs).status_code == 404
    for path in ("/api/checkout", "/api/orders", f"/api/orders/{number}"):
        assert client.get(path).status_code == 401


def test_cancelling_frees_the_items(shopper, session, bank):
    ama, kofi = shopper("ama"), shopper("kofi")
    set_stock(session, MUG, 1)
    number = ama.start()
    assert ama.post(f"/orders/{number}/cancel").status_code == 204
    assert ama.see(number)["status"] == "cancelled"
    assert ama.post(f"/orders/{number}/cancel").status_code == 409
    assert kofi.order().status_code == 201


def test_paying_for_a_cancelled_order_is_refunded(shopper, session, bank):
    ama = shopper()
    number = ama.start()
    ama.post(f"/orders/{number}/cancel")
    bank.pay(number)
    order = ama.see(number)
    assert (order["status"], state(order)) == ("cancelled", "sent")
    assert len(bank.refunds) == 1
    assert on_hand(session) == 5
    assert adds_up(session)


def test_a_second_checkout_replaces_the_first(shopper, session, bank):
    ama = shopper(mugs=5)
    first, second = ama.start(), ama.start()
    assert ama.see(first)["status"] == "cancelled"
    bank.pay(first)
    bank.pay(second)
    assert ama.see(second)["status"] == "paid"
    assert state(ama.see(first)) == "sent"
    assert on_hand(session) == 0
    assert adds_up(session)


def test_nobody_pays_twice_when_the_news_is_slow(shopper, bank):
    ama = shopper()
    number = ama.start()
    bank.pay(number)
    refused = ama.order()
    assert number in problem(refused)
    assert ama.see(number)["status"] == "paid"


def test_a_late_payment_gets_items_that_are_left(shopper, session, bank):
    ama = shopper()
    number = ama.start()
    end_hold(session)
    assert ama.see(number)["status"] == "expired"
    bank.pay(number)
    assert ama.see(number)["status"] == "paid"
    assert on_hand(session) == 4
    assert adds_up(session)


def test_a_late_payment_for_sold_items_is_refunded(shopper, session, bank):
    ama, kofi = shopper("ama"), shopper("kofi")
    set_stock(session, MUG, 1)
    late = ama.start()
    end_hold(session)
    bank.pay(kofi.start())
    bank.pay(late)
    # Kofi holds the last mug but has not come back yet.
    order = ama.see(late)
    assert (order["status"], state(order)) == ("expired", "sent")
    assert on_hand(session) == 1
    tell(ama.client, "refund.processed", transaction_reference=late)
    assert state(ama.see(late)) == "done"
    assert adds_up(session)


def test_a_wrong_amount_is_refunded(shopper, session, bank):
    ama = shopper()
    number = ama.start()
    bank.pay(number, amount=100)
    order = ama.see(number)
    assert (order["status"], state(order)) == ("expired", "sent")
    assert given_back(bank, number) == [100]
    assert adds_up(session)


def test_messages_from_paystack(shopper, client, session, bank):
    ama = shopper()
    number = ama.start()
    # A signed message is only a hint. Paystack has the last word.
    assert tell(client, "charge.success", reference=number).is_success
    assert ama.see(number)["status"] == "awaiting_payment"
    bank.pay(number)
    for _ in range(3):
        assert tell(client, "charge.success", reference=number).is_success
    assert on_hand(session) == 4
    assert tell(client, "charge.success", reference="DT-OTHER").is_success
    assert tell(client, "transfer.success").is_success


def test_forged_messages_are_refused(shopper, client, session, bank):
    number = shopper().start()
    bank.pay(number)
    for signature in ("0" * 128, b"\xe9"):
        answer = tell(client, "charge.success", signature)
        assert answer.status_code == 401
    assert client.post("/api/paystack", content=b"{}").status_code == 401
    assert on_hand(session) == 5
    for body in (b"no", b"[]"):
        answer = client.post(
            "/api/paystack",
            content=body,
            headers={"X-Paystack-Signature": sign(body)},
        )
        assert answer.status_code == 400


def test_paystack_repeats_a_message_we_could_not_check(shopper, client, bank):
    ama = shopper()
    number = ama.start()
    bank.pay(number)
    bank.is_down = True
    assert tell(client, "charge.success", reference=number).status_code == 503
    # The order page still opens.
    assert ama.see(number)["status"] == "awaiting_payment"
    bank.is_down = False
    assert tell(client, "charge.success", reference=number).is_success
    assert ama.see(number)["status"] == "paid"


def test_an_outage_holds_nothing(shopper, session, bank):
    ama = shopper(mugs=5)
    bank.is_down = True
    refused = ama.order()
    assert refused.status_code == 503
    assert "You have not paid" in problem(refused)
    waiting = models.Order.status == OrderStatus.AWAITING_PAYMENT
    assert not session.scalar(select(func.count()).where(waiting))
    bank.is_down = False
    assert ama.order().status_code == 201


def test_catching_up_after_lost_messages(shopper, session, bank):
    ama, kofi = shopper("ama"), shopper("kofi")
    paid, unpaid = ama.start(), kofi.start()
    bank.pay(paid)
    end_hold(session)
    assert payments.catch_up(session) is True
    assert ama.see(paid)["status"] == "paid"
    status = select(models.Order.status).where(models.Order.number == unpaid)
    assert session.scalar(status) == "expired"
    session.execute(
        update(models.Payment).values(
            created_at=func.now() - payments.KEEP_ASKING
        )
    )
    assert payments.catch_up(session) is False


def test_a_refund_survives_an_outage(shopper, session, bank, monkeypatch):
    ama = shopper()
    number = ama.start()
    ama.post(f"/orders/{number}/cancel")
    bank.pay(number)

    def fail(*_):
        raise OSError("no answer")

    with monkeypatch.context() as broken:
        broken.setattr(paystack, "refund", fail)
        assert state(ama.see(number)) == "waiting"
    # Not due again yet.
    refunds.send_due(session)
    assert not bank.refunds
    session.execute(
        update(models.Refund).values(
            tried_at=func.now() - timedelta(minutes=5)
        )
    )
    payments.catch_up(session)
    assert state(ama.see(number)) == "sent"
    # A second try that Paystack has already seen pays nothing more.
    reference = next(iter(bank.refunds))
    paystack.refund(number, bank.payments[number]["amount"], reference)
    assert len(bank.refunds) == 1


def test_old_orders_never_change(shopper, session, bank):
    ama = shopper()
    number = ama.start()
    before = ama.see(number)
    session.execute(
        update(models.Variant)
        .where(models.Variant.sku == MUG)
        .values(price_pesewas=1)
    )
    session.execute(update(models.Pattern).values(name="Other"))
    ama.client.put(
        f"/api/addresses/{ama.get('/checkout').json()['address_id']}",
        json={**ADDRESS, "town": "Tema"},
        headers=ama.headers,
    )
    session.expire_all()
    assert ama.see(number) == before


def test_a_deleted_account_leaves_a_nameless_sale(shopper, session, bank):
    ama = shopper(mugs=1)
    paid = ama.start()
    bank.pay(paid)
    ama.see(paid)
    ama.add(MUG)
    unpaid = ama.start()
    gone = ama.post("/account/delete", password=PASSWORD)
    assert gone.status_code == 204, gone.text
    session.expire_all()
    for order in session.scalars(select(models.Order)):
        kept = [getattr(order, name) for name in (*ADDRESS,)]
        assert kept[:-1] == [""] * 5
        assert order.account_id is None
    bank.pay(unpaid)
    payments.settle(session, unpaid)
    assert given_back(bank, unpaid)
    assert adds_up(session)


def test_checkouts_are_limited(shopper):
    ama = shopper()
    answers = [ama.order().status_code for _ in range(21)]
    assert answers == [201] * 20 + [429]


def test_the_money_check_notices(shopper, session, bank):
    ama = shopper()
    number = ama.start()
    bank.pay(number)
    ama.see(number)
    assert adds_up(session)
    session.execute(update(models.Payment).values(paid_pesewas=1))
    assert not adds_up(session)


def test_the_database_refuses_a_second_sale(shopper, session, bank):
    ama = shopper()
    number = ama.start()
    bank.pay(number)
    ama.see(number)
    sale = session.scalars(
        select(models.StockMovement).where(
            models.StockMovement.order_id.is_not(None)
        )
    ).one()
    session.add(
        models.StockMovement(
            variant_id=sale.variant_id,
            order_id=sale.order_id,
            change=-1,
            reason=models.StockReason.SOLD,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


# These use real connections at the same moment, so they save real rows
# and tidy up after themselves.


@pytest.fixture
def crowd(engine, bank):
    """Return ten shoppers who all want the last three mugs."""
    with Session(engine) as session:
        before = on_hand(session)
        set_stock(session, MUG, 3)
        session.commit()
        mug = session.scalar(
            select(models.Variant.id).where(models.Variant.sku == MUG)
        )
        people = []
        for i in range(10):
            account = models.Account(
                email=f"crowd-{i}@example.com",
                password_hash="none",
                confirmed_at=func.now(),
            )
            session.add(account)
            session.flush()
            basket = models.Basket(account_id=account.id)
            session.add(basket)
            session.flush()
            session.add(
                models.BasketLine(
                    basket_id=basket.id,
                    variant_id=mug,
                    quantity=1,
                    price_seen=1,
                )
            )
            saved.add_address(session, account, schemas.AddressIn(**ADDRESS))
            people.append(account.id)
    yield people
    with engine.begin() as connection:
        # Stock history cannot be deleted, so step around its guard.
        connection.execute(
            text("ALTER TABLE stock_movement DISABLE TRIGGER USER")
        )
        connection.execute(
            delete(models.StockMovement).where(
                models.StockMovement.order_id.is_not(None)
            )
        )
        connection.execute(
            text("ALTER TABLE stock_movement ENABLE TRIGGER USER")
        )
        for table in (
            models.Letter,
            models.Refund,
            models.ReturnLine,
            models.Return,
            models.Payment,
            models.OrderLine,
            models.Order,
            models.Basket,
            models.Account,
            models.Attempt,
        ):
            connection.execute(delete(table))
        connection.execute(text("ALTER TABLE variant DISABLE TRIGGER USER"))
        connection.execute(
            text(
                "UPDATE variant SET on_hand = (SELECT sum(change) FROM "
                "stock_movement WHERE variant_id = variant.id)"
            )
        )
        connection.execute(text("ALTER TABLE variant ENABLE TRIGGER USER"))
    with Session(engine) as session, session.begin():
        set_stock(session, MUG, before)


def together(engine, work, things: list) -> list:
    """Run work on every thing at the same moment."""
    ready = Barrier(len(things))

    def run(thing):
        with Session(engine) as session:
            ready.wait()
            try:
                return work(session, thing)
            except ShopperError:
                return None

    with ThreadPoolExecutor(len(things)) as pool:
        return list(pool.map(run, things))


def buy(session, account_id: int) -> str:
    account = session.get(models.Account, account_id)
    page = orders.quote(session, account, None, None)
    form = schemas.OrderIn(
        address_id=page.address_id, delivery=page.delivery, total=page.total
    )
    return payments.start(session, account, form).number


@pytest.fixture
def slowly(monkeypatch):
    """Pause between counting the stock and using the count.

    Without a lock, everybody would count the same stock in the pause.
    """
    count = orders.lock_stock

    def count_and_pause(*about):
        free = count(*about)
        time.sleep(0.1)
        return free

    monkeypatch.setattr(orders, "lock_stock", count_and_pause)


def test_a_crowd_cannot_buy_more_than_there_is(engine, crowd, bank, slowly):
    numbers = [n for n in together(engine, buy, crowd) if n]
    assert len(numbers) == 3
    for number in numbers:
        bank.pay(number)
    # Each payment is reported five times at once.
    together(engine, payments.settle, numbers * 5)
    with Session(engine) as session:
        assert on_hand(session) == 0
        paid = models.Order.status == OrderStatus.PAID
        assert session.scalar(select(func.count()).where(paid)) == 3
        assert adds_up(session)


def test_late_payments_race_for_what_is_left(engine, crowd, bank, slowly):
    """Holds end one after another, and then everybody pays at once."""
    numbers = []
    for account_id in crowd:
        with Session(engine) as session:
            numbers.append(buy(session, account_id))
            end_hold(session)
            session.commit()
    for number in numbers:
        bank.pay(number)
    together(engine, payments.settle, numbers)
    with Session(engine) as session:
        assert on_hand(session) == 0
        assert len(bank.refunds) == 7
        assert adds_up(session)


def test_one_account_holds_one_order(engine, crowd, bank):
    together(engine, buy, crowd[:1] * 4)
    with Session(engine) as session:
        waiting = models.Order.status == OrderStatus.AWAITING_PAYMENT
        assert session.scalar(select(func.count()).where(waiting)) == 1
