"""Collects the measurements into `results.json`.

python tools/results.py list PUBLIC.json TABLE.csv   writes one row for every finding of `tools/public.py`, to be read
python tools/results.py withhold TABLE.csv           takes private places and names of persons out, before a commit
python tools/results.py SCRATCH                      needs in this folder: compare.json, tables.json, letters.json,
                                                     public_tables.json (tools/tables.py),
                                                     own.json (tools/survey.py), first.json and public.json

In the tables the column `right` gets `yes` or `no` for every finding, and a remark where one is needed. Two remarks are
counted: pictures of sponsors, and links that the bot all-contributors wrote.
"""

from __future__ import annotations

import csv
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIRST, PUBLIC = ROOT / "tools" / "public_findings_first.csv", ROOT / "tools" / "public_findings.csv"
COLUMNS = ["repository", "commit", "file", "line", "level", "rule", "message", "right", "remark"]
PRIVATE = {
    "position": "contains GPS coordinates",
    "name-in-file": "the metadata has a name or a serial number",
    "home-folder": "contains the path of a home folder",
}
SPONSOR, BOT = "a sponsor", "made by a bot for the list of contributors, leads nowhere"
# Addresses with an account in them: pictures that somebody uploaded, pages of an account, badges of OWNER/NAME
_UPLOADED = re.compile(r"((?:avatars\d*\.githubusercontent\.com/u|user-images\.githubusercontent\.com)/)\S+")
_PAGE = re.compile(r"(//)([\w-]+)(?=\.github\.io/)")
_BADGE = re.compile(r"(shields\.io/(?:github/[\w-]+|(?:codecov/c|coveralls)/github|travis)/)([\w-]+)(?=/)")
# #KIND-NAME, the links of the bot all-contributors
_CONTRIBUTOR = re.compile(
    r"#(a11y|audio|blog|bug|business|code|content|data|design|doc|eventOrganizing|example|financial|fundingFinding|ideas|infra"
    r"|maintenance|mentoring|platform|plugin|projectManagement|promotion|question|research|review|security|talk|test|tool"
    r"|translation|tutorial|userTesting|video)-.*"
)


def write_list(source: Path, table: Path) -> None:
    """All findings as a table. Answers that are there already stay."""
    old = {(r["repository"], r["file"], r["line"], r["rule"], r["message"]): r for r in read_list(table)}
    with table.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        out.writeheader()
        for name, x in json.loads(source.read_text(encoding="utf-8")).items():
            for y in x.get("findings", []):
                key = (name, y["file"], str(y["line"]), y["rule"], y["message"])
                answer = old.get(key, {"right": "", "remark": ""})
                row = {"repository": name, "commit": x["commit"][:12], **y}
                out.writerow({**row, "right": answer["right"], "remark": answer["remark"]})


def withhold(table: Path) -> None:
    """Afterwards the count can still be checked, but the table leads nobody to private data or to a person.

    The rows without a place go to the end.
    """
    lists = (ROOT / "tools" / name for name in ("repositories.txt", "repositories_first.txt"))
    owners = {x.split("/")[0].lower() for names in lists for x in names.read_text(encoding="utf-8").split()}

    def account(m: re.Match) -> str:
        return m[0] if m[2].lower() in owners else f"{m[1]}NAME"

    rows = sorted(read_list(table), key=lambda r: r["rule"] in PRIVATE)
    for r in rows:
        if r["rule"] in PRIVATE:
            r.update(repository="(withheld)", commit="", file="", line="", message=PRIVATE[r["rule"]])
        if r["rule"] == "dead-anchor":
            r["message"] = _CONTRIBUTOR.sub(r"#\1-NAME", r["message"])
        r["message"] = _UPLOADED.sub(r"\1...", r["message"])
        r["message"] = _BADGE.sub(account, _PAGE.sub(account, r["message"]))
    with table.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def read_list(table: Path) -> list[dict[str, str]]:
    if not table.exists():
        return []
    with table.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def by_rule(rows: list[dict]) -> dict[str, int]:
    return dict(Counter(r["rule"] for r in rows).most_common())


def public(rows: list[dict[str, str]], runs: dict) -> dict:
    """What was found in one list of public repositories."""
    if any(r["right"] not in {"yes", "no"} for r in rows):
        sys.exit("some findings were not read yet")
    checked = {k: x for k, x in runs.items() if "findings" in x}
    levels = Counter(r["level"] for r in rows)
    dead = {"dead-anchor", "dead-link", "missing-picture"}
    return {
        "listed": len(runs),
        "repositories": len(checked),
        "readme_files": sum(len(x["files"]) for x in checked.values()),
        "findings": len(rows),
        "errors": levels["error"],
        "warnings": levels["warning"],
        "hints": levels["hint"],
        "false_alarms": sum(r["right"] == "no" for r in rows),
        "pictures_of_sponsors": sum(r["remark"] == SPONSOR for r in rows),
        "links_of_a_bot": sum(r["remark"] == BOT for r in rows),
        "repositories_with_findings": sum(bool(x["findings"]) for x in checked.values()),
        "repositories_with_dead_links": sum(any(f["rule"] in dead for f in x["findings"]) for x in checked.values()),
        "median_seconds": statistics.median(x["seconds"] for x in checked.values()),
        "by_rule": by_rule(rows),
        "false_by_rule": by_rule([r for r in rows if r["right"] == "no"]),
    }


def main(folder: Path) -> None:
    def load(name: str) -> dict:
        return json.loads((folder / name).read_text(encoding="utf-8"))

    own = load("own.json")
    own_levels = Counter(f["level"] for f in own["findings"])
    tests = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").glob("test_*.py"))
    rules = "\n".join(p.read_text(encoding="utf-8") for p in ROOT.glob("src/*/rules/*.py"))
    result = {
        "public": public(read_list(PUBLIC), load("public.json")),
        "first": public(read_list(FIRST), load("first.json")),
        "own": {
            "repositories": own["repositories"],
            "readme_files": own["files"],
            "errors": own_levels["error"],
            "warnings": own_levels["warning"],
            "hints": own_levels["hint"],
            "by_rule": by_rule(own["findings"]),
        },
        "parser": load("compare.json"),
        "tables": {k: v for k, v in load("tables.json").items() if k != "rows"},
        "tables_public": {k: v for k, v in load("public_tables.json").items() if k != "rows"},
        "letters": {k: v for k, v in load("letters.json").items() if k != "rows"},
        "rules": len(re.findall(r"^@rule\(", rules, re.M)),
        "test_functions": len(re.findall(r"^def test_", tests, re.M)),
    }
    (ROOT / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "list":
        write_list(Path(sys.argv[2]), Path(sys.argv[3]))
    elif sys.argv[1] == "withhold":
        withhold(Path(sys.argv[2]))
    else:
        main(Path(sys.argv[1]))
