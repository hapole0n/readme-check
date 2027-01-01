"""Draws text in known sizes and compares them with the sizes that readme-check finds.

python tools/letters.py OUT.json
"""

from __future__ import annotations

import json
import statistics
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from readme_check.media import font_sizes

FONTS = Path(__file__).parent / "style" / "fonts"
NAMES = ("LiberationSans-Regular", "LiberationSans-Bold", "LiberationMono-Regular", None)  # None: the font in Pillow
SIZES = (10, 12, 14, 18, 24, 32, 44)
TEXT = "The quick brown fox jumps over the lazy dog, twice"

rows = []
with tempfile.TemporaryDirectory() as folder:
    for name in NAMES:
        for size in SIZES:
            font = ImageFont.truetype(FONTS / f"{name}.ttf", size) if name else ImageFont.load_default(size)
            for paper, ink in (("white", "black"), ("navy", "white")):
                im = Image.new("RGB", (1500, 8 * size + 40), paper)
                for i in range(4):
                    ImageDraw.Draw(im).text((20, 20 + 2 * i * size), TEXT, font=font, fill=ink)
                im.save(Path(folder) / "a.png")
                found = font_sizes(Path(folder) / "a.png", 1500)
                middle = statistics.median(found) if found else 0.0
                rows.append({"font": name or "Pillow", "size": size, "paper": paper, "found": round(middle, 1)})
errors = [abs(r["found"] / r["size"] - 1) * 100 for r in rows if r["found"]]
result = {
    "drawings": len(rows),
    "found": len(errors),
    "middle_error_percent": round(statistics.median(errors), 1),
    "largest_error_percent": round(max(errors), 1),
}
Path(sys.argv[1]).write_text(json.dumps({**result, "rows": rows}, indent=0), encoding="utf-8")
print(result, "not found:", [(r["font"], r["size"], r["paper"]) for r in rows if not r["found"]])
