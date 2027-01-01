"""Position, names and home folders in the metadata of pictures and films."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from .containers import boxes
from .size import BROKEN, FORMATS, LARGEST

FILM = frozenset({".mp4", ".mov", ".m4v", ".webm", ".mkv"})
_NOBODY = "runner|user|username|you|me|name|tmp|ubuntu|pi|node|git|app|docker|vscode|jovyan|Public|Shared"
HOME = re.compile(rf"(?:(?<![\w.])/(?:Users|home)/|\b[A-Za-z]:\\+Users\\+)(?!(?:{_NOBODY})\b)[\w.-]*\w")
_ISO6709 = re.compile(rb"[+-]\d{2,}\.\d{2,}[+-]\d{2,}\.\d{2,}")
_PEOPLE = {0x013B: "Artist", 0x9C9D: "Author", 0xA430: "CameraOwnerName", 0xA431: "BodySerialNumber"}
_NAMED = re.compile(r"(?i)author|artist|creator|owner|last.?modified.?by")


@dataclass
class Metadata:
    """What a file tells about its author. The values are not kept, so no report can repeat them."""

    position: bool = False
    people: list[str] = field(default_factory=list)
    home: bool = False


def metadata(path: Path) -> Metadata:
    """Read the metadata of a picture or a film."""
    kind = path.suffix.lower()
    if kind == ".svg":  # drawing programs write the folder of the file into it
        return Metadata(home=bool(HOME.search(path.read_text(encoding="utf-8", errors="replace"))))
    return _film(path) if kind in FILM else _picture(path)


def _picture(path: Path) -> Metadata:
    out = Metadata()
    try:
        with Image.open(path, formats=FORMATS) as im:
            last = im.format == "PNG" and "exif" not in im.info  # Pillow decodes a PNG to look for EXIF at its end
            exif = Image.Exif() if last and im.width * im.height > LARGEST else im.getexif()
            gps = exif.get_ifd(0x8825)
            out.position = 2 in gps and any(float(x) for x in gps[2])
            tags = {**exif, **exif.get_ifd(0x8769)}
            words = [(_PEOPLE.get(k, ""), v) for k, v in tags.items()]
            words += [(str(k), v) for k, v in im.info.items() if k != "exif"]
    except (*BROKEN, TypeError, ZeroDivisionError):
        return out
    for name, value in words:
        text = _plain(value)
        if (name in _PEOPLE.values() or _NAMED.fullmatch(name)) and text.strip(" \0"):
            out.people.append(name)
        if "xmp" in name.lower():
            out.position |= "exif:GPSLatitude" in text
            creator = text.partition("<dc:creator>")[2].partition("</dc:creator>")[0]
            if re.search(r"<rdf:li[^<>]*>\s*[^<\s]", creator):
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
            for name, a, b in boxes(f, 0, size):
                if name in {b"moov", b"meta", b"udta", b"uuid"}:
                    f.seek(a)
                    parts.append(f.read(min(b - a, 8_000_000)))
    raw = b"".join(parts)
    out = Metadata(home=bool(HOME.search(raw.decode("latin-1"))))
    if b"\xa9xyz" in raw or b"location.ISO6709" in raw:
        out.position = bool(_ISO6709.search(raw))
    marks = {b"\xa9ART": "artist", b"\xa9aut": "author", b"quicktime.author": "author"}
    out.people = [name for mark, name in marks.items() if mark in raw]
    return out
