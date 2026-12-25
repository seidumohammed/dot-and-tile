"""The shop's patterns, each drawn as one repeating SVG tile.

A tile is a square of TILE units. Anything that touches an edge must
continue on the opposite edge, or a seam shows when it repeats.
"""

from collections.abc import Callable

TILE = 120


def rect(x: float, y: float, w: float, h: float, fill: str) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>'


def circle(x: float, y: float, r: float, fill: str) -> str:
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>'


def path(d: str, fill: str) -> str:
    return f'<path d="{d}" fill="{fill}"/>'


def line(d: str, stroke: str, width: float) -> str:
    return (
        f'<path d="{d}" fill="none" stroke="{stroke}" '
        f'stroke-width="{width}" stroke-linecap="round"/>'
    )


def harbour_grid() -> str:
    """Little boats at anchor in a chequered bay."""
    navy, sea, cream, coral = "#16325C", "#2F7FB5", "#FBF1DF", "#F2694B"
    parts = [rect(0, 0, 120, 120, navy)]
    for x, y, water, hull, sail in (
        (0, 0, sea, cream, coral),
        (60, 60, sea, cream, coral),
        (60, 0, navy, coral, cream),
        (0, 60, navy, coral, cream),
    ):
        parts += [
            rect(x, y, 60, 60, water),
            path(f"M{x + 10} {y + 36}h40a20 16 0 0 1-40 0z", hull),
            path(f"M{x + 32} {y + 9}v23h16z", sail),
            path(f"M{x + 28} {y + 15}v17h-13z", sail),
        ]
    return "".join(parts)


def orange_peel() -> str:
    """Four petals to a circle, circles over circles."""
    orange, cream, leaf = "#F07D1A", "#FFF0D6", "#2F6B3C"
    parts = [rect(0, 0, 120, 120, orange)]
    for x, y in ((0, 0), (60, 0), (0, 60), (60, 60)):
        across = f"M{x} {y}q30-20 60 0q-30 20-60 0z"
        below = f"M{x} {y + 60}q30-20 60 0q-30 20-60 0z"
        down = f"M{x} {y}q-20 30 0 60q20-30 0-60z"
        right = f"M{x + 60} {y}q-20 30 0 60q20-30 0-60z"
        parts += [path(d, cream) for d in (across, below, down, right)]
        parts.append(circle(x + 30, y + 30, 7, leaf))
    return "".join(parts)


def night_bus() -> str:
    """Lit windows going past after dark."""
    night, body = "#2A1B4A", "#5B3A9B"
    lit, dim, lamp = "#FFC53D", "#8E6FD0", "#FF7A6B"
    parts = [rect(0, 0, 120, 120, night)]
    for y, shift in ((8, 0), (68, 60)):
        for start in (shift - 120, shift):
            parts.append(
                f'<rect x="{start + 5}" y="{y}" width="110" height="40" '
                f'rx="10" fill="{body}"/>'
            )
            for i, colour in enumerate((lit, dim, lit, lit)):
                parts.append(
                    f'<rect x="{start + 13 + i * 24}" y="{y + 7}" '
                    f'width="18" height="16" rx="4" fill="{colour}"/>'
                )
            parts += [
                rect(start + 5, y + 28, 110, 3, lamp),
                circle(start + 30, y + 40, 8, "#F6EEFF"),
                circle(start + 90, y + 40, 8, "#F6EEFF"),
                circle(start + 30, y + 40, 3.5, night),
                circle(start + 90, y + 40, 3.5, night),
            ]
    return "".join(parts)


def kite_tail() -> str:
    """Two-tone kites, with their strings left loose."""
    sky, pink, deep, sun = "#CDEBF3", "#E8457A", "#A81E54", "#FFD24A"
    amber = "#EFA51E"
    parts = [rect(0, 0, 120, 120, sky)]
    parts += [
        line("M30 52q14 12 0 26t0 26q-6 10 0 16", "#1B4F72", 2.5),
        line("M30 0q4 4 0 8", "#1B4F72", 2.5),
        line("M90 112q14 6 0 8", "#1B4F72", 2.5),
        line("M90 0q-14 10 0 24t0 24q-4 8 0 16", "#1B4F72", 2.5),
    ]
    for x, y, light, dark in ((30, 6, pink, deep), (90, 64, sun, amber)):
        parts += [
            path(f"M{x} {y}l-20 20l20 28z", light),
            path(f"M{x} {y}l20 20l-20 28z", dark),
        ]
    for x, y, colour in ((30, 78, sun), (90, 24, pink)):
        parts.append(path(f"M{x} {y}l-10-6v12zM{x} {y}l10-6v12z", colour))
    return "".join(parts)


def market_day() -> str:
    """Rows of striped awnings seen from across the road."""
    green, cream, red, dark = "#1E7F5C", "#FFF6E4", "#E23D34", "#125540"
    parts = [rect(0, 0, 120, 120, cream)]
    for y, colour, shade in ((0, green, dark), (60, red, "#A92520")):
        for i in range(6):
            fill = colour if i % 2 == 0 else cream
            under = shade if i % 2 == 0 else "#E9DCC0"
            x = i * 20
            parts += [
                path(f"M{x} {y}h20v30a10 10 0 0 1-20 0z", fill),
                path(f"M{x} {y + 26}h20v4a10 10 0 0 1-20 0z", under),
            ]
        parts.append(rect(0, y, 120, 5, shade))
        parts += [circle(x, y + 50, 3.5, colour) for x in (10, 50, 90)]
    return "".join(parts)


def paper_moon() -> str:
    """Crescents cut from paper, and the dots left over."""
    lilac, plum, white, peach = "#C9B6F2", "#4B2A7B", "#FFFFFF", "#FFB59E"
    parts = [rect(0, 0, 120, 120, lilac)]
    for x, y, fill in ((30, 32, plum), (90, 92, white)):
        parts += [circle(x, y, 23, fill), circle(x + 10, y - 7, 19, lilac)]
    parts += [
        circle(90, 30, 13, peach),
        circle(30, 92, 13, peach),
        circle(60, 62, 5, plum),
        circle(62, 8, 4, white),
        circle(8, 62, 4, white),
        circle(112, 58, 4, plum),
        circle(58, 112, 4, plum),
    ]
    return "".join(parts)


def ring_road() -> str:
    """Rings in two halves, rolling along in lanes."""
    ink, white, cobalt = "#1B1F3B", "#FFFFFF", "#2340D9"
    parts = [rect(0, 0, 120, 120, white)]
    squares = ((0, 0, 0), (60, 0, 1), (0, 60, 1), (60, 60, 0))
    for x, y, turn in squares:
        if turn:
            corners = (
                f"M{x} {y}h42a42 42 0 0 1-42 42z",
                f"M{x + 60} {y + 60}h-42a42 42 0 0 1 42-42z",
            )
        else:
            corners = (
                f"M{x + 60} {y}v42a42 42 0 0 1-42-42z",
                f"M{x} {y + 60}v-42a42 42 0 0 1 42 42z",
            )
        parts += [path(corners[0], ink), path(corners[1], cobalt)]
        if turn:
            holes = (
                f"M{x} {y}h18a18 18 0 0 1-18 18z",
                f"M{x + 60} {y + 60}h-18a18 18 0 0 1 18-18z",
            )
        else:
            holes = (
                f"M{x + 60} {y}v18a18 18 0 0 1-18-18z",
                f"M{x} {y + 60}v-18a18 18 0 0 1 18 18z",
            )
        parts += [path(hole, white) for hole in holes]
    return "".join(parts)


def garden_wall() -> str:
    """Leaves pushing through every gap in the bricks."""
    clay, brick, leaf, bright = "#F6D9C6", "#D9734E", "#205C45", "#7FB347"
    parts = [rect(0, 0, 120, 120, clay)]
    for y, shift in ((3, 0), (63, 30)):
        for x in (shift - 60, shift, shift + 60):
            parts.append(
                f'<rect x="{x + 3}" y="{y}" width="54" height="24" '
                f'rx="3" fill="{brick}"/>'
            )
    for x, y in ((30, 46), (90, 46), (0, 106), (60, 106), (120, 106)):
        parts += [
            line(f"M{x} {y + 10}v-24", leaf, 3),
            path(f"M{x} {y + 4}q-22 0-24-18q20-2 24 18z", leaf),
            path(f"M{x} {y + 4}q22 0 24-18q-20-2-24 18z", bright),
        ]
    return "".join(parts)


PATTERNS: dict[str, Callable[[], str]] = {
    "harbour-grid": harbour_grid,
    "orange-peel": orange_peel,
    "night-bus": night_bus,
    "kite-tail": kite_tail,
    "market-day": market_day,
    "paper-moon": paper_moon,
    "ring-road": ring_road,
    "garden-wall": garden_wall,
}


def pattern_fill(
    slug: str, name: str, scale: float, x: float = 0, y: float = 0
) -> str:
    """Return an SVG <pattern> that other shapes can be filled with."""
    return (
        f'<pattern id="{name}" width="{TILE}" height="{TILE}" '
        f'patternUnits="userSpaceOnUse" '
        f'patternTransform="translate({x} {y}) scale({scale})">'
        f"{PATTERNS[slug]()}</pattern>"
    )
