"""Add staff, their activity log and uploaded pictures."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

# The only change allowed is the one that forgets a deleted account.
LOG_RULES = """
CREATE FUNCTION keep_activity() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.account_id IS NULL
        AND to_jsonb(NEW) - 'account_id' = to_jsonb(OLD) - 'account_id'
    THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'The activity log cannot be changed.';
END $$;

CREATE TRIGGER keep_activity BEFORE UPDATE OR DELETE ON activity
FOR EACH ROW EXECUTE FUNCTION keep_activity();
"""


def upgrade() -> None:
    now = sa.text("now()")
    op.add_column(
        "sign_in",
        sa.Column(
            "proved_at",
            sa.DateTime(timezone=True),
            server_default=now,
            nullable=False,
        ),
    )
    op.create_table(
        "staff",
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "owner",
                "packer",
                "editor",
                name="role_known",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "added_at",
            sa.DateTime(timezone=True),
            server_default=now,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["account_id"], ["account.id"], name=op.f("fk_staff_account_id")
        ),
        sa.PrimaryKeyConstraint("account_id", name=op.f("pk_staff")),
    )
    op.create_table(
        "activity",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=True),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("detail", sa.String(), nullable=False),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            server_default=now,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            name=op.f("fk_activity_account_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity")),
    )
    op.create_index(op.f("ix_activity_account_id"), "activity", ["account_id"])
    op.create_table(
        "picture_file",
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_picture_file")),
    )
    op.execute(LOG_RULES)


def downgrade() -> None:
    op.drop_table("picture_file")
    op.drop_table("activity")
    op.execute("DROP FUNCTION keep_activity")
    op.drop_table("staff")
    op.drop_column("sign_in", "proved_at")
