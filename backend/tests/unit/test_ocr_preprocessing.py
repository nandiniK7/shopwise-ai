"""Preprocessing pipeline gray-autocontrast-upscale-binarize-v1."""

from __future__ import annotations

import hashlib

from PIL import Image, ImageDraw

from app.ocr.preprocessing import PIPELINE_ID, otsu_threshold, preprocess


def text_image(size: tuple[int, int], *, background: int = 200, ink: int = 120) -> Image.Image:
    """Low-contrast grey-on-grey text, like a dim phone photo."""
    image = Image.new("L", size, background)
    ImageDraw.Draw(image).text((5, 5), "Aashirvaad atta 5kg", fill=ink)
    return image


def test_pipeline_identifier() -> None:
    assert PIPELINE_ID == "gray-autocontrast-upscale-binarize-v1"


def test_output_is_pure_black_and_white_grayscale() -> None:
    result = preprocess(text_image((800, 300)).convert("RGB"))
    assert result.mode == "L"
    assert set(result.get_flattened_data()) <= {0, 255}
    assert set(result.get_flattened_data()) == {0, 255}  # both ink and paper survive


def test_low_contrast_text_becomes_black_on_white() -> None:
    result = preprocess(text_image((800, 300), background=180, ink=150))
    histogram = result.histogram()
    assert histogram[255] > histogram[0]  # mostly paper
    assert histogram[0] > 0  # the faint text was kept


def test_small_images_are_upscaled_large_ones_downscaled() -> None:
    assert preprocess(text_image((400, 200))).size == (1200, 600)  # capped at 3x
    assert preprocess(text_image((1000, 500))).size == (1600, 800)
    assert preprocess(text_image((2000, 1000))).size == (2000, 1000)  # untouched
    assert preprocess(text_image((8000, 2000))).size == (4000, 1000)


def test_transparent_background_becomes_white_not_black() -> None:
    image = Image.new("RGBA", (300, 100), (0, 0, 0, 0))  # fully transparent
    ImageDraw.Draw(image).text((5, 5), "salt", fill=(0, 0, 0, 255))
    result = preprocess(image)
    assert result.histogram()[255] > result.histogram()[0]


def test_pipeline_is_deterministic() -> None:
    def digest() -> str:
        return hashlib.sha256(preprocess(text_image((640, 240))).tobytes()).hexdigest()

    assert digest() == digest()


def test_otsu_threshold_separates_two_peaks() -> None:
    histogram = [0] * 256
    histogram[40] = 500
    histogram[210] = 500
    assert 40 <= otsu_threshold(histogram) < 210
    assert otsu_threshold([0] * 256) == 128  # empty image: neutral default
