"""Draws the films and pictures of the README from photographs of the example pages.

python tools/shoot.py SHOTS                      photographs, needs a browser
python tools/make_pictures.py SHOTS [NAME ...]   films and pictures, needs numpy and matplotlib

Nothing is staged: the pages, the places and the messages are what readme-check gives for `examples/`.
"""

from __future__ import annotations

import json
import subprocess
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "style"))

from okna import BLACK, NAVY, WHITE, Box, Screen  # noqa: E402
from ostre import Ostry, zapisz  # noqa: E402

from readme_check.media import letters as find  # noqa: E402

OUT = HERE.parent / "docs" / "assets"
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("shots")
COLOURS = {"error": (207, 34, 46), "warning": (191, 135, 0), "hint": (9, 105, 218)}
ICONS = {"error": "error", "warning": "warning", "hint": "info"}
TIP = (255, 255, 225)


def facts() -> dict:
    return json.loads((SHOTS / "facts.json").read_text(encoding="utf-8"))


def wrap(s: Screen, text: str, width: int, font: str = "ui") -> list[str]:
    """Break a text into lines."""
    rows = [""]
    for word in text.split():
        longer = f"{rows[-1]} {word}".strip()
        if s.width(longer, font) > width and rows[-1]:
            rows.append(word)
        else:
            rows[-1] = longer
    return rows


def ease(t: float) -> float:
    return t * t * (3 - 2 * t)


# the banner ---------------------------------------------------------------------------------------------------------
class Page:
    """A photographed page, 3 pixels for every pixel of the browser, with a window to look through."""

    def __init__(self, name: str) -> None:
        self.big = Image.open(SHOTS / f"{name}-390-light.png").convert("RGB")
        self.height = self.big.height // 3
        data = facts()
        self.found = data[name]
        self.places = {p["n"]: tuple(p["frame"]) for p in data[f"{name}-390-light"]["places"]}
        self.spots = {p["n"]: tuple(p["spot"]) for p in data[f"{name}-390-light"]["places"]}
        for n, f in enumerate(self.found):  # the photograph was taken later: here is the first frame of the animation
            if f["rule"] == "empty-start":
                x, y, w, h = (round(3 * v) for v in self.places[n])
                with Image.open(HERE.parent / "examples" / name / "docs" / "counting.webp") as film:
                    self.big.paste(film.convert("RGB").resize((w, h)), (x, y))
        self.half = self.big.resize((780, self.height * 2), Image.Resampling.LANCZOS)

    def view(self, top: float, w: int, h: int, marks: list[tuple[tuple, str]]) -> Image.Image:
        """What the window shows, 2 pixels for a unit, with frames around the places that were found."""
        y, x = round(2 * top), 390 - w
        im = self.half.crop((x, y, x + 2 * w, y + 2 * h))
        d = ImageDraw.Draw(im)
        for (px, py, pw, ph), level in sorted(marks, key=lambda m: list(COLOURS).index(m[1]), reverse=True):
            a = (2 * px - x - 5, 2 * py - y - 5, 2 * (px + pw) - x + 5, 2 * (py + ph) - y + 5)
            d.rectangle(a, outline=COLOURS[level], width=5)
        return im

    def lens(self, x: float, y: float, r: int) -> Image.Image:
        """The surroundings of a point, one and a half times larger."""
        cx, cy = round(3 * x), round(3 * y)
        out = Image.new("RGB", (2 * r, 2 * r), WHITE)
        out.paste(self.big.crop((cx - r, cy - r, cx + r, cy + r)))
        return out


def magnifier(frame: np.ndarray, inside: Image.Image, x: int, y: int, r: int) -> None:
    """Draw a magnifying glass at a place given in units."""
    n = 2 * r + 60
    yy, xx = np.mgrid[0:n, 0:n] - r - 6
    ring = np.hypot(xx, yy)
    along, across = (xx + yy) / 2**0.5, (xx - yy) / 2**0.5
    small = np.zeros((n, n, 4), np.uint8)
    small[(along > r) & (along < r + 38) & (np.abs(across) < 7)] = (0, 0, 0, 255)
    small[(along > r + 4) & (along < r + 36) & (np.abs(across) < 5)] = (196, 118, 34, 255)
    small[(along > r + 4) & (along < r + 36) & (across > 1) & (across < 5)] = (236, 168, 82, 255)
    small[ring < r + 5] = (0, 0, 0, 255)
    small[ring < r + 4] = (192, 192, 192, 255)
    small[(ring < r + 4) & (xx + yy < 0)] = (255, 255, 255, 255)
    small[ring < r + 1] = (0, 0, 0, 255)
    big = Image.fromarray(small.repeat(2, 0).repeat(2, 1))
    hole = Image.fromarray(((ring < r).repeat(2, 0).repeat(2, 1) * 255).astype(np.uint8))
    glass = Image.new("RGB", big.size)
    glass.paste(inside, (12, 12))
    big.paste(glass, (0, 0), hole)
    whole = Image.fromarray(frame)
    whole.paste(big, (2 * (x - r - 6), 2 * (y - r - 6)), big)
    frame[:] = np.asarray(whole)


def banner() -> None:
    broken, repaired = Page("broken"), Page("repaired")
    w, h, r = 640, 400, 46
    seen, order = set(), []
    for n, f in enumerate(broken.found):
        if n in broken.places and f["rule"] not in seen:
            seen.add(f["rule"])
            order.append((n, f))

    def screen(count: int, done: bool = False) -> tuple[Ostry, Box]:
        s = Ostry(w, h)
        c = s.window(8, 8, 230, 100, "readme-check", "notepad")
        s.rect(Box(c.x + 1, c.y, c.w - 2, c.h - 1), WHITE)
        s.text(c.x + 8, c.y + 4, "readme-check", "h2", NAVY)
        for i, row in enumerate(("shows a README the way GitHub", "shows it, and finds what is broken")):
            s.text(c.x + 9, c.y + 34 + 16 * i, row)
        status = "nothing found" if done else f"{count} found" if count else "reading README.md"
        c = s.window(8, 116, 230, 276, "Findings", "warning", status=status)
        s.sunken(Box(c.x, c.y, c.w, c.h))
        for i, (_, f) in enumerate(order[:count]):
            y = c.y + 3 + i * 20
            s.icon(ICONS[f["level"]], c.x + 5, y + 2, 16)
            s.text(c.x + 26, y + 3, f["rule"], "uib")
            s.text(c.r - 6, y + 3, f"line {f['line']}", "ui", (96, 96, 96), anchor="ra")
        if done:
            s.text(c.x + 10, c.y + 10, "README.md", "uib")
            s.text(c.x + 10, c.y + 28, "README.pl.md", "uib")
            s.text(c.x + 10, c.y + 50, "nothing found", "lead", (0, 110, 50))
        c = s.window(246, 8, 386, 384, "README.md", "globe")
        s.text(c.x + 5, c.y + 5, "Address")
        s.sunken(Box(c.x + 54, c.y + 1, c.w - 56, 21))
        s.text(c.x + 60, c.y + 5, "examples/" + ("repaired" if done else "broken") + "/README.md")
        return s, Box(c.x, c.y + 25, c.w, c.h - 25)

    _, area = screen(0)
    visible, lowest = area.h, broken.height - area.h

    def spot(n: int) -> tuple[float, float]:
        (x, y), (_, top, _, high) = broken.spots[n], broken.places[n]
        return min(x, 300.0), min(y, top + 90) if high > 180 else y

    def frame(count: int, top: float, at: tuple[float, float] | None, tip: dict | None) -> np.ndarray:
        s, a = screen(count)
        marks = [(broken.places[n], f["level"]) for n, f in order[:count]]
        s.foto(a, broken.view(top, a.w, a.h, marks))
        px = py = 0
        if at:
            px, py = round(a.x + at[0] - (390 - a.w) / 2), round(a.y + at[1] - top)
        if tip:
            rows = wrap(s, tip["message"], 262)
            box = Box(a.x + 60, 0, 276, 15 * len(rows) + 9)
            box.y = (
                py + r + 34 if py + r + 36 + box.h < a.b else py - r - 12 - box.h
            )  # below the handle or above the glass
            s.rect(box, BLACK)
            s.rect(box.pad(1), TIP)
            s.lines(box.x + 7, box.y + 5, rows)
        out = s.gotowa()
        if at:
            magnifier(out, broken.lens(*at, 2 * r), px, py, r)
        return out

    def top_for(n: int) -> float:
        return min(max(spot(n)[1] - visible * 0.42, 0), lowest)

    frames, times = [frame(0, 0, None, None)], [1300]
    start = (340.0, 300.0)
    stops = [(0.0, start), *((top_for(n), spot(n)) for n, _ in order)]
    for i, ((top0, p0), (top1, p1)) in enumerate(pairwise(stops)):
        steps = 7 if i else 5
        for k in range(1, steps):
            t = ease(k / steps)
            at = (p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1]))
            frames.append(frame(i, top0 + t * (top1 - top0), at, None))
            times.append(70)
        frames.append(frame(i + 1, top1, p1, order[i][1]))
        times.append(1250)
    frames.append(frame(len(order), stops[-1][0], None, None))
    times.append(1500)
    s, a = screen(0, done=True)
    s.foto(a, repaired.view(0, a.w, a.h, []))
    frames.append(s.gotowa())
    times.append(2400)
    save(frames, times, "banner.webp", 78)


# how small letters are found ----------------------------------------------------------------------------------------
def letters() -> None:
    """The chart of the broken example on a phone, then a part of it with the shapes that the program finds."""
    source = HERE.parent / "examples" / "broken" / "docs" / "chart.png"
    chart = Image.open(source).convert("RGB")
    gray = chart.convert("L")
    dark = ImageChops.subtract(gray.filter(ImageFilter.BoxBlur(12)), gray)
    shapes = sorted(find._shapes(dark.point(find.CLEAR)))
    rows: dict[int, list] = {}
    for b in shapes:
        rows.setdefault(b[3], []).append(b)
    chosen = max((c for row in rows.values() for c in find._chains(row)), key=len)
    cw, ch, zoom, phone = 300, 105, 4, 358
    x0, y0 = (chosen[0][0] + chosen[-1][2] - cw) // 2, chosen[0][3] - 82
    inside = [b for b in shapes if x0 <= b[0] and b[2] < x0 + cw and y0 <= b[1] and b[3] < y0 + ch]
    part = chart.crop((x0, y0, x0 + cw, y0 + ch)).resize((cw * zoom, ch * zoom), Image.Resampling.NEAREST)
    tall = sorted(b[3] - b[1] for b in chosen)[len(chosen) // 3]
    font = sorted(find.font_sizes(source, phone))[0]

    def screen(title: str, *text: str) -> tuple[Ostry, Box]:
        s = Ostry(640, 330)
        c = s.window(8, 8, 624, 314, title, "chart")
        s.rect(c, WHITE)
        for i, row in enumerate(text):
            s.text(c.x + 10, c.b - 54 + 22 * i, row, "lead")
        return s, c

    def large(count: int, line: bool, *text: str) -> np.ndarray:
        s, c = screen("chart.png, a part of it, four times larger", *text)
        im = part.copy()
        d = ImageDraw.Draw(im)
        for b in inside[:count]:
            box = [(b[0] - x0) * zoom - 3, (b[1] - y0) * zoom - 3, (b[2] - x0) * zoom + 2, (b[3] - y0) * zoom + 2]
            d.rectangle(box, outline=COLOURS["error" if line and b in chosen else "hint"], width=3)
        if line:
            low = (chosen[0][3] - y0) * zoom + 5
            d.line((0, low, im.width, low), fill=COLOURS["error"], width=3)
        s.foto(Box(c.x + 8, c.y + 6, cw * zoom // 2, ch * zoom // 2), im)
        return s.gotowa()

    text = ("The page is 390 pixels wide, a picture gets 358 of them.", "Its letters are too small to read.")
    s, c = screen("chart.png on a phone", *text)
    little = chart.resize((2 * phone, round(chart.height * phone / chart.width) * 2), Image.Resampling.LANCZOS)
    s.foto(Box(c.x + (c.w - phone) // 2, c.y + 24, phone, little.height // 2), little)
    frames, times = [s.gotowa()], [3400]
    text = "Every dark place that touches no other one is a shape."
    for n in range(len(inside) + 1):
        frames.append(large(n, False, text))
        times.append(80)
    times[1], times[-1] = 1000, 1600
    text = f"{len(chosen)} of them stand on one line, the small letters are {tall} pixels high."
    frames.append(large(len(inside), True, text))
    times.append(3000)
    frames.append(large(len(inside), True, text, f"On the phone that is a font of {font:.1f} pixels. The limit is 6."))
    times.append(4600)
    save(frames, times, "letters.webp", 88)


# computer and phone -------------------------------------------------------------------------------------------------
def phones() -> None:
    """The repaired page on a computer and, dark, on a phone. Both scroll from the first to the last line."""
    wide = Image.open(SHOTS / "repaired-1280-light.png").convert("RGB")
    dark = Image.open(SHOTS / "repaired-390-dark.png").convert("RGB")
    s = Ostry(640, 400)
    c = s.window(8, 8, 412, 384, "1280 pixels, light", "computer")
    left = Box(c.x, c.y, c.w, c.h)
    c = s.window(428, 8, 204, 384, "390 pixels, dark", "window")
    right = Box(c.x, c.y, c.w, c.h)
    column = 890  # the text and a little space beside it
    x = (1280 - column) // 2
    wide = wide.crop((2 * x, 0, 2 * (x + column), wide.height))
    wide = wide.resize((2 * left.w, round(wide.height * 2 * left.w / wide.width)), Image.Resampling.LANCZOS)
    dark = dark.resize((2 * right.w, round(dark.height * 2 * right.w / dark.width)), Image.Resampling.LANCZOS)

    def frame(t: float) -> np.ndarray:
        f = s.copy()
        for box, im in ((left, wide), (right, dark)):
            y = round(t * max(0, im.height - 2 * box.h) / 2) * 2
            f.foto(box, im.crop((0, y, 2 * box.w, y + 2 * box.h)))
        return f.gotowa()

    steps = 44
    frames, times = [frame(0)], [1600]
    for k in range(1, steps + 1):
        frames.append(frame(ease(k / steps)))
        times.append(110)
    times[-1] = 1800
    for k in range(steps - 4, 0, -4):
        frames.append(frame(ease(k / steps)))
        times.append(60)
    save(frames, times, "phones.webp", 74)


# still pictures -----------------------------------------------------------------------------------------------------
def before_after() -> None:
    """The first 640 pixels of both example pages, the marks are the findings."""
    broken, repaired = Page("broken"), Page("repaired")
    s = Ostry(640, 566)
    for i, (page, title) in enumerate(((broken, "broken"), (repaired, "repaired"))):
        c = s.window(8 + 316 * i, 8, 308, 550, f"examples/{title}", "globe")
        w = 374
        marks = [(page.places[n], f["level"]) for n, f in enumerate(page.found) if n in page.places]
        view = page.view(0, w, round(c.h * w / c.w), marks)
        s.foto(Box(c.x, c.y, c.w, c.h), view.resize((2 * c.w, 2 * c.h), Image.Resampling.LANCZOS))
    Image.fromarray(s.gotowa()).save(OUT / "before-after.png", optimize=True)


def report() -> None:
    """The HTML report in a window."""
    im = Image.open(SHOTS / "report.png").convert("RGB")
    s = Ostry(640, 440)
    c = s.window(8, 8, 624, 424, "report.html", "globe")
    k = 2 * c.w / im.width
    im = im.resize((2 * c.w, round(im.height * k)), Image.Resampling.LANCZOS).crop((0, 0, 2 * c.w, 2 * c.h))
    s.foto(Box(c.x, c.y, c.w, c.h), im)
    Image.fromarray(s.gotowa()).save(OUT / "report.png", optimize=True)


def findings() -> None:
    """What was found in public repositories, by rule."""
    from wykres import okno, plt

    data = json.loads((HERE.parent / "results.json").read_text(encoding="utf-8"))["public"]
    names = list(data["by_rule"])[::-1]
    count = np.array([data["by_rule"][n] for n in names])
    wrong = np.array([data["false_by_rule"].get(n, 0) for n in names])
    fig, ax = plt.subplots(figsize=(6.1, 0.34 * len(names) + 0.75))
    ax.barh(names, count - wrong, color="#008080", label="right")
    ax.barh(names, wrong, left=count - wrong, color="#d02020", label="false alarm")
    for i, n in enumerate(count):
        ax.text(n + count.max() * 0.01, i, str(n), va="center")
    ax.set(xlim=(0, count.max() * 1.1), xlabel="findings")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    title = f"{data['findings']} findings in {data['repositories']} public repositories"
    okno(fig, OUT / "findings.png", title, "chart", szer=1224)


def mp4() -> None:
    """The films as MP4 for the release, written into the folder with the photographs."""
    for name in ("banner", "letters", "phones"):
        out = SHOTS / f"readme-check_{name}.mp4"
        with Image.open(OUT / f"{name}.webp") as im:
            call = [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-s",
                f"{im.width}x{im.height}",
            ]
            call += ["-r", "25", "-i", "-", "-an", "-c:v", "libx264", "-crf", "18", "-preset", "medium"]
            call += ["-pix_fmt", "yuv420p", "-movflags", "+faststart", "-map_metadata", "-1", str(out)]
            with subprocess.Popen(call, stdin=subprocess.PIPE) as film:
                shown = wanted = 0.0
                for i in range(im.n_frames):
                    im.seek(i)
                    im.load()
                    data = im.convert("RGB").tobytes()
                    wanted += im.info["duration"] / 40  # 25 pictures a second
                    while shown < round(wanted):
                        film.stdin.write(data)
                        shown += 1
                film.stdin.close()
        print(f"{out.name}: {shown / 25:.1f} s, {out.stat().st_size / 1e6:.2f} MB", flush=True)


def save(frames: list[np.ndarray], times: list[int], name: str, quality: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    size = zapisz(frames, OUT / name, times, quality=quality)
    print(f"{name}: {len(frames)} frames, {sum(times) / 1000:.1f} s, {size / 1e6:.2f} MB", flush=True)


if __name__ == "__main__":
    for name in sys.argv[2:] or ["banner"]:
        globals()[name]()
