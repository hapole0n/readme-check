"""Reads one README into headings, links, pictures, tables and visible text, each with its line.

Markdown and raw HTML end in the same three calls (`start`, `end`, `text`), so a picture is found no matter how it was
written, and `<a href>` around `![badge]()` is no special case.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from markdown_it.token import Token

from . import github


@dataclass
class Heading:
    """A heading with the name of its anchor."""

    level: int
    text: str
    slug: str
    line: int


@dataclass
class Link:
    """A link, `#anchor` included."""

    href: str
    line: int


@dataclass
class Image:
    """A picture. `sources` are the files of `<picture>`, `silent` says that it was left without a description.

    `alt=""` in HTML says that a picture is only decoration. That is fine, except when it is all that a link contains.
    """

    src: str
    line: int
    alt: str = ""
    silent: bool = False
    width: str | None = None
    sources: list[tuple[str, int, str]] = field(default_factory=list)  # address, line, type


@dataclass
class Table:
    """A table: the text of every cell, and the same as pieces that are bold, code or plain."""

    line: int
    rows: list[list[str]] = field(default_factory=list)
    pieces: list[tuple[int, int, str, bool, bool]] = field(default_factory=list)  # row, column, text, bold, code


@dataclass
class Text:
    """A piece of text that a reader sees."""

    text: str
    line: int
    bold: bool
    section: int
    code: bool = False


@dataclass
class Dropped:
    """HTML that GitHub removes."""

    what: str
    line: int


class Document:
    """One Markdown file, read."""

    def __init__(self, source: str, name: str = "README.md", path: Path | None = None) -> None:
        self.source, self.name, self.path = source, name, path
        self.lines = source.splitlines()
        self.headings: list[Heading] = []
        self.links: list[Link] = []
        self.images: list[Image] = []
        self.tables: list[Table] = []
        self.texts: list[Text] = []
        self.dropped: list[Dropped] = []
        self.html_markdown: list[tuple[int, str]] = []  # line, the block of HTML around it
        self.anchors: set[str] = set()
        self.code_blocks: list[tuple[int, str]] = []
        self.tokens = github.parser().parse(source)
        _Reader(self).read(self.tokens)

    @classmethod
    def open(cls, path: Path, root: Path) -> Document:
        """Read a file, its name is given from the root of the repository."""
        return cls(path.read_text(encoding="utf-8-sig", errors="replace"), path.relative_to(root).as_posix(), path)


class _Html(HTMLParser):
    """Sends the tags of raw HTML to the reader. One parser for all, a tag may close in another piece."""

    def __init__(self, reader: _Reader) -> None:
        super().__init__(convert_charrefs=True)
        self.reader, self.base = reader, 0

    def piece(self, html: str, line: int) -> None:
        self.base = line - self.getpos()[0]
        self.feed(html)

    @property
    def line(self) -> int:
        return self.base + self.getpos()[0]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.reader.start(tag, {k: v or "" for k, v in attrs}, self.line, html=True)

    def handle_endtag(self, tag: str) -> None:
        self.reader.end(tag)

    def handle_data(self, data: str) -> None:
        for i, row in enumerate(data.split("\n")):
            if row.strip():
                self.reader.text(row, self.line + i, html=True)


_MARKDOWN = re.compile(r"\*\*[^*\s][^*]*\*\*|!?\[[^\]]+\]\([^)\s]+\)|^\s{0,3}#{1,6} \w")


class _Reader:
    def __init__(self, doc: Document) -> None:
        self.doc, self.html, self.slugs = doc, _Html(self), github.Slugs()
        self.bold = self.code = self.swallowed = 0
        self.nameless: list[Image] | None = None  # decoration in a link that has no words yet
        self.heading: tuple[int, int, list[str]] | None = None
        self.table: Table | None = None
        self.picture: list[tuple[str, int, str]] | None = None
        self.in_block, self.head, self.block = False, False, ""

    # Markdown -------------------------------------------------------------------------------------------------------
    def read(self, tokens: list[Token]) -> None:
        line = 1
        for t in tokens:
            if t.map:
                line = t.map[0] + 1
            if t.type == "inline":
                self.inline(t, line)
            elif t.type == "html_block":
                self.in_block = True
                self.html.piece(t.content, line)
                self.in_block = False
            elif t.type in {"fence", "code_block"}:
                self.doc.code_blocks.append((line, t.info.strip()))
                if self.table and self.table.rows and self.table.rows[-1]:  # its lines are not broken
                    longest = max(t.content.splitlines(), key=len, default="").replace(" ", "_")
                    place = len(self.table.rows) - 1, len(self.table.rows[-1]) - 1
                    self.table.pieces.append((*place, f"{longest}____", False, True))
            elif t.tag and t.nesting == 1:
                self.start(t.tag, {}, line)
            elif t.tag and t.nesting == -1:
                self.end(t.tag)
        self.html.close()

    def inline(self, token: Token, line: int) -> None:
        for t in token.children or []:
            if t.type in {"softbreak", "hardbreak"}:
                line += 1
                self.text(" ", line)
            elif t.type == "html_inline":
                self.html.piece(t.content, line)
                line += t.content.count("\n")
            elif t.type == "image":
                self.start("img", {"src": str(t.attrs.get("src", "")), "alt": t.content}, line)
            elif t.type == "text":
                self.text(t.content, line)
            elif t.type == "code_inline":
                self.code += 1
                self.text(t.content, line)
                self.code -= 1
            elif t.tag and t.nesting == 1:
                self.start(t.tag, {k: str(v) for k, v in t.attrs.items()}, line)
            elif t.tag and t.nesting == -1:
                self.end(t.tag)

    # both -----------------------------------------------------------------------------------------------------------
    def start(self, tag: str, attrs: dict[str, str], line: int, html: bool = False) -> None:
        doc = self.doc
        if html:
            if tag in github.SWALLOWED:
                self.swallowed += 1
            if tag not in github.ALLOWED:
                if tag != "video" or "github" not in attrs.get("src", ""):  # films uploaded to GitHub are played
                    doc.dropped.append(Dropped(f"<{tag}>", line))
                return
            doc.dropped += [Dropped(f"{a}= in <{tag}>", line) for a in attrs if a in github.DROPPED_ATTRIBUTES]
            doc.anchors |= {attrs[a] for a in ("id", "name") if attrs.get(a)}
            if tag in {"p", "div", "td", "th", "li", "details", "summary", "blockquote"}:
                self.block = tag
        if tag == "br":
            self.text(" ", line)
        elif tag in {"b", "strong"}:
            self.bold += 1
        elif tag in {"code", "pre", "kbd", "samp", "tt"}:
            self.code += 1
        elif re.fullmatch(r"h[1-6]", tag):
            self.heading = (int(tag[1]), line, [])
        elif tag == "a" and "href" in attrs:
            self.nameless = [] if not attrs.get("aria-label") else None
            doc.links.append(Link(github.trimmed(attrs["href"]), line))
        elif tag == "picture":
            self.picture = []
        elif tag == "source" and self.picture is not None:
            pieces = github.sources(attrs.get("srcset", ""))
            self.picture += [(github.trimmed(a), line, attrs.get("type", "")) for a, _ in pieces]
        elif tag == "img":
            alt = attrs.get("alt", "").strip()
            silent = not alt and ("alt" not in attrs or not html)
            src = github.trimmed(attrs.get("src", ""))
            image = Image(src, line, alt, silent, attrs.get("width"), self.picture or [])
            doc.images.append(image)
            if alt:
                self.nameless = None
            elif self.nameless is not None:
                self.nameless.append(image)
        elif tag == "table":
            self.table = Table(line)
            doc.tables.append(self.table)
        elif tag == "tr" and self.table:
            self.table.rows.append([])
        elif tag in {"td", "th"} and self.table and self.table.rows:
            self.head = tag == "th"
            self.table.rows[-1].append("")

    def end(self, tag: str) -> None:
        if tag in github.SWALLOWED:
            self.swallowed = max(0, self.swallowed - 1)
        elif tag in {"b", "strong"}:
            self.bold = max(0, self.bold - 1)
        elif tag in {"code", "pre", "kbd", "samp", "tt"}:
            self.code = max(0, self.code - 1)
        elif self.heading and tag == f"h{self.heading[0]}":
            level, line, words = self.heading
            text = "".join(words).strip()
            self.doc.headings.append(Heading(level, text, self.slugs.add(text), line))
            self.heading = None
        elif tag == "a":
            for image in self.nameless or []:
                image.silent = True
            self.nameless = None
        elif tag == "table":
            self.table = None
        elif tag == "picture":
            self.picture = None

    def text(self, text: str, line: int, html: bool = False) -> None:
        if self.swallowed or not text:
            return
        if html and self.in_block and not self.code and _MARKDOWN.search(text):
            self.doc.html_markdown.append((line, self.block))
        if text.strip():
            self.nameless = None
        if self.heading:
            self.heading[2].append(text)
        if self.table and self.table.rows and self.table.rows[-1]:
            self.table.rows[-1][-1] += text
            place = len(self.table.rows) - 1, len(self.table.rows[-1]) - 1
            self.table.pieces.append((*place, text, bool(self.bold) or self.head, bool(self.code)))
        self.doc.texts.append(Text(text, line, bool(self.bold), len(self.doc.headings), bool(self.code)))
