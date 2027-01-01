"""One finding, the list of rules, and what a rule is called with."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from functools import cached_property
from pathlib import Path

from . import media
from .config import Config
from .document import Document

LEVELS = ("error", "warning", "hint")
# The settings in a `.git` of somebody else can make git fetch what is missing, and start a program for that.
_ONLY_READ = {"GIT_ALLOW_PROTOCOL": "none", "GIT_NO_LAZY_FETCH": "1"}


@dataclass(frozen=True)
class Finding:
    """A problem: where it is, which rule found it, what to do."""

    file: str
    line: int
    rule: str
    level: str
    message: str

    def as_dict(self) -> dict[str, str | int]:
        """For JSON."""
        return asdict(self)


@dataclass(frozen=True)
class Rule:
    """A check. The function gives (file, line, message)."""

    name: str
    level: str
    about: str
    run: Callable[[Repo], Iterator[tuple[str, int, str]]]


RULES: dict[str, Rule] = {}


def rule(name: str, level: str, about: str) -> Callable:
    """Put a function into the list of rules."""

    def add(function: Callable) -> Callable:
        RULES[name] = Rule(name, level, about, function)
        return function

    return add


class Repo:
    """A folder with its README files. Everything that costs time is calculated once."""

    def __init__(self, root: Path, config: Config, files: list[Path] | None = None) -> None:
        self.root, self.config = root.resolve(), config
        self._inside: dict[Path, bool] = {}
        files = config.readmes(self.root) if files is None else files
        # The folder is resolved, the file is not: a README that is a symbolic link belongs to the place of the link.
        places = sorted({p.parent.resolve() / p.name for p in files if self.inside(p)})
        self.documents = [Document.open(p, self.root) for p in places]
        self.documents.sort(key=lambda d: (len(d.name), d.name))
        self._pictures: dict[Path, media.Picture | None] = {}
        self._metadata: dict[Path, media.Metadata] = {}
        self._others: dict[Path, Document] = {}

    def inside(self, path: Path) -> bool:
        """Say if this is a file of the repository. A link may lead out of it or to a file that is not in git.

        What lies there is never opened.
        """
        if not os.path.isfile(path):  # False, and no error, for a name that is too long
            return False
        folder = path.parent
        if folder not in self._inside:
            self._inside[folder] = folder.resolve().is_relative_to(self.root)
        if not self._inside[folder] or not os.path.islink(path):
            return self._inside[folder]
        end = path.resolve()
        return end.is_relative_to(self.root) and (
            self.tracked is None or end.relative_to(self.root).as_posix() in self.tracked
        )

    @cached_property
    def tracked(self) -> frozenset[str] | None:
        """Files that git knows, None outside of a git repository."""
        try:
            r = subprocess.run(
                ["git", "-c", "core.fsmonitor=false", "-C", str(self.root), "ls-files", "-z"],
                capture_output=True,
                check=True,
                env=os.environ | _ONLY_READ,
            )
        except (OSError, subprocess.CalledProcessError):
            return None
        return frozenset(r.stdout.decode("utf-8", "replace").split("\0")) - {""} or None

    @cached_property
    def files(self) -> list[str]:
        """All files that would be published, from the root."""
        if self.tracked is not None:
            return sorted(f for f in self.tracked if self.inside(self.root / f))
        skip = {".git", ".venv", "venv", "node_modules", "__pycache__"}
        every = (p.relative_to(self.root) for p in self.root.rglob("*") if self.inside(p))
        return sorted(p.as_posix() for p in every if not skip & set(p.parts))

    @cached_property
    def names(self) -> frozenset[str]:
        """The same as a set."""
        return frozenset(self.files)

    @cached_property
    def folders(self) -> frozenset[str]:
        """All folders that contain a published file, submodules too."""
        modules = {f for f in self.tracked or () if (self.root / f).is_dir()}
        return frozenset(q.as_posix() for f in self.files for q in Path(f).parents) | modules

    def picture(self, path: Path) -> media.Picture | None:
        """Size of a picture, remembered."""
        if path not in self._pictures:
            self._pictures[path] = media.measure(path)
        return self._pictures[path]

    def metadata(self, path: Path) -> media.Metadata:
        """Metadata of a picture or a film, remembered."""
        if path not in self._metadata:
            self._metadata[path] = media.metadata(path)
        return self._metadata[path]

    def other(self, path: Path) -> Document:
        """Another Markdown file that a link points to."""
        if path not in self._others:
            self._others[path] = Document.open(path, self.root)
        return self._others[path]
