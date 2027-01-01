"""Anchors and HTML, with examples from the documentation of GitHub and from its published libraries."""

import re
from html import unescape

import pytest

from readme_check import github


@pytest.mark.parametrize(
    ("heading", "anchor"),
    [
        ("Sample Section", "sample-section"),
        (
            "This'll  be a Helpful Section About the Greek Letter Θ!",
            "thisll--be-a-helpful-section-about-the-greek-letter-θ",
        ),
        ("Set-up & run", "set-up--run"),
        ("What does `-x` do?", "what-does--x-do"),
        ("1.2.0 (2026-12-27)", "120-2026-12-27"),
        ("Zażółć gęślą jaźń", "zażółć-gęślą-jaźń"),
        ("snake_case stays", "snake_case-stays"),
        ("Area in m²", "area-in-m"),  # \w of Python would keep the ²
        ("⚙\ufe0f Settings", "\ufe0f-settings"),  # the gear goes, the invisible sign after it stays
        (":rocket: Start", "rocket-start"),
        ("नमस्ते", "नमस्ते"),  # accents that are characters of their own
    ],
)
def test_slug(heading, anchor):
    assert github.slug(heading) == anchor


def test_the_same_heading_again():
    names = github.Slugs()
    assert [names.add(x) for x in ("Run", "Run", "Run", "run 1", "Run-1")] == [
        "run",
        "run-1",
        "run-2",
        "run-1-1",
        "run-1-2",
    ]


def test_html_that_disappears():
    html = '<div style="color:red" align="center"><script>alert(1)</script><p class="x" onclick="y()">a</p></div>'
    assert github.clean(html) == '<div align="center"><p>a</p></div>'
    assert github.clean('<iframe src="x">inside</iframe><video src="a.mp4"></video>b') == "b"


def test_pictures_and_links_get_their_line():
    assert github.clean('<b>\n<img src="a.png">\n</b>', 10) == '<b>\n<img src="a.png" data-line="11">\n</b>'


def test_comments_leave_their_lines():
    assert github.clean('<!-- a\nb --><img src="c">', 1) == '\n<img src="c" data-line="2">'


def test_extensions():
    html = github.parser().render("~~a~~ www.example.com\n\n- [x] b\n\n> [!NOTE]\n> c\n\n|a|\n|-|\n|b|\n")
    for part in ("<s>a</s>", 'href="http://www.example.com"', 'type="checkbox"', "markdown-alert-note", "<table"):
        assert part in html


@pytest.mark.parametrize(
    "html",
    [
        '<img alt="<" src="a.png" onerror="bad()">',
        '<div>\n<img/src="a.png" onerror="bad()">\n</div>',
        '<div>\n<svg/onload="bad()"></svg>\n</div>',
        '<div>\n<iframe/src="file:///etc/hostname">\n</div>',
        '<div>\n<form/action="http://127.0.0.1/"><input/name="bad"></form>\n</div>',
        "<scr<script></script>ipt/x>bad()</script >",
        '<a href="javascript:bad()">a</a>',
        '<a href=" java&#115;cript:bad()">a</a>',
        '<a href="data:text/html,bad">a</a>',
        '<img srcset="a/b.png 2x, file:///etc/hostname 1x" src="a.png">',
        '<img srcset="https://example.com/b.png 2x,file:///etc/hostname 1x" src="a.png">',
        '<img srcset="a/ b/,file:///etc/hostname" src="a.png">',
        '<img name="querySelector" src="a.png">',
        '<table><tr><td background="file:///etc/hostname">a</td></tr></table>',
        '<table background="../a.png" data-line="7" data-finding="0"><tr><td>a</td></tr></table>',
    ],
)
def test_html_of_somebody_else_cannot_do_anything(html):
    page = unescape(github.parser().render(github.clean(html)))
    assert not re.search(r"<[^>]*(\son\w+=|script:|data:text)|<(svg|iframe|form|input|script)", page)
    assert not re.search(r"file:|name=|background|data-", page)


def test_addresses_that_stay():
    for address in (
        "https://example.com/a,b.png?c:d 1x,https://example.com/d.png 1.5x, e.png 3x",
        "a/b.png 300w,c.png 9w",
    ):
        assert github.clean(f'<source srcset="{address}">') == f'<source srcset="{address}">'
    html = '<a href="mailto:tea@example.com">&lt;a&#33; 1 &lt; 2</a> <a href="docs/a.md?b=c:d#e:f" name="g">h</a>'
    assert github.clean(html) == html


def test_addresses_of_srcset():
    assert list(github.sources(" a.png 1x,b.png  2x, https://example.com/w_1,h_2/c.png,")) == [
        ("a.png", "1x"),
        ("b.png", "2x"),
        ("https://example.com/w_1,h_2/c.png", ""),
    ]
