"""Compares the parser and the anchors of readme-check with the libraries that GitHub and others publish.

pip install cmarkgfm, npm install github-slugger in a folder NODE
python tools/compare.py FOLDER_FOR_DOWNLOADS NODE [OUT.json]

Reads the README files of popular npm packages from the registry (they are not stored here), turns each one into HTML
twice, with cmark-gfm (the parser of GitHub) and with markdown-it-py as readme-check uses it, and compares the pages
tag by tag. Then all headings get an anchor twice, from readme-check and from github-slugger.
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

import cmarkgfm
from cmarkgfm.cmark import Options

from readme_check import github
from readme_check.document import Document

PACKAGES = (Path(__file__).parent / "packages.txt").read_text(encoding="utf-8").split()


def download(folder: Path) -> list[Path]:
    """README of every package, as the registry gives it."""
    folder.mkdir(parents=True, exist_ok=True)

    def one(name: str) -> Path | None:
        out = folder / (name.replace("/", "__") + ".md")
        if not out.exists():
            with urllib.request.urlopen(f"https://registry.npmjs.org/{name}", timeout=60) as r:
                text = json.load(r).get("readme") or ""
            out.write_text(text, encoding="utf-8", newline="\n")
        return out if out.stat().st_size > 500 else None

    with ThreadPoolExecutor(4) as pool:
        return [p for p in pool.map(one, PACKAGES) if p]


class Tags(HTMLParser):
    """A page as a list of tags and words, without the things that both sides may write differently."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.words = ""
        self.feed(html)
        self.close()
        self.flush()

    def flush(self) -> None:
        text = " ".join(self.words.split())
        if text:
            self.out.append(text)
        self.words = ""

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self.flush()
        tag = {"s": "del"}.get(tag, tag)
        wanted = {"href", "src", "alt", "title", "align", "start", "checked"}
        kept = {k: " ".join(unquote(v or "").split()) for k, v in attrs if k in wanted}
        style = dict(attrs).get("style") or ""
        if tag in {"td", "th"} and style.startswith("text-align"):
            kept["align"] = style.split(":")[1]
        self.out.append(f"<{tag}{''.join(f' {k}={v}' for k, v in sorted(kept.items()))}>")

    def handle_endtag(self, tag: str) -> None:
        self.flush()
        self.out.append(f"</{ {'s': 'del'}.get(tag, tag) }>")

    def handle_data(self, data: str) -> None:
        self.words += data


def pages(source: str) -> tuple[list[str], list[str]]:
    theirs = cmarkgfm.github_flavored_markdown_to_html(source, options=Options.CMARK_OPT_UNSAFE)
    md = github.parser()
    md.options["alerts"] = False  # GitHub makes them after the parser
    md.disable(["footnote_def", "footnote_ref", "front_matter"], ignoreInvalid=True)
    return Tags(theirs).out, Tags(md.render(source)).out


def anchors(files: list[Path], node: Path) -> tuple[int, int, list]:
    script = (
        "import{slug}from'./node_modules/github-slugger/index.js';let s='';for await(const c of process.stdin)s+=c;"
        "console.log(JSON.stringify(JSON.parse(s).map(x=>slug(x))))"
    )
    heads = [h.text for f in files for h in Document(f.read_text(encoding="utf-8")).headings]
    r = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=node,
        input=json.dumps(heads),
        capture_output=True,
        text=True,
        check=True,
    )
    wrong = [(h, a, github.slug(h)) for h, a in zip(heads, json.loads(r.stdout), strict=True) if a != github.slug(h)]
    return len(heads), len(wrong), wrong


def main() -> None:
    files = download(Path(sys.argv[1]))
    same, tags, other = 0, 0, []
    for f in files:
        a, b = pages(f.read_text(encoding="utf-8"))
        tags += len(a)
        if a == b:
            same += 1
        else:
            n = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
            other.append((f.stem, a[max(0, n - 2) : n + 3], b[max(0, n - 2) : n + 3]))
    for name, a, b in other:
        print(f"\n{name}\n  cmark-gfm     {a}\n  readme-check  {b}")
    heads, wrong, examples = anchors(files, Path(sys.argv[2]))
    print(*examples[:20], sep="\n")
    result = {"files": len(files), "same_page": same, "tags_and_words": tags, "headings": heads, "other_anchors": wrong}
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
