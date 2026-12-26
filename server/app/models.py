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
    select,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    column_property,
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

    @property
    def free(self) -> int:
        """Return how many nobody has bought or is paying for."""
        return max(self.on_hand - self.held, 0)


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


class PictureFile(Base):
    """One size of a picture that staff uploaded.

    The free server loses its files whenever it restarts, so they are
    kept here. Names are random and never used twice.
    """

    __tablename__ = "picture_file"

    # Such as u-1f0c...-800.webp.
    name: Mapped[str] = mapped_column(primary_key=True)
    data: Mapped[bytes]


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
        # An order can sell each thing once, however often it is told
        # that the payment arrived.
        Index(
            "uq_stock_movement_sale",
            "order_id",
            "variant_id",
            unique=True,
            postgresql_where=text("reason = 'sold'"),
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
    order_id: Mapped[int | None] = mapped_column(ForeignKey("shop_order.id"))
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

    staff: Mapped["Staff | None"] = relationship(back_populates="account")


class Role(enum.StrEnum):
    OWNER = "owner"
    # Packs orders and counts stock.
    PACKER = "packer"
    # Looks after products, prices and pictures.
    EDITOR = "editor"


class Staff(Base):
    """An account that may open the staff area."""

    __tablename__ = "staff"

    # Not deleted with the account. Someone leaves the team first.
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id"), primary_key=True
    )
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            native_enum=False,
            create_constraint=True,
            name="role_known",
            values_callable=lambda roles: [r.value for r in roles],
            length=20,
        )
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    account: Mapped[Account] = relationship(back_populates="staff")


class Activity(Base):
    """One thing that staff changed. Lines are only ever added.

    Each is saved in the same transaction as the change. None may hold a
    shopper's name, phone number or address.
    """

    __tablename__ = "activity"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Empty once that person has left and deleted their account.
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("account.id", ondelete="SET NULL"), index=True
    )
    # What was changed, such as an order number, and its page.
    subject: Mapped[str]
    path: Mapped[str]
    detail: Mapped[str]
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    account: Mapped[Account | None] = relationship()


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
    # When the password was last typed here. The staff area looks at it.
    proved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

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


class OrderStatus(enum.StrEnum):
    AWAITING_PAYMENT = "awaiting_payment"
    PAID = "paid"
    PACKED = "packed"
    SENT = "sent"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class Order(Base):
    """What someone asked for, copied so later changes never reach it.

    While an order awaits payment, and until hold_until, its items are
    held. Nothing has to run for a hold to end.
    """

    __tablename__ = "shop_order"
    __table_args__ = (
        CheckConstraint(
            "total_pesewas = items_pesewas + delivery_pesewas",
            name="total_adds_up",
        ),
        CheckConstraint(
            "items_pesewas > 0 AND delivery_pesewas >= 0",
            name="amounts_make_sense",
        ),
        # An account can hold stock with one order at a time.
        Index(
            "uq_shop_order_waiting",
            "account_id",
            unique=True,
            postgresql_where=text("status = 'awaiting_payment'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # What people see. It is also the payment's reference.
    number: Mapped[str] = mapped_column(unique=True)
    # Empty once the account is deleted. The sale itself is kept.
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("account.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[OrderStatus] = mapped_column(
        Enum(
            OrderStatus,
            native_enum=False,
            create_constraint=True,
            name="status_known",
            values_callable=lambda states: [s.value for s in states],
            length=20,
        )
    )
    hold_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    items_pesewas: Mapped[int]
    delivery_pesewas: Mapped[int]
    total_pesewas: Mapped[int]
    delivery: Mapped[str]
    full_name: Mapped[str]
    phone: Mapped[str]
    street: Mapped[str]
    area: Mapped[str]
    town: Mapped[str]
    region: Mapped[str]
    digital_address: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # When each step happened. Undoing a step empties it again.
    packed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    # Who carries the parcel, and what they call it.
    courier: Mapped[str] = mapped_column(default="", server_default="")
    tracking: Mapped[str] = mapped_column(default="", server_default="")

    lines: Mapped[list["OrderLine"]] = relationship(order_by="OrderLine.id")
    payment: Mapped["Payment"] = relationship(back_populates="order")
    returns: Mapped[list["Return"]] = relationship(
        back_populates="order", order_by="Return.id"
    )


class OrderLine(Base):
    __tablename__ = "order_line"
    __table_args__ = (
        UniqueConstraint("order_id", "variant_id"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("price_pesewas > 0", name="price_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("shop_order.id"))
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("variant.id"), index=True
    )
    product: Mapped[str]
    name: Mapped[str]
    size: Mapped[str]
    colour: Mapped[str]
    picture: Mapped[str]
    price_pesewas: Mapped[int]
    quantity: Mapped[int]


class Payment(Base):
    """One order's payment. Paystack knows it by the order's number."""

    __tablename__ = "payment"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(paid_at, paid_pesewas) IN (0, 2)",
            name="paid_or_not",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("shop_order.id"), unique=True
    )
    # Paystack's page for paying. Empty if Paystack never answered.
    pay_url: Mapped[str | None]
    # When we last asked Paystack about it.
    asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_pesewas: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    order: Mapped[Order] = relationship(back_populates="payment")
    refunds: Mapped[list["Refund"]] = relationship(
        back_populates="payment", order_by="Refund.id"
    )


class RefundStatus(enum.StrEnum):
    WAITING = "waiting"
    SENT = "sent"
    DONE = "done"
    FAILED = "failed"


class Refund(Base):
    """Money to give back: all of a payment, or a part of it.

    The row is written in the same transaction that decides on it, and
    sent to Paystack afterwards, so a crash cannot lose it.
    """

    __tablename__ = "refund"
    __table_args__ = (
        CheckConstraint("amount_pesewas > 0", name="amount_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(
        ForeignKey("payment.id"), index=True
    )
    # What Paystack knows it by. It stays the same however often we try.
    reference: Mapped[str] = mapped_column(unique=True)
    # A return is paid back once.
    return_id: Mapped[int | None] = mapped_column(
        ForeignKey("order_return.id"), unique=True
    )
    amount_pesewas: Mapped[int]
    # The shopper can read this.
    reason: Mapped[str]
    status: Mapped[RefundStatus] = mapped_column(
        Enum(
            RefundStatus,
            native_enum=False,
            create_constraint=True,
            name="status_known",
            values_callable=lambda states: [s.value for s in states],
            length=20,
        )
    )
    tries: Mapped[int] = mapped_column(default=0)
    tried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    payment: Mapped[Payment] = relationship(back_populates="refunds")


class ReturnStatus(enum.StrEnum):
    ASKED = "asked"
    AGREED = "agreed"
    REFUSED = "refused"
    WITHDRAWN = "withdrawn"
    RECEIVED = "received"


class ReturnReason(enum.StrEnum):
    DAMAGED = "damaged"
    WRONG_ITEM = "wrong_item"
    CHANGED_MIND = "changed_mind"


class Return(Base):
    """A shopper's wish to send part of an order back."""

    __tablename__ = "order_return"
    __table_args__ = (
        # One at a time, so two requests cannot be about the same mug.
        Index(
            "uq_order_return_open",
            "order_id",
            unique=True,
            postgresql_where=text("status IN ('asked', 'agreed')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("shop_order.id"), index=True
    )
    status: Mapped[ReturnStatus] = mapped_column(
        Enum(
            ReturnStatus,
            native_enum=False,
            create_constraint=True,
            name="status_known",
            values_callable=lambda states: [s.value for s in states],
            length=20,
        )
    )
    reason: Mapped[ReturnReason] = mapped_column(
        Enum(
            ReturnReason,
            native_enum=False,
            create_constraint=True,
            name="reason_known",
            values_callable=lambda reasons: [r.value for r in reasons],
            length=20,
        )
    )
    # The shopper's words and ours. Both go when the account does.
    note: Mapped[str] = mapped_column(default="")
    answer: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    order: Mapped[Order] = relationship(back_populates="returns")
    lines: Mapped[list["ReturnLine"]] = relationship(order_by="ReturnLine.id")
    refund: Mapped[Refund | None] = relationship()


class ReturnLine(Base):
    __tablename__ = "return_line"
    __table_args__ = (
        UniqueConstraint("return_id", "order_line_id"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint(
            "good >= 0 AND damaged >= 0 AND good + damaged <= quantity",
            name="no_more_than_asked",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    return_id: Mapped[int] = mapped_column(ForeignKey("order_return.id"))
    order_line_id: Mapped[int] = mapped_column(
        ForeignKey("order_line.id"), index=True
    )
    quantity: Mapped[int]
    # What really arrived: fit to sell again, and not.
    good: Mapped[int] = mapped_column(default=0)
    damaged: Mapped[int] = mapped_column(default=0)

    line: Mapped[OrderLine] = relationship()


class Letter(Base):
    """An email about an order, waiting to be sent or sent already.

    It is saved in the same transaction as the news it brings. The
    worker sends it afterwards, and tries again if that fails.
    """

    __tablename__ = "letter"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    order_id: Mapped[int] = mapped_column(
        ForeignKey("shop_order.id"), index=True
    )
    # The step it is about, so undoing the step can take it back.
    about: Mapped[str]
    subject: Mapped[str]
    words: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tries: Mapped[int] = mapped_column(default=0)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    account: Mapped["Account"] = relationship()


# How many of a variant are held by orders that await payment. It is
# worked out each time, so an ended hold stops counting at once.
Variant.held = column_property(
    select(func.coalesce(func.sum(OrderLine.quantity), 0))
    .join(Order, Order.id == OrderLine.order_id)
    .where(
        OrderLine.variant_id == Variant.id,
        Order.status == OrderStatus.AWAITING_PAYMENT,
        Order.hold_until > func.now(),
    )
    .correlate_except(OrderLine, Order)
    .scalar_subquery()
)
