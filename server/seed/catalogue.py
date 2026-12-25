"""The made-up catalogue: what Dot & Tile sells.

Everything here is invented. Prices are in pesewas and include tax.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    slug: str
    name: str
    blurb: str


@dataclass(frozen=True)
class Kind:
    slug: str
    name: str
    category: str
    # Other words shoppers use for the item.
    search_words: str
    description: str
    details: str
    # Size label and price, smallest first.
    sizes: tuple[tuple[str, int], ...]
    colours: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pattern:
    slug: str
    name: str
    # What is in the picture, and its main colours.
    search_words: str
    story: str


CATEGORIES = (
    Category("cushions", "Cushions", "One is enough to change a plain sofa."),
    Category("bags", "Bags", "Strong cotton totes with long handles."),
    Category("mugs", "Mugs", "Printed all the way round, up to the handle."),
    Category("tees", "Tees", "Heavy cotton, with a square of pattern."),
    Category(
        "paper", "Paper", "Notebooks for the desk, posters for above it."
    ),
)

# Slug: (name, colour shown on the swatch), in the order shoppers see
COLOURS = {
    "white": ("White", "#FFFFFF"),
    "natural": ("Natural", "#F0E4CC"),
    "ink": ("Ink", "#23274A"),
    "marigold": ("Marigold", "#F6B73C"),
}

KINDS = (
    Kind(
        "cushion",
        "Cushion",
        "cushions",
        "cushions pillow pillows sofa bedroom home",
        "A plump square cushion, printed on both sides so it never has a "
        "wrong way round.",
        "Cotton cover with a hidden zip. Filling included. Wash the cover "
        "at 30 degrees, inside out.",
        (("45 cm", 13000), ("60 cm", 17500)),
    ),
    Kind(
        "tote",
        "Tote bag",
        "bags",
        "totes bags shopper shopping canvas",
        "A roomy bag that carries a week of vegetables or a laptop, and "
        "folds flat when it has nothing to do.",
        "Heavy cotton canvas. Handles long enough for the shoulder. Wash "
        "at 30 degrees and iron on the back of the print.",
        (("Standard", 8500), ("Large", 10500)),
        ("natural", "ink"),
    ),
    Kind(
        "mug",
        "Mug",
        "mugs",
        "cup cups coffee tea kitchen",
        "A straight-sided mug with the pattern wrapped right round it.",
        "Glazed ceramic. Safe in the microwave and the dishwasher.",
        (("300 ml", 6000), ("450 ml", 7500)),
    ),
    Kind(
        "tee",
        "Tee",
        "tees",
        "t-shirt t-shirts tshirt tshirts shirt shirts top clothes",
        "A heavy cotton T-shirt with one bold block of pattern on the "
        "front and nothing on the back.",
        "Regular fit for everyone. If you are between sizes, take the "
        "larger one. Wash at 30 degrees, inside out.",
        (
            ("S", 14000),
            ("M", 14000),
            ("L", 14000),
            ("XL", 14000),
            ("XXL", 15000),
        ),
        ("white", "ink", "marigold"),
    ),
    Kind(
        "notebook",
        "Notebook",
        "paper",
        "notebooks journal journals diary book stationery",
        "A hard-backed notebook that opens flat, with an elastic band to "
        "keep it shut in a bag.",
        "160 pages of 100 gsm paper. Dotted pages in both sizes.",
        (("A6", 3200), ("A5", 4500)),
    ),
    Kind(
        "poster",
        "Poster",
        "paper",
        "posters print prints wall art picture",
        "The pattern drawn large, with a white border around it.",
        "Printed on 200 gsm matt paper and sent rolled in a tube. The "
        "frame in the picture is not included.",
        (("A3", 7000), ("A2", 11000)),
    ),
)

PATTERNS = (
    Pattern(
        "harbour-grid",
        "Harbour Grid",
        "boat boats sea sailing blue navy harbor",
        "Little boats at anchor in a chequered bay.",
    ),
    Pattern(
        "orange-peel",
        "Orange Peel",
        "petal petals flower flowers orange fruit",
        "Four petals to a circle, circles over circles.",
    ),
    Pattern(
        "night-bus",
        "Night Bus",
        "buses purple yellow city travel",
        "The last bus home, with most of its windows still lit.",
    ),
    Pattern(
        "kite-tail",
        "Kite Tail",
        "kites sky blue pink yellow",
        "Two-tone kites, with their strings left loose.",
    ),
    Pattern(
        "market-day",
        "Market Day",
        "awning awnings stripes striped green red",
        "Rows of striped awnings seen from across the road.",
    ),
    Pattern(
        "paper-moon",
        "Paper Moon",
        "moons lilac purple stars space",
        "Crescents cut from paper, and the dots left over.",
    ),
    Pattern(
        "ring-road",
        "Ring Road",
        "rings circles blue black geometric",
        "Rings in two halves, rolling along in lanes.",
    ),
    Pattern(
        "garden-wall",
        "Garden Wall",
        "bricks leaves leaf plants green orange",
        "Leaves pushing through every gap in the bricks.",
    ),
)

# A real shop has gaps, so this one does too.
NOT_MADE = frozenset({("tee", "garden-wall"), ("notebook", "market-day")})


def picture_name(subject: str, pattern: str, colour: str | None = None) -> str:
    """Return the start of a picture's file name, without its width."""
    return "-".join(part for part in (subject, pattern, colour) if part)
