"""Ways to deliver, and what they cost.

An order copies the name and price it was given, so changing them here
never changes an old order.
"""

from typing import NamedTuple

CAPITAL = "Greater Accra"


class Way(NamedTuple):
    slug: str
    name: str
    price: int


def ways(region: str) -> list[Way]:
    """Return the ways to reach a region, cheapest first."""
    if region == CAPITAL:
        return [
            Way("standard", "Standard, 1 to 2 working days", 20_00),
            Way("next-day", "Next working day", 45_00),
        ]
    return [Way("standard", "Standard, 3 to 5 working days", 35_00)]
