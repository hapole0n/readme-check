"""What pictures and films say about their author without being asked. All published files."""

from __future__ import annotations

from collections.abc import Iterator
from functools import cache
from pathlib import Path

from .. import media
from ..findings import Repo, rule

Found = Iterator[tuple[str, int, str]]


@cache
def _facts(path: Path) -> media.Metadata:
    return media.metadata(path)


def _files(repo: Repo) -> Iterator[tuple[str, media.Metadata]]:
    for name in repo.files:
        if Path(name).suffix.lower() in media.ALL:
            yield name, _facts(repo.root / name)


@rule("position", "error", "a photo or a film that contains the place where it was taken")
def position(repo: Repo) -> Found:
    for name, facts in _files(repo):
        if facts.position:
            yield name, 0, "contains GPS coordinates, remove them: exiftool -gps:all= -xmp:gps*= FILE"


@rule("home-folder", "warning", "a picture, a film or a README that contains the path of a home folder")
def home_folder(repo: Repo) -> Found:
    for name, facts in _files(repo):
        if facts.home:
            yield name, 0, "contains the path of a home folder"
    for doc in repo.documents:
        for i, row in enumerate(doc.lines, 1):
            if media.HOME.search(row):
                yield doc.name, i, "contains the path of a home folder"


@rule("name-in-file", "hint", "a picture or a film with a name or a serial number in its metadata")
def name_in_file(repo: Repo) -> Found:
    for name, facts in _files(repo):
        if facts.people:
            yield name, 0, f"the metadata has a value for {', '.join(sorted(set(facts.people)))}"
