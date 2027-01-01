"""What GitHub does with Markdown: the parser, the names of headings, the HTML that it lets through."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator
from html import escape
from html.parser import HTMLParser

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
# Raw HTML that can carry a mark in the preview.
PLACES = frozenset({"a", "img", "table", "p", "div", "td", "li", "summary", "h1", "h2", "h3", "h4", "h5", "h6"})

_WORD = frozenset("Lu Ll Lt Lm Lo Mn Mc Me Nd Nl Pc".split())

_ATTRIBUTE = re.compile(r"[a-z_:][\w:.-]*")
ADDRESSES = frozenset({"href", "src", "srcset", "cite", "longdesc"})
# Scripts, attributes that make a browser load something, and the marks of this program. GitHub leaves them out too.
_NEVER = re.compile(r"on|data-|(?:background|lowsrc|dynsrc|ping|attributionsrc)$")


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


class _Cleaner(HTMLParser):
    """Writes raw HTML again, only with what GitHub lets through. Nothing is copied as it stands."""

    def __init__(self, line: int | None, place: Callable[[str, str], str] | None) -> None:
        super().__init__(convert_charrefs=False)
        self.start, self.place, self.out, self.hidden = line, place, [], ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.hidden or tag in SWALLOWED:
            self.hidden = self.hidden or tag
        elif tag in ALLOWED:
            kept = [(k, v or "") for k, v in attrs if _stays(tag, k, v or "")]
            if self.place:
                kept = [(k, self.place(k, v) if k in {"href", "src", "srcset"} else v) for k, v in kept]
            if self.start is not None and tag in PLACES:
                kept.append(("data-line", str(self.start + self.getpos()[0] - 1)))
            inside = "".join(f' {k}="{escape(v)}"' for k, v in kept)
            self.out.append(f"<{tag}{inside}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.hidden = "" if self.hidden == tag else self.hidden

    def handle_endtag(self, tag: str) -> None:
        if self.hidden:
            self.hidden = "" if tag == self.hidden else self.hidden
        elif tag in ALLOWED:
            self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.out.append(escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if not self.hidden:
            self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.handle_entityref(f"#{name}")

    def handle_comment(self, data: str) -> None:
        self.out.append("\n" * data.count("\n"))


def _stays(tag: str, name: str, value: str) -> bool:
    """Say if an attribute is written again. `name` of a picture could hide a function: `document.querySelector`."""
    if not _ATTRIBUTE.fullmatch(name) or _NEVER.match(name) or name in DROPPED_ATTRIBUTES:
        return False
    addresses = re.split(r"[\x00-\x20,]+", value) if name == "srcset" else [value]
    return (tag, name) != ("img", "name") and (name not in ADDRESSES or all(harmless(a) for a in addresses))


def trimmed(address: str) -> str:
    """Address as a browser reads it: nothing invisible at its ends, no tabs and line breaks in it."""
    return re.sub(r"[\t\n\r]", "", re.sub(r"^[\x00-\x20]+|[\x00-\x20]+$", "", address))


def harmless(address: str) -> bool:
    """Say if an address has no scheme or http, https, mailto. Browsers skip control characters."""
    scheme = re.match(r"([^/?#]*?):", re.sub(r"[\x00-\x20]", "", address))
    return not scheme or scheme[1].lower() in {"http", "https", "mailto"}


def sources(srcset: str) -> Iterator[tuple[str, str]]:
    """Addresses of `srcset` with their sizes. An address may contain commas, it ends before a space."""
    address, size = "", []
    for word in re.split(r"[ \t\n\f\r]+", srcset):
        if address:
            more, comma, word = word.partition(",")
            size.append(more)
            if not comma:
                continue
            yield address, " ".join(size).strip()
        address, size = word.strip(","), []
        if address and word.endswith(","):
            yield address, ""
            address = ""
    if address:
        yield address, " ".join(size).strip()


def clean(html: str, line: int | None = None, place: Callable[[str, str], str] | None = None) -> str:
    """Raw HTML as GitHub lets it through. With `line`, links and pictures get `data-line`, for the marks.

    `place` gets the name and the value of every `href`, `src` and `srcset` and gives the address for the preview.
    """
    cleaner = _Cleaner(line, place)
    cleaner.feed(html)
    cleaner.close()
    return "".join(cleaner.out)
