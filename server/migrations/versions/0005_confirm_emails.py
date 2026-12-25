"""Remember which accounts have confirmed their email."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    when = sa.DateTime(timezone=True)
    op.add_column("account", sa.Column("confirmed_at", when))
    op.add_column("account", sa.Column("confirm_key_hash", sa.String()))
    op.add_column("account", sa.Column("confirm_until", when))


def downgrade() -> None:
    for name in ("confirm_until", "confirm_key_hash", "confirmed_at"):
        op.drop_column("account", name)
