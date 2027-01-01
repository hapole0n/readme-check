"""The boxes and chunks that picture and film files are made of, read without decoding a single frame."""

from __future__ import annotations

import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass
class Clock:
    """How long an animation is. `loops` is False when it stops after a certain number of rounds."""

    frames: int
    seconds: float
    loops: bool = True


def boxes(f: BinaryIO, start: int, stop: int) -> Iterator[tuple[bytes, int, int]]:
    """Boxes of MP4, MOV and AVIF between two places of a file: name, begin and end of the content."""
    while start + 8 <= stop:
        f.seek(start)
        head = f.read(16)
        length, name = struct.unpack(">I4s", head[:8])
        inside = start + 8
        if length == 1 and len(head) == 16:
            length, inside = struct.unpack(">Q", head[8:])[0], start + 16
        length = length or stop - start
        if length < inside - start:
            return
        yield name, inside, min(start + length, stop)
        start += length


def clock(path: Path) -> Clock | None:
    """Give the duration of a GIF, WebP, AVIF or animated PNG, None for other files and for still pictures."""
    readers = {b"GIF8": _gif, b"RIFF": _webp, b"\x89PNG": _png}
    with path.open("rb") as f:
        head = f.read(12)
        reader = _avif if head[4:8] == b"ftyp" else readers.get(head[:4])
        if reader is None:
            return None
        f.seek(0)
        try:
            out = reader(f, path.stat().st_size)
        except (struct.error, IndexError, RecursionError):
            return None
    return out if out and out.frames > 1 else None


def _gif(f: BinaryIO, size: int) -> Clock:
    data = f.read()
    at = 13 + (3 << (data[10] & 7) + 1 if data[10] & 0x80 else 0)
    frames, hundredths, rounds, delay = 0, 0, 1, 0
    while at < len(data) and data[at] != 0x3B:
        if data[at] == 0x21:
            kind, at = data[at + 1], at + 2
            if kind == 0xF9:
                delay = struct.unpack_from("<H", data, at + 2)[0]
            elif kind == 0xFF and data[at + 1 : at + 12] == b"NETSCAPE2.0":
                rounds = struct.unpack_from("<H", data, at + 14)[0]
        elif data[at] == 0x2C:
            frames += 1
            hundredths += delay if delay > 1 else 10  # browsers show 0 and 1 as a tenth of a second
            delay = 0
            at += 11 + (3 << (data[at + 9] & 7) + 1 if data[at + 9] & 0x80 else 0)
        else:
            break
        while data[at]:  # blocks of data, each begins with its length
            at += data[at] + 1
        at += 1
    return Clock(frames, hundredths / 100, rounds == 0)


def _webp(f: BinaryIO, size: int) -> Clock:
    at, frames, thousandths, rounds = 12, 0, 0, 0
    while at + 8 <= size:
        f.seek(at)
        name, length = struct.unpack("<4sI", f.read(8))
        if name == b"ANIM":
            rounds = struct.unpack("<4xH", f.read(6))[0]
        elif name == b"ANMF":
            frames += 1
            thousandths += int.from_bytes(f.read(15)[12:], "little")
        at += 8 + length + length % 2
    return Clock(frames, thousandths / 1000, rounds == 0)


def _png(f: BinaryIO, size: int) -> Clock:
    at, frames, seconds, rounds = 8, 0, 0.0, 0
    while at + 8 <= size:
        f.seek(at)
        length, name = struct.unpack(">I4s", f.read(8))
        if name == b"acTL":
            rounds = struct.unpack(">4xI", f.read(8))[0]
        elif name == b"fcTL":
            frames += 1
            up, down = struct.unpack(">20xHH", f.read(24))
            seconds += up / (down or 100)
        at += 12 + length
    return Clock(frames, seconds, rounds == 0)


def _avif(f: BinaryIO, size: int) -> Clock:
    out = Clock(1, 0.0)

    def walk(start: int, stop: int) -> None:
        for name, a, b in boxes(f, start, stop):
            if name in {b"moov", b"trak", b"mdia", b"minf", b"stbl"}:
                walk(a, b)
            elif name == b"mdhd":
                f.seek(a)
                data = f.read(32)
                scale, length = struct.unpack(">20xIQ" if data[0] else ">12xII", data[: 32 if data[0] else 20])
                out.seconds = max(out.seconds, length / (scale or 1))
            elif name == b"stsz":
                f.seek(a)
                out.frames = max(out.frames, struct.unpack(">8xI", f.read(12))[0])

    walk(0, size)
    return out
