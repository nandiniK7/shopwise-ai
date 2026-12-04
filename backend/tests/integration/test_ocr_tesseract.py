"""Real-Tesseract tests (marker ``ocr``). Skipped when the binary is absent, and
reported as SKIPPED, never as passed. CI installs Tesseract, so they run there."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.ocr.engine import TesseractEngine
from app.ocr.image import decode_image
from app.ocr.metrics import error_counts
from app.ocr.preprocessing import preprocess

pytestmark = pytest.mark.ocr

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ocr"


@pytest.fixture(scope="module")
def tesseract() -> TesseractEngine:
    settings = get_settings()
    engine = TesseractEngine(settings.tesseract_cmd, settings.ocr_languages)
    if not engine.is_available():
        reason = "Tesseract is not installed (see README: install UB-Mannheim.TesseractOCR)"
        if os.environ.get("REQUIRE_OCR") == "1":
            pytest.fail(f"REQUIRE_OCR=1 but {reason}", pytrace=False)  # CI must not skip
        pytest.skip(reason)
    return engine


def read(engine: TesseractEngine, name: str):  # type: ignore[no-untyped-def]
    decoded = decode_image((FIXTURES / name).read_bytes(), max_pixels=25_000_000)
    return engine.extract(preprocess(decoded.image), timeout_seconds=60)


def test_real_tesseract_reads_a_clean_printed_list(tesseract: TesseractEngine) -> None:
    result = read(tesseract, "printed-arial.png")
    first_two_lines = " ".join(result.text.splitlines()[:2])
    assert error_counts("Aashirvaad atta 5 kg Tata salt 1 kg", first_two_lines).cer < 0.2
    assert result.mean_confidence is not None and result.mean_confidence > 50
    assert all(line.confidence is None or 0 <= line.confidence <= 100 for line in result.lines)


def test_real_tesseract_finds_no_text_in_a_blank_image(tesseract: TesseractEngine) -> None:
    from PIL import Image

    result = tesseract.extract(Image.new("L", (800, 400), 255), timeout_seconds=30)
    assert result.text.strip() == ""
    assert result.mean_confidence is None


def test_exif_rotated_photo_is_read_upright(tesseract: TesseractEngine) -> None:
    assert "toothpaste" in read(tesseract, "rotated-exif-90.jpg").text.lower()
