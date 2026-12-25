"""Draw every picture the shop needs and save it as WebP.

    python -m artwork.build

Files go to web/public/pictures and are named after what they show, for
example mug-night-bus-800.webp. They are made from code, so they are not
kept in Git.
"""

import io
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import resvg_py
from PIL import Image

from artwork.patterns import PATTERNS
from artwork.products import PRODUCTS, close_up, tile
from seed.catalogue import KINDS, NOT_MADE, picture_name

OUTPUT = Path(__file__).resolve().parents[2] / "web/public/pictures"
WIDTHS = (1200, 800, 400)
TILE_WIDTH = 192


def jobs() -> list[tuple[str, str, str, str | None]]:
    """List (file name, what to draw, pattern, fabric colour)."""
    found: list[tuple[str, str, str, str | None]] = [
        (picture_name("pattern", slug), "pattern", slug, None)
        for slug in PATTERNS
    ]
    for kind in KINDS:
        for pattern in PATTERNS:
            if (kind.slug, pattern) in NOT_MADE:
                continue
            for colour in kind.colours or (None,):
                name = picture_name(kind.slug, pattern, colour)
                found.append((name, kind.slug, pattern, colour))
    return found


def draw(job: tuple[str, str, str, str | None]) -> int:
    """Save one drawing at every width. Return the bytes written."""
    name, subject, pattern, colour = job
    artist = close_up if subject == "pattern" else PRODUCTS[subject]
    png = resvg_py.svg_to_bytes(
        svg_string=artist(pattern, colour), width=WIDTHS[0]
    )
    full = Image.open(io.BytesIO(bytes(png))).convert("RGB")
    written = 0
    for width in WIDTHS:
        target = OUTPUT / f"{name}-{width}.webp"
        size = (width, width)
        image = full.resize(size, Image.Resampling.LANCZOS)
        image.save(target, quality=80, method=5)
        written += target.stat().st_size
    if subject != "pattern":
        # Some apps cannot show WebP when a link is shared.
        target = OUTPUT / f"{name}-share.jpg"
        image = full.resize((800, 800), Image.Resampling.LANCZOS)
        image.save(target, quality=82, optimize=True)
        written += target.stat().st_size
    return written


def draw_tile(pattern: str) -> int:
    """Save one repeat of a pattern for strips and swatches."""
    png = resvg_py.svg_to_bytes(svg_string=tile(pattern), width=TILE_WIDTH)
    target = OUTPUT / f"tile-{pattern}.webp"
    image = Image.open(io.BytesIO(bytes(png))).convert("RGB")
    # Lossless, because blurred edges would show as seams.
    image.save(target, lossless=True)
    return target.stat().st_size


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    tiles = sum(draw_tile(pattern) for pattern in PATTERNS)
    print(f"{len(PATTERNS)} tiles, {tiles / 1000:.0f} KB")
    todo = jobs()
    workers = min(4, os.cpu_count() or 1)
    with ProcessPoolExecutor(workers) as pool:
        total = sum(pool.map(draw, todo, chunksize=4))
    print(
        f"{len(todo)} pictures in {len(WIDTHS)} widths, "
        f"{total / 1_000_000:.1f} MB"
    )


if __name__ == "__main__":
    main()
