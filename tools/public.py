"""Runs readme-check on public repositories of other people and keeps all findings, to be read one by one.

python -I tools/public.py LIST.txt OUT.json [FOLDER_FOR_CLONES]
Every repository is cloned without its history, checked and deleted again. Nothing of it is started. The two lists come
from the 147 packages in `packages.txt`, which belong to 146 repositories. In this order the first, fourth, seventh and
so on are in `repositories_first.txt`, with them the rules were corrected. Place 124, DefinitelyTyped, was left out. The
second, fifth, eighth and so on are in `repositories.txt`, they were read once, when the rules were finished. Only the
width of tables (`tables.py`) had been adjusted on some of the same pages.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from readme_check.check import check
from readme_check.config import Config
from readme_check.findings import Repo

names = Path(sys.argv[1]).read_text(encoding="utf-8").split()
out = Path(sys.argv[2])
done = json.loads(out.read_text()) if out.exists() else {}
with tempfile.TemporaryDirectory(dir=sys.argv[3] if len(sys.argv) > 3 else None) as folder:
    for name in names:
        if name in done:
            continue
        root = Path(folder) / name.replace("/", "__")
        get = ["git", "clone", "-q", "--depth", "1", "--single-branch", f"https://github.com/{name}", str(root)]
        try:
            subprocess.run(get, check=True, timeout=40, capture_output=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            done[name] = {"skipped": True}
            print(f"{name}: not cloned in 40 s", flush=True)
            shutil.rmtree(root, ignore_errors=True)
            continue
        commit = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
        start = time.process_time()
        repo = Repo(root, Config())
        found = check(repo)
        done[name] = {
            "commit": commit,
            "files": [d.name for d in repo.documents],
            "lines": {d.name: d.lines for d in repo.documents if any(f.file == d.name for f in found)},
            "seconds": round(time.process_time() - start, 2),
            "findings": [f.as_dict() for f in found],
        }
        out.write_text(json.dumps(done, indent=1), encoding="utf-8")
        print(f"{name}: {len(found)} findings, {done[name]['seconds']} s", flush=True)
        shutil.rmtree(root, ignore_errors=True)
out.write_text(json.dumps(done, indent=1), encoding="utf-8")
