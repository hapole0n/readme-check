"""Draws the pictures of the invented project in `examples/`: coffee beans on a table, found, counted, as a chart.

python tools/make_example.py      (needs numpy, matplotlib)
Every bean is an ellipse with a groove, lit from the top left. The places come from a fixed random number.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent.parent / "examples"
WIDTH, HEIGHT, BEANS, HIDDEN = 1676, 760, 90, 6


def places(rng: np.random.Generator) -> np.ndarray:
    """x, y, half length, angle, tone of every bean: a grid of 13 x 7, moved at random. The last ones touch others."""
    cells = np.array([(c, r) for r in range(7) for c in range(13)])[rng.permutation(91)[:BEANS]]
    at = (cells + 0.5) * (WIDTH / 13, HEIGHT / 7) + rng.uniform(-10, 10, (BEANS, 2))
    at[-HIDDEN:, 0] += np.where(at[-HIDDEN:, 0] > WIDTH / 2, -46, 46)
    return np.column_stack(
        [at, rng.uniform(40, 48, BEANS), rng.uniform(0, np.pi, BEANS), rng.uniform(0.84, 1.12, BEANS)]
    )


def table(beans: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """The photo: wood, shadows, beans."""
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
    grain = 0.5 * np.sin(yy / 7 + 5 * np.sin(xx / 260) + 2.5 * np.sin(xx / 97 + yy / 60))
    grain += 0.25 * np.sin(yy / 2.3 + xx / 300)
    wood = np.stack([214 + 9 * grain, 178 + 9 * grain, 132 + 8 * grain], -1)
    wood *= (1.06 - 0.16 * (xx / WIDTH) - 0.10 * (yy / HEIGHT))[..., None]
    for x, y, r, _, _ in beans:
        d = ((xx - x - 13) ** 2 + ((yy - y - 15) / 0.85) ** 2) / r**2
        wood *= (1 - 0.45 * np.clip(1.2 - d, 0, 0.6) / 0.6)[..., None]
    for bean in beans:
        paint(wood, xx, yy, *bean)
    return np.clip(wood + rng.normal(0, 2.2, (HEIGHT, WIDTH, 1)), 0, 255).astype(np.uint8)


def paint(
    wood: np.ndarray, xx: np.ndarray, yy: np.ndarray, x: float, y: float, r: float, angle: float, tone: float
) -> None:
    """One bean, only the part of the picture around it is calculated."""
    here = np.s_[max(0, int(y - r) - 2) : int(y + r) + 3, max(0, int(x - r) - 2) : int(x + r) + 3]
    c, s, dx, dy = np.cos(angle), np.sin(angle), xx[here] - x, yy[here] - y
    u, v = (dx * c + dy * s) / r, (dy * c - dx * s) / (r * 0.70)
    d = u**2 + v**2
    nx, ny, z = u * c - v * s, u * s + v * c, np.sqrt(np.clip(1 - d, 0, 1))
    light = np.clip(0.42 + 0.62 * z - 0.34 * nx - 0.40 * ny, 0.12, 1.4)[..., None]
    shine = np.clip(1 - ((nx + 0.36) ** 2 + (ny + 0.42) ** 2) / 0.055, 0, 1)[..., None] ** 2
    groove = (np.exp(-(((v - 0.16 * np.sin(2.6 * u)) / 0.075) ** 2)) * (np.abs(u) < 0.86))[..., None]
    colour = (light * (124, 74, 41) * tone + 120 * shine) * (1 - 0.72 * groove)
    inside = np.clip((1 - d) * r / 2.2, 0, 1)[..., None]
    wood[here] = wood[here] * (1 - inside) + colour * inside


def ring(d: ImageDraw.ImageDraw, bean: np.ndarray, number: int) -> None:
    """A circle around a bean, with its number in the corner."""
    x, y, r = bean[0], bean[1], bean[2] + 9
    d.ellipse((x - r, y - r, x + r, y + r), outline=(20, 224, 120), width=6)
    label, font = str(number), ImageFont.load_default(38)
    wide = font.getlength(label) + 14
    left, top = min(x + r * 0.5 - 6, WIDTH - wide - 4), max(y - r - 6, 4)
    d.rounded_rectangle((left, top, left + wide, top + 44), 8, fill=(0, 70, 40))
    d.text((left + 7, top + 1), label, font=font, fill="white")


def chart(path: Path, size: float) -> None:
    """Beans that were found, for several settings. `size` is the size of the letters."""
    x = np.array([20, 40, 60, 80, 100, 120, 140, 160])
    found = np.array([131, 118, 104, 93, 87, 84, 79, 66])
    with plt.rc_context({"font.size": size, "font.family": "DejaVu Sans"}):
        fig, ax = plt.subplots(figsize=(16.76, 6.6), dpi=100)
        ax.axhline(90, color="#2da44e", lw=3)
        ax.plot(x, found, "o-", color="#8a5a2b", lw=4, ms=11)
        ax.annotate("90 beans on the table", (20, 90), (22, 70), color="#1a7f37")
        ax.set(xlabel="smallest bean in pixels", ylabel="beans found")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(path, metadata={"Software": None})
        plt.close(fig)


def main() -> None:
    rng = np.random.default_rng(1995)
    beans = places(rng)
    photo = Image.fromarray(table(beans, rng))
    found = beans[: BEANS - HIDDEN]
    found = found[np.lexsort((found[:, 0], found[:, 1] // (HEIGHT / 7)))]
    for name in ("broken", "repaired"):
        docs = HERE / name / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        photo.save(docs / "beans.jpg", quality=86, optimize=True)
        done = photo.copy()
        for i, b in enumerate(found, 1):
            ring(ImageDraw.Draw(done), b, i)
        done.save(docs / "found.jpg", quality=86, optimize=True)
        chart(docs / "chart.png", 9 if name == "broken" else 25)
        small = photo.resize((838, 380), Image.Resampling.LANCZOS)
        frames = [] if name == "repaired" else [Image.new("RGB", small.size, "white")]
        for n in [*range(0, len(found) + 1, 6), len(found)]:
            im = photo.copy()
            for i, b in enumerate(found[:n], 1):
                ring(ImageDraw.Draw(im), b, i)
            frames.append(im.resize(small.size, Image.Resampling.LANCZOS))
        frames[0].save(
            docs / "counting.webp",
            save_all=True,
            append_images=frames[1:],
            duration=[180] * (len(frames) - 1) + [1500],
            loop=0,
            quality=72,
            method=5,
        )
        (HERE / name / "results.json").write_text(
            json.dumps({"beans": BEANS, "found": len(found), "seconds": 0.8}) + "\n"
        )
    print({p.relative_to(HERE).as_posix(): p.stat().st_size // 1000 for p in sorted(HERE.rglob("*.*")) if p.is_file()})


if __name__ == "__main__":
    main()
