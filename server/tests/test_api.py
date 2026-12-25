"""The catalogue as the website sees it."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, event, select
from sqlalchemy.orm import Session

from app.models import Product, StockMovement, StockReason, Variant


def get(client: TestClient, path: str) -> dict | list:
    response = client.get(path)
    assert response.status_code == 200, response.text
    return response.json()


def set_stock(session: Session, sku: str, wanted: int) -> None:
    variant = session.scalar(select(Variant).where(Variant.sku == sku))
    assert variant
    if wanted != variant.on_hand:
        session.add(
            StockMovement(
                variant_id=variant.id,
                change=wanted - variant.on_hand,
                reason=StockReason.CORRECTED,
            )
        )
        session.flush()
        session.expire_all()


def test_menu_keeps_the_shop_order(client):
    menu = get(client, "/api/menu")
    assert [c["slug"] for c in menu["categories"]] == [
        "cushions",
        "bags",
        "mugs",
        "tees",
        "paper",
    ]
    assert len(menu["patterns"]) == 8


def test_every_made_product_is_listed(client):
    # 6 items in 8 patterns, less the 2 that are not made.
    assert len(get(client, "/api/products")["products"]) == 46


def test_category_lists_only_its_own_items(client):
    page = get(client, "/api/categories/paper")["listing"]
    assert {p["kind"] for p in page["products"]} == {"Notebook", "Poster"}
    assert len(page["products"]) == 15


def test_pattern_names_what_is_not_made(client):
    page = get(client, "/api/patterns/garden-wall")
    assert page["not_made"] == ["Tee"]
    assert {p["pattern"] for p in page["products"]} == {"Garden Wall"}
    assert len(page["products"]) == 5


def test_card_shows_the_lowest_price(client):
    page = get(client, "/api/patterns/night-bus")
    mug = next(p for p in page["products"] if p["kind"] == "Mug")
    assert mug["lowest_price"] == 6000
    assert mug["has_price_range"] is True


def test_product_has_every_size_and_colour(client):
    tee = get(client, "/api/products/tee-harbour-grid")
    assert tee["sizes"] == ["S", "M", "L", "XL", "XXL"]
    assert [c["slug"] for c in tee["colours"]] == ["white", "ink", "marigold"]
    pairs = {(v["size"], v["colour"]) for v in tee["variants"]}
    assert len(pairs) == len(tee["variants"]) == 15


def test_product_pictures_name_their_colour(client):
    tee = get(client, "/api/products/tee-harbour-grid")
    assert [p["colour"] for p in tee["pictures"]] == [
        "white",
        "ink",
        "marigold",
        None,
    ]


def test_card_shows_the_colour_the_product_page_opens_with(client):
    for card in get(client, "/api/products")["products"]:
        first = card["colours"][0]["slug"] if card["colours"] else None
        assert card["picture"]["colour"] == first, card["slug"]


def test_product_says_which_patterns_are_not_made(client):
    tee = get(client, "/api/products/tee-harbour-grid")
    links = {p["slug"]: p["product"] for p in tee["patterns"]}
    assert len(links) == 8
    assert links["night-bus"] == "tee-night-bus"
    assert links["garden-wall"] is None


def test_product_suggests_others_in_the_pattern_but_not_itself(client):
    mug = get(client, "/api/products/mug-paper-moon")
    kinds = [p["kind"] for p in mug["also_in_pattern"]]
    assert kinds == ["Cushion", "Tote bag", "Tee", "Notebook", "Poster"]


@pytest.mark.parametrize(
    ("on_hand", "state", "left"),
    [
        (0, "sold_out", None),
        (1, "low", 1),
        (5, "low", 5),
        (6, "in_stock", None),
    ],
)
def test_exact_stock_is_shown_only_when_low(
    client, session, on_hand, state, left
):
    set_stock(session, "MUG-NIGHT-BUS-300ML", on_hand)
    mug = get(client, "/api/products/mug-night-bus")
    small = next(v for v in mug["variants"] if v["size"] == "300 ml")
    assert (small["availability"], small["left"]) == (state, left)


def test_card_is_sold_out_only_when_every_size_is(client, session):
    def state() -> str:
        page = get(client, "/api/categories/mugs")["listing"]
        cards = {p["slug"]: p["availability"] for p in page["products"]}
        return cards["mug-night-bus"]

    set_stock(session, "MUG-NIGHT-BUS-300ML", 0)
    set_stock(session, "MUG-NIGHT-BUS-450ML", 9)
    assert state() == "in_stock"
    set_stock(session, "MUG-NIGHT-BUS-450ML", 0)
    assert state() == "sold_out"


def test_hidden_product_disappears_everywhere(client, session):
    product = session.scalar(
        select(Product).where(Product.slug == "mug-night-bus")
    )
    product.is_listed = False
    session.flush()
    assert client.get("/api/products/mug-night-bus").status_code == 404
    for path in (
        "/api/products",
        "/api/products/tee-night-bus",
        "/api/products/mug-paper-moon",
        "/api/categories/mugs",
        "/api/patterns/night-bus",
    ):
        assert "mug-night-bus" not in client.get(path).text, path


@pytest.mark.parametrize("group", ["products", "categories", "patterns"])
def test_unknown_page_is_404(client, group):
    assert client.get(f"/api/{group}/no-such-thing").status_code == 404


@pytest.mark.parametrize(
    ("path", "limit"),
    [
        ("/api/menu", 2),
        ("/api/products", 3),
        ("/api/products?q=cushon&colour=ink&in_stock=true", 5),
        ("/api/products?q=tee&colour=ink&in_stock=true", 5),
        ("/api/categories/tees", 4),
        ("/api/patterns/night-bus", 5),
        ("/api/products/tee-night-bus", 7),
    ],
)
def test_query_count_stays_fixed(client, connection, path, limit):
    seen: list[str] = []

    def note(conn: Connection, cursor, statement: str, *rest) -> None:
        if statement.split()[0] in {"SELECT", "WITH"}:
            seen.append(statement)

    event.listen(connection, "before_cursor_execute", note)
    try:
        get(client, path)
    finally:
        event.remove(connection, "before_cursor_execute", note)
    assert len(seen) == limit


def test_health_check_does_not_need_the_database():
    from app.main import app

    assert TestClient(app).get("/healthz").json() == {"status": "ok"}
