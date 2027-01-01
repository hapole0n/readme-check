"""Numbers in a text, whatever language wrote them: 1,995,003 and 1 995 003, 24.5 and 24,5."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from .document import Document

_SPACES = "\u00a0\u202f\u2009"
_GROUPED = rf"(?<![\w.,:/#-])\d{{1,3}}(?:[ {_SPACES},.]\d{{3}})+(?:[.,]\d+)?(?!\w|[.,]\d)"
_PLAIN = r"(?<![\w.,:/#])(?<![^\W\d]-)\d+(?:[.,]\d+)?(?!\w|[.,:]\d)"  # not the 128 of AES-128
_NUMBER = re.compile(f"{_GROUPED}|{_PLAIN}")
_DATE = re.compile(r"\b\d{1,2}[./]\d{1,2}[./]\d{4}\b|\b\d{4}-\d{2}-\d{2}\b")


@dataclass(frozen=True)
class Number:
    """A number as written, and everything that it can mean: `1,234` is 1234 or 1.234."""

    text: str
    line: int
    bold: bool
    values: frozenset[float]
    decimals: int

    def is_small(self, limit: int) -> bool:
        """Say if it is a whole number that is often written as a word."""
        return self.decimals == 0 and max(self.values) <= limit


def read(text: str) -> tuple[frozenset[float], int]:
    """Possible values of one number and the count of its decimals."""
    bare = re.sub(rf"[ {_SPACES}]", "", text)
    values, decimals = set(), 0
    if re.fullmatch(r"\d{1,3}(?:([.,])\d{3})(?:\1\d{3})*", bare):
        values.add(float(re.sub(r"[.,]", "", bare)))
    if re.fullmatch(r"\d+(?:[.,]\d+)?", bare):
        values.add(float(bare.replace(",", ".")))
        decimals = len(re.split(r"[.,]", bare)[1]) if re.search(r"[.,]", bare) else 0
    elif m := re.fullmatch(r"(\d{1,3}(?:([.,])\d{3})+)[.,](\d+)", bare):
        values.add(float(re.sub(r"[.,]", "", m[1]) + "." + m[3]))
        decimals = len(m[3])
    return frozenset(values or {0.0}), decimals


def numbers(doc: Document) -> Iterator[tuple[int, Number]]:
    """All numbers that a reader sees outside of code, with the number of their section."""
    for t in doc.texts:
        if t.code:
            continue
        for m in _NUMBER.finditer(_DATE.sub(lambda m: "_" * len(m[0]), t.text)):
            values, decimals = read(m[0])
            yield t.section, Number(m[0], t.line, t.bold, values, decimals)
