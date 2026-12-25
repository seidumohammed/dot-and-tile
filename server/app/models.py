"""Database tables.

A product is one kind of item in one pattern, such as a tee in Harbour
Grid. A variant is a version a shopper can buy: a size and, for some
kinds, a colour. Stock and price belong to the variant.
"""

import enum
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    MetaData,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Category(Base):
    __tablename__ = "category"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    blurb: Mapped[str]
    position: Mapped[int]


class Pattern(Base):
    __tablename__ = "pattern"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    # Extra words that should find this pattern.
    search_words: Mapped[str] = mapped_column(default="", server_default="")
    story: Mapped[str]
    position: Mapped[int]


class Colour(Base):
    __tablename__ = "colour"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    swatch: Mapped[str]
    position: Mapped[int]


class Kind(Base):
    """A type of item, such as a mug, before a pattern is chosen."""

    __tablename__ = "kind"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("category.id"), index=True
    )
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    # Extra words that should find this item.
    search_words: Mapped[str] = mapped_column(default="", server_default="")
    description: Mapped[str]
    details: Mapped[str]
    position: Mapped[int]

    category: Mapped[Category] = relationship()


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (UniqueConstraint("kind_id", "pattern_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind_id: Mapped[int] = mapped_column(ForeignKey("kind.id"))
    pattern_id: Mapped[int] = mapped_column(
        ForeignKey("pattern.id"), index=True
    )
    slug: Mapped[str] = mapped_column(unique=True)
    # A product is hidden, never deleted, so old orders keep their link.
    is_listed: Mapped[bool] = mapped_column(default=True)

    kind: Mapped[Kind] = relationship()
    pattern: Mapped[Pattern] = relationship()
    variants: Mapped[list["Variant"]] = relationship(
        order_by="Variant.position", back_populates="product"
    )
    pictures: Mapped[list["Picture"]] = relationship(
        order_by="Picture.position"
    )

    @property
    def name(self) -> str:
        return f"{self.kind.name} in {self.pattern.name}"


class Variant(Base):
    __tablename__ = "variant"
    __table_args__ = (
        # Without this, two rows with no colour would not be equal.
        UniqueConstraint(
            "product_id",
            "size",
            "colour_id",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("price_pesewas > 0", name="price_positive"),
        CheckConstraint("on_hand >= 0", name="on_hand_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("product.id"))
    colour_id: Mapped[int | None] = mapped_column(ForeignKey("colour.id"))
    sku: Mapped[str] = mapped_column(unique=True)
    size: Mapped[str]
    price_pesewas: Mapped[int]
    # Kept by a database trigger. Add a StockMovement to change it.
    on_hand: Mapped[int] = mapped_column(default=0)
    position: Mapped[int]

    product: Mapped[Product] = relationship(back_populates="variants")
    colour: Mapped[Colour | None] = relationship()


class Picture(Base):
    __tablename__ = "picture"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("product.id"), index=True
    )
    # Set when the picture shows one colour only.
    colour_id: Mapped[int | None] = mapped_column(ForeignKey("colour.id"))
    # The file name without its width, such as mug-night-bus.
    name: Mapped[str]
    alt: Mapped[str]
    position: Mapped[int]


class StockReason(enum.StrEnum):
    RECEIVED = "received"
    SOLD = "sold"
    RETURNED = "returned"
    DAMAGED = "damaged"
    CORRECTED = "corrected"


class StockMovement(Base):
    """One line in the stock history. Lines are only ever added."""

    __tablename__ = "stock_movement"
    __table_args__ = (
        CheckConstraint("change <> 0", name="change_not_zero"),
        CheckConstraint(
            "(reason NOT IN ('received', 'returned') OR change > 0) AND "
            "(reason NOT IN ('sold', 'damaged') OR change < 0)",
            name="direction_fits_reason",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("variant.id"), index=True
    )
    change: Mapped[int]
    reason: Mapped[StockReason] = mapped_column(
        Enum(
            StockReason,
            native_enum=False,
            create_constraint=True,
            name="reason_known",
            values_callable=lambda reasons: [r.value for r in reasons],
            length=20,
        )
    )
    note: Mapped[str] = mapped_column(default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
