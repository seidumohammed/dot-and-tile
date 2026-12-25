"""Products, as the people who look after them see them."""

import re

from sqlalchemy import delete, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app import catalogue, models, pictures, staff_schemas, team
from app.problems import ShopperError

MOST_PICTURES = 8


def sku_for(product_slug: str, size: str, colour: str | None) -> str:
    parts = (product_slug, size.replace(" ", ""), colour)
    return "-".join(part for part in parts if part).upper()


def money(pesewas: int) -> str:
    return f"GH₵ {pesewas / 100:,.2f}".removesuffix(".00")


def every_product():
    return (
        select(models.Product)
        .join(models.Product.kind)
        .join(models.Product.pattern)
        .options(
            joinedload(models.Product.kind),
            joinedload(models.Product.pattern),
            selectinload(models.Product.variants).joinedload(
                models.Variant.colour
            ),
            selectinload(models.Product.pictures),
        )
        .order_by(models.Kind.position, models.Pattern.position)
    )


def cards(session: Session) -> list[staff_schemas.StaffProductCard]:
    return [
        staff_schemas.StaffProductCard(
            slug=product.slug,
            name=product.name,
            is_listed=product.is_listed,
            picture=product.pictures[0].name if product.pictures else None,
            versions=len(product.variants),
            on_hand=sum(v.on_hand for v in product.variants),
        )
        for product in session.scalars(every_product())
    ]


def find(session: Session, slug: str, lock: bool = False) -> models.Product:
    """Find a product. Lock it before adding to or taking from it."""
    if lock:
        session.execute(
            select(models.Product.id)
            .where(models.Product.slug == slug)
            .with_for_update()
        )
    product = session.scalar(
        every_product()
        .where(models.Product.slug == slug)
        .execution_options(populate_existing=True)
    )
    if product is None:
        raise ShopperError("form", "There is no such product.", 404)
    return product


def note(
    session: Session, me: models.Account, product: models.Product, what: str
) -> None:
    team.log(
        session, me, product.name, f"/staff/products/{product.slug}", what
    )


def read(session: Session, slug: str) -> staff_schemas.StaffProduct:
    product = find(session, slug)
    had_stock = set(
        session.scalars(
            select(models.StockMovement.variant_id).where(
                models.StockMovement.variant_id.in_(
                    [v.id for v in product.variants]
                )
            )
        )
    )
    colours = session.scalars(
        select(models.Colour).order_by(models.Colour.position)
    ).all()
    names = {colour.id: colour.name for colour in colours}
    return staff_schemas.StaffProduct(
        slug=product.slug,
        name=product.name,
        is_listed=product.is_listed,
        kind=product.kind.name,
        shared_with=session.scalar(
            select(func.count()).where(
                models.Product.kind_id == product.kind_id,
                models.Product.id != product.id,
            )
        ),
        description=product.kind.description,
        details=product.kind.details,
        versions=[
            staff_schemas.StaffVersion(
                sku=v.sku,
                size=v.size,
                colour=v.colour.name if v.colour else "",
                price=v.price_pesewas,
                on_hand=v.on_hand,
                can_remove=v.id not in had_stock,
            )
            for v in product.variants
        ],
        pictures=[
            staff_schemas.StaffPicture(
                id=p.id,
                name=p.name,
                alt=p.alt,
                colour=names.get(p.colour_id, ""),
            )
            for p in product.pictures
        ],
        colours=[catalogue.colour_out(colour) for colour in colours],
    )


def set_listed(
    session: Session, me: models.Account, slug: str, is_listed: bool
) -> None:
    product = find(session, slug, lock=True)
    if is_listed and not product.variants:
        raise ShopperError("form", "Add a size and a price first.")
    if is_listed and not product.pictures:
        raise ShopperError("form", "Add a picture first.")
    if product.is_listed != is_listed:
        product.is_listed = is_listed
        what = "Put it in the shop" if is_listed else "Hid it from the shop"
        note(session, me, product, what)
    session.commit()


def set_words(
    session: Session,
    me: models.Account,
    slug: str,
    form: staff_schemas.Words,
) -> None:
    product = find(session, slug)
    kind = product.kind
    if (kind.description, kind.details) != (form.description, form.details):
        kind.description = form.description
        kind.details = form.details
        note(session, me, product, f"Changed the words for every {kind.name}")
    session.commit()


def help_for_new(session: Session) -> staff_schemas.NewProductHelp:
    def choices(table) -> list[staff_schemas.Choice]:
        rows = session.scalars(select(table).order_by(table.position))
        return [staff_schemas.Choice(slug=r.slug, name=r.name) for r in rows]

    return staff_schemas.NewProductHelp(
        kinds=choices(models.Kind),
        patterns=choices(models.Pattern),
        categories=choices(models.Category),
    )


def by_slug[T](session: Session, table: type[T], slug: str, field: str) -> T:
    row = session.scalar(select(table).where(table.slug == slug))
    if row is None:
        raise ShopperError(field, "Choose one from the list.", 422)
    return row


def add_kind(
    session: Session, me: models.Account, form: staff_schemas.NewKind
) -> str:
    category = by_slug(session, models.Category, form.category, "category")
    slug = re.sub(r"[^a-z0-9]+", "-", form.name.lower()).strip("-")
    if not slug:
        raise ShopperError("name", "Use letters from A to Z.", 422)
    kind = models.Kind(
        slug=slug,
        name=form.name,
        category_id=category.id,
        description=form.description,
        details=form.details,
        position=session.scalar(
            select(func.coalesce(func.max(models.Kind.position), 0) + 1)
        ),
    )
    try:
        with session.begin_nested():
            session.add(kind)
    except IntegrityError:
        raise ShopperError("name", "We make this already.") from None
    team.log(
        session, me, form.name, "/staff/products/new", "Added a kind of item"
    )
    session.commit()
    return slug


def add_product(
    session: Session, me: models.Account, form: staff_schemas.NewProduct
) -> str:
    """Start a hidden product, with the sizes its siblings have."""
    kind = by_slug(session, models.Kind, form.kind, "kind")
    pattern = by_slug(session, models.Pattern, form.pattern, "pattern")
    sibling = session.scalar(
        every_product().where(models.Product.kind_id == kind.id).limit(1)
    )
    product = models.Product(
        slug=f"{kind.slug}-{pattern.slug}",
        kind=kind,
        pattern=pattern,
        is_listed=False,
    )
    try:
        with session.begin_nested():
            session.add(product)
            session.flush()
            for old in sibling.variants if sibling else []:
                colour = old.colour
                product.variants.append(
                    models.Variant(
                        sku=sku_for(
                            product.slug,
                            old.size,
                            colour.slug if colour else None,
                        ),
                        size=old.size,
                        colour=colour,
                        price_pesewas=old.price_pesewas,
                        position=old.position,
                    )
                )
    except IntegrityError:
        raise ShopperError(
            "pattern", f"We make a {kind.name} in {pattern.name} already."
        ) from None
    note(session, me, product, "Started this product")
    session.commit()
    return product.slug


def add_version(
    session: Session,
    me: models.Account,
    slug: str,
    form: staff_schemas.NewVersion,
) -> None:
    product = find(session, slug, lock=True)
    colour = (
        by_slug(session, models.Colour, form.colour, "colour")
        if form.colour
        else None
    )
    # The product page asks for a colour first, or never.
    if product.variants and bool(product.variants[0].colour) != bool(colour):
        raise ShopperError(
            "colour",
            "The other sizes have no colour, so leave this empty."
            if colour
            else "Choose a colour, as the other sizes have one.",
        )
    try:
        with session.begin_nested():
            session.add(
                models.Variant(
                    product_id=product.id,
                    sku=sku_for(
                        slug, form.size, colour.slug if colour else None
                    ),
                    size=form.size,
                    colour_id=colour.id if colour else None,
                    price_pesewas=form.price,
                    position=max(
                        (v.position + 1 for v in product.variants), default=0
                    ),
                )
            )
    except IntegrityError:
        raise ShopperError("size", "We have this size already.") from None
    named = " ".join(p for p in (form.size, colour and colour.name) if p)
    note(session, me, product, f"Added {named} at {money(form.price)}")
    session.commit()


def find_version(session: Session, sku: str) -> models.Variant:
    variant = session.scalar(
        select(models.Variant)
        .where(models.Variant.sku == sku)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if variant is None:
        raise ShopperError("form", "There is no such size.", 404)
    return variant


def set_price(
    session: Session,
    me: models.Account,
    sku: str,
    form: staff_schemas.PriceChange,
) -> None:
    variant = find_version(session, sku)
    before = variant.price_pesewas
    if before != form.seen:
        raise ShopperError(
            "form",
            f"The price of {sku} is {money(before)} now. "
            "Someone else has changed it.",
        )
    if before != form.price:
        variant.price_pesewas = form.price
        note(
            session,
            me,
            variant.product,
            f"Changed the price of {sku} "
            f"from {money(before)} to {money(form.price)}",
        )
    session.commit()


def remove_version(session: Session, me: models.Account, sku: str) -> None:
    """Remove a size that was added by mistake.

    One that ever had stock stays, because its history has to.
    """
    variant = find_version(session, sku)
    product = find(session, variant.product.slug, lock=True)
    if session.scalar(
        select(exists().where(models.StockMovement.variant_id == variant.id))
    ):
        raise ShopperError("form", "This size has had stock, so it stays.")
    if product.is_listed and len(product.variants) == 1:
        raise ShopperError("form", "Hide the product first.")
    session.execute(
        delete(models.BasketLine).where(
            models.BasketLine.variant_id == variant.id
        )
    )
    session.execute(
        delete(models.Variant).where(models.Variant.id == variant.id)
    )
    note(session, me, product, f"Removed {sku}")
    session.commit()


def add_picture(
    session: Session,
    me: models.Account,
    slug: str,
    alt: str,
    colour_slug: str,
    data: bytes,
) -> None:
    product = find(session, slug)
    alt = staff_schemas.tidy(alt)
    if not 5 <= len(alt) <= 150:
        raise ShopperError(
            "alt", "Say what the picture shows, in 5 to 150 characters.", 422
        )
    colour = (
        by_slug(session, models.Colour, colour_slug, "colour")
        if colour_slug
        else None
    )
    name = pictures.save(session, data)
    # Locked only now, because preparing a picture takes a moment.
    product = find(session, slug, lock=True)
    if len(product.pictures) >= MOST_PICTURES:
        raise ShopperError(
            "picture", f"A product can have {MOST_PICTURES} pictures."
        )
    session.add(
        models.Picture(
            product_id=product.id,
            colour_id=colour.id if colour else None,
            name=name,
            alt=alt,
            position=max(
                (p.position + 1 for p in product.pictures), default=0
            ),
        )
    )
    note(session, me, product, "Added a picture")
    session.commit()


def own_picture(
    session: Session, picture_id: int
) -> tuple[models.Product, models.Picture]:
    slug = session.scalar(
        select(models.Product.slug)
        .join(models.Picture, models.Picture.product_id == models.Product.id)
        .where(models.Picture.id == picture_id)
    )
    product = find(session, slug or "", lock=True)
    picture = next((p for p in product.pictures if p.id == picture_id), None)
    if picture is None:
        raise ShopperError("form", "That picture is gone.", 404)
    return product, picture


def show_first(session: Session, me: models.Account, picture_id: int) -> None:
    product, picture = own_picture(session, picture_id)
    rest = [p for p in product.pictures if p is not picture]
    for position, one in enumerate([picture, *rest]):
        one.position = position
    note(session, me, product, "Chose another first picture")
    session.commit()


def remove_picture(
    session: Session, me: models.Account, picture_id: int
) -> None:
    """Remove a picture, but keep its files if an order shows it."""
    product, picture = own_picture(session, picture_id)
    if product.is_listed and len(product.pictures) == 1:
        raise ShopperError(
            "form", "The shop needs one picture. Add another first."
        )
    name = picture.name
    session.delete(picture)
    if not session.scalar(
        select(exists().where(models.OrderLine.picture == name))
    ):
        session.execute(
            delete(models.PictureFile).where(
                models.PictureFile.name.startswith(f"{name}-")
            )
        )
    note(session, me, product, "Removed a picture")
    session.commit()
