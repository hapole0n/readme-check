"""README.md against README.pl.md, README.de.md and so on: same headings, same pictures, same numbers."""

from __future__ import annotations

import posixpath
import re
from collections import Counter
from collections.abc import Iterator

from ..document import Document
from ..findings import Repo, rule
from ..numerals import Number, numbers
from .links import outside

Found = Iterator[tuple[str, int, str]]
_NAME = re.compile(r"(.*?)[._-]([a-z]{2})(?:[-_][a-z]{2,4})?\.md", re.I)
# ISO 639-1. Without the list README.js.md would be a translation.
LANGUAGES = frozenset(
    "ab af ak am an ar as ay az ba be bg bh bi bn bo br bs ca ce co cs cy da de dv dz ee el en eo es et eu fa ff fi "
    "fj fo fr fy ga gd gl gn gu ha he hi hr ht hu hy ia id ig is it iu ja jv ka kg kk kl km kn ko ks ku kv kw ky la "
    "lb lg li ln lo lt lv mg mi mk ml mn mr ms mt my nb ne nl nn no nv ny oc om or os pa pl ps pt qu rm rn ro ru rw "
    "sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve "
    "vi wa wo xh yi yo za zh zu cn jp kr".split()
)


def pairs(repo: Repo) -> Iterator[tuple[Document, Document]]:
    """The main file with each of its translations."""
    by_name = {d.name.lower(): d for d in repo.documents}
    for doc in repo.documents:
        m = _NAME.fullmatch(doc.name)
        main = by_name.get(f"{m[1]}.md".lower()) if m and m[2].lower() in LANGUAGES else None
        if main:
            yield main, doc


def _picture(doc: Document, src: str) -> str:
    """`banner.pl.png` counts as `banner.png`."""
    return re.sub(r"[._-][a-z]{2}(?=\.\w+$)", "", posixpath.basename(src.split("?")[0]).lower())


@rule("languages-structure", "warning", "two languages of a README with different headings, pictures, tables or code")
def structure(repo: Repo) -> Found:
    for main, doc in pairs(repo):
        a, b = [h.level for h in main.headings], [h.level for h in doc.headings]
        if a != b:
            yield doc.name, *_headings(main, doc, a, b)
        ours, theirs = ([i for i in d.images if not outside(i.src)] for d in (doc, main))  # badges are often translated
        x, y = (Counter(_picture(d, i.src) for i in images) for d, images in ((main, theirs), (doc, ours)))
        for image in theirs:
            if (x - y)[_picture(main, image.src)] and (name := _picture(main, image.src)) in x:
                yield doc.name, 1, f"{name} is shown in {main.name}, line {image.line}, and not here"
                del x[name]
        for image in ours:
            name = _picture(doc, image.src)
            if name not in {_picture(main, i.src) for i in theirs}:
                yield doc.name, image.line, f"{name} is not shown in {main.name}"
        for what, p, q in (
            ("tables", len(main.tables), len(doc.tables)),
            ("blocks of code", len(main.code_blocks), len(doc.code_blocks)),
        ):
            if p != q:
                yield doc.name, 1, f"{q} {what} here, {p} in {main.name}"


def _headings(main: Document, doc: Document, a: list[int], b: list[int]) -> tuple[int, str]:
    """Line and text for the first heading that is different."""
    n = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
    here, there = doc.headings[n : n + 1], main.headings[n : n + 1]
    line = here[0].line if here else len(doc.lines)
    if len(a) == len(b):
        return line, f'"{here[0].text}" has level {b[n]}, "{there[0].text}" in {main.name} has level {a[n]}'
    ours = f'heading {n + 1} is "{here[0].text}"' if here else f"there is no heading {n + 1}"
    theirs = f'is "{there[0].text}"' if there else "does not exist"
    return line, f"{ours}, in {main.name} it {theirs} ({len(b)} headings here, {len(a)} there)"


def _by_section(doc: Document, small: int) -> dict[int, list[Number]]:
    out: dict[int, list[Number]] = {}
    for section, number in numbers(doc):
        if not number.is_small(small):
            out.setdefault(section, []).append(number)
    return out


def _missing(a: list[Number], b: list[Number]) -> list[Number]:
    rest, out = list(b), []
    for n in a:
        same = next((m for m in rest if m.values & n.values), None)
        if same is None:
            out.append(n)
    return out


@rule("languages-numbers", "warning", "a number that only one of the languages has")
def language_numbers(repo: Repo) -> Found:
    for main, doc in pairs(repo):
        a, b = (_by_section(d, repo.config.small_numbers) for d in (main, doc))
        if [h.level for h in main.headings] != [h.level for h in doc.headings]:  # sections cannot be matched
            a, b = ({0: [n for part in x.values() for n in part]} for x in (a, b))
        for section in sorted(set(a) | set(b)):
            p, q = a.get(section, []), b.get(section, [])
            said = set()
            for n in _missing(p, q):
                if n.text not in said:
                    said.add(n.text)
                    yield main.name, n.line, f"{n.text} is not in the same section of {doc.name}"
            for n in _missing(q, p):
                if n.text not in said:
                    said.add(n.text)
                    yield doc.name, n.line, f"{n.text} is not in the same section of {main.name}"
