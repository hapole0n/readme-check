"""Compares the estimated width of tables with the width that Chromium gives them on a phone.

python tools/tables.py OUT.json FILE_OR_FOLDER ...       (needs playwright and its Chromium)
"""

from __future__ import annotations

import json
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from readme_check import page
from readme_check.document import Document
from readme_check.rules.pages import least_width

WIDTHS = """() => [...document.querySelectorAll(".markdown-body table")].map(t =>
  [+(t.dataset.line || 0), t.scrollWidth, t.clientWidth, t.querySelectorAll("img").length])"""
files = [f for a in map(Path, sys.argv[2:]) for f in (sorted(a.rglob("*.md")) if a.is_dir() else [a])]
rows = []
with sync_playwright() as p, tempfile.TemporaryDirectory() as temp:
    browser = p.chromium.launch()
    tab = browser.new_page(viewport={"width": 390, "height": 800})
    square = BytesIO()
    Image.new("RGB", (100, 100)).save(square, "PNG")  # stands for all pictures from other servers
    tab.route("http*://**", lambda r: r.fulfill(body=square.getvalue(), content_type="image/png"))
    for file in files:
        doc = Document(file.read_text(encoding="utf-8", errors="replace"), file.name)
        if not doc.tables:
            continue
        html = Path(temp) / "page.html"
        html.write_text(page.whole(doc, "light", 390), encoding="utf-8")
        tab.goto(html.as_uri())
        for line, need, has, images in tab.evaluate(WIDTHS):
            table = next((t for t in doc.tables if t.line == line), None)
            if table:
                rows.append([file.name, line, need, has, round(least_width(table)), images])
    browser.close()
wide = [r[2] > r[3] + 1 for r in rows]
says = [r[4] > 1.05 * 358 for r in rows]
result = {
    "tables": len(rows),
    "wide": sum(wide),
    "found": sum(a and b for a, b in zip(wide, says, strict=True)),
    "false_alarms": sum(b and not a for a, b in zip(wide, says, strict=True)),
}
Path(sys.argv[1]).write_text(json.dumps({**result, "rows": rows}, indent=0), encoding="utf-8")
print(json.dumps(result))
