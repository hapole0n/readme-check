"""Settings from `.readme-check.toml` or from `[tool.readme-check]` in `pyproject.toml`."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any


class ConfigError(Exception):
    """A setting that is wrong, with a message for the user."""


@dataclass
class Config:
    """All settings with their default values."""

    files: list[str] = field(default_factory=lambda: ["readme.md", "readme[._-]*.md", ".github/readme.md"])  # any case
    ignore: list[str] = field(default_factory=list)  # "rule" or "rule: part of the message or file"
    column: int = 838  # width of a README on the page of a repository, in pixels
    phone: int = 358  # the same on a phone that is 390 pixels wide
    max_picture_mb: float = 10.0
    smallest_letters: float = 6.0  # size of the font on a phone, in pixels
    shortest_animation: float = 2.0
    results: str = "results.json"
    claims: list[dict[str, str]] = field(default_factory=list)
    small_numbers: int = 12  # whole numbers up to this one may be written as words in one of the languages
    words: str = ""  # file with private words
    avoid: list[str] = field(default_factory=list)  # characters or words that this author does not want

    def readmes(self, folder: Path) -> list[Path]:
        """README files of a folder. Like GitHub this does not care about upper and lower case."""
        every = [p for x in ("*", ".github/*", "docs/*") for p in folder.glob(x) if p.is_file()]
        names = {p: p.relative_to(folder).as_posix().lower() for p in every}
        return sorted(p for p, name in names.items() if any(fnmatchcase(name, x.lower()) for x in self.files))

    @classmethod
    def load(cls, root: Path) -> Config:
        """Read the settings of a repository, the file of its own wins over `pyproject.toml`."""
        own, project = root / ".readme-check.toml", root / "pyproject.toml"
        for file in (own, project):
            if file.is_symlink() and not file.resolve().is_relative_to(root.resolve()):
                raise ConfigError(f"{file.name} is a link that leaves the repository")
        try:
            if own.is_file():
                return cls.make(tomllib.loads(own.read_text(encoding="utf-8-sig")), own.name)
            if project.is_file():
                tool = tomllib.loads(project.read_text(encoding="utf-8-sig")).get("tool", {})
                return cls.make(tool.get("readme-check", {}) if isinstance(tool, dict) else {}, project.name)
        except (ValueError, OverflowError, RecursionError) as e:  # no TOML, no UTF-8, a number or a list without end
            raise ConfigError(f"{own.name if own.is_file() else project.name}: {e}") from None
        return cls()

    @classmethod
    def make(cls, data: dict[str, Any], where: str) -> Config:
        """Check names and types, `max-picture-mb` and `max_picture_mb` are the same."""
        if not isinstance(data, dict):
            raise ConfigError(f"{where}: [tool.readme-check] has to be a table")
        out, known = cls(), {f.name: f for f in fields(cls)}
        for key, value in data.items():
            name = key.replace("-", "_")
            if name not in known:
                names = ", ".join(k.replace("_", "-") for k in known)
                raise ConfigError(f"{where}: no setting {key}, there are: {names}")
            wanted = type(getattr(out, name))
            if wanted is float and isinstance(value, int):
                value = float(value)
            if not isinstance(value, wanted):
                raise ConfigError(f"{where}: {key} has to be of the type {wanted.__name__}")
            kind = dict if name == "claims" else str
            if wanted is list and not all(isinstance(x, kind) for x in value):
                raise ConfigError(f"{where}: {key} has to be a list of the type {kind.__name__}")
            setattr(out, name, value)
        for claim in out.claims:
            if set(claim) != {"text", "value"} or "{}" not in str(claim["text"]) or not isinstance(claim["value"], str):
                raise ConfigError(f'{where}: a claim needs text = "about {{}} MB" and value = "path.in.results"')
        return out
