"""Facts about pictures and films: size, duration, metadata, how small the letters are."""

from PIL import features

from .letters import ENOUGH, font_sizes
from .metadata import FILM, HOME, Metadata, metadata
from .size import Picture, measure

RASTER = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".tif", ".tiff"})
ALL = RASTER | FILM | {".svg"}
# Of these it can be said whether they are damaged. Pillow is sometimes built without AVIF.
READABLE = (RASTER | {".svg"}) - (set() if features.check("avif") else {".avif"})

__all__ = [
    "ALL",
    "ENOUGH",
    "FILM",
    "HOME",
    "RASTER",
    "READABLE",
    "Metadata",
    "Picture",
    "font_sizes",
    "measure",
    "metadata",
]
