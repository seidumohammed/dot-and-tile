"""Finding products by words, with room for spelling mistakes.

Each word a shopper types must match the start of some word that
describes the product. A word that matches nothing in the whole shop is
swapped for the closest word the shop does use, if one is close enough.
"""

import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

MOST_WORDS = 6
# How alike two words must be, from 0 to 1. At 0.35, "cushon" becomes
# "cushion", and "ten" does not become "tee".
CLOSE_ENOUGH = 0.35
SMALL_WORDS = frozenset(
    {"a", "an", "and", "for", "in", "of", "on", "or", "the", "to", "with"}
)

SPELLING = text("""
    WITH vocabulary AS (
        SELECT DISTINCT unnest(words) AS word FROM product_search
    )
    SELECT
        typed.word,
        EXISTS (
            SELECT 1 FROM vocabulary
            WHERE starts_with(vocabulary.word, typed.word)
        ) AS known,
        (
            SELECT vocabulary.word FROM vocabulary
            WHERE similarity(vocabulary.word, typed.word) >= :close_enough
            ORDER BY
                similarity(vocabulary.word, typed.word) DESC,
                vocabulary.word
            LIMIT 1
        ) AS closest
    FROM unnest(CAST(:words AS text[]))
        WITH ORDINALITY AS typed (word, place)
    ORDER BY typed.place
""")

# Keep products where no typed word is left without a match. Words in
# the product's name count more than words that only describe it.
MATCHES = text("""
    SELECT
        product_id,
        (
            SELECT count(*) FROM unnest(CAST(:words AS text[])) AS typed
            WHERE EXISTS (
                SELECT 1 FROM unnest(name_words) AS word
                WHERE starts_with(word, typed)
            )
        ) AS in_name
    FROM product_search
    WHERE NOT EXISTS (
        SELECT 1 FROM unnest(CAST(:words AS text[])) AS typed
        WHERE NOT EXISTS (
            SELECT 1 FROM unnest(words) AS word
            WHERE starts_with(word, typed)
        )
    )
""")


@dataclass(frozen=True)
class Found:
    # Product id to how many typed words are in its name.
    scores: dict[int, int]
    corrected: str | None


def split_words(query: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", query.lower())
    return [word for word in words if word not in SMALL_WORDS][:MOST_WORDS]


def search(session: Session, query: str) -> Found | None:
    """Return matching products, or None with nothing to look for."""
    typed = split_words(query)
    if not typed:
        return None
    rows = session.execute(
        SPELLING, {"words": typed, "close_enough": CLOSE_ENOUGH}
    ).all()
    words = [row.word if row.known else row.closest for row in rows]
    if None in words:
        return Found({}, None)
    matches = session.execute(MATCHES, {"words": words})
    return Found(
        {row.product_id: row.in_name for row in matches},
        " ".join(words) if words != typed else None,
    )
