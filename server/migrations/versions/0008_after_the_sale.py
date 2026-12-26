"""after the sale."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "letter",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("about", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("words", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tries", sa.Integer(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            name=op.f("fk_letter_account_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["shop_order.id"], name=op.f("fk_letter_order_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_letter")),
    )
    op.create_index(
        op.f("ix_letter_account_id"), "letter", ["account_id"], unique=False
    )
    op.create_index(
        op.f("ix_letter_order_id"), "letter", ["order_id"], unique=False
    )
    op.create_table(
        "order_return",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "asked",
                "agreed",
                "refused",
                "withdrawn",
                "received",
                name="status_known",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "reason",
            sa.Enum(
                "damaged",
                "wrong_item",
                "changed_mind",
                name="reason_known",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.String(), nullable=False),
        sa.Column("answer", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["shop_order.id"],
            name=op.f("fk_order_return_order_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_return")),
    )
    op.create_index(
        op.f("ix_order_return_order_id"),
        "order_return",
        ["order_id"],
        unique=False,
    )
    op.create_index(
        "uq_order_return_open",
        "order_return",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('asked', 'agreed')"),
    )
    op.create_table(
        "return_line",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("return_id", sa.Integer(), nullable=False),
        sa.Column("order_line_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("good", sa.Integer(), nullable=False),
        sa.Column("damaged", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "good >= 0 AND damaged >= 0 AND good + damaged <= quantity",
            name=op.f("ck_return_line_no_more_than_asked"),
        ),
        sa.CheckConstraint(
            "quantity > 0", name=op.f("ck_return_line_quantity_positive")
        ),
        sa.ForeignKeyConstraint(
            ["order_line_id"],
            ["order_line.id"],
            name=op.f("fk_return_line_order_line_id"),
        ),
        sa.ForeignKeyConstraint(
            ["return_id"],
            ["order_return.id"],
            name=op.f("fk_return_line_return_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_return_line")),
        sa.UniqueConstraint(
            "return_id", "order_line_id", name=op.f("uq_return_line_return_id")
        ),
    )
    op.create_index(
        op.f("ix_return_line_order_line_id"),
        "return_line",
        ["order_line_id"],
        unique=False,
    )
    op.add_column("refund", sa.Column("reference", sa.String()))
    # Refunds so far were the only one for their payment, and Paystack
    # already knows them by this name.
    op.execute(
        "UPDATE refund SET reference = shop_order.number || '-refund' "
        "FROM payment JOIN shop_order ON shop_order.id = payment.order_id "
        "WHERE payment.id = refund.payment_id"
    )
    op.alter_column("refund", "reference", nullable=False)
    op.add_column(
        "refund", sa.Column("return_id", sa.Integer(), nullable=True)
    )
    op.drop_constraint(op.f("uq_refund_payment_id"), "refund", type_="unique")
    op.create_index(
        op.f("ix_refund_payment_id"), "refund", ["payment_id"], unique=False
    )
    op.create_unique_constraint(
        op.f("uq_refund_reference"), "refund", ["reference"]
    )
    op.create_unique_constraint(
        op.f("uq_refund_return_id"), "refund", ["return_id"]
    )
    op.create_foreign_key(
        op.f("fk_refund_return_id"),
        "refund",
        "order_return",
        ["return_id"],
        ["id"],
    )
    op.add_column(
        "shop_order",
        sa.Column("packed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "shop_order",
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "shop_order",
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "shop_order",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "shop_order",
        sa.Column("courier", sa.String(), server_default="", nullable=False),
    )
    op.add_column(
        "shop_order",
        sa.Column("tracking", sa.String(), server_default="", nullable=False),
    )
    # We did not keep these times before. An order that was already
    # delivered gets its full time to ask for a return.
    op.execute(
        "UPDATE shop_order SET packed_at = now() "
        "WHERE status IN ('packed', 'sent', 'delivered')"
    )
    op.execute(
        "UPDATE shop_order SET sent_at = now() "
        "WHERE status IN ('sent', 'delivered')"
    )
    op.execute(
        "UPDATE shop_order SET delivered_at = now() WHERE status = 'delivered'"
    )


def downgrade() -> None:
    op.drop_column("shop_order", "tracking")
    op.drop_column("shop_order", "courier")
    op.drop_column("shop_order", "cancelled_at")
    op.drop_column("shop_order", "delivered_at")
    op.drop_column("shop_order", "sent_at")
    op.drop_column("shop_order", "packed_at")
    op.drop_constraint(
        op.f("fk_refund_return_id"), "refund", type_="foreignkey"
    )
    op.drop_constraint(op.f("uq_refund_return_id"), "refund", type_="unique")
    op.drop_constraint(op.f("uq_refund_reference"), "refund", type_="unique")
    op.drop_index(op.f("ix_refund_payment_id"), table_name="refund")
    op.create_unique_constraint(
        op.f("uq_refund_payment_id"),
        "refund",
        ["payment_id"],
        postgresql_nulls_not_distinct=False,
    )
    op.drop_column("refund", "return_id")
    op.drop_column("refund", "reference")
    op.drop_index(
        op.f("ix_return_line_order_line_id"), table_name="return_line"
    )
    op.drop_table("return_line")
    op.drop_index(
        "uq_order_return_open",
        table_name="order_return",
        postgresql_where=sa.text("status IN ('asked', 'agreed')"),
    )
    op.drop_index(op.f("ix_order_return_order_id"), table_name="order_return")
    op.drop_table("order_return")
    op.drop_index(op.f("ix_letter_order_id"), table_name="letter")
    op.drop_index(op.f("ix_letter_account_id"), table_name="letter")
    op.drop_table("letter")
