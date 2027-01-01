"""Photographs the example pages for the films and pictures of the README, with the place of every finding.

python tools/shoot.py OUT_FOLDER       (needs playwright and its Chromium)
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from readme_check import page, report
from readme_check.check import check
from readme_check.config import Config
from readme_check.findings import Repo

HERE, OUT = Path(__file__).resolve().parent.parent, Path(sys.argv[1])
# For every finding: its frame, and the point that the magnifying glass looks at: the number with which the message
# begins, if the element contains it. Of a link in two lines the longer part is taken.
PLACES = """messages => [...document.querySelectorAll("[data-finding]")].flatMap(e => {
  const parts = [...e.getClientRects()].sort((a, b) => b.width - a.width);
  const r = e.tagName === "A" ? parts[0] : e.getBoundingClientRect();
  return e.dataset.finding.split(" ").map(n => {
    let x = r.x + r.width / 2, y = r.y + r.height / 2;
    const word = messages[+n].split(" ")[0];
    const walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) if (/\\d/.test(word) && t.data.includes(word)) {
      const range = document.createRange();
      range.setStart(t, t.data.indexOf(word)); range.setEnd(t, t.data.indexOf(word) + word.length);
      const q = range.getBoundingClientRect(); x = q.x + q.width / 2; y = q.y + q.height / 2; break;
    }
    return { n: +n, frame: [r.x, r.y, r.width, r.height], spot: [x, y] };
  });
})"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    facts = {}
    with sync_playwright() as p, tempfile.TemporaryDirectory() as temp:
        browser = p.chromium.launch()
        for name in ("broken", "repaired"):
            root = HERE / "examples" / name
            repo = Repo(root, Config.load(root))
            found, doc = check(repo), repo.documents[0]
            mine = [f for f in found if f.file == doc.name]
            for width, theme, scale in ((390, "light", 3), (390, "dark", 2), (1280, "light", 2), (1280, "dark", 2)):
                file = Path(temp) / "page.html"
                file.write_text(page.mark(page.whole(doc, theme, width, root.as_uri() + "/"), mine), encoding="utf-8")
                tab = browser.new_page(
                    viewport={"width": width, "height": 800}, color_scheme=theme, device_scale_factor=scale
                )
                tab.goto(file.as_uri())
                shot = f"{name}-{width}-{theme}"
                tab.screenshot(path=OUT / f"{shot}.png", full_page=True)
                facts[shot] = {"scale": scale, "places": tab.evaluate(PLACES, [f.message for f in mine])}
                tab.close()
            facts[name] = [f.as_dict() for f in mine]
            if name == "broken":
                file = root / "report.html"
                file.write_text(report.as_html(repo, found, file), encoding="utf-8")
                tab = browser.new_page(viewport={"width": 820, "height": 560}, device_scale_factor=2)
                tab.goto(file.as_uri())
                tab.click("nav button:nth-of-type(4)")
                tab.wait_for_timeout(900)
                tab.screenshot(path=OUT / "report.png")
                tab.close()
                file.unlink()
        browser.close()
    (OUT / "facts.json").write_text(json.dumps(facts, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
