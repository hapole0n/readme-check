"""Collects the measurements into `results.json`.

python tools/results.py list PUBLIC.json     writes `tools/public_findings.csv`, one row for every finding, to be read
python tools/results.py SCRATCH              needs in this folder: compare.json, tables.json, letters.json, own.json

In the table the column `right` gets `yes` or `no` for every finding, and a remark where it is `no`.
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
TABLE = ROOT / "tools" / "public_findings.csv"
COLUMNS = ["repository", "commit", "file", "line", "level", "rule", "message", "right", "remark"]


def write_list(source: Path) -> None:
    """All findings of `tools/public.py` as a table. Answers that are there already stay."""
    old = {(r["repository"], r["file"], r["line"], r["rule"], r["message"]): r for r in read_list()}
    with TABLE.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        out.writeheader()
        for name, x in json.loads(source.read_text(encoding="utf-8")).items():
            for y in x.get("findings", []):
                key = (name, y["file"], str(y["line"]), y["rule"], y["message"])
                answer = old.get(key, {"right": "", "remark": ""})
                row = {"repository": name, "commit": x["commit"][:12], **y}
                out.writerow({**row, "right": answer["right"], "remark": answer["remark"]})


def read_list() -> list[dict[str, str]]:
    if not TABLE.exists():
        return []
    with TABLE.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def by_rule(rows: list[dict]) -> dict[str, int]:
    return dict(Counter(r["rule"] for r in rows).most_common())


def main(folder: Path) -> None:
    def load(name: str) -> dict:
        return json.loads((folder / name).read_text(encoding="utf-8"))

    rows, own, public = read_list(), load("own.json"), load("public.json")
    if any(r["right"] not in {"yes", "no"} for r in rows):
        sys.exit("some findings were not read yet")
    checked = {k: x for k, x in public.items() if "findings" in x}
    levels, own_levels = Counter(r["level"] for r in rows), Counter(f["level"] for f in own["findings"])
    dead = {r["repository"] for r in rows if r["rule"] in {"dead-anchor", "dead-link", "missing-picture"}}
    source = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").glob("test_*.py"))
    result = {
        "public": {
            "repositories": len(checked),
            "readme_files": sum(len(x["files"]) for x in checked.values()),
            "findings": len(rows),
            "errors": levels["error"],
            "warnings": levels["warning"],
            "hints": levels["hint"],
            "false_alarms": sum(r["right"] == "no" for r in rows),
            "repositories_with_findings": len({r["repository"] for r in rows}),
            "repositories_with_dead_links": len(dead),
            "median_seconds": statistics.median(x["seconds"] for x in checked.values()),
            "by_rule": by_rule(rows),
            "false_by_rule": by_rule([r for r in rows if r["right"] == "no"]),
        },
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
        "letters": {k: v for k, v in load("letters.json").items() if k != "rows"},
        "rules": len(re.findall(r"^@rule\(", "\n".join(p.read_text() for p in ROOT.glob("src/*/rules/*.py")), re.M)),
        "test_functions": len(re.findall(r"^def test_", source, re.M)),
    }
    (ROOT / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "list":
        write_list(Path(sys.argv[2]))
    else:
        main(Path(sys.argv[1]))
