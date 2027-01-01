"""Small repositories that are built for every test."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from readme_check.check import check
from readme_check.config import Config
from readme_check.findings import Repo


def picture(width: int = 400, height: int = 200, kind: str = "PNG", colour: str = "teal", **options: object) -> bytes:
    """A picture with a square in it."""
    im = Image.new("RGB", (width, height), colour)
    ImageDraw.Draw(im).rectangle((width // 4, height // 4, width // 2, height // 2), fill="gold")
    out = BytesIO()
    im.save(out, kind, **options)
    return out.getvalue()


def film(durations: list[int], kind: str = "GIF", empty: bool = False, loop: int | None = 0) -> bytes:
    """An animation: a square moves. With `empty` the first frame has only one colour."""
    frames = []
    for i in range(len(durations)):
        im = Image.new("RGB", (200, 100), "teal")
        if i or not empty:
            ImageDraw.Draw(im).rectangle((10 * i, 20, 10 * i + 50, 70), fill="gold")
        frames.append(im)
    out = BytesIO()
    more = {} if loop is None else {"loop": loop}
    frames[0].save(out, kind, save_all=True, append_images=frames[1:], duration=durations, **more)
    return out.getvalue()


def page_of_text(size: int, width: int = 1000, rows: int = 4) -> bytes:
    """A picture with some lines of text in a font of this size."""
    im = Image.new("RGB", (width, rows * 2 * size + 40), "white")
    for i in range(rows):
        ImageDraw.Draw(im).text(
            (20, 20 + 2 * i * size),
            "The quick brown fox jumps over the lazy dog, twice",
            font=ImageFont.load_default(size),
            fill="black",
        )
    out = BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def make(tmp_path: Path) -> Callable[..., Repo]:
    """Build a repository from a dictionary. Names in `untracked` are written, but git does not know them."""

    def build(
        files: dict[str, str | bytes], untracked: tuple[str, ...] = (), git: bool = True, **settings: object
    ) -> Repo:
        root = tmp_path / "repo"
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode())
        if git:
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            known = [f for f in files if f not in untracked]
            subprocess.run(["git", "-C", str(root), "add", "-f", "--", *known], check=True)
        return Repo(root, Config.make(settings, "test") if settings else Config.load(root))

    return build


def found(repo: Repo, rule: str = "") -> list[tuple[str, str, int, str]]:
    """Findings as tuples: rule, file, line, message."""
    return [(f.rule, f.file, f.line, f.message) for f in check(repo) if rule in {"", f.rule}]
