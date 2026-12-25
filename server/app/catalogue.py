"""Reading the catalogue."""

from collections.abc import Iterable

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app import models, schemas

LOW_STOCK = 5


def availability(on_hand: int) -> schemas.Availability:
    if on_hand <= 0:
        return "sold_out"
    return "low" if on_hand <= LOW_STOCK else "in_stock"


def listed_products() -> Select[tuple[models.Product]]:
    """Select listed products with everything a card needs.

    Loading the related rows here keeps the number of queries the same
    however many products there are.
    """
    return (
        select(models.Product)
        .join(models.Product.kind)
        .join(models.Product.pattern)
        .where(models.Product.is_listed)
        .options(
            joinedload(models.Product.kind).joinedload(models.Kind.category),
            joinedload(models.Product.pattern),
            selectinload(models.Product.variants).joinedload(
                models.Variant.colour
            ),
            selectinload(models.Product.pictures),
        )
        .order_by(models.Kind.position, models.Pattern.position)
    )


def colours_of(product: models.Product) -> list[models.Colour]:
    found = {v.colour_id: v.colour for v in product.variants if v.colour}
    return sorted(found.values(), key=lambda colour: colour.position)


def category_out(category: models.Category) -> schemas.CategoryOut:
    return schemas.CategoryOut(
        slug=category.slug, name=category.name, blurb=category.blurb
    )


def pattern_out(pattern: models.Pattern) -> schemas.PatternOut:
    return schemas.PatternOut(
        slug=pattern.slug, name=pattern.name, story=pattern.story
    )


def colour_out(colour: models.Colour) -> schemas.ColourOut:
    return schemas.ColourOut(
        slug=colour.slug, name=colour.name, swatch=colour.swatch
    )


def pictures_out(product: models.Product) -> list[schemas.PictureOut]:
    slugs = {colour.id: colour.slug for colour in colours_of(product)}
    return [
        schemas.PictureOut(
            name=picture.name,
            alt=picture.alt,
            colour=slugs.get(picture.colour_id),
        )
        for picture in product.pictures
    ]


def card(
    product: models.Product, variants: list[models.Variant] | None = None
) -> schemas.ProductCard:
    """Describe a product, or only the given variants of it.

    Someone who filters for ink tees should see an ink tee and the price
    of an ink tee.
    """
    chosen = variants or product.variants
    prices = {variant.price_pesewas for variant in chosen}
    pictures = pictures_out(product)
    colours = {v.colour.slug for v in chosen if v.colour}
    picture = next((p for p in pictures if p.colour in colours), pictures[0])
    return schemas.ProductCard(
        slug=product.slug,
        name=product.name,
        kind=product.kind.name,
        pattern=product.pattern.name,
        lowest_price=min(prices),
        has_price_range=len(prices) > 1,
        colours=[colour_out(colour) for colour in colours_of(product)],
        picture=picture,
        # One size running low is not news. The whole product is.
        availability=availability(sum(v.on_hand for v in chosen)),
    )


def cards(products: Iterable[models.Product]) -> list[schemas.ProductCard]:
    """Make cards, leaving out products with nothing to sell or show."""
    return [card(p) for p in products if p.variants and p.pictures]


def menu(session: Session) -> schemas.CatalogueOut:
    categories = session.scalars(
        select(models.Category).order_by(models.Category.position)
    )
    patterns = session.scalars(
        select(models.Pattern).order_by(models.Pattern.position)
    )
    return schemas.CatalogueOut(
        categories=[category_out(category) for category in categories],
        patterns=[pattern_out(pattern) for pattern in patterns],
    )


def pattern_page(session: Session, slug: str) -> schemas.PatternPage | None:
    pattern = session.scalar(
        select(models.Pattern).where(models.Pattern.slug == slug)
    )
    if pattern is None:
        return None
    products = cards(
        session.scalars(
            listed_products().where(models.Product.pattern_id == pattern.id)
        )
    )
    kinds = session.scalars(
        select(models.Kind.name).order_by(models.Kind.position)
    )
    made = {product.kind for product in products}
    return schemas.PatternPage(
        pattern=pattern_out(pattern),
        products=products,
        not_made=[kind for kind in kinds if kind not in made],
    )


def product_page(session: Session, slug: str) -> schemas.ProductOut | None:
    product = session.scalar(
        listed_products().where(models.Product.slug == slug)
    )
    if product is None or not product.variants or not product.pictures:
        return None

    same_kind = session.execute(
        select(models.Pattern.slug, models.Pattern.name, models.Product.slug)
        .outerjoin(
            models.Product,
            (models.Product.pattern_id == models.Pattern.id)
            & (models.Product.kind_id == product.kind_id)
            & models.Product.is_listed,
        )
        .order_by(models.Pattern.position)
    )
    also = session.scalars(
        listed_products().where(
            models.Product.pattern_id == product.pattern_id,
            models.Product.id != product.id,
        )
    )
    return schemas.ProductOut(
        slug=product.slug,
        name=product.name,
        kind=product.kind.name,
        description=product.kind.description,
        details=product.kind.details,
        category=category_out(product.kind.category),
        pattern=pattern_out(product.pattern),
        colours=[colour_out(colour) for colour in colours_of(product)],
        # A dict keeps the first of each size, in the order given.
        sizes=list(dict.fromkeys(v.size for v in product.variants)),
        variants=[variant_out(variant) for variant in product.variants],
        pictures=pictures_out(product),
        patterns=[
            schemas.PatternChoice(slug=slug, name=name, product=other)
            for slug, name, other in same_kind
        ],
        also_in_pattern=cards(also),
    )


def variant_out(variant: models.Variant) -> schemas.VariantOut:
    state = availability(variant.on_hand)
    return schemas.VariantOut(
        sku=variant.sku,
        size=variant.size,
        colour=variant.colour.slug if variant.colour else None,
        price=variant.price_pesewas,
        availability=state,
        left=variant.on_hand if state == "low" else None,
    )
