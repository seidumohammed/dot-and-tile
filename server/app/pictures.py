"""Pictures that staff upload.

A file from a computer is never passed on as it came. It is opened,
turned the right way up, cropped to a square and saved again, so what
shoppers get is always our own file. That also drops anything hidden
inside, such as the place where a phone took the photo.
"""

import io
import secrets

from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from app import models
from app.problems import ShopperError

MOST_BYTES = 10_000_000
# A JPEG can be opened at a smaller size. The others need memory for
# every dot, and the server has 512 MB for everything.
MOST_DOTS = {"JPEG": 25_000_000, "PNG": 8_000_000, "WEBP": 8_000_000}
SMALLEST = 800
WIDTHS = (1200, 800, 400)
# The background of the shop's own pictures.
MIST = (242, 243, 249)


def refuse(words: str) -> ShopperError:
    return ShopperError("picture", words, 422)


def make_square(data: bytes) -> Image.Image:
    """Turn an uploaded file into a square picture without extras."""
    try:
        with Image.open(io.BytesIO(data), formats=list(MOST_DOTS)) as image:
            # Only the start of the file has been read so far.
            wide, high = image.size
            if wide * high > MOST_DOTS[image.format]:
                raise refuse("This picture is too large. Make it smaller.")
            if min(wide, high) < SMALLEST:
                raise refuse(
                    f"This picture is too small. Each side needs at least "
                    f"{SMALLEST} dots."
                )
            image.draft("RGB", (WIDTHS[0], WIDTHS[0]))
            whole = ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise refuse("Choose a JPEG, PNG or WebP picture.") from None
    square = ImageOps.fit(
        whole, (WIDTHS[0], WIDTHS[0]), Image.Resampling.LANCZOS
    )
    plain = Image.new("RGB", square.size, MIST)
    plain.paste(square, mask=square.getchannel("A"))
    return plain


def save(session: Session, data: bytes) -> str:
    """Store every size the website asks for. Return the short name."""
    full = make_square(data)
    # Random, so a copy kept by a browser is never out of date.
    name = f"u-{secrets.token_hex(12)}"
    for width in WIDTHS:
        image = full.resize((width, width), Image.Resampling.LANCZOS)
        add(session, f"{name}-{width}.webp", image, "WEBP", 80)
    share = full.resize((800, 800), Image.Resampling.LANCZOS)
    # Some apps cannot show WebP when a link is shared.
    add(session, f"{name}-share.jpg", share, "JPEG", 82)
    return name


def add(
    session: Session, name: str, image: Image.Image, kind: str, quality: int
) -> None:
    out = io.BytesIO()
    image.save(out, kind, quality=quality)
    session.add(models.PictureFile(name=name, data=out.getvalue()))


def read(session: Session, name: str) -> bytes | None:
    found = session.get(models.PictureFile, name)
    return found.data if found else None
