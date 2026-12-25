"""Stock, as the people who count it see it."""

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app import catalogue, models, staff_schemas, team
from app.models import StockReason
from app.problems import ShopperError

PAGE = 50


def rows_with_names():
    return (
        select(models.Variant)
        .join(models.Variant.product)
        .join(models.Product.kind)
        .join(models.Product.pattern)
        .options(
            joinedload(models.Variant.colour),
            joinedload(models.Variant.product).options(
                joinedload(models.Product.kind),
                joinedload(models.Product.pattern),
            ),
        )
        .order_by(
            models.Kind.position,
            models.Pattern.position,
            models.Variant.position,
            models.Variant.id,
        )
    )


def row(variant: models.Variant) -> dict[str, object]:
    return {
        "sku": variant.sku,
        "product": variant.product.slug,
        "name": variant.product.name,
        "size": variant.size,
        "colour": variant.colour.name if variant.colour else "",
        "on_hand": variant.on_hand,
        "held": variant.held,
    }


def shelves(
    session: Session, find: str, only: str, page: int
) -> staff_schemas.StockPage:
    query = rows_with_names()
    # Every word has to be somewhere, so "tee ink" finds ink tees.
    for word in find.split()[:6]:
        query = query.where(
            (
                models.Variant.sku
                + " "
                + models.Kind.name
                + " in "
                + models.Pattern.name
            ).icontains(word, autoescape=True)
        )
    if only == "sold_out":
        query = query.where(models.Variant.on_hand == 0)
    elif only == "low":
        query = query.where(
            models.Variant.on_hand.between(1, catalogue.LOW_STOCK)
        )
    found = session.scalars(
        query.offset((page - 1) * PAGE).limit(PAGE + 1)
    ).all()
    return staff_schemas.StockPage(
        rows=[staff_schemas.StockRow(**row(v)) for v in found[:PAGE]],
        more=len(found) > PAGE,
    )


def read(session: Session, sku: str) -> staff_schemas.StockCard:
    variant = session.scalar(
        rows_with_names().where(models.Variant.sku == sku)
    )
    if variant is None:
        raise ShopperError("form", "There is no such item.", 404)
    history = session.scalars(
        select(models.StockMovement)
        .where(models.StockMovement.variant_id == variant.id)
        .order_by(models.StockMovement.id.desc())
        .limit(PAGE)
    )
    return staff_schemas.StockCard(
        **row(variant),
        history=[
            staff_schemas.MovementOut(
                change=line.change,
                reason=line.reason.value,
                note=line.note,
                at=line.created_at,
            )
            for line in history
        ],
    )


def change(
    session: Session,
    me: models.Account,
    sku: str,
    form: staff_schemas.StockChange,
) -> None:
    """Add a line to the history, if the count is still what they saw.

    The lock is the one that the checkout takes, so a sale cannot slip
    in between looking and writing.
    """
    variant = session.scalar(
        select(models.Variant)
        .where(models.Variant.sku == sku)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if variant is None:
        raise ShopperError("form", "There is no such item.", 404)
    before = variant.on_hand
    if before != form.seen:
        session.rollback()
        raise ShopperError(
            "form",
            f"The count is {before} now. It changed after you opened this "
            "page, so check it and try again.",
        )
    if form.action == "received":
        by, reason = form.amount, StockReason.RECEIVED
        detail = f"Received {form.amount}"
    elif form.action == "damaged":
        by, reason = -form.amount, StockReason.DAMAGED
        detail = f"Took out {form.amount} damaged"
    else:
        by, reason = form.amount - before, StockReason.CORRECTED
        detail = f"Counted {form.amount}"
    if by == 0:
        raise ShopperError(
            "amount",
            "That is the count we have already."
            if form.action == "counted"
            else "Enter 1 or more.",
        )
    if before + by < 0:
        raise ShopperError("amount", f"There are only {before} in stock.")
    session.add(
        models.StockMovement(
            variant_id=variant.id, change=by, reason=reason, note=form.note
        )
    )
    team.log(
        session,
        me,
        sku,
        f"/staff/stock/{sku}",
        f"{detail}, so {before} became {before + by}",
    )
    session.commit()
