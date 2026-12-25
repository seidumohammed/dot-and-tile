"""Baskets, and joining a guest's basket to an account."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app import accounts, baskets, models
from app.problems import ShopperError
from tests.test_api import set_stock

MUG, BIG_MUG = "MUG-NIGHT-BUS-300ML", "MUG-NIGHT-BUS-450ML"
PASSWORD = "kite lane tile street"


@pytest.fixture(autouse=True)
def plenty(request):
    """Give both mugs plenty of stock in tests that use the client."""
    if "session" in request.fixturenames:
        session = request.getfixturevalue("session")
        set_stock(session, MUG, 20)
        set_stock(session, BIG_MUG, 20)


@pytest.fixture
def shop(client):
    return Shop(client)


class Shop:
    """A browser that keeps the shop's two secrets."""

    def __init__(self, client) -> None:
        self.client = client
        self.headers: dict[str, str] = {}

    def add(self, sku: str, quantity: int = 1, **extra: object):
        answer = self.client.post(
            "/api/basket/lines",
            json={"sku": sku, "quantity": quantity, **extra},
            headers=self.headers,
        )
        if answer.is_success and answer.json()["new_key"]:
            self.headers["X-Basket"] = answer.json()["new_key"]
        return answer

    def enter(self, path: str) -> None:
        answer = self.client.post(
            path,
            json={"email": "ama@example.com", "password": PASSWORD},
            headers=self.headers,
        )
        assert answer.status_code == 201, answer.text
        self.headers = {"X-Session": answer.json()["key"]}

    def basket(self) -> dict:
        return self.client.get("/api/basket", headers=self.headers).json()

    def held(self) -> dict[str, int]:
        return {x["sku"]: x["quantity"] for x in self.basket()["lines"]}

    def count(self) -> int:
        answer = self.client.get("/api/me", headers=self.headers)
        return answer.json()["basket_count"]


def test_looking_does_not_create_a_basket(shop, session):
    assert shop.basket() == {
        "lines": [],
        "subtotal": 0,
        "ready": False,
        "can_check_out": False,
    }
    assert session.scalar(select(func.count(models.Basket.id))) == 0


def test_a_guest_fills_a_basket(shop):
    shop.add(MUG)
    shop.add(BIG_MUG, 2)
    shop.add(MUG)
    assert shop.held() == {MUG: 2, BIG_MUG: 2}
    assert shop.count() == 4
    basket = shop.basket()
    assert basket["subtotal"] == 2 * 6000 + 2 * 7500
    assert basket["ready"] is True


def test_a_price_from_the_browser_is_ignored(shop):
    shop.add(MUG, price=1, price_seen=1)
    [line] = shop.basket()["lines"]
    assert line["total"] == 6000
    assert line["old_price"] is None


def test_a_key_opens_only_its_own_basket(shop, client):
    shop.add(MUG)
    other = Shop(client)
    other.add(BIG_MUG)
    assert shop.headers != other.headers
    assert shop.held() == {MUG: 1}
    assert other.held() == {BIG_MUG: 1}
    stranger = Shop(client)
    stranger.headers = {"X-Basket": "a guess"}
    assert stranger.held() == {}


def test_the_stored_hash_does_not_open_the_basket(shop, session):
    shop.add(MUG)
    stored = session.scalar(select(models.Basket.guest_key_hash))
    shop.headers = {"X-Basket": stored}
    assert shop.held() == {}


def test_quantities_are_limited(shop, session):
    answer = shop.add(MUG, 9).json()
    assert "up to 5" in answer["message"]
    assert shop.held() == {MUG: 5}
    set_stock(session, BIG_MUG, 3)
    answer = shop.add(BIG_MUG, 9).json()
    assert "only have 3" in answer["message"]
    assert shop.held() == {MUG: 5, BIG_MUG: 3}


def test_asking_for_more_never_reveals_the_stock(client, session):
    def ask_for_100(stock: int) -> tuple[str, list[dict]]:
        set_stock(session, MUG, stock)
        shop = Shop(client)
        message = shop.add(MUG, 100).json()["message"]
        return message, shop.basket()["lines"]

    assert ask_for_100(7) == ask_for_100(700)


def test_changing_and_removing(shop):
    shop.add(MUG)
    path = f"/api/basket/lines/{MUG}"
    shop.client.put(path, json={"quantity": 3}, headers=shop.headers)
    assert shop.held() == {MUG: 3}
    zero = shop.client.put(path, json={"quantity": 0}, headers=shop.headers)
    assert zero.status_code == 422
    for _ in range(2):
        gone = shop.client.delete(path, headers=shop.headers)
        assert gone.status_code == 204
    assert shop.held() == {}


def test_sold_out_and_hidden_things_cannot_be_added(shop, session):
    set_stock(session, MUG, 0)
    assert shop.add(MUG).status_code == 409
    assert shop.add("NO-SUCH-THING").status_code == 409
    hide(session, "mug-night-bus")
    assert shop.add(BIG_MUG).status_code == 409
    # A refused first add must not leave an empty basket behind.
    assert session.scalar(select(func.count(models.Basket.id))) == 0


def hide(session, slug: str) -> None:
    session.execute(
        update(models.Product)
        .where(models.Product.slug == slug)
        .values(is_listed=False)
    )


def test_the_basket_explains_what_changed(shop, session):
    shop.add(MUG, 4)
    shop.add(BIG_MUG, 1)
    session.execute(
        update(models.Variant)
        .where(models.Variant.sku == BIG_MUG)
        .values(price_pesewas=8000)
    )
    set_stock(session, MUG, 2)
    basket = shop.basket()
    small, big = basket["lines"]
    assert (small["problem"], small["left"], small["most"]) == ("fewer", 2, 2)
    # Nothing is taken out without the shopper knowing.
    assert small["quantity"] == 4
    assert (big["price"], big["old_price"]) == (8000, 7500)
    assert basket["ready"] is False

    set_stock(session, MUG, 0)
    basket = shop.basket()
    assert basket["lines"][0]["problem"] == "sold_out"
    assert basket["subtotal"] == 8000
    hide(session, "mug-night-bus")
    basket = shop.basket()
    assert {line["problem"] for line in basket["lines"]} == {"gone"}
    assert basket["subtotal"] == 0


def test_adding_never_takes_away(shop, session):
    shop.add(MUG, 4)
    set_stock(session, MUG, 2)
    shop.add(MUG)
    assert shop.held() == {MUG: 4}


def test_a_new_account_keeps_the_basket(shop, session):
    shop.add(MUG, 2)
    shop.enter("/api/account")
    assert shop.held() == {MUG: 2}
    assert session.scalar(select(func.count(models.Basket.id))) == 1


def test_signing_in_joins_baskets_with_the_larger_number(shop, client):
    shop.enter("/api/account")
    shop.add(MUG, 3)
    guest = Shop(client)
    guest.add(MUG, 2)
    guest.add(BIG_MUG, 1)
    old = dict(guest.headers)
    guest.enter("/api/session")
    assert guest.held() == shop.held() == {MUG: 3, BIG_MUG: 1}
    # The guest basket is used up, so its key opens nothing now.
    guest.headers = old
    assert guest.held() == {}


def test_a_failed_sign_in_leaves_the_guest_basket(shop, client):
    shop.enter("/api/account")
    guest = Shop(client)
    guest.add(MUG, 2)
    answer = client.post(
        "/api/session",
        json={"email": "ama@example.com", "password": "a guess"},
        headers=guest.headers,
    )
    assert answer.status_code == 401
    assert guest.held() == {MUG: 2}


def test_signing_out_hides_the_basket(shop):
    shop.enter("/api/account")
    shop.add(MUG)
    shop.client.delete("/api/session", headers=shop.headers)
    assert shop.held() == {}
    shop.headers = {}
    shop.enter("/api/session")
    assert shop.held() == {MUG: 1}


def test_guest_baskets_are_forgotten_after_60_days(shop, session):
    shop.add(MUG)
    session.execute(
        update(models.Basket).values(
            changed_at=func.now() - baskets.KEEP_GUEST_BASKET
        )
    )
    assert shop.held() == {}
    old = dict(shop.headers)
    shop.add(MUG)
    assert shop.headers != old
    assert session.scalar(select(func.count(models.Basket.id))) == 1


def test_the_basket_uses_a_fixed_number_of_queries(
    shop, session, connection, count_queries
):
    shop.add(MUG)
    session.expire_all()
    with count_queries() as one:
        shop.basket()
    skus = session.scalars(
        select(models.Variant.sku).where(models.Variant.on_hand > 0).limit(20)
    ).all()
    for sku in skus:
        shop.add(sku)
    session.expunge_all()
    with count_queries() as many:
        shop.basket()
    assert len(many) == len(one)


# These use real connections at the same moment, so they save real rows
# and tidy up after themselves.


@pytest.fixture
def ama(engine):
    with Session(engine) as session:
        key = accounts.sign_up(session, "ama@example.com", PASSWORD, None)
    yield key
    with engine.begin() as connection:
        for table in (models.Basket, models.Account, models.Attempt):
            connection.execute(delete(table))


def at_once(engine, work, times: int) -> list:
    def run(_: int):
        with Session(engine) as session:
            return work(session)

    with ThreadPoolExecutor(times) as pool:
        return list(pool.map(run, range(times)))


def in_stock(session) -> str:
    return session.scalar(
        select(models.Variant.sku)
        .where(models.Variant.on_hand > 5)
        .order_by(models.Variant.id)
        .limit(1)
    )


def held_by(session, key: str) -> dict[str, int]:
    account = accounts.account_for(session, key)
    lines = baskets.read(session, account, None).lines
    return {line.sku: line.quantity for line in lines}


def test_adds_at_the_same_moment_are_all_counted(engine, ama):
    def add_one(session):
        account = accounts.account_for(session, ama)
        baskets.add(session, account, None, in_stock(session), 1)

    at_once(engine, add_one, 4)
    with Session(engine) as session:
        assert list(held_by(session, ama).values()) == [4]


def test_two_sign_ins_join_a_basket_once(engine, ama):
    with Session(engine) as session:
        sku = in_stock(session)
        guest = baskets.add(session, None, None, sku, 2).new_key

    def enter(session):
        return accounts.sign_in(session, "ama@example.com", PASSWORD, guest)

    at_once(engine, enter, 4)
    with Session(engine) as session:
        assert held_by(session, ama) == {sku: 2}
        assert session.scalar(select(func.count(models.Basket.id))) == 1


def test_guesses_at_the_same_moment_are_all_counted(engine, ama):
    def guess(session):
        try:
            accounts.sign_in(session, "ama@example.com", "a guess", None)
        except ShopperError as problem:
            return problem.status

    codes = at_once(engine, guess, 14)
    assert codes.count(429) >= 4


def test_two_sign_ups_make_one_account(engine, ama):
    def enter(session):
        try:
            accounts.sign_up(session, "esi@example.com", PASSWORD, None)
        except ShopperError as problem:
            return problem.field

    assert sorted(at_once(engine, enter, 3), key=str) == [
        None,
        "email",
        "email",
    ]
