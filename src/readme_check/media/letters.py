"""Finds lines of letters in a picture without reading them, to know how small they become on a phone.

Letters are many small shapes of nearly the same height that stand on one line with small gaps. A shape is a connected
place that is darker or brighter than its surroundings. The height of the small letters gives the size of the font.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

from .size import BROKEN, measure

Box = tuple[int, int, int, int]  # left, top, right, bottom
X_HEIGHT = 0.52  # small letters of common fonts are about half as high as the size of the font
WIDEST = 1700  # larger pictures are made smaller first
LAST_FRAME = 60  # an animation is judged by its first frame or, if there is no text, by one in the middle
ENOUGH = 3  # lines of letters that say something about a picture


def font_sizes(path: Path, width: float) -> list[float]:
    """Size of the font of every line of text, in pixels, when the picture is shown `width` pixels wide."""
    if path.suffix.lower() == ".svg":  # the sizes are written in the file, transformations are not followed
        info, source = measure(path), path.read_text(encoding="utf-8", errors="replace")
        sizes = re.findall(r"font-size\s*[:=]\s*[\"']?([\d.]+)(?:px)?\s*[;\"'}]", source)
        return [float(x) * width / info.width for x in sizes] if info and info.width else []
    try:
        with Image.open(path) as im:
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
    around, out = gray.filter(ImageFilter.BoxBlur(12)), []
    for a, b in ((gray, around), (around, gray)):  # brighter, darker
        out += _lines(_shapes(ImageChops.subtract(a, b).point([0] * 40 + [255] * 216)))
    return out


def _shapes(mask: Image.Image) -> list[Box]:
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
    return [b for i, b in enumerate(boxes) if parent[i] == i]


def _lines(shapes: list[Box], least: int = 8) -> list[float]:
    """Join shapes that stand on one line, give the height of the small letters of each line."""
    rows: dict[int, list[Box]] = {}
    for s in shapes:
        if 4 <= s[3] - s[1] <= 60 and s[2] - s[0] <= 3 * (s[3] - s[1]):
            rows.setdefault(s[3], []).append(s)
    out = []
    for bottom in sorted(rows):
        below = rows.get(bottom + 1, [])  # round letters reach one pixel lower than straight ones
        for line in _chains(sorted(rows[bottom] + below)):
            if len(line) >= least and len({s[2] - s[0] for s in line}) >= 3:  # equal widths are a pattern, not text
                heights = sorted(s[3] - s[1] for s in line)
                out.append(float(heights[len(heights) // 3]))
                below[:] = set(below) - set(line)
    return out


def _chains(row: list[Box]) -> Iterator[list[Box]]:
    """Cut a row where the gap is wide or the height changes suddenly."""
    line = row[:1]
    for s in row[1:]:
        size = line[-1][3] - line[-1][1]
        if s[0] - line[-1][2] > 1.2 * size or not 0.45 <= (s[3] - s[1]) / size <= 2.2:
            yield line
            line = []
        line.append(s)
    if line:
        yield line
