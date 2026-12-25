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
    Index,
    MetaData,
    UniqueConstraint,
    func,
    text,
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


class Account(Base):
    __tablename__ = "account"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Always lower case, so one address cannot have two accounts.
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    # For the newest confirmation link. Older links stop working.
    confirm_key_hash: Mapped[str | None]
    confirm_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SignIn(Base):
    """One signed-in browser. Deleting the row signs it out."""

    __tablename__ = "sign_in"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    # The key itself is only in the shopper's cookie.
    key_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    account: Mapped[Account] = relationship()


class PasswordReset(Base):
    """A link that was emailed to someone who forgot their password."""

    __tablename__ = "password_reset"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    key_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    account: Mapped[Account] = relationship()


class Attempt(Base):
    """One try at something that is limited, such as a password."""

    __tablename__ = "attempt"
    __table_args__ = (Index("ix_attempt_what_at", "what", "at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    what: Mapped[str]
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Basket(Base):
    """A basket belongs to an account or to a guest, never to both."""

    __tablename__ = "basket"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(account_id, guest_key_hash) = 1", name="one_owner"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), unique=True
    )
    guest_key_hash: Mapped[str | None] = mapped_column(unique=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    lines: Mapped[list["BasketLine"]] = relationship(
        order_by="BasketLine.added_at, BasketLine.variant_id",
        passive_deletes=True,
    )


class BasketLine(Base):
    __tablename__ = "basket_line"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )

    basket_id: Mapped[int] = mapped_column(
        ForeignKey("basket.id", ondelete="CASCADE"), primary_key=True
    )
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("variant.id"), primary_key=True, index=True
    )
    quantity: Mapped[int]
    # Used only to say that a price has changed, never to charge.
    price_seen: Mapped[int]
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    variant: Mapped[Variant] = relationship()


class Address(Base):
    __tablename__ = "address"
    __table_args__ = (
        # The database allows one usual address for each account.
        Index(
            "uq_address_usual",
            "account_id",
            unique=True,
            postgresql_where=text("is_usual"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    full_name: Mapped[str]
    phone: Mapped[str]
    street: Mapped[str]
    area: Mapped[str]
    town: Mapped[str]
    region: Mapped[str]
    digital_address: Mapped[str]
    is_usual: Mapped[bool] = mapped_column(default=False)


class Wish(Base):
    """A product someone has saved for later."""

    __tablename__ = "wish"

    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("product.id"), primary_key=True, index=True
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
