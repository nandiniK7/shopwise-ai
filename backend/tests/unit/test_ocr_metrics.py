"""WER/CER metrics (app/ocr/metrics.py) and the fixture set's integrity."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from app.ocr.image import decode_image
from app.ocr.metrics import ZERO, edit_distance, error_counts

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ocr"


@pytest.mark.parametrize(
    ("ref", "hyp", "distance"),
    [("", "", 0), ("abc", "abc", 0), ("abc", "", 3), ("", "ab", 2), ("kitten", "sitting", 3)],
)
def test_edit_distance(ref: str, hyp: str, distance: int) -> None:
    assert edit_distance(list(ref), list(hyp)) == distance


def test_perfect_output_has_zero_error() -> None:
    counts = error_counts("Tata salt 1 kg\nmilk 2 l", "tata  SALT 1 kg milk 2 l")
    assert (counts.wer, counts.cer) == (0.0, 0.0)  # case and layout are not errors


def test_word_and_character_errors() -> None:
    counts = error_counts("Aashirvaad atta 5 kg", "Aashirvad ata 5 kg")
    assert (counts.word_errors, counts.reference_words) == (2, 4)
    assert counts.wer == 0.5
    assert counts.char_errors == 2  # one missing 'a' in each word
    assert counts.cer == pytest.approx(2 / 20)


def test_missing_output_is_100_percent_word_error() -> None:
    assert error_counts("sugar 2 kg", "").wer == 1.0


def test_counts_pool_across_documents() -> None:
    pooled = ZERO + error_counts("a b", "a x") + error_counts("c d e f", "c d e f")
    assert (pooled.word_errors, pooled.reference_words) == (1, 6)
    assert pooled.wer == pytest.approx(1 / 6)


# ------------------------------------------------------------------ fixture set
def test_fixture_set_is_complete_and_decodable() -> None:
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))["fixtures"]
    assert len(manifest) >= 20
    categories = Counter(f["category"] for f in manifest)
    assert set(categories) == {
        "printed", "receipt", "screenshot", "handwriting_neat", "handwriting_difficult",
        "rotated", "low_contrast", "blurry",
    }  # fmt: skip
    for fixture in manifest:
        assert fixture["expected_text"].strip()
        assert fixture["synthetic"] is True  # never presented as real photos
        decoded = decode_image((FIXTURES / fixture["file"]).read_bytes(), max_pixels=25_000_000)
        assert decoded.mime_type in {"image/png", "image/jpeg"}


def test_exif_fixture_is_stored_sideways_and_turned_upright() -> None:
    from PIL import Image

    data = (FIXTURES / "rotated-exif-90.jpg").read_bytes()
    with Image.open(FIXTURES / "rotated-exif-90.jpg") as raw:
        stored = raw.size
    upright = decode_image(data, max_pixels=25_000_000).image.size
    assert stored[1] > stored[0]  # pixels are stored portrait (sideways)
    assert upright[0] > upright[1]  # the pipeline turns it back to landscape
