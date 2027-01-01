"""The program as a user starts it."""

import json
import os
import re
import subprocess
import sys
import threading
from html import unescape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from conftest import found, picture

from readme_check import online, page, report
from readme_check.check import check
from readme_check.cli import main
from readme_check.document import Document

BAD = {"README.md": "# Tea\n\n### Green\n\n[a](b.md)\n![](cup.png)", "cup.png": picture()}


def test_text_and_exit_code(make, capsys):
    root = make(BAD).root
    assert main([str(root)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "README.md"
    assert [row.split()[:3] for row in out[1:4]] == [
        ["3", "warning", "heading-skip"],
        ["5", "error", "dead-link"],
        ["6", "warning", "no-alt"],
    ]
    assert out[-1] == "1 error, 2 warnings, 0 hints"


def test_five_of_a_kind(make, capsys):
    root = make({"README.md": "".join(f"[a](b{i}.md)\n" for i in range(8))}).root
    main([str(root)])
    out = capsys.readouterr().out
    assert (out.count("does not exist"), "and 3 more, --all shows them" in out, "8 errors" in out) == (5, True, True)
    main([str(root), "--all"])
    assert capsys.readouterr().out.count("does not exist") == 8


def test_only_warnings(make):
    root = make({**BAD, "b.md": "x"}).root
    assert main([str(root)]) == 0
    assert main([str(root), "--strict"]) == 1
    assert main([str(root), "--strict", "--ignore", "no-alt", "--ignore", "heading-skip"]) == 0


def test_one_file_in_a_folder_below(make, capsys):
    root = make({"README.md": "[a](x.md)", "docs/b.md": "[a](../README.md)\n[b](README.md)"}).root
    assert main([str(root / "docs" / "b.md"), "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert [(f["file"], f["line"]) for f in data["findings"]] == [("docs/b.md", 2)]
    assert data["count"] == {"error": 1, "warning": 0, "hint": 0}


def test_annotations_are_escaped(make):
    repo = make({"README.md": "[a](100%25,b.md)"})
    first = report.annotations(repo, check(repo)).splitlines()[0]
    assert first == "::error file=README.md,line=1,title=dead-link::100%25,b.md does not exist"


def test_summary_of_a_run(make, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    root = make({"README.md": "Write <name>\n\n[a](zażółć|b.md)"}).root
    main([str(root), "--format", "github"])
    page_ = (tmp_path / "summary.md").read_text()
    assert "### README check: 1 error, 1 warning, 0 hints" in page_
    assert Document(page_).tables[0].rows[1:] == [
        ["README.md:1", "warning dropped-html: GitHub removes <name>"],
        ["README.md:3", "error dead-link: zażółć|b.md does not exist"],
    ]
    assert capsys.readouterr().out.count("::") == 4


def test_problems_of_the_program_itself(make, tmp_path, capsys):
    assert main([str(tmp_path / "nothing")]) == 2
    (tmp_path / "empty").mkdir()
    assert main([str(tmp_path / "empty")]) == 2
    root = make({"README.md": "x"}).root
    for text, message in {
        "colum = 3": "no setting colum",
        "column = '3'": "type int",
        "column": ".readme-check.toml",
        "ignore = [3]": "list of the type str",
        'claims = [{text = "{} cups", value = 3}]': "a claim needs",
        "avoid = ['\udcff']": "can't decode",
    }.items():
        (root / ".readme-check.toml").write_text(text, errors="surrogateescape")
        assert main([str(root)]) == 2
        assert message in capsys.readouterr().err
    for wrong in (["--widths", "wide"], ["--widths", "0"], ["--themes", "blue"]):
        with pytest.raises(SystemExit, match="2"):
            main([str(root), "--pictures", "out", *wrong])


def test_a_fault_of_the_program_is_no_error_in_the_readme(make, monkeypatch, capsys):
    monkeypatch.setattr("readme_check.cli.check", lambda repo: 1 / 0)
    assert main([str(make({"README.md": "x"}).root)]) == 2
    assert "ZeroDivisionError" in (err := capsys.readouterr().err) and "a fault of the program" in err


def test_odd_settings_and_results(make, tmp_path, capsys):
    root = make({"README.md": "**87** cups", "results.json": "[" * 100_000}).root
    assert main([str(root)]) == 0
    for name, text, message in (
        ("pyproject.toml", "[tool]\nreadme-check = 1", "has to be a table"),
        ("pyproject.toml", "max = " + "[" * 100_000, "recursion"),
        (".readme-check.toml", "max-picture-mb = 1" + "0" * 400, "too large"),
    ):
        (root / name).write_text(text)
        assert main([str(root)]) == 2
        err = capsys.readouterr().err
        assert message in err and "Traceback" not in err
    (tmp_path / "other.toml").write_text("secret = 1")
    (root / ".readme-check.toml").unlink()
    (root / ".readme-check.toml").symlink_to("../other.toml")
    assert main([str(root)]) == 2
    assert "leaves the repository" in (err := capsys.readouterr().err) and "secret" not in err


def test_a_report_that_cannot_be_written(make, capsys):
    root = make({"README.md": "x"}).root
    assert main([str(root), "--html", str(root)]) == 2
    assert "Traceback" not in capsys.readouterr().err


def test_no_control_characters_in_the_terminal(make, capsys):
    main([str(make({"README.md": "# Tea\n\n### \x1b[2J\x07Green"}).root)])
    assert "Green" in (out := capsys.readouterr().out) and "\x1b" not in out and "\x07" not in out


def test_settings_of_a_foreign_git_folder_start_nothing(make, tmp_path):
    repo, ran = make({"README.md": "x", "docs/a/b.md": "x"}), tmp_path / "ran"

    def git(*a: str) -> str:
        who = ["-c", "user.name=a", "-c", "user.email=a@example.com"]
        return subprocess.run(["git", "-C", repo.root, *who, *a], check=True, capture_output=True, text=True).stdout

    git("commit", "-qm", "x")
    git("sparse-checkout", "set", "--cone", "--sparse-index")
    tree = git("rev-parse", "HEAD:docs").strip()
    (repo.root / ".git" / "objects" / tree[:2] / tree[2:]).unlink()  # git fetches it, with the program in `url`
    with (repo.root / ".git" / "config").open("a") as f:
        f.write(f'[core]\nrepositoryformatversion = 1\nfsmonitor = touch {ran}\n[protocol "ext"]\nallow = always\n')
        f.write(f'[extensions]\npartialClone = o\n[remote "o"]\npromisor = true\nurl = ext::touch {ran}\n')
    assert main([str(repo.root)]) == 0
    assert not ran.exists()


def test_the_action_starts_nothing_of_the_repository(tmp_path):
    action = (Path(__file__).parent.parent / "action.yml").read_text(encoding="utf-8")
    first = next(row.strip() for row in action.splitlines() if row.strip().startswith("python3"))
    (tmp_path / "venv.py").write_text("open('ran', 'w')")
    subprocess.run(["bash", "-c", first], cwd=tmp_path, env={**os.environ, "RUNNER_TEMP": str(tmp_path)}, check=True)
    assert not (tmp_path / "ran").exists() and (tmp_path / "readme-check" / "bin" / "activate").exists()


def test_files_from_windows(make, tmp_path, capsys):
    (tmp_path / "words.txt").write_text("\ufeffearl grey\n")  # Notepad begins a file with a byte order mark
    root = make({"README.md": "\ufeff# Tea\n\nEarl Grey", ".readme-check.toml": "\ufeffcolumn = 700"}).root
    assert main([str(root), "--words", str(tmp_path / "words.txt")]) == 1
    assert "line 1 of the private list" in capsys.readouterr().out
    (tmp_path / "words.txt").write_bytes(b"caf\xe9")
    assert main([str(root), "--words", str(tmp_path / "words.txt")]) == 2
    assert "words.txt" in capsys.readouterr().err


def test_private_list_that_is_not_here(make, tmp_path, capsys):
    root = make({"README.md": "x", ".readme-check.toml": 'words = "~/surely-not-here.txt"'}).root
    assert main([str(root)]) == 0
    assert "private words are not checked" in capsys.readouterr().err
    assert main([str(root), "--words", str(tmp_path / "nothing.txt")]) == 2


def test_settings_in_pyproject(make):
    files = {"README.md": "a - b", "pyproject.toml": '[tool.readme-check]\navoid = [" - "]\nmax-picture-mb = 3'}
    repo = make(files)
    assert repo.config.max_picture_mb == 3.0
    assert found(repo) == [("avoided", "README.md", 1, '" - " is on your list of things to avoid')]


def test_html_report(make, tmp_path):
    repo = make(BAD)
    out = tmp_path / "repo" / "out" / "report.html"
    main([str(repo.root), "--html", str(out)])
    html = out.read_text()
    assert re.search(r'<h3[^>]*data-line="3"[^>]*data-level="warning"', html)
    assert re.search(r'<a [^>]*data-level="error"[^>]*title="b.md does not exist"', html)
    assert re.search(r'<img [^>]*src="../cup.png"[^>]*data-level="warning"', html)
    assert html.count("<button") == 3
    assert str(tmp_path) not in html


def test_marks_choose_the_right_element(make):
    text = "[good](README.md) [good](#bad-news) [bad](ż.md) [bad](#bad)\n\n- [x] on **87** beans\n\n# Bad news\n\n"
    text += f"| a | b |\n|---|---|\n| {'x' * 60} | 1 |"
    repo = make({"README.md": text, "results.json": '{"a": 1}'})
    html = page.mark(page.body(repo.documents[0]), check(repo))
    assert re.findall(r'href="(\S+)"[^>]*data-level="error"', html) == ["%C5%BC.md", "#bad"]
    assert re.search(r'<li [^>]*data-line="3"[^>]*data-level="hint" data-finding="2"', html)
    assert re.search(r'<table [^>]*data-line="7"[^>]*data-level="hint" data-finding="3"', html)


def test_page_keeps_links_in_order():
    doc = Document("[a](../b.md#c) ![d](/e.png) [f](#g)\n\n<img srcset='h.png 2x' src='i.png'>", "docs/README.md")
    html = page.body(doc, "../")
    for part in ('href="../b.md#c"', 'src="../e.png"', 'href="#g"', 'srcset="../docs/h.png 2x"', 'src="../docs/i.png"'):
        assert part in html


def test_page_shows_only_published_pictures():
    doc = Document('![a](a.png) ![b](../b.png) <img srcset="c.png" src="https://example.com/d.png"> [e](../e.png)')
    html = page.body(doc, "../", {"a.png"})
    assert re.findall(r'(?:src|href|srcset)="(\S+)"', html) == [
        "../a.png",
        "about:invalid#../b.png",
        "about:invalid#c.png",
        "https://example.com/d.png",
        "../../e.png",
    ]


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("![a](it's.png)", "../it%27s.png"),
        ('<img src="my cup.png">', "../my%20cup.png"),
        ("![a](/secret.png#')", "about:invalid#secret.png#'"),
        ("![a](//localhost/secret.png)", "https://localhost/secret.png"),
        ("![a](///secret.png)", "https:///secret.png"),
        ('<img src="/&#9;/[secret.png">', "https://[secret.png"),  # Python cannot read this address
        ('<img src="\n my cup.png ">', "../my%20cup.png"),
        ('<img srcset="\x01 /secret.png, it\'s.png 2x">', "../it%27s.png 2x"),
        ("[a](page.html#b)", "#page.html#b"),  # a browser would run the scripts of this page
        ("[a](phone:1)", "#phone%3A1"),
    ],
)
def test_addresses_in_the_preview(text, address):
    html = page.body(Document(text), "../", {"it's.png", "my cup.png"})
    assert unescape(re.search(r' (?:src|srcset|href)="([^"]*)"', html)[1]) == address


def test_text_that_looks_like_an_address_stays():
    assert "a src='b.png' c" in page.body(Document("a src='b.png' c"), "../", set())


def test_rules_are_listed(capsys):
    assert main(["--rules"]) == 0
    assert "dead-link" in capsys.readouterr().out


def test_no_browser_is_needed():
    code = (
        "import sys; sys.modules['playwright'] = None; from readme_check.cli import main; sys.exit(main(['--rules']))"
    )
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


@pytest.fixture
def server():
    class Answers(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response({"/ok": 200, "/shy": 405, "/closed": 403}.get(self.path, 404))
            self.end_headers()

        def do_GET(self):
            self.send_response({"/ok": 200, "/shy": 200, "/closed": 403}.get(self.path, 404))
            self.end_headers()

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), Answers)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


def test_online(make, server, monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    repo = make({"README.md": "\n".join(f"[a]({server}/{x})" for x in ("ok#b", "shy", "closed", "gone"))})
    assert [(f.level, f.line, f.message.rsplit("/", 1)[1]) for f in online.check(repo)] == [
        ("hint", 3, "closed answers 403, look yourself"),
        ("error", 4, "gone answers 404"),
    ]
