"""Durations against Pillow, sizes of letters against the font that drew them."""

import struct
import warnings
import zlib
from io import BytesIO

import pytest
from conftest import film, page_of_text, picture
from PIL import Image, ImageDraw, ImageFile, ImageFont

from readme_check import media
from readme_check.media.containers import clock

TIMES = [100, 250, 40, 1210]


@pytest.mark.parametrize("kind", ["GIF", "WEBP", "PNG", "AVIF"])
def test_duration_without_decoding(tmp_path, kind):
    path = tmp_path / f"a.{kind.lower()}"
    path.write_bytes(film(TIMES, kind))
    facts = clock(path)
    assert facts.frames == len(TIMES)
    assert facts.seconds == pytest.approx(sum(TIMES) / 1000, abs=0.01)
    assert facts.loops


def test_the_duration_is_the_one_that_pillow_reads(tmp_path):
    path = tmp_path / "a.webp"
    path.write_bytes(film([70] * 9, "WEBP"))
    with Image.open(path) as im:
        total = 0
        for i in range(im.n_frames):
            im.seek(i)
            im.load()
            total += im.info["duration"]
    assert clock(path).seconds == pytest.approx(total / 1000)


@pytest.mark.parametrize("kind", ["GIF", "WEBP", "PNG"])
def test_an_animation_that_plays_only_once(tmp_path, kind):
    path = tmp_path / f"a.{kind.lower()}"
    path.write_bytes(film([500] * 4, kind, loop=None if kind == "GIF" else 1))
    assert clock(path).loops is False


def test_gif_without_delay_is_slow_in_a_browser(tmp_path):
    (tmp_path / "a.gif").write_bytes(film([0] * 5))
    assert clock(tmp_path / "a.gif").seconds == pytest.approx(0.5)


def test_chunks_of_odd_length_have_a_byte_more(tmp_path):
    def chunk(name: bytes, content: bytes) -> bytes:
        return name + struct.pack("<I", len(content)) + content + b"\0" * (len(content) % 2)

    frame = chunk(b"ANMF", b"\0" * 12 + (1500).to_bytes(3, "little") + b"\0")
    parts = chunk(b"VP8X", b"\0" * 10) + chunk(b"ANIM", b"\0" * 6) + chunk(b"XMP ", b"odd") + frame + frame
    (tmp_path / "a.webp").write_bytes(b"RIFF" + struct.pack("<I", len(parts) + 4) + b"WEBP" + parts)
    facts = clock(tmp_path / "a.webp")
    assert (facts.frames, facts.seconds, facts.loops) == (2, 3.0, True)


def test_files_that_do_not_move_or_are_broken(tmp_path):
    for name, content in {
        "a.png": picture(),
        "b.gif": film([100] * 3)[:40],
        "c.webp": b"RIFF\0",
        "d.txt": b"Tea",
    }.items():
        (tmp_path / name).write_bytes(content)
        assert clock(tmp_path / name) is None
    assert media.measure(tmp_path / "d.txt") is None


def test_size_of_a_photo_that_lies_on_its_side(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6
    (tmp_path / "a.jpg").write_bytes(picture(400, 200, "JPEG", exif=exif))
    size = media.measure(tmp_path / "a.jpg")
    assert (size.width, size.height) == (200, 400)


@pytest.mark.parametrize(
    ("head", "size"),
    [
        ('width="120" height="60"', (120, 60)),
        ('viewBox="0 0 300 150"', (300, 150)),
        ('width="100" viewBox="0 0 300 150"', (100, 50)),
        ('width="100%" viewBox="0 0 300 150" stroke-width="7"', (300, 150)),
    ],
)
def test_size_of_an_svg(tmp_path, head, size):
    (tmp_path / "a.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {head}></svg>')
    facts = media.measure(tmp_path / "a.svg")
    assert (facts.width, facts.height) == size


@pytest.mark.parametrize("size", [10, 12, 14, 18, 24, 32, 44])
def test_font_size(tmp_path, size):
    (tmp_path / "a.png").write_bytes(page_of_text(size))
    sizes = media.font_sizes(tmp_path / "a.png", 1000)
    assert len(sizes) >= 4
    assert sizes == pytest.approx([size] * len(sizes), rel=0.12)


def test_the_inside_of_letters_is_no_letter(tmp_path):
    im = Image.new("RGB", (1600, 220), "white")
    for y in (20, 110):
        ImageDraw.Draw(im).text((20, y), "good food book moon door pool", font=ImageFont.load_default(44), fill="black")
    im.save(tmp_path / "a.png")
    assert media.font_sizes(tmp_path / "a.png", 1600) == pytest.approx([44, 44], rel=0.12)


def test_letters_with_wide_gaps(tmp_path):
    im = Image.new("RGB", (1500, 200), "white")
    for y in (20, 100):
        ImageDraw.Draw(im).text((20, y), " ".join("the quick brown fox"), font=ImageFont.load_default(24), fill="black")
    im.save(tmp_path / "a.png")
    assert media.font_sizes(tmp_path / "a.png", 1500) == pytest.approx([24, 24], rel=0.12)


def test_font_size_when_the_picture_is_shown_smaller(tmp_path):
    (tmp_path / "a.png").write_bytes(page_of_text(24))
    assert media.font_sizes(tmp_path / "a.png", 500)[0] == pytest.approx(12, rel=0.12)


def test_font_size_of_an_animation_that_begins_without_text(tmp_path):
    with Image.open(BytesIO(page_of_text(20))) as im:
        empty = Image.new("RGB", im.size, "white")
        empty.save(tmp_path / "a.gif", save_all=True, append_images=[im.convert("RGB")] * 9, duration=100)
    assert media.font_sizes(tmp_path / "a.gif", 1000)[0] == pytest.approx(20, rel=0.12)


def test_a_huge_picture_is_measured_and_not_decoded(tmp_path, monkeypatch):
    def chunk(name: bytes, content: bytes) -> bytes:
        return struct.pack(">I", len(content)) + name + content + struct.pack(">I", zlib.crc32(name + content))

    head = chunk(b"IHDR", struct.pack(">IIBBBBB", 16_000, 16_000, 8, 2, 0, 0, 0))  # Pillow alone refuses this size
    path, decoded = tmp_path / "a.png", []
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + head + chunk(b"IDAT", b"") + chunk(b"IEND", b""))
    monkeypatch.setattr(ImageFile.ImageFile, "load", lambda im: decoded.append(im.size))
    assert media.measure(path) == media.Picture(16_000, 16_000)
    assert media.font_sizes(path, 358) == [] and media.metadata(path) == media.Metadata()
    assert decoded == []


def test_pictures_without_text(tmp_path):
    im = Image.effect_mandelbrot((600, 400), (-2, -1.2, 1, 1.2), 60)
    im.save(tmp_path / "a.png")
    (tmp_path / "b.png").write_bytes(picture(900, 400))
    assert media.font_sizes(tmp_path / "a.png", 600) == []
    assert media.font_sizes(tmp_path / "b.png", 900) == []


def test_font_size_in_an_svg(tmp_path):
    source = (
        '<svg viewBox="0 0 716 100"><text font-size="12">a</text><text style="font-size:20px;fill:red">b</text></svg>'
    )
    (tmp_path / "a.svg").write_text(source)
    assert media.font_sizes(tmp_path / "a.svg", 358) == [6, 10]


def test_empty_gps_block_is_no_position(tmp_path):
    exif = Image.Exif()
    exif.get_ifd(0x8825).update({0: b"\2\3\0\0"})
    (tmp_path / "a.jpg").write_bytes(picture(kind="JPEG", exif=exif))
    assert not media.metadata(tmp_path / "a.jpg").position
    exif.get_ifd(0x8825).update({1: "N", 2: (0.0, 0.0, 0.0), 3: "E", 4: (0.0, 0.0, 0.0)})  # some cameras write zeros
    (tmp_path / "b.jpg").write_bytes(picture(kind="JPEG", exif=exif))
    assert not media.metadata(tmp_path / "b.jpg").position


def test_position_in_xmp(tmp_path):
    xmp = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:Description exif:GPSLatitude="10,30.0N"/></x:xmpmeta>'
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        (tmp_path / "a.webp").write_bytes(picture(kind="WEBP", xmp=xmp))
    assert media.metadata(tmp_path / "a.webp").position


def test_only_the_creator_in_xmp_is_a_name(tmp_path):
    for creator, people in (("<rdf:li>Anna</rdf:li>", ["dc:creator"]), ("", [])):
        xmp = f"<dc:creator>{creator}</dc:creator><dc:subject><rdf:li>tea</rdf:li></dc:subject>"
        (tmp_path / "a.webp").write_bytes(picture(kind="WEBP", xmp=xmp.encode()))
        assert media.metadata(tmp_path / "a.webp").people == people
