"""Searching, filtering, counting and sorting products.

Search runs in the database. Filters run here, on products already
loaded, because every filter also needs a count beside each choice and
the shop has fewer than a hundred products. With thousands, this would
move into SQL and gain pages.
"""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, schemas
from app.catalogue import card, category_out, listed_products
from app.search import search

PRICE_STEPS = (5000, 10000, 15000)


def matching_variants(
    product: models.Product, filters: schemas.Filters
) -> list[models.Variant]:
    """Return the versions that pass every filter at once.

    One version must pass them all. A tee with ink sold out and white in
    stock is not an answer to "ink, in stock".
    """
    if filters.category and product.kind.category.slug not in filters.category:
        return []
    if filters.pattern and product.pattern.slug not in filters.pattern:
        return []
    return [
        variant
        for variant in product.variants
        if (
            not filters.colour
            or (variant.colour and variant.colour.slug in filters.colour)
        )
        and (not filters.size or variant.size in filters.size)
        and (
            filters.max_price is None
            or variant.price_pesewas <= filters.max_price
        )
        and (not filters.in_stock or variant.on_hand > 0)
    ]


def count(
    products: list[models.Product], filters: schemas.Filters, **change: object
) -> int:
    """Count what would show if one filter were changed."""
    changed = filters.model_copy(update=change)
    return sum(1 for p in products if matching_variants(p, changed))


def options(
    products: list[models.Product], filters: schemas.Filters
) -> dict[schemas.FilterName, list[schemas.Option]]:
    """List the choices in each filter with their counts.

    A count answers "how many if I pick this", so it keeps the other
    filters and ignores the rest of its own.
    """
    categories = {
        c.slug: c for c in (p.kind.category for p in products)
    }.values()
    patterns = {p.pattern.slug: p.pattern for p in products}.values()
    colours = {
        v.colour.slug: v.colour
        for p in products
        for v in p.variants
        if v.colour
    }.values()

    choices: dict[schemas.FilterName, list[tuple[str, str]]] = {
        "category": in_order(categories),
        "pattern": in_order(patterns),
        "colour": in_order(colours),
        "size": sizes(products, filters),
    }
    found: dict[schemas.FilterName, list[schemas.Option]] = {}
    for name, values in choices.items():
        chosen = getattr(filters, name)
        # One choice is no choice, unless it is already ticked.
        if len(values) > 1 or chosen:
            found[name] = [
                schemas.Option(
                    value=value,
                    label=label,
                    count=count(products, filters, **{name: [value]}),
                    chosen=value in chosen,
                )
                for value, label in values
            ]
    found["max_price"] = [
        schemas.Option(
            value=str(price),
            label=f"Up to GH₵ {price // 100}",
            count=count(products, filters, max_price=price),
            chosen=filters.max_price == price,
        )
        for price in PRICE_STEPS
    ]
    return found


def in_order(
    rows: Iterable[models.Category | models.Pattern | models.Colour],
) -> list[tuple[str, str]]:
    ordered = sorted(rows, key=lambda row: row.position)
    return [(row.slug, row.name) for row in ordered]


def sizes(
    products: list[models.Product], filters: schemas.Filters
) -> list[tuple[str, str]]:
    """List sizes only when everything shown is the same kind of item.

    "M" and "300 ml" in one list would help nobody.
    """
    anything = filters.model_copy(update={"size": []})
    shown = [p for p in products if matching_variants(p, anything)]
    if len({p.kind_id for p in shown}) != 1:
        return [(size, size) for size in filters.size]
    found = dict.fromkeys(v.size for p in shown for v in p.variants)
    return [(size, size) for size in found]


def find(
    session: Session,
    filters: schemas.Filters,
    category: models.Category | None = None,
) -> schemas.Listing:
    query = listed_products()
    if category:
        query = query.where(models.Kind.category_id == category.id)
    found = search(session, filters.q)
    if found:
        query = query.where(models.Product.id.in_(found.scores))
    products = [p for p in session.scalars(query) if p.variants and p.pictures]
    if found:
        # Sorting keeps the shop's own order between equal scores.
        products.sort(key=lambda p: -found.scores[p.id])

    cards = [
        card(product, variants)
        for product in products
        if (variants := matching_variants(product, filters))
    ]
    if filters.sort != "featured":
        cards.sort(
            key=lambda c: c.lowest_price, reverse=filters.sort == "price_down"
        )
    return schemas.Listing(
        products=cards,
        options=options(products, filters),
        corrected=found.corrected if found else None,
    )


def category_page(
    session: Session, slug: str, filters: schemas.Filters
) -> schemas.CategoryPage | None:
    category = session.scalar(
        select(models.Category).where(models.Category.slug == slug)
    )
    if category is None:
        return None
    # The address already names the category, so ignore that filter.
    filters = filters.model_copy(update={"category": []})
    return schemas.CategoryPage(
        category=category_out(category),
        listing=find(session, filters, category),
    )
