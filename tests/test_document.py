"""Everything gets the right line, no matter if it was written in Markdown or in HTML."""

from readme_check.document import Document

SOURCE = """\
<h1 align="center">
  Tea timer
</h1>

First line,
second with a [link](a.md) and
an ![icon](i.png) and <a href="b.md">another</a>.

[![badge](c.svg)](ci.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="dark.png 1x, dark2.png 2x">
  <img src="light.png" alt="A timer" width="400">
</picture>

## Table

| Tea | Minutes |
|---|---|
| **Green** | 2 |
| [Black](d.md) | 4 |

```python
print("[no](link.md)")
```

- [ ] one
- two
  with [e](e.md)

<a name="old-place"></a>
Text[^1]

[^1]: A note with [f](f.md)
"""


def test_lines():
    doc = Document(SOURCE)
    assert [(x.href, x.line) for x in doc.links] == [
        ("a.md", 6), ("b.md", 7), ("ci.md", 9), ("d.md", 21), ("e.md", 29), ("f.md", 34),
    ]  # fmt: skip
    assert [(x.src, x.line, x.alt) for x in doc.images] == [
        ("i.png", 7, "icon"), ("c.svg", 9, "badge"), ("light.png", 13, "A timer"),
    ]  # fmt: skip
    assert [(h.level, h.text, h.slug, h.line) for h in doc.headings] == [
        (1, "Tea timer", "tea-timer", 1), (2, "Table", "table", 16),
    ]  # fmt: skip


def test_picture_with_sources():
    image = Document(SOURCE).images[2]
    assert image.width == "400"
    assert [(a, line) for a, line, _ in image.sources] == [("dark.png", 12), ("dark2.png", 12)]


def test_table_code_anchor():
    doc = Document(SOURCE)
    assert doc.tables[0].rows == [["Tea", "Minutes"], ["Green", "2"], ["Black", "4"]]
    assert doc.tables[0].line == 18
    assert doc.code_blocks == [(23, "python")]
    assert "old-place" in doc.anchors


def test_bold_text_and_sections():
    doc = Document("**1** a\n\n# H\n\n<b>2</b> `3`\n")
    seen = {t.text: t for t in doc.texts}
    assert (seen["1"].bold, seen["1"].section) == (True, 0)
    assert (seen["2"].bold, seen["2"].section, seen["2"].line) == (True, 1, 5)
    assert seen["3"].code


def test_heading_with_a_picture_in_it():
    doc = Document('# <img src="logo.png" alt="logo"> Tea\n')
    assert doc.headings[0].slug == "tea"
    assert doc.images[0].alt == "logo"


def test_a_tag_over_two_lines():
    doc = Document('Text <a\n  href="a.md">b</a> and\n[c](d.md)')
    assert [(x.href, x.line) for x in doc.links] == [("a.md", 1), ("d.md", 3)]
