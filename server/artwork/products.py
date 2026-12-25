"""Drawings of the shop's products, printed with any pattern.

Each function returns a complete SVG on a 1000 by 1000 canvas. The print
is drawn first, then soft shapes in black and white on top of it give
folds, light and shadow, so one drawing works for every pattern.
"""

import math
from collections.abc import Callable

from artwork.patterns import PATTERNS, TILE, pattern_fill

BACKGROUND = "#F1F3FA"
SHADOW = "#1B1F3B"

# Fabric colour, then the colour of its seams.
FABRICS = {
    "white": ("#FFFFFF", "#D3D6E4"),
    "ink": ("#23274A", "#0F1228"),
    "marigold": ("#F6B73C", "#C98A14"),
    "natural": ("#F0E4CC", "#CDBB96"),
}

GRADIENTS = """
<linearGradient id="side" x1="0" x2="1" y1="0" y2="0">
<stop offset="0" stop-color="#000" stop-opacity=".34"/>
<stop offset=".16" stop-color="#000" stop-opacity=".08"/>
<stop offset=".32" stop-color="#fff" stop-opacity=".26"/>
<stop offset=".5" stop-color="#fff" stop-opacity="0"/>
<stop offset=".8" stop-color="#000" stop-opacity=".12"/>
<stop offset="1" stop-color="#000" stop-opacity=".42"/>
</linearGradient>
<radialGradient id="puff" cx=".4" cy=".34" r=".72">
<stop offset="0" stop-color="#fff" stop-opacity=".3"/>
<stop offset=".45" stop-color="#fff" stop-opacity="0"/>
<stop offset="1" stop-color="#000" stop-opacity=".34"/>
</radialGradient>
<linearGradient id="sheen" x1="0" x2="1" y1="0" y2="1">
<stop offset="0" stop-color="#fff" stop-opacity=".2"/>
<stop offset=".5" stop-color="#fff" stop-opacity="0"/>
<stop offset="1" stop-color="#000" stop-opacity=".14"/>
</linearGradient>
<filter id="soft" x="-30%" y="-30%" width="160%" height="160%">
<feGaussianBlur stdDeviation="16"/></filter>
<filter id="fold" x="-60%" y="-30%" width="220%" height="160%">
<feGaussianBlur stdDeviation="9"/></filter>
"""


def canvas(defs: str, body: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
        f"<defs>{GRADIENTS}{defs}</defs>"
        f'<rect width="1000" height="1000" fill="{BACKGROUND}"/>'
        f"{body}</svg>"
    )


def ground(cx: float, cy: float, rx: float, ry: float) -> str:
    return (
        f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" '
        f'fill="{SHADOW}" opacity=".24" filter="url(#soft)"/>'
    )


def cushion(pattern: str, fabric: str | None = None) -> str:
    shape = (
        "M178 196Q500 246 822 196Q838 194 836 212"
        "Q786 510 836 808Q838 826 822 824"
        "Q500 774 178 824Q162 826 164 808"
        "Q214 510 164 212Q162 194 178 196Z"
    )
    creases = "".join(
        f'<path d="{d}" fill="none" stroke="#000" stroke-width="14" '
        'stroke-linecap="round" opacity=".2" filter="url(#fold)"/>'
        for d in (
            "M200 232L300 330",
            "M800 232L700 330",
            "M200 788L300 690",
            "M800 788L700 690",
        )
    )
    return canvas(
        pattern_fill(pattern, "print", 1.55, 128, 138),
        ground(500, 836, 330, 30)
        + f'<path d="{shape}" fill="url(#print)"/>'
        + creases
        + f'<path d="{shape}" fill="url(#puff)"/>'
        + f'<path d="{shape}" fill="none" stroke="#000" '
        'stroke-opacity=".22" stroke-width="5"/>',
    )


def tote(pattern: str, fabric: str | None = "natural") -> str:
    base, seam = FABRICS[fabric or "natural"]
    bag = "M226 356H774L806 890Q806 908 788 908H212Q194 908 194 890Z"

    def handle(top: int, colour: str) -> str:
        return (
            f'<path d="M362 372C362 {top} 638 {top} 638 372" fill="none" '
            f'stroke="{colour}" stroke-width="30"/>'
        )

    return canvas(
        pattern_fill(pattern, "print", 1.333, 260, 442),
        ground(500, 912, 320, 24)
        + handle(66, seam)
        + f'<path d="{bag}" fill="{base}"/>'
        + '<rect x="260" y="442" width="480" height="360" '
        'fill="url(#print)"/>'
        + f'<path d="{bag}" fill="url(#sheen)"/>'
        + f'<path d="M224 390H776" stroke="{seam}" stroke-width="4" '
        'stroke-dasharray="12 8"/>'
        + handle(34, base)
        + f'<path d="M347 372h30v52h-30zM623 372h30v52h-30z" fill="{base}" '
        f'stroke="{seam}" stroke-width="3"/>'
        + f'<path d="M345 372C345 14 655 14 655 372M379 372'
        'C379 60 621 60 621 372" fill="none" '
        f'stroke="{seam}" stroke-width="3"/>',
    )


def mug(pattern: str, fabric: str | None = None) -> str:
    """Wrap the print round the mug.

    The front of a cylinder is cut into thin upright strips. Strips near
    the edge are narrower, as they would look on a real mug.
    """
    left, right, top, bottom = 200, 700, 300, 790
    middle, radius = (left + right) / 2, (right - left) / 2
    strips, count = [], 60
    for i in range(count):
        a = -math.pi / 2 + math.pi * i / count
        b = -math.pi / 2 + math.pi * (i + 1) / count
        x0 = middle + radius * math.sin(a)
        x1 = middle + radius * math.sin(b)
        source, width = radius * (a + math.pi / 2), radius * (b - a)
        squeeze = (x1 - x0 + 0.9) / width
        drop = 34 * math.cos((a + b) / 2)
        strips.append(
            f'<g transform="translate({x0:.2f} {drop:.2f}) '
            f'scale({squeeze:.4f} 1) translate({-source:.2f} 0)">'
            f'<rect x="{source:.2f}" y="{top}" width="{width:.2f}" '
            f'height="{bottom - top}" fill="url(#print)"/></g>'
        )
    body = (
        f"M{left} {top}V{bottom}A{radius} 34 0 0 0 {right} {bottom}V{top}"
        f"A{radius} 34 0 0 1 {left} {top}Z"
    )
    handle = "M690 400C890 372 890 700 690 676"
    return canvas(
        pattern_fill(pattern, "print", 1.36, 6, top),
        ground(470, 822, 290, 26)
        + f'<path d="{handle}" fill="none" stroke="#C9CDDD" '
        'stroke-width="62"/>'
        + f'<path d="{handle}" fill="none" stroke="#FFF" '
        'stroke-width="50"/>'
        + "".join(strips)
        + f'<path d="{body}" fill="url(#side)"/>'
        + f'<ellipse cx="{middle}" cy="{top}" rx="{radius}" ry="34" '
        'fill="#FFF"/>'
        + f'<ellipse cx="{middle}" cy="{top + 3}" rx="{radius - 14}" '
        'ry="25" fill="#D5D9E8"/>'
        + f'<ellipse cx="{middle}" cy="{top + 12}" rx="{radius - 34}" '
        'ry="15" fill="#E9ECF6"/>',
    )


def tee(pattern: str, fabric: str | None = "white") -> str:
    base, seam = FABRICS[fabric or "white"]
    shirt = (
        "M372 156Q500 236 628 156L736 196Q768 208 786 238L912 432"
        "L782 510L724 424Q716 640 728 872Q728 886 714 888"
        "Q500 906 286 888Q272 886 272 872Q284 640 276 424L218 510"
        "L88 432L214 238Q232 208 264 196Z"
    )
    folds = "".join(
        f'<path d="{d}" fill="none" stroke="#000" stroke-width="18" '
        'stroke-linecap="round" opacity=".08" filter="url(#fold)"/>'
        for d in (
            "M284 430Q330 500 318 640",
            "M716 430Q670 500 684 640",
            "M330 860Q352 780 344 720",
            "M664 866Q640 790 652 730",
        )
    )
    return canvas(
        pattern_fill(pattern, "print", 1.2, 356, 312),
        f'<path d="{shirt}" fill="{SHADOW}" opacity=".2" '
        'transform="translate(0 16)" filter="url(#soft)"/>'
        + f'<path d="M372 156Q500 120 628 156Q500 236 372 156Z" '
        f'fill="{seam}"/>'
        + f'<path d="{shirt}" fill="{base}"/>'
        + '<rect x="356" y="312" width="288" height="384" '
        'fill="url(#print)"/>'
        + folds
        + f'<path d="{shirt}" fill="url(#sheen)"/>'
        + f'<path d="M372 156Q500 236 628 156M352 164Q500 268 648 164'
        "M276 424Q270 330 292 250M724 424Q730 330 708 250"
        'M108 420L230 492M892 420L770 492M274 862Q500 880 726 862" '
        f'fill="none" stroke="{seam}" stroke-width="4"/>',
    )


def notebook(pattern: str, fabric: str | None = None) -> str:
    return canvas(
        pattern_fill(pattern, "print", 1.38, 244, 146),
        '<g transform="rotate(-5 500 500)">'
        '<rect x="262" y="166" width="504" height="700" rx="18" '
        f'fill="{SHADOW}" opacity=".32" filter="url(#soft)"/>'
        '<rect x="256" y="158" width="500" height="696" rx="14" '
        'fill="#C9CDDD"/>'
        '<path d="M262 838H748M262 844H750M750 170V840M745 166V836" '
        'stroke="#FFF" stroke-width="3"/>'
        '<rect x="244" y="146" width="498" height="692" rx="14" '
        'fill="url(#print)"/>'
        '<rect x="244" y="146" width="498" height="692" rx="14" '
        'fill="url(#sheen)"/>'
        '<rect x="244" y="146" width="46" height="692" rx="14" '
        'fill="#000" opacity=".2"/>'
        '<path d="M292 146V838" stroke="#fff" stroke-opacity=".3" '
        'stroke-width="3"/>'
        '<rect x="664" y="142" width="20" height="700" fill="#1B1F3B"/>'
        '<rect x="664" y="142" width="6" height="700" fill="#fff" '
        'opacity=".18"/></g>',
    )


def poster(pattern: str, fabric: str | None = None) -> str:
    return canvas(
        pattern_fill(pattern, "print", 1.825, 281, 173),
        '<rect x="222" y="126" width="572" height="790" '
        f'fill="{SHADOW}" opacity=".34" filter="url(#soft)"/>'
        '<rect x="208" y="100" width="584" height="800" fill="#1B1F3B"/>'
        '<path d="M208 100H792L774 118H226Z" fill="#fff" opacity=".2"/>'
        '<path d="M792 100V900L774 882V118Z" fill="#000" opacity=".25"/>'
        '<rect x="226" y="118" width="548" height="764" fill="#FFF"/>'
        '<rect x="281" y="173" width="438" height="654" '
        'fill="url(#print)"/>'
        '<path d="M226 118H590L330 882H226Z" fill="#fff" opacity=".1"/>',
    )


def close_up(pattern: str, fabric: str | None = None) -> str:
    """Show the pattern on its own, two and a bit repeats across."""
    return canvas(
        pattern_fill(pattern, "print", 1000 / (TILE * 2.5)),
        '<rect width="1000" height="1000" fill="url(#print)"/>',
    )


def tile(pattern: str, fabric: str | None = None) -> str:
    """Draw exactly one repeat, so the website can tile it."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {TILE} {TILE}">{PATTERNS[pattern]()}</svg>'
    )


PRODUCTS: dict[str, Callable[[str, str | None], str]] = {
    "cushion": cushion,
    "tote": tote,
    "mug": mug,
    "tee": tee,
    "notebook": notebook,
    "poster": poster,
}
