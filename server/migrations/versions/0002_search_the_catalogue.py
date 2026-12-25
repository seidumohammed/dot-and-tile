"""Search the catalogue by words."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# A view is worked out when it is read, so it can never be out of date.
# It has no index. That is fine for a small shop, and the README says
# when to change it.
SEARCH_VIEW = """
CREATE VIEW product_search AS
SELECT
    product.id AS product_id,
    regexp_split_to_array(
        lower(kind.name || ' ' || pattern.name), '[^a-z0-9]+'
    ) AS name_words,
    regexp_split_to_array(
        lower(concat_ws(
            ' ',
            kind.name,
            pattern.name,
            category.name,
            kind.search_words,
            pattern.search_words,
            (
                SELECT string_agg(DISTINCT colour.name, ' ')
                FROM variant JOIN colour ON colour.id = variant.colour_id
                WHERE variant.product_id = product.id
            )
        )),
        '[^a-z0-9]+'
    ) AS words
FROM product
JOIN kind ON kind.id = product.kind_id
JOIN category ON category.id = kind.category_id
JOIN pattern ON pattern.id = product.pattern_id
WHERE product.is_listed
"""


def upgrade() -> None:
    for table in ("kind", "pattern"):
        op.add_column(
            table,
            sa.Column(
                "search_words", sa.String(), server_default="", nullable=False
            ),
        )
    # Gives similarity(), which compares words three letters at a time.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(SEARCH_VIEW)


def downgrade() -> None:
    op.execute("DROP VIEW product_search")
    op.execute("DROP EXTENSION pg_trgm")
    for table in ("pattern", "kind"):
        op.drop_column(table, "search_words")
