"""The staff area: who may do what, and what happens when they do."""

import io
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from PIL import Image
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app import check_money, check_stock, models, pictures, stockroom, team
from app.backstage import router
from app.models import OrderStatus, Role
from app.problems import ShopperError
from app.settings import get_settings
from app.staff_schemas import StockChange
from tests.test_accounts import PASSWORD, join_up  # noqa: F401
from tests.test_orders import MUG, bank, on_hand, shopper  # noqa: F401

ALL = {"owner", "packer", "editor"}
PACK = {"owner", "packer"}
EDIT = {"owner", "editor"}
OWN = {"owner"}
# Every route in the staff area, and who may use it.
RULES = {
    "GET /api/staff/me": ALL,
    "POST /api/staff/proof": ALL,
    "GET /api/staff/home": ALL,
    "GET /api/staff/orders": PACK,
    "GET /api/staff/orders/{number}": PACK,
    "POST /api/staff/orders/{number}/move": PACK,
    "POST /api/staff/orders/{number}/cancel": OWN,
    "POST /api/staff/orders/{number}/refunds": OWN,
    "POST /api/staff/orders/{number}/refunds/{refund_id}/again": OWN,
    "GET /api/staff/refunds": OWN,
    "GET /api/staff/returns": PACK,
    "POST /api/staff/orders/{number}/returns/{return_id}/answer": PACK,
    "POST /api/staff/orders/{number}/returns/{return_id}/arrived": PACK,
    "GET /api/staff/stock": ALL,
    "GET /api/staff/stock/{sku}": ALL,
    "POST /api/staff/stock/{sku}": PACK,
    "GET /api/staff/products": EDIT,
    "GET /api/staff/product-help": EDIT,
    "POST /api/staff/kinds": EDIT,
    "POST /api/staff/products": EDIT,
    "GET /api/staff/products/{slug}": EDIT,
    "PUT /api/staff/products/{slug}/listed": EDIT,
    "PUT /api/staff/products/{slug}/words": EDIT,
    "POST /api/staff/products/{slug}/versions": EDIT,
    "PUT /api/staff/versions/{sku}/price": EDIT,
    "DELETE /api/staff/versions/{sku}": EDIT,
    "POST /api/staff/products/{slug}/pictures": EDIT,
    "PUT /api/staff/pictures/{picture_id}/first": EDIT,
    "DELETE /api/staff/pictures/{picture_id}": EDIT,
    "GET /api/staff/team": OWN,
    "POST /api/staff/team": OWN,
    "PUT /api/staff/team/{account_id}": OWN,
    "DELETE /api/staff/team/{account_id}": OWN,
    "GET /api/staff/activity": OWN,
}
WORDS = {
    "description": "A tea towel that dries a whole rack of plates.",
    "details": "Linen. Wash at 40 degrees.",
}


class Worker:
    def __init__(self, client, headers, account_id: int) -> None:
        self.client = client
        self.headers = headers
        self.id = account_id

    def call(self, method: str, path: str, **more: object):
        return self.client.request(
            method, f"/api/staff{path}", headers=self.headers, **more
        )

    def get(self, path: str):
        answer = self.call("GET", path)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def do(self, method: str, path: str, **body: object):
        return self.call(method, path, json=body)


@pytest.fixture
def hire(client, session, join_up):  # noqa: F811
    """Return a function that makes someone with a role, or without."""

    def make(role: str | None, name: str | None = None) -> Worker:
        name = name or f"staff-{role or 'nobody'}"
        headers = join_up(name)
        account = session.scalar(
            select(models.Account).where(
                models.Account.email == f"{name}@example.com"
            )
        )
        account.confirmed_at = func.now()
        if role:
            session.add(models.Staff(account_id=account.id, role=Role(role)))
        session.commit()
        return Worker(client, headers, account.id)

    return make


def problems(answer) -> dict[str, str]:
    return answer.json()["problems"]


def photo(
    size: tuple[int, int] = (1000, 900), kind: str = "JPEG", **more: object
) -> bytes:
    out = io.BytesIO()
    mode = "RGB" if kind == "JPEG" else "RGBA"
    Image.new(mode, size, "red").save(out, kind, **more)
    return out.getvalue()


# Who may do what


def test_every_route_has_a_rule():
    routes = {
        f"{method} {route.path}"
        for route in router.routes
        for method in route.methods
    }
    assert routes == set(RULES)


@pytest.mark.parametrize("role", [None, "packer", "editor", "owner"])
def test_each_role_reaches_only_its_own_routes(hire, role):
    worker = hire(role)
    for rule, allowed in RULES.items():
        method, path = rule.split(" ")
        path = path.removeprefix("/api/staff")
        path = path.replace("{picture_id}", "0").replace("{account_id}", "0")
        path = path.replace("{refund_id}", "0").replace("{return_id}", "0")
        status = worker.call(method, path, json={}).status_code
        if role is None:
            assert status == 404, rule
        elif role in allowed:
            assert status not in {401, 403}, rule
        else:
            assert status == 403, rule


def test_a_guest_is_asked_to_sign_in(client):
    for rule in RULES:
        method, path = rule.split(" ")
        path = path.replace("{picture_id}", "0").replace("{account_id}", "0")
        path = path.replace("{refund_id}", "0").replace("{return_id}", "0")
        assert client.request(method, path, json={}).status_code == 401, rule


def test_a_removed_person_is_out_at_the_next_click(hire):
    owner, packer = hire("owner"), hire("packer")
    assert packer.call("GET", "/orders").status_code == 200
    assert owner.do("DELETE", f"/team/{packer.id}").status_code == 204
    assert packer.call("GET", "/orders").status_code == 404


def test_the_password_is_needed_again_after_a_day_of_work(hire, session):
    packer = hire("packer")
    session.execute(
        update(models.SignIn).values(
            proved_at=func.now() - timedelta(hours=13)
        )
    )
    session.commit()
    answer = packer.call("GET", "/orders")
    assert answer.status_code == 403 and "proof" in problems(answer)
    assert packer.get("/me")["proved"] is False
    wrong = packer.do("POST", "/proof", password="not this one")
    assert wrong.status_code == 403
    assert packer.call("GET", "/orders").status_code == 403
    assert packer.do("POST", "/proof", password=PASSWORD).is_success
    assert packer.call("GET", "/orders").status_code == 200


# The team


def test_the_first_owner_comes_from_the_settings(
    hire, session, monkeypatch, client
):
    boss, other = hire(None, "boss"), hire(None, "other")
    monkeypatch.setattr(get_settings(), "owner_email", "boss@example.com")
    assert other.call("GET", "/me").status_code == 404
    session.execute(update(models.Account).values(confirmed_at=None))
    session.commit()
    # Anyone can sign up with an address that is not theirs.
    assert boss.call("GET", "/me").status_code == 404
    session.execute(update(models.Account).values(confirmed_at=func.now()))
    session.commit()
    me = client.get("/api/me", headers=boss.headers).json()
    assert me["role"] == "owner"
    # With an owner in place, the setting does nothing.
    monkeypatch.setattr(get_settings(), "owner_email", "other@example.com")
    assert other.call("GET", "/me").status_code == 404


def test_an_owner_runs_the_team(hire):
    owner, new = hire("owner"), hire(None, "new")
    unknown = owner.do(
        "POST", "/team", email="nobody@example.com", role="packer"
    )
    assert "no account" in problems(unknown)["email"]
    body = {"email": "new@example.com", "role": "packer"}
    assert owner.do("POST", "/team", **body).status_code == 204
    assert "already" in problems(owner.do("POST", "/team", **body))["email"]
    assert new.get("/me")["role"] == "packer"
    assert owner.do("PUT", f"/team/{new.id}", role="editor").is_success
    assert new.call("GET", "/orders").status_code == 403
    details = [line["detail"] for line in owner.get("/activity")["lines"]]
    assert details == [
        "Changed new@example.com from packer to product editor",
        "Added new@example.com as packer",
    ]


def test_the_shop_always_has_an_owner(hire, client):
    owner = hire("owner")
    for answer in (
        owner.do("DELETE", f"/team/{owner.id}"),
        owner.do("PUT", f"/team/{owner.id}", role="packer"),
    ):
        assert "needs an owner" in problems(answer)["form"]
    gone = client.post(
        "/api/account/delete",
        json={"password": PASSWORD},
        headers=owner.headers,
    )
    assert "off the team" in problems(gone)["form"]


def test_two_owners_cannot_remove_each_other(engine):
    with Session(engine) as session:
        pair = [
            models.Account(
                email=f"pair-{i}@example.com",
                password_hash="none",
                staff=models.Staff(role=Role.OWNER),
            )
            for i in range(2)
        ]
        session.add_all(pair)
        session.commit()
        ids = [account.id for account in pair]
    ready = Barrier(2)

    def remove(me: int, them: int) -> bool:
        with Session(engine) as session:
            account = session.get(models.Account, me)
            ready.wait()
            try:
                team.change(session, account, them, None)
            except ShopperError:
                return False
            return True

    try:
        with ThreadPoolExecutor(2) as pool:
            done = list(pool.map(remove, ids, reversed(ids)))
        with Session(engine) as session:
            left = session.scalar(select(func.count(models.Staff.account_id)))
        assert sorted(done) == [False, True]
        assert left == 1
    finally:
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE activity, staff"))
            connection.execute(
                delete(models.Account).where(models.Account.id.in_(ids))
            )


# The activity log


def test_nobody_can_change_the_log(hire, session):
    owner = hire("owner")
    owner.do("POST", f"/stock/{MUG}", **receive(session, 3))
    for change in (
        "UPDATE activity SET detail = 'Nothing'",
        "UPDATE activity SET detail = 'Nothing', account_id = NULL",
        "DELETE FROM activity",
    ):
        with pytest.raises(DBAPIError, match="cannot be changed"):
            with session.begin_nested():
                session.execute(text(change))


def test_the_log_outlives_the_person(hire, client):
    owner, packer = hire("owner"), hire("packer")
    sku = owner.get("/stock")["rows"][0]
    packer.do(
        "POST",
        f"/stock/{sku['sku']}",
        action="received",
        amount=1,
        seen=sku["on_hand"],
    )
    owner.do("DELETE", f"/team/{packer.id}")
    answer = client.post(
        "/api/account/delete",
        json={"password": PASSWORD},
        headers=packer.headers,
    )
    assert answer.status_code == 204, answer.text
    left, received = owner.get("/activity")["lines"]
    assert left["who"] == "staff-owner@example.com"
    assert received["who"] is None
    assert received["detail"].startswith("Received 1,")


# Orders


@pytest.fixture
def paid(shopper, bank):  # noqa: F811
    person = shopper("kofi", mugs=2)
    number = person.start()
    bank.pay(number)
    assert person.see(number)["status"] == "paid"
    return person, number


def go(worker: Worker, number: str, seen: str, to: str):
    return worker.do("POST", f"/orders/{number}/move", seen=seen, to=to)


def test_an_order_is_packed_sent_and_delivered(paid, hire, session):
    person, number = paid
    packer, owner = hire("packer"), hire("owner")
    [card] = packer.get("/orders")["orders"]
    assert (card["number"], card["pieces"]) == (number, 2)
    assert packer.get("/home")["to_pack"] == 1
    order = packer.get(f"/orders/{number}")
    assert order["address"]["full_name"] and order["lines"][0]["sku"] == MUG
    states = ["paid", "packed", "sent", "delivered"]
    for seen, to in zip(states, states[1:], strict=False):
        assert packer.get(f"/orders/{number}")["forward"] == to
        assert go(packer, number, seen, to).status_code == 204
        assert person.see(number)["status"] == to
    # The parcel has arrived, so a packer has no need for the address.
    order = packer.get(f"/orders/{number}")
    assert order["address"] is None and order["no_address"] == "not_needed"
    assert owner.get(f"/orders/{number}")["address"]
    assert check_money.check(session) == (1, [])
    log = [line["detail"] for line in owner.get("/activity")["lines"]]
    assert log[0] == "Marked as delivered"


def test_orders_move_one_step_and_mistakes_can_be_undone(paid, hire):
    _, number = paid
    packer = hire("packer")
    assert go(packer, number, "paid", "sent").status_code == 409
    assert go(packer, number, "paid", "cancelled").status_code == 409
    assert go(packer, number, "paid", "packed").is_success
    # A second click, or a colleague with an old page.
    again = go(packer, number, "paid", "packed")
    assert "Someone else" in problems(again)["form"]
    assert go(packer, number, "packed", "paid").is_success


def test_unpaid_orders_are_not_shown_to_packers(shopper, hire):  # noqa: F811
    number = shopper().start()
    packer = hire("packer")
    assert packer.get("/orders")["orders"] == []
    assert packer.get(f"/orders?find={number}")["orders"] == []
    assert packer.call("GET", f"/orders/{number}").status_code == 404
    assert go(packer, number, "awaiting_payment", "paid").status_code == 404


def test_an_order_without_a_person_is_called_off(paid, hire, session):
    person, number = paid
    stock = on_hand(session)
    assert person.post("/account/delete", password=PASSWORD).is_success
    assert on_hand(session) == stock + 2
    packer = hire("packer")
    order = packer.get(f"/orders/{number}")
    assert order["status"] == "cancelled"
    assert order["no_address"] == "account_deleted"
    assert order["forward"] is None and order["left"] == 0
    assert go(packer, number, "paid", "packed").status_code == 409
    assert check_money.check(session) == (1, [])


def test_a_parcel_that_left_can_still_arrive(paid, hire, session):
    person, number = paid
    packer = hire("packer")
    assert go(packer, number, "paid", "packed").is_success
    assert go(packer, number, "packed", "sent").is_success
    assert person.post("/account/delete", password=PASSWORD).is_success
    order = packer.get(f"/orders/{number}")
    assert (order["status"], order["forward"]) == ("sent", "delivered")
    assert go(packer, number, "sent", "delivered").is_success
    assert check_money.check(session) == (1, [])


def test_an_order_is_found_by_its_number(paid, hire):
    _, number = paid
    packer = hire("packer")
    for typed in (number, number[3:].lower(), number[:6], f" {number} "):
        found = packer.get(f"/orders?status=sent&find={typed}")["orders"]
        assert [card["number"] for card in found] == [number], typed
    assert packer.get("/orders?find=%25")["orders"] == []


def test_the_log_has_no_personal_details(paid, hire, session):
    _, number = paid
    packer = hire("packer")
    go(packer, number, "paid", "packed")
    order = session.scalar(select(models.Order))
    line = session.scalar(select(models.Activity))
    said = f"{line.subject} {line.path} {line.detail}"
    for private in (order.full_name, order.phone, order.street, order.area):
        assert private and private not in said


# Stock


def receive(session, amount: int) -> dict[str, object]:
    return {
        "action": "received",
        "amount": amount,
        "seen": on_hand(session),
    }


def test_stock_is_received_damaged_and_counted(hire, session):
    packer = hire("packer")
    start = on_hand(session)

    def change(action: str, amount: int, seen: int, note: str = ""):
        return packer.do(
            "POST",
            f"/stock/{MUG}",
            action=action,
            amount=amount,
            seen=seen,
            note=note,
        )

    assert change("received", 12, start, "From the printer").is_success
    assert on_hand(session) == start + 12
    # The same form sent twice counts once.
    twice = change("received", 12, start, "From the printer")
    assert "changed after you opened" in problems(twice)["form"]
    assert change("damaged", 2, start + 12).is_success
    assert change("counted", 4, start + 10).is_success
    assert on_hand(session) == 4
    assert "already" in problems(change("counted", 4, 4))["amount"]
    assert "only 4" in problems(change("damaged", 5, 4))["amount"]
    assert "1 or more" in problems(change("received", 0, 4))["amount"]
    assert change("received", -1, 4).status_code == 422
    history = packer.get(f"/stock/{MUG}")["history"]
    assert [(h["change"], h["reason"]) for h in history[:3]] == [
        (4 - start - 10, "corrected"),
        (-2, "damaged"),
        (12, "received"),
    ]
    assert history[2]["note"] == "From the printer"
    assert check_stock.differences(session) == []


def test_stock_can_be_searched(hire):
    editor = hire("editor")
    skus = [r["sku"] for r in editor.get("/stock?find=mug night")["rows"]]
    assert skus == ["MUG-NIGHT-BUS-300ML", "MUG-NIGHT-BUS-450ML"]
    gone = editor.get("/stock?only=sold_out")["rows"]
    assert gone and all(row["on_hand"] == 0 for row in gone)
    pages = [editor.get(f"/stock?page={n}") for n in (1, 2, 3, 4)]
    assert [page["more"] for page in pages] == [True, True, True, False]
    assert sum(len(page["rows"]) for page in pages) == 199


# Products


def test_a_new_kind_of_product_reaches_the_shop(hire, client, session):
    editor, packer = hire("editor"), hire("packer")
    kind = {"name": "Tea towel", "category": "mugs", **WORDS}
    made = editor.do("POST", "/kinds", **kind)
    assert made.json() == {"slug": "tea-towel"}
    assert "already" in problems(editor.do("POST", "/kinds", **kind))["name"]
    body = {"kind": "tea-towel", "pattern": "night-bus"}
    slug = editor.do("POST", "/products", **body).json()["slug"]
    assert slug == "tea-towel-night-bus"
    twice = editor.do("POST", "/products", **body)
    assert "already" in problems(twice)["pattern"]

    show = ("PUT", f"/products/{slug}/listed")
    assert "size" in problems(editor.do(*show, is_listed=True))["form"]
    versions = f"/products/{slug}/versions"
    one = {"size": "50 x 70", "price": 4500}
    assert editor.do("POST", versions, **one).status_code == 204
    assert "already" in problems(editor.do("POST", versions, **one))["size"]
    mixed = editor.do("POST", versions, size="L", price=4500, colour="ink")
    assert "no colour" in problems(mixed)["colour"]
    assert "picture" in problems(editor.do(*show, is_listed=True))["form"]
    assert add_photo(editor, slug).status_code == 204
    assert client.get(f"/api/products/{slug}").status_code == 404
    assert editor.do(*show, is_listed=True).is_success

    [version] = editor.get(f"/products/{slug}")["versions"]
    sku = version["sku"]
    assert packer.do(
        "POST", f"/stock/{sku}", action="received", amount=5, seen=0
    ).is_success
    page = client.get(f"/api/products/{slug}").json()
    assert page["variants"][0]["availability"] == "low"
    found = client.get("/api/products?q=tea towel").json()["products"]
    assert slug in [card["slug"] for card in found]
    assert client.post(
        "/api/basket/lines", json={"sku": sku, "quantity": 1}
    ).is_success
    assert editor.do(*show, is_listed=False).is_success
    assert client.get(f"/api/products/{slug}").status_code == 404


def test_a_new_pattern_copies_the_sizes_of_its_siblings(hire):
    editor = hire("editor")
    body = {"kind": "tee", "pattern": "garden-wall"}
    slug = editor.do("POST", "/products", **body).json()["slug"]
    new = editor.get(f"/products/{slug}")
    old = editor.get("/products/tee-night-bus")
    same = ("size", "colour", "price")
    assert [[v[k] for k in same] for v in new["versions"]] == [
        [v[k] for k in same] for v in old["versions"]
    ]
    assert not new["is_listed"] and not new["pictures"]
    assert all(v["on_hand"] == 0 for v in new["versions"])
    need = editor.do(
        "POST", f"/products/{slug}/versions", size="XXL", price=9000
    )
    assert "Choose a colour" in problems(need)["colour"]


def test_prices_change_for_the_next_order_only(paid, hire, client):
    person, number = paid
    editor = hire("editor")
    before = person.see(number)["lines"][0]["price"]
    path = f"/versions/{MUG}/price"
    assert editor.do("PUT", path, price=9950, seen=before).is_success
    assert person.see(number)["lines"][0]["price"] == before
    page = client.get("/api/products/mug-night-bus").json()
    assert page["variants"][0]["price"] == 9950
    late = editor.do("PUT", path, price=100, seen=before)
    assert "GH₵ 99.50" in problems(late)["form"]
    assert editor.do("PUT", path, price=0, seen=9950).status_code == 422
    owner = hire("owner")
    [line] = owner.get("/activity")["lines"]
    assert line["detail"].endswith("to GH₵ 99.50")


def test_only_a_size_without_history_can_be_removed(hire, client, session):
    editor = hire("editor")
    kept = editor.do("DELETE", f"/versions/{MUG}")
    assert "so it stays" in problems(kept)["form"]
    versions = "/products/mug-night-bus/versions"
    editor.do("POST", versions, size="1 l", price=9000)
    assert editor.do("DELETE", "/versions/MUG-NIGHT-BUS-1L").is_success
    page = client.get("/api/products/mug-night-bus").json()
    assert "1 l" not in page["sizes"]


@pytest.mark.parametrize("size", ["", "../x", "a/b", "?", "x" * 21, "é"])
def test_a_size_fits_in_an_address(hire, size):
    answer = hire("editor").do(
        "POST", "/products/mug-night-bus/versions", size=size, price=9000
    )
    assert answer.status_code == 422


def test_words_are_shared_by_a_kind(hire, client):
    editor = hire("editor")
    path = "/products/mug-night-bus/words"
    assert editor.do("PUT", path, **WORDS).is_success
    other = client.get("/api/products/mug-paper-moon").json()
    assert other["description"] == WORDS["description"]


# Pictures


def add_photo(worker, slug="mug-night-bus", data=None, **query: str):
    query = {"alt": "A mug on a wooden table", **query}
    return worker.call(
        "POST",
        f"/products/{slug}/pictures",
        params=query,
        content=photo() if data is None else data,
    )


def test_an_uploaded_picture_is_made_again(hire, client):
    editor = hire("editor")
    exif = Image.Exif()
    exif[0x0112] = 6  # The phone was held on its side.
    exif[0x010E] = "SECRET-PLACE"
    data = photo((1200, 900), exif=exif) + b"<script>SECRET-TAIL</script>"
    assert b"SECRET-PLACE" in data
    assert add_photo(editor, data=data).status_code == 204
    name = editor.get("/products/mug-night-bus")["pictures"][-1]["name"]
    for ending, width in (
        ("400.webp", 400),
        ("800.webp", 800),
        ("1200.webp", 1200),
        ("share.jpg", 800),
    ):
        answer = client.get(f"/api/pictures/{name}-{ending}")
        assert answer.headers["content-type"].startswith("image/")
        assert b"SECRET" not in answer.content
        image = Image.open(io.BytesIO(answer.content))
        assert image.size == (width, width)
        assert not image.getexif()
    assert client.get("/api/pictures/u-none-400.webp").status_code == 404


def test_a_picture_is_turned_the_right_way_up():
    side = Image.new("RGB", (1000, 1000), "white")
    side.paste("black", (0, 0, 1000, 500))
    exif = Image.Exif()
    exif[0x0112] = 6
    out = io.BytesIO()
    side.save(out, "JPEG", exif=exif)
    made = pictures.make_square(out.getvalue())
    # Turned a quarter to the right, the dark top is on the right.
    assert made.getpixel((1100, 600))[0] < 40
    assert made.getpixel((100, 600))[0] > 215


def test_clear_parts_get_the_shops_background():
    out = io.BytesIO()
    Image.new("RGBA", (900, 900), (0, 0, 0, 0)).save(out, "PNG")
    assert pictures.make_square(out.getvalue()).getpixel((5, 5)) == (
        pictures.MIST
    )


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (b"", "JPEG, PNG or WebP"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "JPEG, PNG or WebP"),
        (photo()[:900], "JPEG, PNG or WebP"),
        (photo((900, 900), "GIF"), "JPEG, PNG or WebP"),
        (photo((1000, 700)), "too small"),
        (photo((4000, 3001), "PNG"), "too large"),
        (b"x" * (pictures.MOST_BYTES + 1), "10 MB"),
    ],
    ids=["empty", "svg", "cut", "gif", "small", "large", "heavy"],
)
def test_files_that_are_refused(hire, session, data, words):
    answer = add_photo(hire("editor"), data=data)
    assert answer.status_code == 422
    assert words in problems(answer)["picture"]
    assert not session.scalar(select(func.count(models.PictureFile.name)))


def test_pictures_are_ordered_and_removed(hire, session):
    editor = hire("editor")
    add_photo(editor)
    path = "/products/mug-night-bus"
    old, pattern, new = editor.get(path)["pictures"]
    assert editor.do("PUT", f"/pictures/{new['id']}/first").is_success
    shown = editor.get(path)["pictures"]
    assert [p["id"] for p in shown] == [new["id"], old["id"], pattern["id"]]
    assert editor.do("DELETE", f"/pictures/{new['id']}").is_success
    assert not session.scalar(select(func.count(models.PictureFile.name)))
    editor.do("DELETE", f"/pictures/{old['id']}")
    last = editor.do("DELETE", f"/pictures/{pattern['id']}")
    assert "needs one picture" in problems(last)["form"]


def test_an_order_keeps_the_picture_it_was_bought_with(
    hire,
    shopper,  # noqa: F811
    bank,  # noqa: F811
    client,
):
    editor = hire("editor")
    add_photo(editor)
    new = editor.get("/products/mug-night-bus")["pictures"][-1]
    editor.do("PUT", f"/pictures/{new['id']}/first")
    person = shopper("esi")
    number = person.start()
    assert person.see(number)["lines"][0]["picture"] == new["name"]
    editor.do("DELETE", f"/pictures/{new['id']}")
    assert client.get(f"/api/pictures/{new['name']}-400.webp").is_success


def test_a_product_has_a_limit_of_pictures(hire, monkeypatch):
    monkeypatch.setattr("app.products.MOST_PICTURES", 2)
    answer = add_photo(hire("editor"))
    assert "can have 2" in problems(answer)["picture"]


def test_two_packers_move_an_order_once(paid, hire, session):
    """The log must show one move, whoever was faster."""
    _, number = paid
    first, second = hire("packer", "one"), hire("packer", "two")
    done = [go(p, number, "paid", "packed") for p in (first, second)]
    assert [answer.status_code for answer in done] == [204, 409]
    assert session.scalar(select(func.count(models.Activity.id))) == 1
    assert session.scalar(select(models.Order.status)) == OrderStatus.PACKED


def test_two_counts_at_the_same_moment_become_one(engine):
    with Session(engine) as session:
        account = models.Account(email="race@example.com", password_hash="-")
        session.add(account)
        session.commit()
        me, before = account.id, on_hand(session)
    ready = Barrier(4)
    form = StockChange(action="received", amount=10, seen=before)

    def receive_ten(_: int) -> bool:
        with Session(engine) as session:
            account = session.get(models.Account, me)
            ready.wait()
            try:
                stockroom.change(session, account, MUG, form)
            except ShopperError:
                return False
            return True

    try:
        with ThreadPoolExecutor(4) as pool:
            assert sum(pool.map(receive_ten, range(4))) == 1
        with Session(engine) as session:
            assert on_hand(session) == before + 10
            assert session.scalar(select(func.count(models.Activity.id))) == 1
    finally:
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE activity"))
            connection.execute(delete(models.Account))
            # Stock history cannot be deleted, so step around its guard.
            for table in ("stock_movement", "variant"):
                connection.execute(
                    text(f"ALTER TABLE {table} DISABLE TRIGGER USER")
                )
            connection.execute(
                text(
                    "DELETE FROM stock_movement WHERE id = "
                    "(SELECT max(id) FROM stock_movement)"
                )
            )
            connection.execute(
                update(models.Variant)
                .where(models.Variant.sku == MUG)
                .values(on_hand=before)
            )
            for table in ("stock_movement", "variant"):
                connection.execute(
                    text(f"ALTER TABLE {table} ENABLE TRIGGER USER")
                )
