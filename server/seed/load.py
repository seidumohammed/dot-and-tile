"""Wipe the shop and load the sample catalogue again.

    python -m seed.load
    python -m seed.load --if-empty

Refuses to run unless DEMO_MODE is on, because it empties every table.
With --if-empty it leaves a shop that has products alone.
"""

import random
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

from app import models
from app.db import get_engine
from app.settings import get_settings
from seed import catalogue


def colour_words(colour: str | None) -> str:
    if colour is None:
        return ""
    return f" on {catalogue.COLOURS[colour][0].lower()} cotton"


def sku_for(product_slug: str, size: str, colour: str | None) -> str:
    parts = (product_slug, size.replace(" ", ""), colour)
    return "-".join(part for part in parts if part).upper()


def opening_stock(chance: random.Random) -> int:
    """Pick a delivery size. Some versions arrive in tiny numbers."""
    return chance.choice((3, 12, 18, 24, 30, 36))


def load(session: Session) -> None:
    """Fill empty tables. The same data comes out every time."""
    chance = random.Random(24)  # noqa: S311 - sample data, not security
    categories = {
        row.slug: models.Category(
            slug=row.slug, name=row.name, blurb=row.blurb, position=i
        )
        for i, row in enumerate(catalogue.CATEGORIES)
    }
    patterns = {
        row.slug: models.Pattern(
            slug=row.slug,
            name=row.name,
            search_words=row.search_words,
            story=row.story,
            position=i,
        )
        for i, row in enumerate(catalogue.PATTERNS)
    }
    colours = {
        slug: models.Colour(slug=slug, name=name, swatch=swatch, position=i)
        for i, (slug, (name, swatch)) in enumerate(catalogue.COLOURS.items())
    }
    session.add_all(
        [*categories.values(), *patterns.values(), *colours.values()]
    )
    for i, row in enumerate(catalogue.KINDS):
        kind = models.Kind(
            slug=row.slug,
            name=row.name,
            search_words=row.search_words,
            description=row.description,
            details=row.details,
            position=i,
            category=categories[row.category],
        )
        for pattern in patterns.values():
            if (row.slug, pattern.slug) not in catalogue.NOT_MADE:
                add_product(session, row, kind, pattern, colours, chance)


def add_product(
    session: Session,
    row: catalogue.Kind,
    kind: models.Kind,
    pattern: models.Pattern,
    colours: dict[str, models.Colour],
    chance: random.Random,
) -> None:
    slug = f"{row.slug}-{pattern.slug}"
    product = models.Product(slug=slug, kind=kind, pattern=pattern)
    session.add(product)
    choices: tuple[str | None, ...] = row.colours or (None,)
    for colour in choices:
        for size, price in row.sizes:
            product.variants.append(
                models.Variant(
                    sku=sku_for(slug, size, colour),
                    size=size,
                    colour=colours[colour] if colour else None,
                    price_pesewas=price,
                    position=len(product.variants),
                )
            )
    session.flush()

    for colour in choices:
        product.pictures.append(
            models.Picture(
                colour_id=colours[colour].id if colour else None,
                name=catalogue.picture_name(row.slug, pattern.slug, colour),
                alt=f"{product.name}{colour_words(colour)}",
                position=len(product.pictures),
            )
        )
    product.pictures.append(
        models.Picture(
            name=catalogue.picture_name("pattern", pattern.slug),
            alt=f"The {pattern.name} pattern close up",
            position=len(product.pictures),
        )
    )
    for variant in product.variants:
        add_history(session, variant, chance)


def add_history(
    session: Session, variant: models.Variant, chance: random.Random
) -> None:
    received = opening_stock(chance)
    # About one version in nine has sold out.
    sold_out = chance.random() < 0.11
    sold = received if sold_out else chance.randint(0, received - 1)
    lines = [(received, models.StockReason.RECEIVED, "Opening delivery")]
    if sold:
        lines.append((-sold, models.StockReason.SOLD, "Sold at a market"))
    for change, reason, note in lines:
        session.add(
            models.StockMovement(
                variant_id=variant.id, change=change, reason=reason, note=note
            )
        )
        # Send lines in order, so stock arrives before it is sold.
        session.flush()


def empty(session: Session) -> None:
    names = ", ".join(t.name for t in models.Base.metadata.sorted_tables)
    session.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


def main() -> None:
    if not get_settings().demo_mode:
        sys.exit("Stopped: this empties the shop. Set DEMO_MODE=true first.")
    # One transaction, so shoppers never see a half-filled shop.
    with Session(get_engine()) as session, session.begin():
        if "--if-empty" in sys.argv and session.query(models.Product).count():
            print("The shop already has products, so nothing was changed")
            return
        local = session.get_bind().url.host in {"127.0.0.1", "localhost"}
        customers = (
            session.query(models.Account).count()
            or session.query(models.Order).count()
        )
        if not local and customers:
            sys.exit("Stopped: this database has customers in it.")
        empty(session)
        load(session)
        count = session.query(models.Product).count()
    print(f"Loaded {count} products")


if __name__ == "__main__":
    main()
