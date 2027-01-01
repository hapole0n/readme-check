"""Command line."""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path

from . import __version__, browser, online, page, report
from .check import allowed, check, order
from .config import Config, ConfigError
from .findings import RULES, Repo


def _widths(text: str) -> list[int]:
    numbers = [int(x) if x.strip().isdecimal() else 0 for x in text.split(",")]
    if not 200 <= min(numbers) <= max(numbers) <= 5000:
        raise argparse.ArgumentTypeError("pixels are needed, from 200 to 5000: 1280,390")
    return numbers


def _themes(text: str) -> list[str]:
    if not set(text.split(",")) <= set(page.COLOURS):
        raise argparse.ArgumentTypeError(f"there are only these: {','.join(page.COLOURS)}")
    return text.split(",")


def _arguments() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="readme-check", description="Shows a README the way GitHub shows it and finds what is broken in it."
    )
    p.add_argument("path", nargs="?", default=".", type=Path, help="folder of a repository or one Markdown file")
    p.add_argument("--format", choices=["text", "json", "github"], default="text", help="github: for GitHub Actions")
    p.add_argument("--html", type=Path, metavar="FILE", help="write a report: the page with marks and a list")
    p.add_argument("--pictures", type=Path, metavar="FOLDER", help="photograph the page (needs Playwright)")
    p.add_argument("--widths", default="1280,1012,390", type=_widths, help="widths of the window for --pictures")
    p.add_argument("--themes", default="light,dark", type=_themes, help="themes for --pictures")
    p.add_argument("--words", metavar="FILE", help="list of private words, one per line")
    p.add_argument("--online", action="store_true", help="ask the servers of all links too")
    p.add_argument("--ignore", action="append", default=[], metavar="RULE", help="leave out a rule")
    p.add_argument("--all", action="store_true", help="write every finding, not only five of a kind in one file")
    p.add_argument("--no-hints", action="store_true", help="only errors and warnings")
    p.add_argument("--strict", action="store_true", help="warnings also give exit code 1")
    p.add_argument("--rules", action="store_true", help="list the rules")
    p.add_argument("--version", action="version", version=__version__)
    return p


def main(argv: list[str] | None = None) -> int:
    """Exit code: 0 nothing serious, 1 errors in the README, 2 the program could not work."""
    a = _arguments().parse_args(argv)
    if a.rules:
        print("\n".join(f"{r.level:<7}  {r.name:<20} {r.about}" for r in RULES.values()))
        return 0
    try:
        return _run(a)
    except (ConfigError, browser.NoBrowserError, OSError) as e:  # also a report that cannot be written
        print(f"readme-check: {e}", file=sys.stderr)
    except Exception:  # exit code 1 says that the README has errors, here the program has one
        traceback.print_exc()
        print("readme-check: this is a fault of the program, not of the README", file=sys.stderr)
    return 2


def _run(a: argparse.Namespace) -> int:
    path = a.path.resolve() if a.path.is_dir() else a.path.parent.resolve() / a.path.name
    if not path.exists():
        raise ConfigError(f"{a.path} does not exist")
    root = _root(path)
    config = Config.load(root)
    config.ignore += a.ignore
    if a.words:
        config.words = str(Path(a.words).resolve())
    elif config.words and not (root / Path(config.words).expanduser()).is_file():  # a private list is not everywhere
        print(f"readme-check: {config.words} does not exist here, private words are not checked", file=sys.stderr)
        config.words = ""
    repo = Repo(root, config, config.readmes(path) if path.is_dir() else [path])
    if not repo.documents:
        raise ConfigError(f"no README.md in {a.path}")
    found = check(repo)
    if a.online:
        found = order(repo, found + allowed(repo, online.check(repo)))
    if a.pictures:
        files, more = browser.pictures(repo, a.pictures, a.widths, a.themes)
        if min(a.widths) < 500:  # measured is better than estimated
            found = [f for f in found if f.rule != "wide-table"]
        known = {(f.file, f.line) for f in found if f.rule in {"missing-picture", "film-as-picture"}}
        more = [f for f in more if f.rule != "broken-picture" or (f.file, f.line) not in known]
        found = order(repo, found + allowed(repo, more))
        print(f"{len(files)} pictures in {a.pictures}", file=sys.stderr)
    if a.no_hints:
        found = [f for f in found if f.level != "hint"]
    if a.html:
        a.html.parent.mkdir(parents=True, exist_ok=True)
        a.html.write_text(report.as_html(repo, found, a.html), encoding="utf-8")
    if a.format == "text":
        print(report.text(repo, found, len(found) if a.all else 5))
    else:
        print({"json": report.as_json, "github": report.annotations}[a.format](repo, found))
    if a.format == "github" and (run := os.environ.get("GITHUB_STEP_SUMMARY")):
        with open(run, "a", encoding="utf-8") as f:
            f.write(report.job_summary(repo, found))
    bad = {"error", "warning"} if a.strict else {"error"}
    return int(any(f.level in bad for f in found))


def _root(path: Path) -> Path:
    """Folder of the repository: the nearest one above with `.git` or with own settings."""
    here = path if path.is_dir() else path.parent
    marks = (".git", ".readme-check.toml")
    return next((p for p in (here, *here.parents) if any((p / m).exists() for m in marks)), here)
