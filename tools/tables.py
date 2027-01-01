"""Compares the estimated width of tables with the width that Chromium gives them on a phone.

python tools/tables.py OUT.json FILE_OR_FOLDER ...       (needs playwright and its Chromium)
Widths that OUT.json contains already are not measured again, only compared with the present estimate.
"""

from __future__ import annotations

import json
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image

from readme_check import page
from readme_check.document import Document
from readme_check.rules.pages import least_width

PHONE = 358
WIDTHS = """() => [...document.querySelectorAll(".markdown-body table")].map(t =>
  [+(t.dataset.line || 0), t.scrollWidth, t.clientWidth])"""


def measure(docs: dict[str, Document]) -> list[list]:
    """Name, line, needed and available width of every table."""
    from playwright.sync_api import sync_playwright

    rows, square = [], BytesIO()
    Image.new("RGB", (100, 100)).save(square, "PNG")  # stands for all pictures from other servers
    with sync_playwright() as p, tempfile.TemporaryDirectory() as temp:
        browser = p.chromium.launch()
        tab = browser.new_page(viewport={"width": 390, "height": 800})
        tab.route("http*://**", lambda r: r.fulfill(body=square.getvalue(), content_type="image/png"))
        for name, doc in docs.items():
            html = Path(temp) / "page.html"
            html.write_text(page.whole(doc, "light", 390), encoding="utf-8")
            tab.goto(html.as_uri())
            rows += [[name, *row] for row in tab.evaluate(WIDTHS)]
        browser.close()
    return rows


def main(out: Path, places: list[Path]) -> None:
    files = [f for a in places for f in (sorted(a.rglob("*.md")) if a.is_dir() else [a])]
    docs = {f.name: Document(f.read_text(encoding="utf-8", errors="replace"), f.name) for f in files}
    docs = {name: d for name, d in docs.items() if d.tables}
    widths = [r[:4] for r in json.loads(out.read_text())["rows"]] if out.exists() else measure(docs)
    rows = []
    for name, line, need, has in widths:
        table = next((t for t in docs[name].tables if t.line == line), None)
        if table:
            rows.append([name, line, need, has, round(least_width(table))])
    wide, says = [r[2] > r[3] + 1 for r in rows], [r[4] > PHONE for r in rows]
    result = {
        "readme_files": len(docs),
        "tables": len(rows),
        "wide": sum(wide),
        "found": sum(a and b for a, b in zip(wide, says, strict=True)),
        "false_alarms": sum(b and not a for a, b in zip(wide, says, strict=True)),
    }
    out.write_text(json.dumps({**result, "rows": rows}, indent=0), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main(Path(sys.argv[1]), [Path(x) for x in sys.argv[2:]])
