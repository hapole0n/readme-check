"""The README as a page: HTML with the styles of GitHub, and marks at the places of the findings."""

from __future__ import annotations

import html as h
import re
from collections.abc import Collection
from functools import cache, partial
from importlib.resources import files
from pathlib import Path
from urllib.parse import quote, unquote

from markdown_it.renderer import RendererHTML

from . import github
from .document import Document
from .findings import LEVELS, Finding
from .rules.links import outside, target
from .rules.pictures import PICTURE_RULES

BOX = """
body { margin: 0; background: var(--rc-page); }
.rc-page { box-sizing: border-box; margin: 0 auto; padding: 24px 0; }
.rc-diagram { border: 1px dashed #888; border-radius: 6px; padding: 24px; text-align: center; opacity: .75; }
.markdown-body .markdown-alert-title { text-transform: capitalize; }
"""
# A page made from a README of somebody else runs no script, opens no frame and sends no form, whatever is in it.
POLICY = (
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src * data: file:; '
    "media-src * file:; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; script-src {}\">"
)
COLOURS = {"light": "#ffffff", "dark": "#0d1117"}
# A browser would open these files as a page and run the scripts in them, GitHub shows their source.
_ACTIVE = re.compile(r"\.(?:x?html?|xht|shtml|mht(?:ml)?|svgz?|xml|xslt?)$", re.I)


@cache
def styles(theme: str) -> str:
    """Give the stylesheet for the light or the dark theme."""
    return (files("readme_check") / "css" / f"github-markdown-{theme}.css").read_text(encoding="utf-8")


def column(width: int, wide: int = 838) -> int:
    """Width of the text: a repository page, the page of one file, a phone."""
    return wide if width >= 1200 else width - 64 if width >= 768 else width - 32


def _html(self: RendererHTML, tokens: list, i: int, options: object, env: object) -> str:
    return github.clean(tokens[i].content, tokens[i].meta.get("line"), env["place"])


def _fence(self: RendererHTML, tokens: list, i: int, options: object, env: object) -> str:
    t = tokens[i]
    kind = (t.info.split() or [""])[0]
    if kind in {"mermaid", "geojson", "topojson", "stl"}:
        return f'<div class="rc-diagram">{kind}: GitHub draws this block, the preview does not</div>\n'
    return f'<div class="highlight"><pre><code>{h.escape(t.content)}</code></pre></div>\n'


def body(doc: Document, up: str = "", names: Collection[str] | None = None) -> str:
    """Content of the page. `up` leads from the page to the root of the repository.

    `names` are the published files. Any other picture stays broken, as on GitHub, although it may lie on this computer.
    """
    md = github.parser()
    for name, function in (("html_block", _html), ("html_inline", _html), ("fence", _fence)):
        md.add_render_rule(name, function)
    tokens, slugs, line = md.parse(doc.source), github.Slugs(), 1
    place = partial(_place, doc, up, names)
    for i, t in enumerate(tokens):
        if t.map:
            line = t.map[0] + 1
            t.attrSet("data-line", str(line))
        if t.type == "heading_open":
            words = "".join(c.content for c in tokens[i + 1].children or [] if c.type in {"text", "code_inline"})
            t.attrSet("id", slugs.add(words))
        t.meta["line"] = line
        inner = line
        for c in t.children or []:
            c.meta["line"] = inner
            if c.type in {"image", "link_open"}:
                name = "src" if c.type == "image" else "href"
                c.attrSet(name, place(name, str(c.attrs[name])))
                c.attrSet("data-line", str(inner))
            inner += c.type in {"softbreak", "hardbreak"} or c.content.count("\n") * (c.type == "html_inline")
    return md.renderer.render(tokens, md.options, {"place": place})


def _place(doc: Document, up: str, names: Collection[str] | None, attribute: str, value: str) -> str:
    """Address in the preview: a published file of the repository, or another server. Nothing else of this computer.

    The preview is a file, there `//host/a.png` would be a file too. On GitHub it is `https://host/a.png`.
    """
    if attribute == "srcset":
        places = [(_place(doc, up, names, "src", a), size) for a, size in github.sources(value)]
        return ", ".join(f"{a} {size}".strip() for a, size in places if a)
    nowhere = "#" if attribute == "href" else "about:invalid#"  # a click does nothing, a picture stays broken
    address = github.trimmed(value)
    if not address or address.startswith("#"):
        return address
    if address.startswith("//"):
        return f"https:{address}"
    if outside(address):
        drawn = attribute == "src" and address.startswith("data:")
        return address if drawn or github.harmless(address) else nowhere + quote(address)
    name = target(doc, address)
    there = not _ACTIVE.search(name) if attribute == "href" else names is None or name in names
    return (up if there else nowhere) + quote(name) + "".join(address.partition("#")[1:])


_ELEMENT = re.compile(r'<(\w+)\b[^>]*\bdata-line="(\d+)"[^>]*>')
# Findings that belong to one kind of element, all others mark the innermost block of their line.
_KINDS = dict.fromkeys(("dead-link", "dead-anchor", "anchor-case", "dead-url"), "a") | {"wide-table": "table"}
_KINDS |= dict.fromkeys([*PICTURE_RULES, "broken-picture"], "img")


def mark(page: str, found: list[Finding]) -> str:
    """Give the element of every finding `data-finding` with its number, `data-level` and the message as a title."""
    elements = list(_ELEMENT.finditer(page))
    marks: dict[int, list[tuple[int, Finding]]] = {}
    for n, f in enumerate(found):
        same = [m for m in elements if int(m[2]) == f.line and m[1] == _KINDS.get(f.rule)]
        names = [w.rsplit("/", 1)[-1].strip(",:?") + '"' for w in f.message.split()]  # the message contains the address
        best = next((m for name in names for m in same if name in unquote(m[0])), same[0] if same else None)
        if best is None:
            before = [m for m in elements if int(m[2]) <= f.line and m[1] not in {"a", "img"}]
            best = max(before, key=lambda m: (int(m[2]), m.start()), default=None)
        if best is not None:
            marks.setdefault(best.start(), []).append((n, f))
    for m in reversed(elements):
        if m.start() in marks:
            mine = marks[m.start()]
            title, numbers = h.escape("; ".join(f.message for _, f in mine)), " ".join(str(n) for n, _ in mine)
            level = min((f.level for _, f in mine), key=LEVELS.index)
            new = f'{m[0].rstrip(" />")} data-level="{level}" data-finding="{numbers}" title="{title}">'
            page = page[: m.start()] + new + page[m.end() :]
    return page


def whole(
    doc: Document, theme: str, width: int, up: str = "", wide: int = 838, names: Collection[str] | None = None
) -> str:
    """Give a complete HTML page for one README, one theme and one width of the window."""
    policy = POLICY.format("'none'")
    return (
        f'<!doctype html><html lang="en"><meta charset="utf-8">{policy}<title>{h.escape(doc.name)}</title>'
        f"<style>{styles(theme)}{BOX.replace('var(--rc-page)', COLOURS[theme])}</style>"
        f'<div class="rc-page" style="width:{column(width, wide)}px;max-width:100%">'
        f'<article class="markdown-body">{body(doc, up, names)}</article></div></html>'
    )


def way_up(page: Path, root: Path) -> str:
    """Relative way from the folder of a page to the root of the repository, with a slash at the end."""
    try:
        parts = page.resolve().parent.relative_to(root.resolve()).parts
        return "../" * len(parts)
    except ValueError:
        return root.resolve().as_uri() + "/"
