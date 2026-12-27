"""Numbers in the README against `results.json`."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any

from ..findings import Repo, rule
from ..numerals import Number, numbers, read

Found = Iterator[tuple[str, int, str]]


def flatten(data: Any, name: str = "") -> Iterator[tuple[str, float]]:
    """All numbers of a JSON file with their path: `first.blind_m2`, `runs.0.seconds`."""
    if isinstance(data, bool) or data is None:
        return
    if isinstance(data, int | float):
        yield name, float(data)
    elif isinstance(data, str):
        for m in re.finditer(r"\d+(?:\.\d+)?", data):
            yield name, float(m[0])
    elif isinstance(data, list):
        yield name + ".length", float(len(data))
        for i, x in enumerate(data):
            yield from flatten(x, f"{name}.{i}".lstrip("."))
    elif isinstance(data, dict):
        for k, x in data.items():
            yield from flatten(x, f"{name}.{k}".lstrip("."))


def agrees(number: Number, value: float, scales: tuple[float, ...] = (1.0,)) -> bool:
    """`24.5` agrees with 24.4871: the value is rounded to the digits that are printed."""
    half = 0.5000001 * 10**-number.decimals
    return any(abs(abs(value) * s - n) <= half for s in scales for n in number.values)


def _results(repo: Repo) -> dict[str, float] | None:
    path = repo.root / repo.config.results
    if not path.is_file():
        return None
    try:
        return dict(flatten(json.loads(path.read_text(encoding="utf-8"))))
    except ValueError:
        return None


def _pattern(text: str) -> re.Pattern:
    before, _, after = text.partition("{}")
    return re.compile(re.escape(before) + r"(\d[\d.,\u00a0\u202f ]*\d|\d)" + re.escape(after))


@rule("claim", "error", "a sentence from the settings whose number is not the one in `results.json`")
def claim(repo: Repo) -> Found:
    if not repo.config.claims:
        return
    values = _results(repo) or {}
    for c in repo.config.claims:
        pattern = _pattern(c["text"])
        hits = [(d, i, m) for d in repo.documents for i, row in enumerate(d.lines, 1) for m in pattern.finditer(row)]
        first = repo.documents[0].name if repo.documents else repo.config.results
        if c["value"] not in values:
            yield first, 1, f"{repo.config.results} has no number {c['value']}"
        elif not hits:
            yield first, 1, f'no README contains "{c["text"]}", the claim checks nothing'
        else:
            for doc, line, m in hits:
                wanted, (possible, decimals) = values[c["value"]], read(m[1])
                if not agrees(Number(m[1], line, False, possible, decimals), wanted):
                    says = f"{repo.config.results} says {wanted:g} ({c['value']})"
                    yield doc.name, line, f"{m[1]} is written here, {says}"


@rule("bold-number", "hint", "a number in bold type that `results.json` does not contain")
def bold_number(repo: Repo) -> Found:
    values = _results(repo)
    if not values:
        return
    claims = [_pattern(c["text"]) for c in repo.config.claims]
    for doc in repo.documents:
        for _, n in numbers(doc):
            if not n.bold or n.is_small(repo.config.small_numbers):
                continue
            row = doc.lines[n.line - 1]
            if any(p.search(row) for p in claims) or re.search(rf"{re.escape(n.text)}-[^\W\d]", row):
                continue  # said once is enough, and the 128 of "128-bit key" is not a result
            if not any(agrees(n, v, (1.0, 100.0, 1e-3, 1e-6)) for v in values.values()):
                yield doc.name, n.line, f"{n.text} is not in {repo.config.results}"
