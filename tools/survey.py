"""Runs readme-check on many repositories and counts, without writing their names into the result.

python tools/survey.py FOLDER OUT.json [NAME_TO_LEAVE_OUT ...]
FOLDER contains repositories. OUT.json gets all findings with names, it stays outside of this repository.
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

from readme_check.check import check
from readme_check.config import Config
from readme_check.findings import Repo

folder, out, leave = Path(sys.argv[1]), Path(sys.argv[2]), set(sys.argv[3:])
rows, count, seconds, read = [], Counter(), {}, 0
for root in sorted(p for p in folder.iterdir() if (p / "README.md").exists() and p.name not in leave):
    start = time.process_time()
    repo = Repo(root, Config.load(root))
    found = check(repo)
    seconds[root.name] = round(time.process_time() - start, 2)
    read += len(repo.documents)
    rows += [{"repo": root.name, **f.as_dict()} for f in found]
    count.update((f.level, f.rule) for f in found)
    print(f"{root.name:<45} {len(found):>4} findings {seconds[root.name]:>7.1f} s", flush=True)
out.write_text(
    json.dumps({"repositories": len(seconds), "files": read, "seconds": seconds, "findings": rows}, indent=1)
)
for (level, name), n in sorted(count.items(), key=lambda x: (x[0][0], -x[1])):
    print(f"{level:<8} {name:<22} {n}")
