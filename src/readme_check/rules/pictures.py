"""Pictures: missing, without a description, too heavy, wider than needed, letters too small, animations."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

from .. import media
from ..document import Document, Image
from ..findings import RULES, Repo, rule
from .links import outside, problem, target

Found = Iterator[tuple[str, int, str]]


def local(repo: Repo) -> Iterator[tuple[Document, Image, str, Path, int]]:
    """All pictures of the README files that lie in the repository, files of `<source>` included."""
    for doc in repo.documents:
        for image in doc.images:
            for address, line in [(image.src, image.line), *((s[0], s[1]) for s in image.sources)]:
                if address and not outside(address):
                    name = target(doc, address)
                    path = repo.root / name
                    if path.is_file() and path.resolve().is_relative_to(repo.root):
                        yield doc, image, unquote(address), path, line


def once(repo: Repo) -> Iterator[tuple[Document, Image, str, Path, int]]:
    """Give every file once, although two languages show it."""
    seen = set()
    for row in local(repo):
        if row[3] not in seen:
            seen.add(row[3])
            yield row


def shown(image: Image, width: float, column: int) -> float:
    """Width on the page in pixels: the `width` attribute or the own width, at most the column."""
    wish = (image.width or "").strip().removesuffix("px")
    if wish.endswith("%") and wish[:-1].isdigit():
        return column * int(wish[:-1]) / 100
    return min(float(wish) if wish.isdigit() else width, column)


@rule("missing-picture", "error", "a picture that is not in the repository or cannot be opened")
def missing_picture(repo: Repo) -> Found:
    for doc in repo.documents:
        for image in doc.images:
            if not image.src:
                yield doc.name, image.line, "a picture without an address"
            for address, line in [(image.src, image.line), *((s[0], s[1]) for s in image.sources)]:
                if address and not outside(address):
                    why = problem(repo, doc, address)
                    path = repo.root / target(doc, address)
                    if why:
                        yield doc.name, line, why
                    elif path.is_file() and path.suffix.lower() in media.RASTER | {".svg"} and _damaged(repo, path):
                        yield doc.name, line, f"{unquote(address)} cannot be opened as a picture"


def _damaged(repo: Repo, path: Path) -> bool:
    with path.open("rb") as f:
        waits = f.read(40).startswith(b"version https://git-lfs")  # a picture in Git LFS that was not fetched
    return not waits and repo.picture(path) is None


@rule("film-as-picture", "error", "a film written like a picture, GitHub shows a broken picture")
def film_as_picture(repo: Repo) -> Found:
    for doc in repo.documents:
        for image in doc.images:
            if Path(image.src.split("?")[0]).suffix.lower() in media.FILM:
                yield doc.name, image.line, f"{image.src} is a film, use a GIF, WebP or AVIF, or link to the film"


@rule("no-alt", "warning", 'a picture without a description for people who do not see it. alt="" says: decoration')
def no_alt(repo: Repo) -> Found:
    for doc in repo.documents:
        for image in doc.images:
            if image.silent:
                yield doc.name, image.line, f"{image.src} has no alt text"


@rule("heavy-picture", "error", "a picture above the limit of `max-picture-mb`")
def heavy_picture(repo: Repo) -> Found:
    for doc, _, address, path, line in once(repo):
        size = path.stat().st_size / 1e6
        if size > repo.config.max_picture_mb:
            yield doc.name, line, f"{address} has {size:.1f} MB, the limit is {repo.config.max_picture_mb:g} MB"


@rule("wide-picture", "hint", "a file above 100 kB with more than 2.5 pixels for every pixel on the page")
def wide_picture(repo: Repo) -> Found:
    for doc, image, address, path, line in once(repo):
        info = repo.picture(path)
        if info is None or path.suffix.lower() == ".svg":
            continue
        width, size = shown(image, info.width, repo.config.column), path.stat().st_size / 1000
        if width and info.width > 2.5 * width and size > 100:
            text = f"{address} is {info.width:.0f} px wide and shown at {width:.0f}, {2 * width:.0f} are enough"
            yield doc.name, line, f"{text} ({size:.0f} kB now)"


@rule("small-letters", "hint", "text in a picture that is too small on a phone")
def small_letters(repo: Repo) -> Found:
    limit = repo.config.smallest_letters
    for doc, image, address, path, line in once(repo):
        info = repo.picture(path)
        if info is None or not info.width or path != repo.root / target(doc, image.src):
            continue  # <source> shows the same in another format
        sizes = sorted(media.font_sizes(path, shown(image, info.width, repo.config.phone)))
        small = [s for s in sizes if s < limit]
        if len(small) >= media.ENOUGH and len(small) >= len(sizes) / 2:
            text = f"text in {address} is about {small[len(small) // 2]:.1f} px high on a phone"
            yield doc.name, line, f"{text}, the limit is {limit:g}"


@rule("empty-start", "warning", "an animation whose first frame is empty: this is the preview")
def empty_start(repo: Repo) -> Found:
    for doc, _, address, path, line in once(repo):
        info = repo.picture(path)
        if info and info.empty_start:
            yield doc.name, line, f"{address} begins with an empty frame"


@rule("short-animation", "hint", "an animation that is over before it is understood, or that plays only once")
def short_animation(repo: Repo) -> Found:
    for doc, _, address, path, line in once(repo):
        info = repo.picture(path)
        if info is None or info.clock is None:
            continue
        if info.clock.seconds < repo.config.shortest_animation:
            yield doc.name, line, f"{address} lasts {info.clock.seconds:.1f} s"
        elif not info.clock.loops:
            yield doc.name, line, f"{address} plays only once, a reader who scrolls down later sees the last frame"


@rule("avif-alone", "hint", "an AVIF without a picture for browsers that do not know the format")
def avif_alone(repo: Repo) -> Found:
    for doc in repo.documents:
        for image in doc.images:
            if image.src.lower().endswith(".avif"):
                yield doc.name, image.line, f"{image.src}: put it into <picture> with a WebP or GIF as <img>"


PICTURE_RULES = frozenset(r.name for r in RULES.values() if r.run.__module__ == __name__)
