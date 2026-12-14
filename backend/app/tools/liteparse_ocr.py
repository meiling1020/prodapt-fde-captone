"""Read a cropped synthetic licence using the local OCRia-nano model."""

import json
import sys
from io import BytesIO


def main() -> None:
    from liteparse import LiteParse
    from PIL import Image

    # LiteParse accepts PDF bytes. Wrap the verified PNG crop in memory.
    pdf = BytesIO()
    with Image.open(BytesIO(sys.stdin.buffer.read()), formats=["PNG"]) as crop:
        crop.convert("RGB").save(pdf, format="PDF", resolution=72.0)

    parser = LiteParse(ocr_backend="ocria-nano", output_format="markdown",
                       extract_images=False, extract_links=False, image_mode="off")
    result = parser.parse(pdf.getvalue())

    # The parent extracts allowlisted fields. Raw Markdown stays in the OCR boundary.
    json.dump(result.text.splitlines(), sys.stdout)


if __name__ == "__main__":
    main()
