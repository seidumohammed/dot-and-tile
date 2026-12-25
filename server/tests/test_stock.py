"""The rules the database itself keeps about stock."""

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.check_stock import differences
from app.models import StockMovement, StockReason, Variant


@pytest.fixture
def variant(session: Session) -> Variant:
    found = session.scalar(
        select(Variant).where(Variant.on_hand > 6).order_by(Variant.id)
    )
    assert found
    return found


def add(session: Session, variant: Variant, change: int, reason: str) -> None:
    session.add(
        StockMovement(
            variant_id=variant.id, change=change, reason=StockReason(reason)
        )
    )
    session.flush()


def test_sample_data_matches_its_history(session):
    assert differences(session) == []


def test_adding_a_line_changes_the_count(session, variant):
    before = variant.on_hand
    add(session, variant, 10, "received")
    add(session, variant, -4, "sold")
    session.refresh(variant)
    assert variant.on_hand == before + 6
    assert differences(session) == []


def test_stock_cannot_go_below_zero(session, variant):
    with pytest.raises(IntegrityError, match="on_hand_not_negative"):
        add(session, variant, -(variant.on_hand + 1), "sold")


def test_count_cannot_be_set_directly(session, variant):
    with pytest.raises(ProgrammingError, match="Add a stock movement"):
        session.execute(
            update(Variant).where(Variant.id == variant.id).values(on_hand=99)
        )


def test_new_variant_cannot_start_with_stock(session, variant):
    with pytest.raises(ProgrammingError, match="Add a stock movement"):
        session.add(
            Variant(
                product_id=variant.product_id,
                sku="NEW",
                size="Huge",
                price_pesewas=100,
                on_hand=5,
                position=9,
            )
        )
        session.flush()


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE stock_movement SET change = 1",
        "DELETE FROM stock_movement",
    ],
)
def test_history_cannot_be_rewritten(session, statement):
    with pytest.raises(ProgrammingError, match="cannot be changed"):
        session.execute(text(statement))


@pytest.mark.parametrize(
    ("change", "reason"),
    [(-1, "received"), (1, "sold"), (1, "damaged"), (-1, "returned")],
)
def test_direction_must_fit_the_reason(session, variant, change, reason):
    with pytest.raises(IntegrityError, match="direction_fits_reason"):
        add(session, variant, change, reason)


def test_price_can_still_be_changed(session, variant):
    variant.price_pesewas += 100
    session.flush()


def test_same_size_twice_is_refused(session):
    mug = session.scalar(select(Variant).where(Variant.colour_id.is_(None)))
    session.add(
        Variant(
            product_id=mug.product_id,
            sku="COPY",
            size=mug.size,
            price_pesewas=100,
            position=9,
        )
    )
    with pytest.raises(IntegrityError, match="uq_variant_product_id"):
        session.flush()


def test_check_finds_a_wrong_count(session, variant):
    # Switch the guard off, as someone with full access could.
    session.execute(text("ALTER TABLE variant DISABLE TRIGGER USER"))
    session.execute(
        update(Variant)
        .where(Variant.id == variant.id)
        .values(on_hand=Variant.on_hand + 1)
    )
    assert [row[0] for row in differences(session)] == [variant.sku]
