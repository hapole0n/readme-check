"""Relative links, anchors, files that only exist on this computer."""

from __future__ import annotations

import os
import posixpath
import re
from collections.abc import Iterator
from difflib import get_close_matches
from urllib.parse import unquote, urlsplit

from ..document import Document, Link
from ..findings import Repo, rule

Found = Iterator[tuple[str, int, str]]
# Pages of GitHub next to the files: ../../releases in README.md is https://github.com/OWNER/NAME/releases.
_SITE = re.compile(
    r"^\.\./\.\./(actions|commits?|compare|contributors|deployments|discussions|forks|graphs|issues|labels|milestones?"
    r"|network|packages|projects|pulls?|releases|security|stargazers|tags|tree|blob|raw|watchers|wiki)\b"
)
_WHOLE = re.compile(
    r"/[\w.-]+/[\w.-]+/(blob|tree|raw|issues|pulls?|wiki|releases|discussions|actions)\b"
)  # /OWNER/NAME/...
_OWN = re.compile(r"top|readme|L\d+(C\d+)?(-L\d+(C\d+)?)?|fn(ref)?-[\w-]+")  # anchors that GitHub makes itself


def outside(address: str) -> bool:
    """Say if an address has its own host or scheme, `https://...`, `mailto:...`, `//host`."""
    return bool(re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:|//", address))


def target(doc: Document, address: str) -> str:
    """Path from the root of the repository. `/docs/a.md` begins at the root, as on GitHub."""
    path = unquote(urlsplit(address).path)
    folder = "" if path.startswith("/") else posixpath.dirname(doc.name)
    return posixpath.normpath(posixpath.join(folder, path.lstrip("/"))) if path else doc.name


def problem(repo: Repo, doc: Document, address: str) -> str | None:
    """Say why a relative address does not work on GitHub, None when it does."""
    if _WHOLE.match(address):
        return None
    path, address = target(doc, address), unquote(address)
    if path == "." or path in repo.folders or path in repo.names or _SITE.match(path):
        return None
    if path.startswith(".."):
        return f"{address} leaves the repository"
    same = next((f for f in [*repo.files, *repo.folders] if f.lower() == path.lower()), None)
    if same:
        return f"{address} differs from {same} in upper and lower case, GitHub makes a difference"
    if os.path.exists(repo.root / path):
        if not (repo.root / path).resolve().is_relative_to(repo.root):
            return f"{address} is a link that leaves the repository"
        return f"{address} exists on this computer, but is not in git"
    near = _near(path, repo.files)
    return f"{address} does not exist" + (f", did you mean {near}?" if near else "")


def _near(path: str, files: list[str]) -> str | None:
    """The file that was probably meant: the same name in another folder, or a similar one in the same folder."""
    folder, name = posixpath.split(path)
    moved = next((f for f in files if posixpath.basename(f) == name), None)
    stems = {posixpath.splitext(posixpath.basename(f))[0]: f for f in files if posixpath.dirname(f) == folder}
    similar = get_close_matches(posixpath.splitext(name)[0], stems, n=1, cutoff=0.7)
    return moved or (stems[similar[0]] if similar else None)


@rule("dead-link", "error", "a relative link to a file that is not in the repository")
def dead_link(repo: Repo) -> Found:
    for doc in repo.documents:
        for link in doc.links:
            if link.href and not link.href.startswith("#") and not outside(link.href):
                why = problem(repo, doc, link.href)
                if why:
                    yield doc.name, link.line, why


def _anchors(repo: Repo) -> Iterator[tuple[Document, Link, str, str, set[str]]]:
    """All links to a place in a Markdown file: the name of the place, the file, the names that exist there."""
    for doc in repo.documents:
        for link in doc.links:
            if "#" not in link.href or outside(link.href):
                continue
            name, path = unquote(urlsplit(link.href).fragment).removeprefix("user-content-"), target(doc, link.href)
            if name and path.endswith(".md") and path in repo.names | {doc.name} and not _OWN.fullmatch(name):
                there = doc if path == doc.name else repo.other(repo.root / path)
                yield doc, link, name, path, {h.slug for h in there.headings} | there.anchors


@rule("dead-anchor", "error", "a link to a heading that does not exist, here or in another Markdown file")
def dead_anchor(repo: Repo) -> Found:
    for doc, link, name, path, names in _anchors(repo):
        if name not in names and name.lower() not in names:
            place = "" if path == doc.name else f" in {path}"
            near = get_close_matches(name.lower(), sorted(names), n=1, cutoff=0.6)
            yield doc.name, link.line, f"no heading #{name}{place}" + (f", did you mean #{near[0]}?" if near else "")


@rule("anchor-case", "hint", "a link to a heading with capital letters, the names of headings have none")
def anchor_case(repo: Repo) -> Found:
    for doc, link, name, _, names in _anchors(repo):
        if name not in names and name.lower() in names:
            yield doc.name, link.line, f"#{name} is called #{name.lower()}"
