"""Create the catalogue and the stock history."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


# The history is the truth and variant.on_hand is a copy of its sum.
# These rules live in the database so no code path can skip them.
STOCK_RULES = """
CREATE FUNCTION apply_stock_movement() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE variant SET on_hand = on_hand + NEW.change
    WHERE id = NEW.variant_id;
    RETURN NULL;
END $$;

CREATE TRIGGER apply_stock_movement AFTER INSERT ON stock_movement
FOR EACH ROW EXECUTE FUNCTION apply_stock_movement();

CREATE FUNCTION keep_stock_history() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Stock history cannot be changed. Add a correction.';
END $$;

CREATE TRIGGER keep_stock_history BEFORE UPDATE OR DELETE ON stock_movement
FOR EACH ROW EXECUTE FUNCTION keep_stock_history();

-- A depth of 1 means someone set the count directly. A depth of 2 means
-- apply_stock_movement did it.
CREATE FUNCTION guard_stock_count() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'Add a stock movement to change the stock count.';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER guard_stock_count BEFORE UPDATE OF on_hand ON variant
FOR EACH ROW EXECUTE FUNCTION guard_stock_count();

CREATE TRIGGER guard_first_count BEFORE INSERT ON variant
FOR EACH ROW WHEN (NEW.on_hand <> 0)
EXECUTE FUNCTION guard_stock_count();
"""


def upgrade() -> None:
    op.create_table(
        "category",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("blurb", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_category")),
        sa.UniqueConstraint("slug", name=op.f("uq_category_slug")),
    )
    op.create_table(
        "colour",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("swatch", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_colour")),
        sa.UniqueConstraint("slug", name=op.f("uq_colour_slug")),
    )
    op.create_table(
        "pattern",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("story", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pattern")),
        sa.UniqueConstraint("slug", name=op.f("uq_pattern_slug")),
    )
    op.create_table(
        "kind",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("details", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"], ["category.id"], name=op.f("fk_kind_category_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kind")),
        sa.UniqueConstraint("slug", name=op.f("uq_kind_slug")),
    )
    op.create_index(
        op.f("ix_kind_category_id"), "kind", ["category_id"], unique=False
    )
    op.create_table(
        "product",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind_id", sa.Integer(), nullable=False),
        sa.Column("pattern_id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("is_listed", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["kind_id"], ["kind.id"], name=op.f("fk_product_kind_id")
        ),
        sa.ForeignKeyConstraint(
            ["pattern_id"], ["pattern.id"], name=op.f("fk_product_pattern_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product")),
        sa.UniqueConstraint(
            "kind_id", "pattern_id", name=op.f("uq_product_kind_id")
        ),
        sa.UniqueConstraint("slug", name=op.f("uq_product_slug")),
    )
    op.create_index(
        op.f("ix_product_pattern_id"), "product", ["pattern_id"], unique=False
    )
    op.create_table(
        "picture",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("colour_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("alt", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["colour_id"], ["colour.id"], name=op.f("fk_picture_colour_id")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["product.id"], name=op.f("fk_picture_product_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_picture")),
    )
    op.create_index(
        op.f("ix_picture_product_id"), "picture", ["product_id"], unique=False
    )
    op.create_table(
        "variant",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("colour_id", sa.Integer(), nullable=True),
        sa.Column("sku", sa.String(), nullable=False),
        sa.Column("size", sa.String(), nullable=False),
        sa.Column("price_pesewas", sa.Integer(), nullable=False),
        sa.Column("on_hand", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "on_hand >= 0", name=op.f("ck_variant_on_hand_not_negative")
        ),
        sa.CheckConstraint(
            "price_pesewas > 0", name=op.f("ck_variant_price_positive")
        ),
        sa.ForeignKeyConstraint(
            ["colour_id"], ["colour.id"], name=op.f("fk_variant_colour_id")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["product.id"], name=op.f("fk_variant_product_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_variant")),
        sa.UniqueConstraint(
            "product_id",
            "size",
            "colour_id",
            name=op.f("uq_variant_product_id"),
            postgresql_nulls_not_distinct=True,
        ),
        sa.UniqueConstraint("sku", name=op.f("uq_variant_sku")),
    )
    op.create_table(
        "stock_movement",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=False),
        sa.Column("change", sa.Integer(), nullable=False),
        sa.Column(
            "reason",
            sa.Enum(
                "received",
                "sold",
                "returned",
                "damaged",
                "corrected",
                name="reason_known",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.String(), server_default="", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(reason NOT IN ('received', 'returned') OR change > 0) AND "
            "(reason NOT IN ('sold', 'damaged') OR change < 0)",
            name=op.f("ck_stock_movement_direction_fits_reason"),
        ),
        sa.CheckConstraint(
            "change <> 0", name=op.f("ck_stock_movement_change_not_zero")
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["variant.id"],
            name=op.f("fk_stock_movement_variant_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_movement")),
    )
    op.create_index(
        op.f("ix_stock_movement_variant_id"),
        "stock_movement",
        ["variant_id"],
        unique=False,
    )
    op.execute(STOCK_RULES)


def downgrade() -> None:
    op.drop_index(
        op.f("ix_stock_movement_variant_id"), table_name="stock_movement"
    )
    op.drop_table("stock_movement")
    op.drop_table("variant")
    op.drop_index(op.f("ix_picture_product_id"), table_name="picture")
    op.drop_table("picture")
    op.drop_index(op.f("ix_product_pattern_id"), table_name="product")
    op.drop_table("product")
    op.drop_index(op.f("ix_kind_category_id"), table_name="kind")
    op.drop_table("kind")
    op.drop_table("pattern")
    op.drop_table("colour")
    op.drop_table("category")
    op.execute(
        "DROP FUNCTION apply_stock_movement, keep_stock_history, "
        "guard_stock_count"
    )
