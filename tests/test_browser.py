"""Pictures of the page. Left out when Playwright or its Chromium is not installed."""

import os
import socket
from io import BytesIO

import pytest
from conftest import found, picture
from PIL import Image

from readme_check import browser

pytest.importorskip("playwright")

TEXT = """# Tea

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="dark.png">
  <img src="light.png" alt="a square">
</picture>

| a | b |
|---|---|
| {long} | {long} |

| a | b |
|---|---|
| 1 | 2 |

![lost](lost.png)
"""


def photograph(*a):
    try:
        return browser.pictures(*a)
    except browser.NoBrowserError as e:
        if "CI" in os.environ:  # a browser that does not start must not look like a passed test
            raise
        pytest.skip(str(e))


@pytest.fixture
def shots(make, tmp_path):
    files = {
        "README.md": TEXT.format(long="x" * 30),
        "light.png": picture(300, 300, colour="red"),
        "dark.png": picture(300, 300, colour="lime"),
    }
    repo = make(files)
    return repo, *photograph(repo, tmp_path / "out", [1280, 390], ["light", "dark"])


def test_pictures(shots):
    _, files, _ = shots
    assert [f.name for f in files] == [f"README-{w}-{t}.png" for t in ("light", "dark") for w in (1280, 390)]
    pixels = {}
    for f in files:
        with Image.open(BytesIO(f.read_bytes())) as im:
            assert im.width == int(f.name.split("-")[1])
            pixels[f.name] = {c for _, c in im.convert("RGB").getcolors(1 << 24)}
    assert (255, 0, 0) in pixels["README-390-light.png"] and (0, 255, 0) not in pixels["README-390-light.png"]
    assert (0, 255, 0) in pixels["README-390-dark.png"] and (255, 0, 0) not in pixels["README-390-dark.png"]
    assert (13, 17, 23) in pixels["README-1280-dark.png"]


def test_measured_on_the_phone(shots):
    repo, _, more = shots
    assert [(f.rule, f.line) for f in more] == [("wide-table", 8), ("broken-picture", 16)]
    assert [line for _, _, line, _ in found(repo, "wide-table")] == [8]  # the estimate says the same


def test_a_server_that_does_not_answer(make, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(browser, "PATIENCE", 1)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        repo = make({"README.md": f"# Tea\n\n![a cup](http://127.0.0.1:{silent.getsockname()[1]}/cup.png)"})
        files, more = photograph(repo, tmp_path / "out", [390], ["light"])
    assert [f.name for f in files] == ["README-390-light.png"] and more == []
    assert "README.md: a picture from another server did not come" in capsys.readouterr().err


def test_pictures_of_this_computer_are_not_shown(make, tmp_path):
    secret = tmp_path / "secret.png"
    secret.write_bytes(picture(300, 300, colour="lime"))
    text = f"![a](../secret.png#')\n\n![b]({secret}?')\n\n![c](//localhost{secret})\n\n![d](//{secret})\n\n"
    text += f'<table><tr><td background="{secret}">e<br>f</td></tr></table>'
    files, _ = photograph(make({"README.md": text}), tmp_path / "out", [390], ["light"])
    with Image.open(files[0]) as im:
        assert (0, 255, 0) not in {c for _, c in im.convert("RGB").getcolors(1 << 24)}
