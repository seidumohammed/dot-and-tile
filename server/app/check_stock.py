"""Compare every stock count with its history.

    python -m app.check_stock

Exits with an error if any count is not the sum of its lines.
"""

import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import StockMovement, Variant


def differences(session: Session) -> list[tuple[str, int, int]]:
    """Return (SKU, count, sum of history) for each mismatch."""
    total = func.coalesce(func.sum(StockMovement.change), 0)
    rows = session.execute(
        select(Variant.sku, Variant.on_hand, total)
        .outerjoin(StockMovement, StockMovement.variant_id == Variant.id)
        .group_by(Variant.id)
        .having(Variant.on_hand != total)
        .order_by(Variant.sku)
    )
    return [tuple(row) for row in rows]


def main() -> None:
    with Session(get_engine()) as session:
        wrong = differences(session)
        checked = session.scalar(select(func.count(Variant.id)))
    for sku, count, history in wrong:
        print(f"{sku}: count is {count}, history adds up to {history}")
    if wrong:
        sys.exit(1)
    print(f"All {checked} stock counts match their history")


if __name__ == "__main__":
    main()
