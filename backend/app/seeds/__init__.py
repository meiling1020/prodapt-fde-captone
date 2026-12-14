"""Local synthetic demo setup."""

import json

from ..settings import SAMPLE_DIR


def load_sample(filename: str):
    return json.loads((SAMPLE_DIR / filename).read_text(encoding="utf-8"))
