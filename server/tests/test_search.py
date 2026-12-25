"""Search, filters, counts and sorting."""

import pytest
from sqlalchemy import select

from app.models import Kind, StockMovement, StockReason, Variant
from app.search import split_words
from app.settings import Settings


@pytest.fixture
def find(client):
    def ask(path: str = "/api/products", **params: object) -> dict:
        response = client.get(path, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    return ask


def slugs(listing: dict) -> list[str]:
    return [product["slug"] for product in listing["products"]]


def kinds(listing: dict) -> set[str]:
    return {product["kind"] for product in listing["products"]}


def counts(listing: dict, name: str) -> dict[str, int]:
    return {o["value"]: o["count"] for o in listing["options"][name]}


def sell_out(session, *skus: str) -> None:
    for variant in session.scalars(
        select(Variant).where(Variant.sku.in_(skus))
    ).all():
        if variant.on_hand:
            session.add(
                StockMovement(
                    variant_id=variant.id,
                    change=-variant.on_hand,
                    reason=StockReason.SOLD,
                )
            )
    session.flush()
    session.expire_all()


@pytest.mark.parametrize(
    ("query", "corrected", "kind"),
    [
        ("mug", None, "Mug"),
        ("MUGS", None, "Mug"),
        ("cush", None, "Cushion"),
        ("pillow", None, "Cushion"),
        ("t-shirt", None, "Tee"),
        ("tshirts", None, "Tee"),
        ("cushon", "cushion", "Cushion"),
        ("notbook", "notebook", "Notebook"),
        ("postre", "poster", "Poster"),
        ("mugg", "mug", "Mug"),
    ],
)
def test_words_and_mistakes_find_the_item(find, query, corrected, kind):
    listing = find(q=query)
    assert kinds(listing) == {kind}
    assert listing["corrected"] == corrected


def test_every_word_must_match(find):
    assert slugs(find(q="mug in night bus")) == ["mug-night-bus"]
    assert slugs(find(q="nigt bus mug")) == ["mug-night-bus"]
    assert kinds(find(q="marigold")) == {"Tee"}


def test_a_name_match_comes_before_a_description_match(find):
    # "orange" is in one pattern's name and describes another.
    found = slugs(find(q="orange"))
    half = len([s for s in found if "orange-peel" in s])
    assert all("orange-peel" in s for s in found[:half])
    assert any("garden-wall" in s for s in found[half:])


@pytest.mark.parametrize("query", ["bicycle", "xqzw", "mug bicycle"])
def test_nothing_close_finds_nothing(find, query):
    listing = find(q=query)
    assert listing["products"] == []
    assert listing["corrected"] is None


@pytest.mark.parametrize("query", ["", "   ", "the", "!!!", "%"])
def test_empty_search_shows_everything(find, query):
    assert len(find(q=query)["products"]) == 46


@pytest.mark.parametrize("query", ["' OR 1=1 --", "mug%", "\\", "₵"])
def test_strange_letters_are_only_letters(find, query):
    assert len(find(q=query)["products"]) in {0, 8, 46}


def test_an_underscore_only_separates_words(find):
    # In a SQL pattern it would match any letter, and find every mug.
    assert slugs(find(q="mug_night")) == ["mug-night-bus"]


def test_search_words_are_limited():
    assert len(split_words("mug " * 50)) == 6


def test_a_change_to_the_catalogue_is_found_at_once(find, session):
    assert find(q="beaker")["products"] == []
    mug = session.scalar(select(Kind).where(Kind.slug == "mug"))
    mug.search_words += " beaker"
    session.flush()
    assert kinds(find(q="beaker")) == {"Mug"}


def test_choices_in_one_filter_add_up_and_filters_narrow(find):
    both = find(pattern=["night-bus", "kite-tail"])
    assert len(both["products"]) == 12
    narrowed = find(pattern=["night-bus", "kite-tail"], category=["mugs"])
    assert slugs(narrowed) == ["mug-night-bus", "mug-kite-tail"]


def test_one_version_must_pass_every_filter(find, session):
    sizes = ("S", "M", "L", "XL", "XXL")
    sell_out(session, *(f"TEE-NIGHT-BUS-{size}-INK" for size in sizes))
    ink = find(colour="ink", category="tees")
    ready = find(colour="ink", category="tees", in_stock=True)
    assert "tee-night-bus" in slugs(ink)
    # Other colours are in stock, but ink is what was asked for.
    assert "tee-night-bus" not in slugs(ready)


def test_card_shows_the_colour_and_price_asked_for(find):
    ink = find(colour="ink")["products"]
    assert {card["picture"]["colour"] for card in ink} == {"ink"}
    large = find("/api/categories/tees", size="XXL")["listing"]["products"]
    assert {card["lowest_price"] for card in large} == {15000}
    assert not any(card["has_price_range"] for card in large)


def test_counts_are_what_a_shopper_would_get(find):
    """Check every count by really choosing the option."""
    chosen = {"category": ["tees", "bags"], "max_price": 14000}
    listing = find(**chosen)
    for name, options in listing["options"].items():
        for option in options:
            result = find(**{**chosen, name: option["value"]})
            assert len(result["products"]) == option["count"], option


def test_sizes_are_offered_for_one_kind_only(find):
    assert "size" not in find()["options"]
    tees = find("/api/categories/tees")["listing"]
    assert list(counts(tees, "size")) == ["S", "M", "L", "XL", "XXL"]


def test_category_page_has_no_category_filter(find):
    page = find("/api/categories/paper", category="mugs")
    assert "category" not in page["listing"]["options"]
    assert kinds(page["listing"]) == {"Notebook", "Poster"}


@pytest.mark.parametrize("sort", ["price_up", "price_down"])
def test_sorting_by_price(find, sort):
    prices = [p["lowest_price"] for p in find(sort=sort)["products"]]
    assert prices == sorted(prices, reverse=sort == "price_down")


@pytest.mark.parametrize(
    "params", [{"sort": "luck"}, {"max_price": -5}, {"q": "a" * 81}]
)
def test_bad_values_are_refused(client, params):
    assert client.get("/api/products", params=params).status_code == 422


@pytest.mark.parametrize("scheme", ["postgres", "postgresql"])
def test_database_address_works_as_the_host_gives_it(scheme):
    settings = Settings(database_url=f"{scheme}://a:b@host/shop?sslmode=on")
    assert settings.database_url == (
        "postgresql+psycopg://a:b@host/shop?sslmode=on"
    )
