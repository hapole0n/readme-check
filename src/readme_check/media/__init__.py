"""Facts about pictures and films: size, duration, metadata, how small the letters are."""

from .letters import ENOUGH, font_sizes
from .metadata import FILM, HOME, Metadata, metadata
from .size import Picture, measure

RASTER = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".tif", ".tiff"})
ALL = RASTER | FILM | {".svg"}

__all__ = ["ALL", "ENOUGH", "FILM", "HOME", "RASTER", "Metadata", "Picture", "font_sizes", "measure", "metadata"]
