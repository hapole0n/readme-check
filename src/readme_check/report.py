"""Findings as text, JSON, annotations of GitHub Actions and as an HTML report."""

from __future__ import annotations

import hashlib
import html as h
import json
import re
from base64 import b64encode
from collections import Counter
from pathlib import Path

from . import page
from .findings import LEVELS, Finding, Repo

# Signs that move the cursor, change the title of a terminal or turn the text round. Lines and tabs stay.
_INVISIBLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def summary(found: list[Finding]) -> str:
    """`2 errors, 1 warning, 3 hints`."""
    n = Counter(f.level for f in found)
    return ", ".join(f"{n[x]} {x}{'' if n[x] == 1 else 's'}" for x in LEVELS)


def text(repo: Repo, found: list[Finding], most: int = 5) -> str:
    """For a terminal. Of every rule at most `most` findings are written for one file, the others are counted."""
    if not found:
        return f"{', '.join(d.name for d in repo.documents)}: nothing found"
    wide, rows = max(len(f.rule) for f in found), []
    for name in dict.fromkeys(f.file for f in found):
        mine, seen = [f for f in found if f.file == name], Counter()
        rows.append(name)
        for f in mine:
            seen[f.rule] += 1
            if seen[f.rule] <= most:
                rows.append(f"{f.line or '-':>5}  {f.level:<7}  {f.rule:<{wide}}  {f.message}")
        rows += [f"{'':>14}  {r:<{wide}}  and {n - most} more, --all shows them" for r, n in seen.items() if n > most]
        rows.append("")
    return _INVISIBLE.sub("\ufffd", "\n".join([*rows, summary(found)]))


def as_json(repo: Repo, found: list[Finding]) -> str:
    """For other programs."""
    count = Counter(f.level for f in found)
    data = {
        "files": [d.name for d in repo.documents],
        "count": {x: count[x] for x in LEVELS},
        "findings": [f.as_dict() for f in found],
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


def annotations(repo: Repo, found: list[Finding]) -> str:
    """Lines that GitHub Actions shows next to the code of a pull request."""

    def escape(s: str, more: str = "") -> str:
        for c in "%\r\n" + more:
            s = s.replace(c, f"%{ord(c):02X}")
        return s

    names = {"error": "error", "warning": "warning", "hint": "notice"}
    rows = [
        f"::{names[f.level]} file={escape(f.file, ':,')},line={max(1, f.line)},title={f.rule}::{escape(f.message)}"
        for f in found
    ]
    return _INVISIBLE.sub("\ufffd", "\n".join([*rows, summary(found)]))


def job_summary(repo: Repo, found: list[Finding]) -> str:
    """Markdown for the page of a run in GitHub Actions, which shows only a few annotations of every step."""
    rows = [f"### README check: {summary(found)}", ""]
    if found:
        rows += ["| Place | Finding |", "|---|---|"]
    for f in found:
        message = h.escape(f.message, quote=False).replace("|", "\\|")
        rows.append(f"| {f.file}:{f.line} | **{f.level}** {f.rule}: {message} |")
    return "\n".join(rows) + "\n"


_LOOK = """
body { display: grid; grid-template-columns: 350px 1fr; font: 15px/1.4 system-ui, sans-serif; color: #1f2328; background: #f6f8fa; }
nav { position: sticky; top: 0; height: 100vh; overflow: auto; box-sizing: border-box; padding: 20px 16px; background: #fff; border-right: 1px solid #d1d9e0; }
nav h1 { font-size: 19px; margin: 0 0 4px; } nav h2 { font-size: 16px; margin: 18px 0 6px; }
nav button { display: block; width: 100%; text-align: left; font: inherit; background: none; border: 0; border-left: 4px solid; padding: 6px 10px; margin: 4px 0; cursor: pointer; }
nav button:hover, nav button:focus { background: #f0f3f6; } nav small { color: #59636e; font-size: inherit; }
nav .error { border-color: #cf222e; } nav .warning { border-color: #bf8700; } nav .hint { border-color: #0969da; }
main { padding: 24px; min-width: 0; } main section { background: #fff; border: 1px solid #d1d9e0; border-radius: 6px; margin: 0 auto 24px; padding: 32px; max-width: 838px; }
[data-level] { outline: 3px solid #cf222e; outline-offset: 3px; } [data-level=warning] { outline-color: #bf8700; }
[data-level=hint] { outline: 2px dashed #0969da; } .rc-here { box-shadow: 0 0 0 9px #ffd33d; }
@media (max-width: 780px) { body { display: block; } nav { position: static; height: auto; } }
"""  # noqa: E501
_SCRIPT = """
for (const b of document.querySelectorAll("nav button")) b.onclick = () => {
  document.querySelectorAll(".rc-here").forEach(x => x.classList.remove("rc-here"));
  const at = document.querySelector(`#${b.dataset.page} [data-finding~="${b.dataset.n}"]`);
  if (at) { at.classList.add("rc-here"); at.scrollIntoView({ block: "center", behavior: "smooth" }); }
};
"""


def as_html(repo: Repo, found: list[Finding], out: Path) -> str:
    """One page: the list on the left, every README on the right with marks at the places."""
    up, nav, main = page.way_up(out, repo.root), [], []
    for i, doc in enumerate(repo.documents):
        mine = [f for f in found if f.file == doc.name]
        nav.append(f"<h2>{h.escape(doc.name)}</h2>")
        nav += [
            f'<button class="{f.level}" data-page="p{i}" data-n="{n}">{h.escape(f.message)}<br>'
            f"<small>line {f.line}, {f.rule}</small></button>"
            for n, f in enumerate(mine)
        ]
        text_ = page.mark(page.body(doc, up, repo.names), mine)
        main.append(f'<section id="p{i}"><article class="markdown-body">{text_}</article></section>')
    others = [f for f in found if f.file not in {d.name for d in repo.documents}]
    if others:
        nav.append("<h2>Other files</h2>")
        nav += [
            f'<button class="{f.level}">{h.escape(f.file)}: {h.escape(f.message)}<br><small>{f.rule}</small></button>'
            for f in others
        ]
    script = f"'sha256-{b64encode(hashlib.sha256(_SCRIPT.encode()).digest()).decode()}'"
    return (
        f'<!doctype html><html lang="en"><meta charset="utf-8">{page.POLICY.format(script)}'
        '<meta name="viewport" content="width=device-width">'
        f"<title>README check</title><style>{page.styles('light')}{page.BOX}{_LOOK}</style>"
        f"<nav><h1>README check</h1><small>{summary(found)}</small>{''.join(nav)}</nav>"
        f"<main>{''.join(main)}</main><script>{_SCRIPT}</script></html>"
    )
