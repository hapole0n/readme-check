"""Pictures of the page and measurements in a real browser. The only module that needs Playwright."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from . import page
from .findings import Finding, Repo

HELP = "pictures need a browser: pip install 'readme-check[pictures]' && playwright install chromium"
TALLEST = 12_000  # Chromium cuts pictures that are higher than 16384 pixels
PATIENCE = 10  # seconds for the pictures on other servers

_MEASURE = """() => ({
  tables: [...document.querySelectorAll(".markdown-body table")].map(t => [
    +(t.dataset.line || 0), t.scrollWidth, t.clientWidth]),
  broken: [...document.images].filter(i => !i.naturalWidth && !/^https?:/.test(i.getAttribute("src") || ""))
    .map(i => [+(i.dataset.line || 0), (i.getAttribute("src") || "").split(/[/#]/).pop()]),
  height: document.documentElement.scrollHeight,
})"""


class NoBrowserError(Exception):
    """Playwright or its browser is not installed."""


def pictures(repo: Repo, folder: Path, widths: list[int], themes: list[str]) -> tuple[list[Path], list[Finding]]:
    """Photograph every README. Gives the files and what only a browser can measure on the narrowest page."""
    try:
        from playwright.sync_api import Error, TimeoutError, sync_playwright
    except ImportError:
        raise NoBrowserError(HELP) from None
    folder.mkdir(parents=True, exist_ok=True)
    files, found, silent = [], [], set()
    with sync_playwright() as p, tempfile.TemporaryDirectory() as temp:
        try:
            browser = p.chromium.launch()
        except Error as e:
            raise NoBrowserError(f"{HELP} ({str(e).strip().splitlines()[0]})") from None
        for doc in repo.documents:
            for theme in themes:
                for width in widths:
                    source = Path(temp) / "page.html"
                    up = repo.root.as_uri() + "/"
                    html = page.whole(doc, theme, width, up, repo.config.column, repo.names)
                    source.write_text(html, encoding="utf-8")
                    tab = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)
                    try:
                        tab.goto(source.as_uri(), wait_until="load", timeout=1000 * PATIENCE)
                    except TimeoutError:  # the page is there, a server with a picture does not answer
                        silent.add(doc.name)
                    facts = tab.evaluate(_MEASURE)
                    if theme == themes[0] and width == min(widths):
                        found += _judge(doc.name, facts, width)
                    parts = range(0, max(1, facts["height"]), TALLEST)
                    for n, top in enumerate(parts, 1):
                        name = f"{doc.name.removesuffix('.md').replace('/', '_')}-{width}-{theme}"
                        out = folder / (f"{name}-{n}.png" if len(parts) > 1 else f"{name}.png")
                        clip = {"x": 0, "y": top, "width": width, "height": min(TALLEST, facts["height"] - top)}
                        tab.screenshot(path=out, full_page=True, clip=clip)
                        files.append(out)
                    tab.close()
        browser.close()
    for name in sorted(silent):
        print(f"{name}: a picture from another server did not come in {PATIENCE} seconds", file=sys.stderr)
    return files, found


def _judge(name: str, facts: dict, width: int) -> list[Finding]:
    out = []
    for line, need, has in facts["tables"]:
        if need > has + 1:
            text = f"the table is {need} px wide, a page of {width} px has {has} for it"
            out.append(Finding(name, line, "wide-table", "hint", text))
    for line, src in facts["broken"]:
        out.append(Finding(name, line, "broken-picture", "error", f"the browser cannot show {src}"))
    return out
