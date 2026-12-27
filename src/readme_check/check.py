"""Runs the rules, leaves out what the author allowed."""

from __future__ import annotations

import re

from . import rules  # noqa: F401  (fills RULES)
from .findings import LEVELS, RULES, Finding, Repo

_COMMENT = re.compile(r"<!--\s*readme-check:\s*ignore\s+([\w, -]+?)\s*-->")


def check(repo: Repo) -> list[Finding]:
    """All findings of a repository, in the order of the files and lines."""
    out = [Finding(f, line, r.name, r.level, text) for r in RULES.values() for f, line, text in r.run(repo)]
    return order(repo, allowed(repo, out))


def allowed(repo: Repo, found: list[Finding]) -> list[Finding]:
    """Without the exceptions from the settings and from comments in the README."""
    here: set[tuple[str, int, str]] = set()
    for doc in repo.documents:
        for i, row in enumerate(doc.lines, 1):
            for m in _COMMENT.finditer(row):
                for name in re.split(r"[,\s]+", m[1]):
                    here |= {(doc.name, i, name), (doc.name, i + 1, name)}
    return [f for f in found if (f.file, f.line, f.rule) not in here and not _in_settings(repo, f)]


def _in_settings(repo: Repo, f: Finding) -> bool:
    for row in repo.config.ignore:
        name, _, part = (x.strip() for x in row.partition(":"))
        if name == f.rule and part in f"{f.file}: {f.message}":
            return True
    return False


def order(repo: Repo, found: list[Finding]) -> list[Finding]:
    """README first, then its translations, then other files."""
    names = [d.name for d in repo.documents]
    return sorted(
        dict.fromkeys(found),
        key=lambda f: (names.index(f.file) if f.file in names else 99, f.file, f.line, LEVELS.index(f.level), f.rule),
    )
