"""Image decoding and validation (app/ocr/image.py): all in memory, by content."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from app.ocr.image import UnprocessableImageError, UnsupportedImageError, decode_image
from tests.fakes import huge_png_header, image_bytes

MAX_PIXELS = 25_000_000


@pytest.mark.parametrize(
    ("fmt", "mime"), [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")]
)
def test_accepts_jpeg_png_and_webp_detected_from_content(fmt: str, mime: str) -> None:
    decoded = decode_image(image_bytes(fmt), max_pixels=MAX_PIXELS)
    assert decoded.mime_type == mime
    assert (decoded.width, decoded.height) == (400, 200)
    assert len(decoded.sha256) == 64


def test_hash_identifies_identical_uploads() -> None:
    data = image_bytes("PNG")
    assert (
        decode_image(data, max_pixels=MAX_PIXELS).sha256
        == decode_image(data, max_pixels=MAX_PIXELS).sha256
    )


@pytest.mark.parametrize(
    "data",
    [
        b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 200,  # a Windows .exe renamed to .jpg
        b"%PDF-1.7\n" + b"x" * 200,
        b"<svg xmlns='http://www.w3.org/2000/svg'></svg>",
        b"just some text",
    ],
    ids=["exe", "pdf", "svg", "text"],
)
def test_non_images_are_unsupported_whatever_they_are_called(data: bytes) -> None:
    with pytest.raises(UnsupportedImageError):
        decode_image(data, max_pixels=MAX_PIXELS)


@pytest.mark.parametrize("fmt", ["GIF", "BMP", "TIFF"])
def test_real_images_in_other_formats_are_unsupported(fmt: str) -> None:
    with pytest.raises(UnsupportedImageError, match="not supported"):
        decode_image(image_bytes(fmt), max_pixels=MAX_PIXELS)


def test_empty_file_is_unsupported() -> None:
    with pytest.raises(UnsupportedImageError, match="empty"):
        decode_image(b"", max_pixels=MAX_PIXELS)


def test_decompression_bomb_is_refused_from_the_header_alone() -> None:
    bomb = huge_png_header(30_000, 30_000)  # declares 900 megapixels
    assert len(bomb) < 10_000  # ...in a file of a few kilobytes
    with pytest.raises(UnprocessableImageError, match="too large"):
        decode_image(bomb, max_pixels=MAX_PIXELS)


def test_pixel_limit_is_exact() -> None:
    assert decode_image(image_bytes("PNG", (100, 100)), max_pixels=10_000).width == 100
    with pytest.raises(UnprocessableImageError):
        decode_image(image_bytes("PNG", (101, 100)), max_pixels=10_000)


def test_truncated_image_is_unprocessable() -> None:
    data = image_bytes("JPEG", (800, 800))
    with pytest.raises(UnprocessableImageError, match="damaged"):
        decode_image(data[: len(data) // 2], max_pixels=MAX_PIXELS)


@pytest.mark.parametrize(
    ("orientation", "size"),
    [(1, (400, 200)), (3, (400, 200)), (6, (200, 400)), (8, (200, 400))],
)
def test_exif_orientation_is_applied(orientation: int, size: tuple[int, int]) -> None:
    data = image_bytes("JPEG", (400, 200), exif_orientation=orientation)
    decoded = decode_image(data, max_pixels=MAX_PIXELS)
    assert decoded.image.size == size
    assert (decoded.width, decoded.height) == size  # stored as the user sees it


def test_exif_rotation_moves_the_content() -> None:
    # A black block in the top-left corner ends up top-right after a 90 deg turn (6).
    image = Image.new("RGB", (40, 20), "white")
    image.paste((0, 0, 0), (0, 0, 10, 10))
    exif = Image.Exif()
    exif[0x0112] = 6
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", exif=exif)
    rotated = decode_image(buffer.getvalue(), max_pixels=MAX_PIXELS).image.convert("L")
    assert rotated.size == (20, 40)
    assert rotated.getpixel((15, 5)) < 50  # dark, top-right
    assert rotated.getpixel((5, 5)) > 200  # white, top-left
