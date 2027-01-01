"""Words that the author does not want to publish."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from .. import media
from ..config import ConfigError
from ..findings import Repo, rule

Found = Iterator[tuple[str, int, str]]
BINARY = media.ALL - {".svg"} | set(".ico .pdf .zip .gz .ttf .otf .woff .woff2 .npz .pt .onnx".split())


def _patterns(path: Path) -> list[tuple[int, re.Pattern]]:
    """One word or phrase per line, `re:` begins a regular expression, `#` a remark."""
    out = []
    try:
        rows = path.read_text(encoding="utf-8-sig").splitlines()
    except ValueError as e:
        raise ConfigError(f"the word list {path.name}: {e}") from None
    for i, row in enumerate(rows, 1):
        row = row.strip()
        if not row or row.startswith("#"):
            continue
        source = row[3:].strip() if row.startswith("re:") else rf"(?<!\w){re.escape(row)}(?!\w)"
        try:
            out.append((i, re.compile(source, re.I)))
        except re.error as e:
            raise ConfigError(f"line {i} of the word list is no regular expression: {e}") from None
    return out


@rule("private-word", "error", "a word from your private list, in any text file. The message does not repeat the word")
def private_word(repo: Repo) -> Found:
    if not repo.config.words:
        return
    path = repo.root / Path(repo.config.words).expanduser()
    if not path.is_file():
        raise ConfigError(f"the word list {repo.config.words} does not exist")
    patterns = _patterns(path)
    for name in repo.files:
        file = repo.root / name
        if file.resolve() == path.resolve():
            yield name, 0, "the private list itself is in git"
            continue
        if file.suffix.lower() in BINARY or file.stat().st_size > 5_000_000:
            continue
        for i, row in enumerate(file.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
            for number, pattern in patterns:
                if pattern.search(row):
                    yield name, i, f"contains the word from line {number} of the private list"


@rule("avoided", "warning", "a character or a word from the setting `avoid`")
def avoided(repo: Repo) -> Found:
    for doc in repo.documents:
        for i, row in enumerate(doc.lines, 1):
            for word in repo.config.avoid:
                if word in row:
                    name = f"U+{ord(word):04X}" if len(word) == 1 else f'"{word}"'
                    yield doc.name, i, f"{name} is on your list of things to avoid"
