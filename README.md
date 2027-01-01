**English** | [Polski](README.pl.md)

# readme-check

<img src="docs/assets/banner.webp" width="838" alt="A desktop from 1995. In a browser window a README scrolls by. A magnifying glass stops at a wrong number, at two dead links, at a picture that is missing and at one without a description. A yellow note says each time what is wrong, and the list on the left grows. At the end the repaired page is shown and nothing is found">

[![CI](https://github.com/hapole0n/readme-check/actions/workflows/ci.yml/badge.svg)](https://github.com/hapole0n/readme-check/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-000080)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-008080)](pyproject.toml)

readme-check shows a README the way GitHub shows it and lists what is broken in it: the line, the reason and often what was
meant. In 49 well-known repositories it reported **330** things. Every one was read, and **3** were false alarms.

## Your own README in one minute

You need Python 3.11 or newer and git. A browser is not needed.

```bash
pip install git+https://github.com/hapole0n/readme-check
cd your-repository
readme-check
```

The page in the film is [`examples/broken`](examples/broken/README.md). It has 25 lines, and this is the answer:

```text
README.md
    3  error    claim                87 is written here, results.json says 84 (found)
    3  warning  languages-numbers    87 is not in the same section of README.pl.md
    4  error    dead-anchor          no heading #result, did you mean #results?
    4  error    dead-link            docs/setpu.md does not exist, did you mean docs/setup.md?
    6  error    missing-picture      docs/Beans.jpg differs from docs/beans.jpg in upper and lower case, GitHub makes a difference
    8  warning  heading-skip         "How it works" has level 3 after level 1
   11  warning  markdown-in-html     Markdown is not read inside HTML: put an empty line after the tag, and take <div>, a <p> ends there
   14  warning  no-alt               docs/found.jpg has no alt text
   16  warning  empty-start          docs/counting.webp begins with an empty frame
   20  hint     wide-table           the table needs about 475 px, a phone has 358
   25  hint     small-letters        text in docs/chart.png is about 2.7 px high on a phone, the limit is 6

README.pl.md
    1  warning  languages-structure  chart.png is shown in README.md, line 25, and not here
    8  warning  languages-structure  "Jak to działa" has level 2, "How it works" in README.md has level 3

4 errors, 7 warnings, 2 hints
```

![The first part of the page before and after the repair. On the left frames around a wrong number, two dead links, a missing picture, a heading, two asterisks, a picture without a description and an empty animation, on the right the same page without mistakes](docs/assets/before-after.png)

The exit code is 1 when there are errors, with `--strict` also for warnings, and 2 when the program itself could not work.
`readme-check --html report.html` writes the same as a page. A click on a finding leads to its place:

![The report: on the left the findings in three colours, on the right the page with frames around a dead link, a missing picture and a heading](docs/assets/report.png)

## What your readers see

```bash
pip install "readme-check[pictures] @ git+https://github.com/hapole0n/readme-check"
playwright install chromium
readme-check --pictures out
```

<!-- readme-check: ignore small-letters -->
![The same README on a computer, light, and on a phone, dark. Both scroll from the first line to the last](docs/assets/phones.webp)

This photographs every README as the page of a repository, as the page of a single file and on a phone, light and dark. Alerts,
task lists, tables, footnotes and `<picture>` with a dark version are drawn too, close to GitHub but not the same: alerts have
no icon, for example. HTML that GitHub removes is removed here too, so no script from a README runs. A picture that is not in
git is missing here as well, although it lies on your computer.

The browser loads pictures from other servers, here and when you open the report. Apart from that the program uses the network
only with `--online`.

## What it checks

- **Links**: files that are not in git, names that differ in upper and lower case (works on a Mac, not on GitHub), headings that do not
  exist, here or in another file. With `--online` also addresses on other servers.
- **Pictures**: missing or damaged, without a description, too heavy, a film written like a picture, letters that are too small on a phone,
  animations that begin with an empty frame, last less than two seconds or play only once.
- **The page**: headings that skip a level, tables wider than a phone, tables that are shown as text, cells that GitHub leaves out, HTML
  that it removes, Markdown inside HTML.
- **Languages**: `README.md` against `README.pl.md`, `README-de.md` or `README_zh-CN.md`: the same headings, pictures, tables, blocks of
  code and numbers. 24.5 and 24,5 are the same number.
- **Numbers**: sentences that have to agree with `results.json`, and bold numbers that it does not contain.
- **Private things**: coordinates, names and serial numbers in photos and films, paths of home folders, words from your own list.

`readme-check --rules` prints all 26 rules with their level.

Settings are in `.readme-check.toml`, or in `pyproject.toml` under `[tool.readme-check]`:

```toml
max-picture-mb = 10
smallest-letters = 6           # pixels on a phone
words = "~/private-words.txt"  # one per line. A message gives the number of the line, not the word
avoid = ["TODO"]
ignore = ["wide-table: README.pl.md"]

[[claims]]                     # this sentence and results.json have to agree
text = "it found **{}** beans"
value = "beans.found"
```

For a single exception write `<!-- readme-check: ignore no-alt -->` on the line above it.

## On every push

```yaml
- uses: actions/checkout@v7
- uses: hapole0n/readme-check@v0.1.0
  with:
    arguments: --strict
```

The findings then stand next to the lines of the pull request. GitHub shows only a few of them there, all are in the summary of
the run. The action needs a runner with Linux or macOS and Python 3.11 or newer, `ubuntu-22.04` has an older one. This repository
[checks itself](.github/workflows/ci.yml) in this way, and the main numbers of this page are compared with
[`results.json`](results.json).

## How it finds letters that are too small

A chart that is easy to read on a monitor gets 358 pixels on a phone. The program finds out how high its letters are then. It
does not read them, so it needs no model and no large library.

![A chart on a phone, then a part of it four times larger. Blue boxes appear around the letters, then a red line under them and the size of the font: 2.5 pixels, the limit is 6](docs/assets/letters.webp)

1. A shape is a connected place that is darker or brighter than its surroundings, by 40 of 255 levels.
2. The inside of an `o` is a shape too. One or two shapes in a box as narrow as a letter are left out.
3. Eight or more shapes of similar height that stand on one line with small gaps are text. If all have the same width, it is a
   pattern. Numbers on an axis stand far apart, so groups of digits with the same height are joined.
4. Small letters are about half as high as the size of the font, digits are a little higher. That gives the size.

In 56 drawings, four fonts in sizes from 10 to 44 pixels, dark on white and white on blue, it found the text 54 times. The size
was off by 2.7 % in the median and by 13 % in the worst case. Bold letters of 10 pixels were not found, they touch each other.

## Results

**Other people's repositories.** Two lists were made from the 146 repositories behind 147 popular npm packages. With the first
one the rules were corrected. The second one, 49 repositories, was read once, when the rules were finished. Only the width of
tables had been adjusted on some of the same pages. Of its 330 findings 199 are pictures without a description, 117 of them
pictures of sponsors, and 77 are links that a bot writes into lists of contributors and that lead nowhere, all in two
repositories. The other 54 include a code of conduct that does not exist, a film that begins with an empty frame and 4 photos
with coordinates.

All findings are in [`tools/public_findings.csv`](tools/public_findings.csv), those of the first list in
[`tools/public_findings_first.csv`](tools/public_findings_first.csv), with commit and verdict, so that the count can be checked.
They do not rate these projects, most of them are small things. Where private data was found, the place is not given.

![Bar chart: findings in 49 public repositories by rule, false alarms in red](docs/assets/findings.png)

False alarms: all three were among the 5 reports about missing files. One README was a symbolic link, and its picture lay beside
the link. Two addresses begin with `/OWNER/NAME/blob/`. Perhaps GitHub accepts them, that was not tested, so they count as
false. Both kinds were corrected after the count.

**My own repositories.** 25 of them had been reviewed before this program looked at them. There was no dead link and no missing
picture left, but 154 pictures have letters below 6 pixels on a phone, and 66 tables are wider than its screen.

| Question | Answer |
|---|---|
| Is it the page that GitHub shows? | GitHub publishes its parser, cmark-gfm. For 108 of 113 README files of npm packages both give the same page, 94,690 tags and words were compared. In the other 5 an address stands directly after a quotation mark or `<`, GitHub makes a link of it, this program does not |
| Do the names of headings agree? | 2,256 of 2,256 are the same as those of github-slugger |
| Is a table too wide for a phone? | Without a browser the width is estimated. In the public repositories Chromium drew 71 tables and 30 were too wide. The estimate found 29 of them and gave no false alarm. With `--pictures` the browser measures |
| How long does it take? | 0.02 seconds of processor time for a public repository in the median, one to three seconds with many films |

The numbers come from `tools/` and are stored in [`results.json`](results.json). The estimate for tables was adjusted on 291
tables, and some of them are also in these repositories.

## What went wrong and what I changed

| What went wrong | Now |
|---|---|
| Only `README.md` was looked for. The first repository on the list, Express, has a `Readme.md` | Upper and lower case do not matter, as on GitHub |
| A heading with `m²` got the wrong name: `\w` in Python keeps the small 2, GitHub drops it. With the invisible sign after an emoji it is the other way round | The rule goes by Unicode categories. It was compared with github-slugger for every character up to U+1FFFF, only signs newer than that library differ, and circled letters |
| The inside of `o` and `e` was counted as a letter, a font of 44 pixels came out as 23 | Shapes inside a letter are left out |
| Short words in a typewriter font were taken for digits, the size was up to 29 % too small | Digits have no high letters among them |
| Pictures in tables were added to their width, but a browser makes them smaller. Code was measured like text | 108 instead of 75 of the 111 wide tables are found |
| `alt=""` was reported, although it says that a picture is decoration | Only when the picture is all that a link contains |
| `filter.webp` is missing, did you mean `banner.webp`: the path before the name was the same | Only names are compared, in the same folder |
| A picture of 7 kB was called too large because of its 1080 pixels | Only files above 100 kB |
| Raw HTML was cleaned with search and replace. A README of somebody else could run a script in the report | It is parsed and written again, and the page itself forbids scripts |

## Limits

- The preview was not compared with a photograph of github.com. The style is that of
  [github-markdown-css](https://github.com/sindresorhus/github-markdown-css), the widths of 838, 948 and 358 pixels are assumed.
- Diagrams, maps and formulas are shown as a box or as text, code has no colours, `:rocket:` stays a word. A link to an HTML or SVG
  file does nothing in the report, because a browser would run the scripts in that file.
- Links to headings with capital letters are only a hint. Whether GitHub forgives them was not tested.
- Letters that touch each other, handwriting and text that runs upwards are not found in pictures. Above 40 million pixels the
  program does not look for letters.
- Metadata means EXIF, XMP and text in pictures, and the header of films. For photos that must not give anything away, use exiftool.
- Private words are looked for in the text files as they are now, not in the history of git, in PDF or in Office files.
- A picture that cannot be opened is reported, one that is cut off in the middle is not.
- The tests passed on Linux with Python 3.11 and 3.13 and with Chromium. Windows and macOS were not tried.

Ideas for later: a hook for pre-commit, contrast of text in pictures, colours in code, a comparison with the last release.

## Structure

```text
src/readme_check/   document (reads a README), github (parser, anchors), rules/, media/ (pictures, films, letters),
                    page (preview), report, browser, online, cli
examples/           one README with ten mistakes, and the same one repaired
tests/              184 tests: a small repository for every mistake, and the same one without it
tools/              the measurements and the films of this page
```

```bash
git clone https://github.com/hapole0n/readme-check && cd readme-check
pip install -e ".[dev]"
pytest && ruff check .
```

## About

The program comes from the work on my other repositories in December 2026: each of them has a README in two languages with films
and photos, and the same mistakes came back. The bean counter in the examples is invented, its photo is calculated.

The films of this page are in the [release](https://github.com/hapole0n/readme-check/releases/latest) as MP4.

Licence: [MIT](LICENSE). The stylesheet of the preview is by Sindre Sorhus, [MIT](src/readme_check/css/LICENSE). The fonts in
`tools/style/fonts` are under the SIL Open Font License. This project has no connection with GitHub.

Oleh Kropyva, Lublin, mail@kropyva.com