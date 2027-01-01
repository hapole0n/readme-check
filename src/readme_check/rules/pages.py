"""The page itself: headings, tables, HTML that GitHub removes."""

from __future__ import annotations

import re
from collections.abc import Iterator

from ..document import Document, Table
from ..findings import Repo, rule

Found = Iterator[tuple[str, int, str]]


@rule("heading-skip", "warning", "a heading that skips a level, screen readers use the levels for navigation")
def heading_skip(repo: Repo) -> Found:
    for doc in repo.documents:
        last = 0
        for h in doc.headings:
            if last and h.level > last + 1:
                yield doc.name, h.line, f'"{h.text}" has level {h.level} after level {last}'
            last = h.level


_BREAK = re.compile(r"(?<=[-?])(?=\w)|(?<= )|(?= )")  # Chromium may begin a new line here, not after a slash


def least_width(table: Table) -> float:
    """Estimate the smallest width of a table in pixels: the longest piece without a gap in every column."""
    widest: dict[int, float] = {}
    word, place = 0.0, (0, 0)
    for row, column, text, bold, code in table.pieces:
        if (row, column) != place:
            word, place = 0.0, (row, column)
        for i, part in enumerate(_BREAK.split(text)):
            if i or part == " ":
                word = 0.0
            if part and part != " ":
                word += text_width(part, bold, code)
                widest[column] = max(widest.get(column, 0.0), word)
    columns = max((len(r) for r in table.rows), default=0)
    return 1 + 27 * columns + sum(widest.values())  # 27: space on both sides and a line. Pictures shrink


_NARROW, _WIDE = set("iljtfrI.,:;'|!()[]`"), set("mwMW@%")


def text_width(word: str, bold: bool = False, code: bool = False) -> float:
    """Width of a word at 16 px in a common sans serif, by classes of letters. Code: 13.6 px, all letters are equal."""
    if code:
        return 8.2 * len(word) + 5.4
    width = sum(4.8 if c in _NARROW else 13.4 if c in _WIDE else 11.0 if c.isupper() else 9.1 for c in word)
    return width * 1.05 if bold else width


@rule("wide-table", "hint", "a table that has to be moved sideways on a phone")
def wide_table(repo: Repo) -> Found:
    for doc in repo.documents:
        for table in doc.tables:
            need = least_width(table)
            if need > repo.config.phone:
                yield doc.name, table.line, f"the table needs about {need:.0f} px, a phone has {repo.config.phone}"


_DIVIDER = re.compile(r"(?=.*\|)\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*")


def _cells(row: str) -> int:
    row = re.sub(r"\\\|", "", row.strip())
    return len(row.removeprefix("|").removesuffix("|").split("|"))


@rule("broken-table", "warning", "lines that look like a table and are shown as text, or cells that GitHub leaves out")
def broken_table(repo: Repo) -> Found:
    for doc in repo.documents:
        inside = _table_lines(doc)
        for token in doc.tokens:
            if token.type != "inline" or not token.map or token.map[0] in inside:
                continue
            rows = token.content.split("\n")
            for n, row in enumerate(rows):
                if n and _DIVIDER.fullmatch(row) and "|" in rows[n - 1]:
                    yield doc.name, token.map[0] + n + 1, "this table is shown as text: compare the number of columns"
        for start, stop in _tables(doc):
            columns = _cells(doc.lines[start])
            for n in range(start + 2, min(stop, len(doc.lines))):
                if _cells(doc.lines[n]) > columns:  # a | in code ends a cell too, only \\| does not
                    yield doc.name, n + 1, f"this row has more than {columns} cells, GitHub leaves out the rest"


def _tables(doc: Document) -> list[tuple[int, int]]:
    return [tuple(t.map) for t in doc.tokens if t.type == "table_open" and t.map]  # type: ignore[misc]


def _table_lines(doc: Document) -> set[int]:
    return {n for a, b in _tables(doc) for n in range(a, b)}


@rule("dropped-html", "warning", "HTML that GitHub removes")
def dropped_html(repo: Repo) -> Found:
    for doc in repo.documents:
        for d in doc.dropped:
            yield doc.name, d.line, f"GitHub removes {d.what}"


@rule("markdown-in-html", "warning", "Markdown inside an HTML block without an empty line before it")
def markdown_in_html(repo: Repo) -> Found:
    for doc in repo.documents:
        for line, block in doc.html_markdown:
            div = ", and take <div>, a <p> ends there" if block == "p" else ""
            yield doc.name, line, f"Markdown is not read inside HTML: put an empty line after the tag{div}"
