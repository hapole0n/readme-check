"""The two examples, and what the README of this repository says about them."""

from pathlib import Path

import pytest

from readme_check.check import check
from readme_check.config import Config
from readme_check.findings import Repo
from readme_check.report import text

ROOT = Path(__file__).resolve().parent.parent


def example(name: str) -> Repo:
    root = ROOT / "examples" / name
    return Repo(root, Config.load(root))


def test_broken():
    assert [(f.file, f.line, f.rule) for f in check(example("broken"))] == [
        ("README.md", 3, "claim"),
        ("README.md", 3, "languages-numbers"),
        ("README.md", 4, "dead-anchor"),
        ("README.md", 4, "dead-link"),
        ("README.md", 6, "missing-picture"),
        ("README.md", 8, "heading-skip"),
        ("README.md", 11, "markdown-in-html"),
        ("README.md", 14, "no-alt"),
        ("README.md", 16, "empty-start"),
        ("README.md", 20, "wide-table"),
        ("README.md", 25, "small-letters"),
        ("README.pl.md", 1, "languages-structure"),
        ("README.pl.md", 8, "languages-structure"),
    ]


def test_repaired():
    assert check(example("repaired")) == []


@pytest.mark.parametrize("name", ["README.md", "README.pl.md"])
def test_the_readme_shows_the_real_answer(name):
    repo = example("broken")
    assert f"```text\n{text(repo, check(repo))}\n```" in (ROOT / name).read_text(encoding="utf-8")
