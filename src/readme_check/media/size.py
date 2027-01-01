"""Size of a picture, and what its first frame looks like."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .containers import Clock, clock

# What Pillow and the sizes in an SVG say about bad files.
BROKEN = (ArithmeticError, EOFError, LookupError, OSError, RuntimeError, SyntaxError, ValueError, struct.error)
LARGEST = 40_000_000  # pixels. Above that decoding takes a gigabyte of memory and more
# Pillow looks into the file, not at its name, and knows more kinds: for EPS it starts Ghostscript, which runs the file.
FORMATS = ("PNG", "JPEG", "GIF", "WEBP", "AVIF", "BMP", "TIFF")
Image.MAX_IMAGE_PIXELS = None  # a photo of 200 megapixels may have coordinates too. Nothing above LARGEST is decoded


@dataclass
class Picture:
    """Facts about one picture. `clock` is None when it does not move."""

    width: float
    height: float
    clock: Clock | None = None
    empty_start: bool = False


def measure(path: Path) -> Picture | None:
    """Size and duration, None when the file cannot be read as a picture."""
    try:
        if path.suffix.lower() == ".svg":
            return _svg(path.read_text(encoding="utf-8", errors="replace"))
        with Image.open(path, formats=FORMATS) as im:
            turned = im.format in {"JPEG", "MPO"} and im.getexif().get(0x0112, 1) >= 5
            out = Picture(*(im.size[::-1] if turned else im.size), clock=clock(path))
            if out.clock and im.width * im.height <= LARGEST:
                out.empty_start = _flat(im.convert("RGB"))
            return out
    except BROKEN:
        return None


def _flat(im: Image.Image) -> bool:
    """Say if at least 99 % of the picture have one colour."""
    small = im.resize((64, 64), Image.Resampling.NEAREST).quantize(16)
    return max(n for n, _ in small.getcolors()) >= 0.99 * 64 * 64


def _svg(source: str) -> Picture | None:
    head = re.search(r"<svg\b[^>]*>", source, re.S)
    if not head:
        return None
    size = {k: float(v) for k, v in re.findall(r"\s(width|height)=[\"']([\d.]+)(?:px)?[\"']", head[0])}
    box = re.search(r"viewBox=[\"']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)", head[0])
    w, h = (float(box[1]), float(box[2])) if box else (300.0, 150.0)
    if "width" in size and "height" not in size:
        h *= size["width"] / w
    return Picture(size.get("width", w), size.get("height", h))
