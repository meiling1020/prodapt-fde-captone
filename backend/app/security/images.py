"""Mask reviewed synthetic PNGs locally before any downstream use."""

from hashlib import sha256
from io import BytesIO
from warnings import catch_warnings, simplefilter

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .privacy import PrivacyError


def protected_png(raw: bytes, *, reviewed: dict[str, str]) -> bytes:
    """The restricted processor supplies a reviewed layout and trusted file digest."""
    # Never infer mask locations from the filename or accept end-user rectangles.
    if not isinstance(raw, bytes) or len(raw) > 2_000_000:
        raise PrivacyError()
    # Bind each reviewed file to its layout. A same-size image may need a
    # completely different mask, so dimensions alone cannot select the layout.
    layout = reviewed.get(sha256(raw).hexdigest())
    if layout not in ("vehicle-v1", "licence-v1", "licence-v2"):
        raise PrivacyError()
    try:
        with catch_warnings():
            simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=["PNG"]) as source:
                source.verify()
        with Image.open(BytesIO(raw), formats=["PNG"]) as source:
            if (source.mode != "RGB" or source.is_animated
                    or source.size != (800, 320) or source.getexif().get(274, 1) != 1):
                raise PrivacyError()
            # A new canvas drops EXIF, comments, profiles and other hidden metadata.
            clean = Image.new("RGB", source.size)
            clean.paste(source)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        raise PrivacyError() from None

    if layout == "licence-v1":
        # The generated licences have a public header and two restricted text rows.
        clean.paste("black", (0, 80, 800, 320))
    elif layout == "licence-v2":
        # Replace both protected regions with labels drawn from fixed text only.
        clean.paste("#e8eff2", (0, 80, 560, 320))
        clean.paste("#dae4e8", (560, 48, 800, 320))
        draw = ImageDraw.Draw(clean)
        font = ImageFont.load_default(size=25)
        draw.text((280, 200), "Licence details masked", fill="#2f4958", font=font, anchor="mm")
        draw.text((680, 184), "Photo hidden", fill="#2f4958", font=font, anchor="mm")
    else:
        # Both regions are fixed by the synthetic fixture. Reduce each region
        # to its blurred mean colour so even large characters lose their shape.
        for box in ((40, 40, 260, 280), (400, 180, 760, 280)):
            blur_region(clean, box)

    output = BytesIO()
    clean.save(output, format="PNG")
    return output.getvalue()


def blur_region(image: Image.Image, box: tuple[int, int, int, int]) -> None:
    # Collapse the blurred region to one colour so no facial features remain.
    region = image.crop(box).filter(ImageFilter.GaussianBlur(24))
    colour = region.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    image.paste(colour, box)
