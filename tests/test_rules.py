"""Every rule has a small repository with its mistake, and the same one without it."""

import json
import struct
import subprocess
import time
from io import BytesIO

import pytest
from conftest import film, found, page_of_text, picture
from PIL import Image, ImageDraw, ImageFont

from readme_check.cli import main
from readme_check.findings import RULES, Repo
from readme_check.rules.languages import pairs

HOME = "/ho" + "me/anna/tea"  # in two pieces, so that this file does not contain the path of a home folder


def gps() -> bytes:
    exif = Image.Exif()
    exif.get_ifd(0x8825).update({1: "N", 2: (10.0, 30.0, 0.0), 3: "E", 4: (20.0, 15.0, 0.0)})
    return picture(kind="JPEG", exif=exif)


def noise(size: int) -> bytes:
    out = BytesIO()
    Image.effect_noise((size, size), 90).save(out, "PNG")
    return out.getvalue()


def artist() -> bytes:
    exif = Image.Exif()
    exif[0x013B] = "Anna"
    return picture(kind="JPEG", exif=exif)


TABLE = "| a | b |\n|---|---|\n"
# rule: (files with the mistake, file, line, part of the message, files that repair it)
SAMPLES = {
    "dead-link": (
        {"README.md": "Read\n[this](docs/setpu.md)", "docs/setup.md": "x"},
        "README.md", 2, "did you mean docs/setup.md?",
        {"README.md": "Read\n[this](docs/setup.md)"},
    ),
    "dead-anchor": (
        {"README.md": "[a](#how-to-instal)\n\n# How to install?"},
        "README.md", 1, "did you mean #how-to-install?",
        {"README.md": "[a](#how-to-install)\n\n# How to install?"},
    ),
    "anchor-case": (
        {"README.md": "[a](#Green)\n\n# Green"},
        "README.md", 1, "#Green is called #green",
        {"README.md": "[a](#green)\n\n# Green"},
    ),
    "missing-picture": (
        {"README.md": "\n\n![a cup](Cup.png)", "cup.png": picture()},
        "README.md", 3, "differs from cup.png in upper and lower case",
        {"README.md": "\n\n![a cup](cup.png)"},
    ),
    "film-as-picture": (
        {"README.md": "![a cup](cup.mp4)", "cup.mp4": b"\0"},
        "README.md", 1, "is a film",
        {"README.md": "[a film of a cup](cup.mp4)"},
    ),
    "no-alt": (
        {"README.md": '<p>\n<img src="cup.png">\n</p>', "cup.png": picture()},
        "README.md", 2, "cup.png has no alt text",
        {"README.md": '<p>\n<img src="cup.png" alt="a cup">\n</p>'},
    ),
    "heavy-picture": (
        {"README.md": "![a cup](cup.png)", "cup.png": picture() + b"\0" * 10_100_000},
        "README.md", 1, "has 10.1 MB, the limit is 10 MB",
        {"cup.png": picture()},
    ),
    "wide-picture": (
        {"README.md": '<img src="cup.png" alt="a cup" width="200">', "cup.png": noise(600)},
        "README.md", 1, "is 600 px wide and shown at 200, 400 are enough",
        {"cup.png": noise(400)},
    ),
    "small-letters": (
        {"README.md": "![a page](page.png)", "page.png": page_of_text(14)},
        "README.md", 1, "px high on a phone, the limit is 6",
        {"page.png": page_of_text(28)},
    ),
    "empty-start": (
        {"README.md": "![a cup](cup.gif)", "cup.gif": film([500] * 6, empty=True)},
        "README.md", 1, "begins with an empty frame",
        {"cup.gif": film([500] * 6)},
    ),
    "short-animation": (
        {"README.md": "![a cup](cup.webp)", "cup.webp": film([100] * 6, "WEBP")},
        "README.md", 1, "lasts 0.6 s",
        {"cup.webp": film([500] * 6, "WEBP")},
    ),
    "avif-alone": (
        {"README.md": "![a cup](cup.avif)", "cup.avif": picture(kind="AVIF"), "cup.png": picture()},
        "README.md", 1, "put it into <picture>",
        {"README.md": '<picture><source srcset="cup.avif"><img src="cup.png" alt="a cup"></picture>'},
    ),
    "heading-skip": (
        {"README.md": "# Tea\n\n### Green"},
        "README.md", 3, '"Green" has level 3 after level 1',
        {"README.md": "# Tea\n\n## Green"},
    ),
    "wide-table": (
        {"README.md": "Tea\n\n| a | b |\n|---|---|\n| " + "x" * 30 + " | " + "y" * 30 + " |"},
        "README.md", 3, "a phone has 358",
        {"README.md": "Tea\n\n| a | b |\n|---|---|\n| " + "x " * 30 + " | " + "y " * 30 + " |"},
    ),
    "broken-table": (
        {"README.md": "Tea\n\n| a | b |\n|---|\n| 1 | 2 |"},
        "README.md", 4, "shown as text",
        {"README.md": "Tea\n\n" + TABLE + "| 1 | 2 |"},
    ),
    "dropped-html": (
        {"README.md": 'a\n\n<p style="color: red">b</p>'},
        "README.md", 3, "GitHub removes style= in <p>",
        {"README.md": 'a\n\n<p align="center">b</p>'},
    ),
    "markdown-in-html": (
        {"README.md": '<p align="center">\n**Tea** is ready\n</p>'},
        "README.md", 2, "put an empty line after the tag, and take <div>",
        {"README.md": '<div align="center">\n\n**Tea** is ready\n</div>'},
    ),
    "languages-structure": (
        {"README.md": "# Tea\n\n## Green\n\n## Black", "README.pl.md": "# Herbata\n\n## Zielona\n\n### Czarna"},
        "README.pl.md", 5, '"Czarna" has level 3, "Black" in README.md has level 2',
        {"README.pl.md": "# Herbata\n\n## Zielona\n\n## Czarna"},
    ),
    "languages-numbers": (
        {"README.md": "It takes 24.5 s for 1,995,003 cups", "README.pl.md": "Trwa 25,4 s dla 1 995 003 kubków"},
        "README.md", 1, "24.5 is not in the same section of README.pl.md",
        {"README.pl.md": "Trwa 24,5 s dla 1 995 003 kubków"},
    ),
    "claim": (
        {
            "README.md": "The film weighs 4.1 MB.",
            "results.json": json.dumps({"film": {"mb": 4.348}}),
            ".readme-check.toml": '[[claims]]\ntext = "weighs {} MB"\nvalue = "film.mb"',
        },
        "README.md", 1, "4.1 is written here, results.json says 4.348 (film.mb)",
        {"README.md": "The film weighs 4.3 MB."},
    ),
    "bold-number": (
        {"README.md": "It found **87** of 90 cups", "results.json": '{"found": 78}'},
        "README.md", 1, "87 is not in results.json",
        {"README.md": "It found **78** of 90 cups"},
    ),
    "position": (
        {"README.md": "Tea", "photos/cup.jpg": gps()},
        "photos/cup.jpg", 0, "GPS",
        {"photos/cup.jpg": picture(kind="JPEG")},
    ),
    "home-folder": (
        {"README.md": "Tea", "drawing.svg": f'<svg export="{HOME}.png" width="9" height="9"/>'},
        "drawing.svg", 0, "home folder",
        {"drawing.svg": '<svg width="9" height="9"/>'},
    ),
    "name-in-file": (
        {"README.md": "Tea", "cup.jpg": artist()},
        "cup.jpg", 0, "the metadata has a value for Artist",
        {"cup.jpg": picture(kind="JPEG")},
    ),
    "private-word": (
        {
            "README.md": "Tea",
            "src/a.py": "# for Mr Bean\n",
            ".readme-check.toml": 'words = "../words.txt"',
            "../words.txt": "Mr Bean",
        },
        "src/a.py", 1, "contains the word from line 1",
        {"src/a.py": "# for everybody\n"},
    ),
    "avoided": (
        {"README.md": "Tea \u2026", ".readme-check.toml": 'avoid = ["\u2026"]'},
        "README.md", 1, "U+2026 is on your list",
        {"README.md": "Tea ..."},
    ),
}  # fmt: skip


def test_every_rule_has_a_sample():
    assert set(SAMPLES) == set(RULES)


@pytest.mark.parametrize("rule", SAMPLES)
def test_mistake_and_repair(make, rule):
    files, name, line, message, repair = SAMPLES[rule]
    tracked = tuple(f for f in files if f.startswith(".."))
    hits = found(make(files, untracked=tracked), rule)
    assert [(r, f, n) for r, f, n, _ in hits[:1]] == [(rule, name, line)]
    assert message in hits[0][3]
    assert found(make({**files, **repair}, untracked=tracked), rule) == []


# more about single rules --------------------------------------------------------------------------------------------
def test_links_that_work(make):
    text = (
        "[a](docs) [b](docs/) [c](docs/a%20b.md) [d](/docs/a%20b.md#two) [e](../../releases) [f](https://example.com/x)\n"
        "[g](mailto:a@example.com) [h](#) [i](#top) [j](LICENSE?raw=1) [k](docs/a%20b.md#L10) [l](//example.com/x)\n"
        "[m](/anna/tea/blob/main/LICENSE)"
    )
    assert found(make({"README.md": text, "docs/a b.md": "# One\n\n# Two", "LICENSE": "x"})) == []


def test_file_that_is_not_in_git(make):
    repo = make({"README.md": "[a](notes.md)", "notes.md": "x"}, untracked=("notes.md",))
    assert found(repo) == [("dead-link", "README.md", 1, "notes.md exists on this computer, but is not in git")]


def test_folder_without_git(make):
    assert found(make({"README.md": "[a](notes.md) [b](other.md)", "notes.md": "x"}, git=False)) == [
        ("dead-link", "README.md", 1, "other.md does not exist")
    ]


def test_link_out_of_the_repository(make):
    text = found(make({"README.md": "x", "docs/README.md": "x"}), "dead-link")
    assert text == []
    repo = make({"README.md": "[a](../other/x.md)"})
    assert found(repo)[0][3] == "../other/x.md leaves the repository"


def test_anchor_in_another_file(make):
    files = {"README.md": "[a](docs/a.md#here) [b](docs/a.md#there)", "docs/a.md": '# Here\n<a id="there"></a>'}
    assert found(make(files)) == []
    assert "no heading #there in docs/a.md" in found(make({**files, "docs/a.md": "# Here"}))[0][3]


def test_dark_picture_is_checked_too(make):
    text = '<picture>\n<source srcset="dark.png">\n<img src="a.png" alt="a">\n</picture>'
    assert found(make({"README.md": text, "a.png": picture()})) == [
        ("missing-picture", "README.md", 2, "dark.png does not exist")
    ]


def test_row_with_too_many_cells(make):
    repo = make({"README.md": TABLE + "| 1 | `2 | 3` |\n| 1 \\| 2 | `3 \\| 4` |"})
    assert [(line, m) for _, _, line, m in found(repo)] == [
        (3, "this row has more than 2 cells, GitHub leaves out the rest")
    ]


def test_width_of_a_table(make):
    cells = {
        "a" * 40: True,
        "aaaa " * 20: False,
        "aaaa-" * 20: False,
        "aaaa<br>" * 20: False,
        "a/" * 30: True,  # Chromium does not break a line after a slash
        "`" + "a" * 40 + "`": True,
        "**aaaa** " * 10: False,
        "**" + "a" * 20 + "**" + "`" + "a" * 20 + "`": True,  # one word in two fonts
    }
    for cell, wide in cells.items():
        assert bool(found(make({"README.md": TABLE + f"| {cell} | 2 |"}), "wide-table")) is wide, cell


def test_table_that_is_only_described(make):
    assert found(make({"README.md": "```\n| a | b |\n|---|\n```"})) == []


def test_pictures_that_only_one_language_shows(make):
    files = {"README.md": "![a](a.png)", "README.pl.md": "![b](b.png)", "a.png": picture(), "b.png": picture()}
    assert {(f, m) for _, f, _, m in found(make(files))} == {
        ("README.pl.md", "a.png is shown in README.md, line 1, and not here"),
        ("README.pl.md", "b.png is not shown in README.md"),
    }


def test_translated_picture_and_badge_are_the_same(make):
    badge = "![x](https://img.shields.io/badge/{}-MIT-blue)"
    files = {
        "README.md": badge.format("licence") + " ![a](a.png)",
        "README.pl.md": badge.format("licencja") + " ![a](a.pl.png)",
        "a.png": picture(),
        "a.pl.png": picture(),
    }
    assert found(make(files)) == []


def test_small_numbers_may_be_words(make):
    files = {"README.md": "3 cups, on 27.12.2026", "README.pl.md": "trzy kubki, 27 grudnia"}
    assert found(make(files)) == [
        ("languages-numbers", "README.pl.md", 1, "27 is not in the same section of README.md")
    ]


def test_bold_number_in_percent_and_rounded(make):
    results = json.dumps({"share": 0.87123, "bytes": 4_348_000, "text": "12 of 5000"})
    text = "**87.1** % of **4.35** MB, **5000** cups, **5** pots, `**99**`"
    assert found(make({"README.md": text, "results.json": results})) == []


@pytest.mark.parametrize(
    ("written", "value", "same"),
    [
        ("24.5", 24.4871, True),
        ("24.5", 24.56, False),
        ("24,5", 24.5, True),
        ("24", 24.4871, True),
        ("1,995,003", 1995003, True),
        ("1 995 003", 1995004, False),
    ],
)
def test_rounding(make, written, value, same):
    claims = [{"text": "{} cups", "value": "cups"}]
    repo = make({"README.md": f"for {written} cups", "results.json": json.dumps({"cups": value})}, claims=claims)
    assert (found(repo, "claim") == []) is same


def test_claim_over_two_lines(make):
    claims = [{"text": "it found **{}** of the cups", "value": "cups"}]
    text = "Tea\n\nIn the kitchen it\nfound **87** of\nthe cups"
    hits = found(make({"README.md": text, "results.json": '{"cups": 84}'}, claims=claims))
    assert hits == [("claim", "README.md", 4, "87 is written here, results.json says 84 (cups)")]


def test_claim_that_checks_nothing(make):
    settings = {"claims": [{"text": "{} cups", "value": "cups"}, {"text": "{} pots", "value": "pots"}]}
    repo = make({"README.md": "Tea for 20 pots", "results.json": '{"cups": 1}'}, **settings)
    assert [m for _, _, _, m in found(repo, "claim")] == [
        'no README contains "{} cups", the claim checks nothing',
        "results.json has no number pots",
    ]


def test_position_in_a_film(make):
    def box(name: bytes, content: bytes) -> bytes:
        return struct.pack(">I4s", len(content) + 8, name) + content

    place = box(b"moov", box(b"udta", box(b"\xa9xyz", b"\0\x12\x15\xc7+10.5000+020.2500/")))
    start = box(b"ftyp", b"qt  \0\0\0\0")
    assert found(make({"README.md": "x", "a.mov": start + box(b"mdat", b"\0" * 50) + place}), "position")
    hidden = start + box(b"mdat", b"\xa9xyz+10.5000+020.2500/")  # these bytes are a picture, not metadata
    assert not found(make({"README.md": "x", "a.mov": hidden}), "position")


def test_private_words_are_not_repeated(make):
    files = {"README.md": "Dr. Tea and 77-88", "../list.txt": "# names\nre:\\d\\d-\\d\\d\nDr. Tea\n"}
    hits = found(make(files, untracked=("../list.txt",), words="../list.txt"))
    assert [m for _, _, _, m in hits] == [
        "contains the word from line 2 of the private list",
        "contains the word from line 3 of the private list",
    ]


def test_exceptions(make):
    text = "[a](x.md)\n\n<!-- readme-check: ignore dead-link -->\n[b](y.md)\n\n[c](z.md)"
    assert [m for _, _, _, m in found(make({"README.md": text}, ignore=["dead-link: z.md"]))] == ["x.md does not exist"]
    assert found(make({"README.md": text}, ignore=["dead-link"])) == []


def test_names_of_readme_files(make):
    names = (
        "Readme.md",
        "README.pl.md",
        "readme-de.md",
        "README_zh-CN.md",
        "README.js.md",
        ".github/README.md",
        "a.md",
    )
    repo = make(dict.fromkeys(names, "# Tea"))
    assert {d.name for d in repo.documents} == set(names) - {"a.md"}
    assert [(a.name, b.name) for a, b in pairs(repo)] == [
        ("Readme.md", n) for n in ("README.pl.md", "readme-de.md", "README_zh-CN.md")
    ]


def test_language_with_a_heading_less(make):
    repo = make({"README.md": "# Tea\n\n## Green\n\n### China", "README.pl.md": "# Herbata\n\n## Zielona\n"})
    assert [m for _, _, _, m in found(repo)] == [
        'there is no heading 3, in README.md it is "China" (2 headings here, 3 there)'
    ]


def test_decoration_needs_no_description(make):
    text = (
        '<img src="a.png" alt=""> Tea\n\n<a href="#tea"><img src="a.png" alt=""></a>\n\n<a href="#tea">b</a>\n'
        '<img src="a.png" alt="">\n\n![](a.png)\n\n# Tea\n\n<a href="#tea"><img src="a.png" alt=""> Tea</a>\n'
        '<a href="#tea" aria-label="Tea"><img src="a.png" alt=""></a>'
    )
    assert [line for _, _, line, _ in found(make({"README.md": text, "a.png": picture()}), "no-alt")] == [3, 8]


def test_home_folders_of_nobody(make):
    windows = "C:\\Us" + "ers\\Public\\tea"  # in two pieces like HOME above
    text = f"/home/user/tea /Users/runner/tea https://example.com/home/anna {windows} `/home/<you>/tea`"
    assert found(make({"README.md": text})) == []
    assert [line for _, _, line, _ in found(make({"README.md": f"a\n`{HOME}/x`\nfile://{HOME}"}))] == [2, 3]


def test_film_uploaded_to_github(make):
    text = '<video src="https://github.com/user-attachments/assets/1"></video>\n\n<video src="tea.mp4"></video>'
    assert [(line, m) for _, _, line, m in found(make({"README.md": text}))] == [(3, "GitHub removes <video>")]


def test_placeholder_that_disappears(make):
    assert found(make({"README.md": "Write <name> or `<name>`"})) == [
        ("dropped-html", "README.md", 1, "GitHub removes <name>")
    ]


def test_what_was_meant(make):
    files = ("docs/setup.md", "docs/banner.webp", "old/notes.md")
    text = "[a](docs/setpu.md) [b](docs/filter.webp) [c](docs/notes.md)"
    assert [m for _, _, _, m in found(make({"README.md": text, **dict.fromkeys(files, "x")}))] == [
        "docs/setpu.md does not exist, did you mean docs/setup.md?",
        "docs/filter.webp does not exist",
        "docs/notes.md does not exist, did you mean old/notes.md?",
    ]


def test_numbers_that_are_names(make):
    text = "**AES-128**, **a 128-bit key**, **SO-101**, **v2.17**, **1.2.3**, **3D**,\nfrom **40-50** cups"
    assert [m for _, _, _, m in found(make({"README.md": text, "results.json": '{"cups": 40}'}))] == [
        "50 is not in results.json"
    ]


def test_a_small_line_below_large_ones_is_fine(make):
    im = Image.new("RGB", (1000, 520), "white")
    for i, size in enumerate([28] * 5 + [14] * 2):
        font = ImageFont.load_default(size)
        ImageDraw.Draw(im).text((20, 20 + 70 * i), "How many cups of tea fit into a day", font=font, fill="black")
    out = BytesIO()
    im.save(out, "PNG")
    assert found(make({"README.md": "![cups](a.png)", "a.png": out.getvalue()}), "small-letters") == []


def test_readme_that_is_a_link_to_another_file(make):
    repo = make({"packages/tea/README.md": "![a cup](cup.png)", "cup.png": picture()})
    (repo.root / "README.md").symlink_to("packages/tea/README.md")
    assert [d.name for d in Repo(repo.root, repo.config).documents] == ["README.md"]
    assert found(Repo(repo.root, repo.config)) == []
    assert main([str(repo.root / "README.md")]) == 0
    assert main([str(repo.root / "packages/tea/README.md")]) == 1


def test_picture_that_cannot_be_opened(make):
    text = "![a](a.png)\n![b](b.svg)\n![c](c.png)\n![d](d.png)"
    lfs = "version https://git-lfs.github.com/spec/v1\noid sha256:0\nsize 9\n"
    files = {
        "a.png": "<html>404</html>",
        "b.svg": '<svg width="9" viewBox="0 0 0 0"/>',
        "c.png": lfs,
        "d.png": picture(),
    }
    assert found(make({"README.md": text, **files})) == [
        ("missing-picture", "README.md", 1, "a.png cannot be opened as a picture"),
        ("missing-picture", "README.md", 2, "b.svg cannot be opened as a picture"),
    ]


def test_a_postscript_program_is_no_picture(make):
    program = "%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 400 200\n%%EndComments\n(tea) print\nshowpage\n"
    assert found(make({"README.md": "![a](a.png)", "a.png": program})) == [  # Pillow would let Ghostscript run it
        ("missing-picture", "README.md", 1, "a.png cannot be opened as a picture")
    ]


def test_nothing_outside_of_the_repository_is_opened(make):
    repo = make({"README.md": "![a](../big.png)", "../big.png": noise(3000)}, untracked=("../big.png",))
    assert [m for _, _, _, m in found(repo)] == ["../big.png leaves the repository"]
    (repo.root / "README.pl.md").symlink_to("../big.png")
    assert [d.name for d in Repo(repo.root, repo.config).documents] == ["README.md"]


def test_links_that_lead_out_of_the_repository(make):
    text = "![a](a.jpg)\n[b](b.md#tea) **5** cups"
    repo = make({"README.md": text}, claims=[{"text": "**{}** cups", "value": "cups"}])
    for name, content in {"a.jpg": gps(), "b.md": "# Tea time", "results.json": '{"cups": 84}'}.items():
        (repo.root.parent / name).write_bytes(content if isinstance(content, bytes) else content.encode())
        (repo.root / name).symlink_to(f"../{name}")
    subprocess.run(["git", "-C", str(repo.root), "add", "."], check=True)
    assert found(Repo(repo.root, repo.config)) == [
        ("claim", "README.md", 1, "results.json has no number cups"),
        ("missing-picture", "README.md", 1, "a.jpg is a link that leaves the repository"),
        ("dead-link", "README.md", 2, "b.md#tea is a link that leaves the repository"),
    ]


def test_names_that_are_too_long(make):
    text = f"![a]({'a' * 300}.png)\n[b]({'b' * 300}.md#c)"
    assert [(rule, line) for rule, _, line, _ in found(make({"README.md": text}))] == [
        ("missing-picture", 1),
        ("dead-link", 2),
    ]


def test_byte_order_mark_is_no_text(make):
    assert found(make({"README.md": "\ufeff# Tea\n\n[a](#tea)"})) == []


def test_commas_in_an_address(make):
    text = '<picture><source srcset="https://example.com/w_1,h_2/a.png 2x, a.png"><img src="a.png" alt="a"></picture>'
    assert found(make({"README.md": text, "a.png": picture()})) == []


def test_link_in_git_to_a_file_that_is_not(make):
    repo = make({"README.md": "![a](a.png)", "private.png": picture()}, untracked=("private.png",))
    for name in ("a.png", "README.pl.md"):
        (repo.root / name).symlink_to("private.png")
        subprocess.run(["git", "-C", str(repo.root), "add", name], check=True)
    assert found(Repo(repo.root, repo.config)) == [
        ("missing-picture", "README.md", 1, "a.png exists on this computer, but is not in git")
    ]


def test_a_comment_full_of_spaces_takes_no_time(make):
    start = time.process_time()
    assert found(make({"README.md": "<!-- readme-check: ignore" + " " * 3000})) == []
    assert time.process_time() - start < 3
