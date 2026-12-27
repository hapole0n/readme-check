"""Facts about pictures and films: size, frames, duration, metadata, how small the letters are."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

RASTER = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".tif", ".tiff"})
FILM = frozenset({".mp4", ".mov", ".m4v", ".webm", ".mkv"})
ALL = RASTER | FILM | {".svg"}

HOME = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\+Users\\+)(?!runner\b|user\b|you\b|me\b|name\b|username\b)[\w.\- ]*\w")
_ISO6709 = re.compile(rb"[+-]\d{2,}\.\d{2,}[+-]\d{2,}\.\d{2,}")
_PEOPLE = {0x013B: "Artist", 0x9C9D: "Author", 0xA430: "CameraOwnerName", 0xA431: "BodySerialNumber"}
_NAMED = re.compile(r"(?i)^(author|artist|creator|owner|last.?modified.?by)$")


@dataclass
class Picture:
    """What Pillow or the SVG source says about one file."""

    width: float
    height: float
    frames: int = 1
    seconds: float = 0.0
    loops: bool = True
    empty_start: bool = False


@dataclass
class Metadata:
    """Things in a file that its author may not know about. Values are not kept, so no report repeats them."""

    position: bool = False
    people: list[str] = field(default_factory=list)
    home: bool = False


def measure(path: Path) -> Picture | None:
    """Size and animation of a picture, None when the file cannot be read as one."""
    if path.suffix.lower() == ".svg":
        return _svg(path.read_text(encoding="utf-8", errors="replace"))
    try:
        with Image.open(path) as im:
            frames = getattr(im, "n_frames", 1)
            out = Picture(im.width, im.height, frames)
            if frames > 1:
                out.loops = im.info.get("loop", 1 if path.suffix.lower() == ".gif" else 0) == 0
                out.empty_start = _flat(im.convert("RGB"))
                total = 0.0
                for i in range(frames):
                    im.seek(i)
                    if im.format != "GIF":
                        im.load()  # WebP and AVIF know the duration only after decoding
                    total += float(im.info.get("duration", 0) or 0)
                out.seconds = total / 1000
            return out
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError):
        return None


def _flat(im: Image.Image) -> bool:
    """Say if at least 99 % of the picture have one colour."""
    small = im.resize((64, 64), Image.Resampling.NEAREST).quantize(16)
    return max(n for n, _ in small.getcolors()) >= 0.99 * 64 * 64


def _svg(source: str) -> Picture | None:
    head = re.search(r"<svg\b[^>]*>", source, re.S)
    if not head:
        return None
    size = {k: float(v) for k, v in re.findall(r"\b(width|height)=[\"']([\d.]+)(?:px)?[\"']", head[0])}
    box = re.search(r"viewBox=[\"']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)", head[0])
    w, h = (float(box[1]), float(box[2])) if box else (300.0, 150.0)
    return Picture(size.get("width", w), size.get("height", h))


# metadata -----------------------------------------------------------------------------------------------------------
def metadata(path: Path) -> Metadata:
    """Position, names and home folders in the metadata of a picture or a film."""
    kind = path.suffix.lower()
    if kind == ".svg":
        source = path.read_text(encoding="utf-8", errors="replace")
        return Metadata(home=bool(HOME.search(source)))
    if kind in FILM:
        return _film(path)
    out = Metadata()
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            gps = exif.get_ifd(0x8825)
            out.position = 2 in gps and any(float(x) for x in gps[2])
            tags = {**exif, **exif.get_ifd(0x8769)}
            words = [(_PEOPLE.get(k, ""), v) for k, v in tags.items()]
            words += [(k, v) for k, v in im.info.items() if k != "exif"]
    except (OSError, ValueError, SyntaxError, TypeError, ZeroDivisionError, Image.DecompressionBombError):
        return out
    for name, value in words:
        text = _plain(value)
        if (name in _PEOPLE.values() or _NAMED.match(str(name))) and text.strip(" \0"):
            out.people.append(str(name))
        if str(name).lower().startswith("xmp") or "xmp" in str(name).lower():
            out.position |= bool(re.search(r"exif:GPSLatitude", text))
            if re.search(r"<dc:creator>.*?<rdf:li[^>]*>\s*[^<\s]", text, re.S):
                out.people.append("dc:creator")
        out.home |= bool(HOME.search(text))
    return out


def _plain(value: object) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-16-le" if value[1:2] == b"\0" else "utf-8", "replace")
    return value if isinstance(value, str) else ""


def _film(path: Path) -> Metadata:
    """MP4 and MOV: all except pictures and sound (`mdat`). WebM and MKV: the first and the last 64 kB."""
    parts, size = [], path.stat().st_size
    with path.open("rb") as f:
        if path.suffix.lower() in {".webm", ".mkv"}:
            parts.append(f.read(65536))
            f.seek(max(0, size - 65536))
            parts.append(f.read())
        else:
            at = 0
            while at + 8 <= size:
                f.seek(at)
                head = f.read(16)
                length, name = struct.unpack(">I4s", head[:8])
                if length == 1 and len(head) == 16:
                    length = struct.unpack(">Q", head[8:])[0]
                length = length or size - at
                if length < 8:
                    break
                if name in {b"moov", b"meta", b"udta", b"uuid"}:
                    f.seek(at)
                    parts.append(f.read(min(length, 8_000_000)))
                at += length
    raw = b"".join(parts)
    out = Metadata(home=bool(HOME.search(raw.decode("latin-1"))))
    if b"\xa9xyz" in raw or b"location.ISO6709" in raw:
        out.position = bool(_ISO6709.search(raw))
    marks = {b"\xa9ART": "artist", b"\xa9aut": "author", b"quicktime.author": "author"}
    out.people = [name for mark, name in marks.items() if mark in raw]
    return out


# letters ------------------------------------------------------------------------------------------------------------
def svg_letters(path: Path) -> list[float]:
    """Sizes of all texts in an SVG, in its own units. Transformations are not followed."""
    source = path.read_text(encoding="utf-8", errors="replace")
    return [float(x) for x in re.findall(r"font-size\s*[:=]\s*[\"']?([\d.]+)", source)]


def letters(path: Path, widest: int = 1700) -> tuple[list[float], int]:
    """Find lines of letters without reading them. Gives the height of the small letters of every line, and the width.

    Letters are many small shapes of nearly the same height that stand on one line with small gaps. Shapes are the
    places that differ from their surroundings, darker and brighter ones separately. An animation is judged by its
    middle frame.
    """
    with Image.open(path) as im:
        frames = getattr(im, "n_frames", 1)
        if frames > 1:
            for i in range(frames // 2 + 1):  # WebP and AVIF have to be decoded in order anyway
                im.seek(i)
        gray = im.convert("RGBA")
    back = Image.new("RGBA", gray.size, "white")
    gray = Image.alpha_composite(back, gray).convert("L")
    if gray.width > widest:
        gray = gray.resize((widest, round(gray.height * widest / gray.width)), Image.Resampling.LANCZOS)
    around = gray.filter(ImageFilter.BoxBlur(12))
    found: list[float] = []
    for a, b in ((gray, around), (around, gray)):
        mask = ImageChops.subtract(a, b).point([0] * 40 + [255] * 216)
        found += _lines(_shapes(mask))
    return found, gray.width


def _shapes(mask: Image.Image) -> list[tuple[int, int, int, int]]:
    """Connected shapes as (left, top, right, bottom), from the runs of every row."""
    w, h = mask.size
    data, run = mask.tobytes(), re.compile(rb"\xff+")
    parent: list[int] = []
    boxes: list[list[int]] = []

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    above: list[tuple[int, int, int]] = []
    for y in range(h):
        row, at = [], 0
        for m in run.finditer(data, y * w, (y + 1) * w):
            x0, x1 = m.start() - y * w, m.end() - y * w
            me = -1
            while at < len(above) and above[at][1] < x0:
                at += 1
            j = at
            while j < len(above) and above[j][0] <= x1:
                other = root(above[j][2])
                if me < 0:
                    me = other
                elif other != me:
                    parent[other] = me
                    p, q = boxes[me], boxes[other]
                    p[:] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3])]
                j += 1
            if me < 0:
                me = len(parent)
                parent.append(me)
                boxes.append([x0, y, x1, y + 1])
            p = boxes[me]
            p[:] = [min(p[0], x0), p[1], max(p[2], x1), y + 1]
            row.append((x0, x1, me))
        above = row
    return [tuple(b) for i, b in enumerate(boxes) if parent[i] == i]  # type: ignore[misc]


def _lines(shapes: list[tuple[int, int, int, int]], least: int = 8) -> list[float]:
    letters_ = [s for s in shapes if 4 <= s[3] - s[1] <= 60 and s[2] - s[0] <= 3 * (s[3] - s[1])]
    rows: dict[int, list[tuple[int, int, int, int]]] = {}
    for s in letters_:
        rows.setdefault(s[3], []).append(s)
    out = []
    for row in rows.values():
        row.sort()
        line = [row[0]]
        for s in [*row[1:], (10**9, 0, 10**9, 1)]:
            size = line[-1][3] - line[-1][1]
            if s[0] - line[-1][2] <= 1.2 * size and 0.45 <= (s[3] - s[1]) / size <= 2.2:
                line.append(s)
                continue
            widths = {t[2] - t[0] for t in line}
            if len(line) >= least and len(widths) >= 3:
                heights = sorted(t[3] - t[1] for t in line)
                out.append(float(heights[len(heights) // 3]))
            line = [s]
    return out
