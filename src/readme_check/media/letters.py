"""Finds lines of letters in a picture without reading them, to know how small they become on a phone.

Letters are many small shapes of nearly the same height that stand on one line with small gaps. A shape is a connected
place that is darker or brighter than its surroundings. The height of the small letters gives the size of the font.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

from .size import BROKEN, measure

Box = tuple[int, int, int, int]  # left, top, right, bottom
X_HEIGHT = 0.52  # small letters of common fonts are about half as high as the size of the font
DIGIT = X_HEIGHT / 0.72  # digits are higher, about 0.72 of it
WIDEST = 1700  # larger pictures are made smaller first
LARGEST = 40_000_000  # pixels. Above that decoding takes a gigabyte of memory and more
LOWEST, HIGHEST = 4, 60  # letters outside of this height are not looked at
CLEAR = [0] * 40 + [255] * 216  # a difference of 40 levels out of 255 is a shape
LAST_FRAME = 60  # an animation is judged by its first frame or, if there is no text, by one in the middle
ENOUGH = 2  # lines of letters that say something about a picture


def font_sizes(path: Path, width: float) -> list[float]:
    """Size of the font of every line of text, in pixels, when the picture is shown `width` pixels wide."""
    if path.suffix.lower() == ".svg":  # the sizes are written in the file, transformations are not followed
        info, source = measure(path), path.read_text(encoding="utf-8", errors="replace")
        sizes = re.findall(r"font-size\s*[:=]\s*[\"']?([\d.]+)(?:px)?\s*[;\"'}]", source)
        sizes = [float(x) for x in sizes if x.count(".") < 2 and x != "."]
        return [x * width / info.width for x in sizes] if info and info.width else []
    try:
        with Image.open(path) as im:
            if im.width * im.height > LARGEST:
                return []
            heights = _heights(im)
            frames = getattr(im, "n_frames", 1)
            if frames > 1 and len(heights) < ENOUGH:
                for i in range(1, min(frames // 2, LAST_FRAME) + 1):  # one frame needs all those before it
                    im.seek(i)
                    im.load()
                heights = _heights(im)
            return [(h - 0.5) / X_HEIGHT * width / min(im.width, WIDEST) for h in heights]  # half a pixel is blur
    except BROKEN:
        return []


def _heights(im: Image.Image) -> list[float]:
    """Height of the small letters in every line of text."""
    colour = im.convert("RGBA")
    gray = Image.alpha_composite(Image.new("RGBA", colour.size, "white"), colour).convert("L")
    if gray.width > WIDEST:
        gray = gray.resize((WIDEST, round(gray.height * WIDEST / gray.width)), Image.Resampling.LANCZOS)
    around = gray.filter(ImageFilter.BoxBlur(12))
    brighter = _shapes(ImageChops.subtract(gray, around).point(CLEAR))
    darker = _shapes(ImageChops.subtract(around, gray).point(CLEAR))
    return _lines(brighter - _holes(brighter, darker)) + _lines(darker - _holes(darker, brighter))


def _shapes(mask: Image.Image) -> set[Box]:
    """Connected shapes. Every row is cut into runs, a run joins the shapes of all runs above that touch it."""
    width, height = mask.size
    data, runs = mask.tobytes(), re.compile(rb"\xff+")
    parent: list[int] = []
    boxes: list[Box] = []

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = i = parent[parent[i]]
        return i

    above: list[tuple[int, int, int]] = []
    for y in range(height):
        row, first = [], 0
        for run in runs.finditer(data, y * width, (y + 1) * width):
            left, right = run.start() - y * width, run.end() - y * width
            box, me = (left, y, right, y + 1), len(parent)
            while first < len(above) and above[first][1] < left:
                first += 1
            for i in range(first, len(above)):
                if above[i][0] > right:
                    break
                other = root(above[i][2])
                if other != me:
                    a = boxes[other]
                    box = (min(a[0], box[0]), min(a[1], box[1]), max(a[2], box[2]), max(a[3], box[3]))
                    if me < len(parent):
                        parent[other] = me
                    else:
                        me = other
            if me == len(parent):
                parent.append(me)
                boxes.append(box)
            boxes[me] = box
            row.append((left, right, me))
        above = row
    return {b for i, b in enumerate(boxes) if parent[i] == i and LOWEST <= b[3] - b[1] <= HIGHEST}


def _holes(shapes: set[Box], letters: set[Box]) -> set[Box]:
    """Find the insides of letters: one or two shapes in a box of the other brightness that is as narrow as a letter."""
    at: dict[int, list[Box]] = {}
    for s in shapes:
        at.setdefault(s[1] // HIGHEST, []).append(s)
    out: set[Box] = set()
    for x0, y0, x1, y1 in letters:
        if x1 - x0 > 1.3 * (y1 - y0):
            continue
        near = (s for row in {y0 // HIGHEST, y1 // HIGHEST} for s in at.get(row, ()))
        inside = [s for s in near if x0 < s[0] and s[2] < x1 and y0 < s[1] and s[3] < y1]
        if len(inside) <= 2:
            out.update(inside)
    return out


def _lines(shapes: set[Box], least: int = 8) -> list[float]:
    """Join shapes that stand on one line, give the height of the small letters of each line."""
    rows: dict[int, list[Box]] = {}
    for s in shapes:
        if s[2] - s[0] <= 3 * (s[3] - s[1]):
            rows.setdefault(s[3], []).append(s)
    out = []
    for bottom in sorted(rows):
        below = rows.get(bottom + 1, [])  # round letters reach one pixel lower than straight ones
        rest: list[Box] = []
        for line in _chains(sorted(rows[bottom] + below)):
            if len(line) >= least and _is_text(line):
                heights = sorted(s[3] - s[1] for s in line)
                out.append(float(heights[len(heights) // 3]))
                below[:] = set(below) - set(line)
            elif 2 <= len(line) <= 6:
                rest += line
        same = _same_height(rest)  # single words, or numbers along the axis of a chart
        if len(same) >= least and _is_text(same):
            height, higher = same[0][3] - same[0][1], len(rest) - len(same)
            out.append(
                float(height) if higher > len(rest) / 8 else height * DIGIT
            )  # digits have no `b` or `l` among them
            below[:] = set(below) - set(same)
    return out


def _is_text(line: list[Box]) -> bool:
    return len({s[2] - s[0] for s in line}) >= 3  # shapes of the same width are a pattern


def _same_height(shapes: list[Box]) -> list[Box]:
    """The largest group of shapes that differ in height by one pixel at most."""
    heights = Counter(s[3] - s[1] for s in shapes)
    best = max(heights, key=lambda h: heights[h] + heights.get(h + 1, 0), default=0)
    return sorted((s for s in shapes if best <= s[3] - s[1] <= best + 1), key=lambda s: s[3] - s[1])


def _chains(row: list[Box]) -> Iterator[list[Box]]:
    """Cut a row where the gap is wide or the height changes suddenly."""
    line = row[:1]
    for s in row[1:]:
        size = line[-1][3] - line[-1][1]
        if s[0] - line[-1][2] > 1.6 * size or not 0.45 <= (s[3] - s[1]) / size <= 2.2:
            yield line
            line = []
        line.append(s)
    if line:
        yield line
