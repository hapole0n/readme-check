"""What GitHub does with Markdown: the parser, the names of headings, the HTML that it lets through."""

from __future__ import annotations

import re
import unicodedata

from markdown_it import MarkdownIt
from mdit_py_plugins.gfm import gfm_plugin

# Elements that survive, from the public allowlist of html-pipeline, plus what the Markdown extensions produce.
ALLOWED = frozenset(
    "h1 h2 h3 h4 h5 h6 br b i strong em a pre code img tt div ins del sup sub p picture ol ul table thead tbody tfoot "
    "blockquote dl dt dd kbd q samp var hr ruby rt rp li tr td th s strike summary details caption figure figcaption "
    "abbr bdo cite dfn mark small source span time wbr".split()
)
# These disappear together with everything between the tags.
SWALLOWED = frozenset({"script", "style", "iframe", "title", "textarea", "xmp", "noembed", "noframes", "plaintext"})
DROPPED_ATTRIBUTES = frozenset({"style", "class"})
VOID = frozenset({"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"})

_WORD = frozenset("Lu Ll Lt Lm Lo Mn Mc Me Nd Nl Pc".split())

_TAG = re.compile(r"<(/?)([a-zA-Z][\w:-]*)((?:\s+[^<>]*)?)(/?)>", re.S)
_ATTRIBUTE = re.compile(r"\s+([a-zA-Z_:][\w:.-]*)(?:\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))?", re.S)


def parser() -> MarkdownIt:
    """Give a Markdown parser with the extensions of GitHub."""
    return MarkdownIt("commonmark").use(gfm_plugin, front_matter=True)


def slug(text: str) -> str:
    """Name of the anchor that GitHub gives a heading: `Set-up & run` becomes `set-up--run`.

    Letters, their accents, digits, `_` and `-` stay. That leaves out the 2 of `m²`, which `\\w` of Python would keep,
    and keeps the invisible sign U+FE0F of an emoji, which `\\w` would drop.
    """
    kept = (c for c in text.strip().lower() if c in "- " or unicodedata.category(c) in _WORD)
    return "".join(kept).replace(" ", "-")


class Slugs:
    """The second heading with the same text gets `-1`, the third `-2`."""

    def __init__(self) -> None:
        self.seen: dict[str, int] = {}

    def add(self, text: str) -> str:
        """Name for the next heading."""
        name = base = slug(text)
        while name in self.seen:
            self.seen[base] += 1
            name = f"{base}-{self.seen[base]}"
        self.seen[name] = 0
        return name


def clean(html: str, line: int | None = None) -> str:
    """Raw HTML as GitHub lets it through. With `line`, links and pictures get `data-line`, for the marks."""
    for name in SWALLOWED:
        html = re.sub(rf"<{name}\b[^>]*>.*?</{name}\s*>", "", html, flags=re.S | re.I)
    html = re.sub(r"<!--.*?-->", lambda m: "\n" * m[0].count("\n"), html, flags=re.S)

    def tag(m: re.Match) -> str:
        name = m[2].lower()
        if name not in ALLOWED:
            return ""
        if m[1]:
            return f"</{name}>"
        kept = [
            m2[0]
            for m2 in _ATTRIBUTE.finditer(m[3])
            if m2[1].lower() not in DROPPED_ATTRIBUTES and not m2[1].lower().startswith("on")
        ]
        if line is not None and name in {"a", "img", "table", "h1", "h2", "h3", "h4", "h5", "h6"}:
            kept.append(f' data-line="{line + html.count(chr(10), 0, m.start())}"')
        return f"<{name}{''.join(kept)}>"

    return _TAG.sub(tag, html)
