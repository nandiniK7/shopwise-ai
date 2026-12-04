"""TesseractEngine: TSV parsing, and subprocess handling via a scripted fake binary."""

from __future__ import annotations

import json
import os
import stat
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from PIL import Image

from app.ocr import engine as engine_module
from app.ocr.engine import (
    OcrError,
    OcrTimeoutExpiredError,
    OcrUnavailableError,
    TesseractEngine,
    parse_tsv,
)

HEADER = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
)


def word(block: int, line: int, conf: float, text: str) -> str:
    return f"5\t1\t{block}\t1\t{line}\t1\t0\t0\t10\t10\t{conf}\t{text}"


# ------------------------------------------------------------------ TSV
def test_groups_words_into_lines_with_mean_confidence() -> None:
    tsv = "\n".join(
        [
            HEADER,
            "1\t1\t0\t0\t0\t0\t0\t0\t100\t100\t-1\t",  # page row: ignored
            word(1, 1, 90, "Aashirvad"),
            word(1, 1, 80, "ata"),
            word(1, 1, 70, "5kg"),
            word(1, 2, 60.5, "milk"),
            word(2, 1, 95, "salt"),
        ]
    )
    result = parse_tsv(tsv)
    assert result.text == "Aashirvad ata 5kg\nmilk\nsalt"
    assert [(line.text, line.confidence) for line in result.lines] == [
        ("Aashirvad ata 5kg", Decimal("80.00")),
        ("milk", Decimal("60.50")),
        ("salt", Decimal("95.00")),
    ]
    assert result.mean_confidence == Decimal("79.10")  # mean over all 5 words


def test_words_without_a_confidence_are_kept_but_not_averaged() -> None:
    result = parse_tsv("\n".join([HEADER, word(1, 1, -1, "tata"), word(1, 1, 90, "salt")]))
    assert result.lines[0].text == "tata salt"
    assert result.lines[0].confidence == Decimal("90.00")  # -1 is excluded, not treated as 0


def test_no_confidence_at_all_stays_null() -> None:
    result = parse_tsv("\n".join([HEADER, word(1, 1, -1, "salt")]))
    assert result.lines[0].confidence is None
    assert result.mean_confidence is None


def test_empty_output_means_no_text() -> None:
    result = parse_tsv(HEADER + "\n")
    assert (result.text, result.lines, result.mean_confidence) == ("", (), None)


# ------------------------------------------------------------------ subprocess
@pytest.fixture
def fake_tesseract(tmp_path: Path):  # type: ignore[no-untyped-def]
    """A stand-in `tesseract` executable whose behaviour each test scripts."""
    script = tmp_path / "fake_tesseract.py"
    behaviour = tmp_path / "behaviour.json"
    received = tmp_path / "stdin.bin"
    script.write_text(
        "import json, sys, time\n"
        f"b = json.load(open({str(behaviour)!r}))\n"
        "if sys.argv[1:] == ['--version']:\n"
        "    print(b.get('version', 'tesseract v5.4.0.20240606'))\n"
        "    sys.exit(b.get('version_exit', 0))\n"
        f"open({str(received)!r}, 'wb').write(sys.stdin.buffer.read())\n"
        "json.dump(sys.argv[1:], open(" + repr(str(tmp_path / "argv.json")) + ", 'w'))\n"
        "time.sleep(b.get('sleep', 0))\n"
        "sys.stdout.write(b.get('tsv', ''))\n"
        "sys.exit(b.get('exit', 0))\n"
    )
    if os.name == "nt":
        launcher = tmp_path / "tesseract.cmd"
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\n')
    else:
        launcher = tmp_path / "tesseract"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)

    def configure(**values: object) -> TesseractEngine:
        behaviour.write_text(json.dumps(values))
        return TesseractEngine(str(launcher), "eng")

    configure.received = received  # type: ignore[attr-defined]
    configure.argv = tmp_path / "argv.json"  # type: ignore[attr-defined]
    return configure


def blank() -> Image.Image:
    return Image.new("L", (50, 20), 255)


def test_reports_version_and_availability(fake_tesseract) -> None:  # type: ignore[no-untyped-def]
    engine = fake_tesseract()
    assert engine.is_available()
    assert engine.version == "5.4.0"


def test_missing_binary_is_unavailable() -> None:
    engine = TesseractEngine("Z:/definitely/not/here/tesseract.exe", "eng")
    assert not engine.is_available()
    assert engine.version == "unknown"
    with pytest.raises(OcrUnavailableError):
        engine.extract(blank(), timeout_seconds=5)


def test_broken_binary_is_unavailable(fake_tesseract) -> None:  # type: ignore[no-untyped-def]
    assert not fake_tesseract(version_exit=1).is_available()


def test_image_is_sent_on_stdin_as_png_and_tsv_parsed(fake_tesseract) -> None:  # type: ignore[no-untyped-def]
    engine = fake_tesseract(tsv="\n".join([HEADER, word(1, 1, 88, "salt")]) + "\n")
    result = engine.extract(blank(), timeout_seconds=10)
    assert result.text == "salt"
    assert fake_tesseract.received.read_bytes().startswith(b"\x89PNG")
    argv = json.loads(fake_tesseract.argv.read_text())
    assert argv == ["stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"]  # no temp files


def test_timeout_kills_the_process(fake_tesseract) -> None:  # type: ignore[no-untyped-def]
    engine = fake_tesseract(sleep=10)
    with pytest.raises(OcrTimeoutExpiredError):
        engine.extract(blank(), timeout_seconds=1)


def test_non_zero_exit_is_an_engine_error(fake_tesseract) -> None:  # type: ignore[no-untyped-def]
    engine = fake_tesseract(exit=1)
    with pytest.raises(OcrError) as info:
        engine.extract(blank(), timeout_seconds=10)
    assert info.value.code == "ocr_failed"


def test_availability_is_cached(fake_tesseract, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    engine = fake_tesseract()
    probes = 0
    original = engine._probe

    def counting_probe() -> str | None:
        nonlocal probes
        probes += 1
        return original()

    monkeypatch.setattr(engine, "_probe", counting_probe)
    for _ in range(5):
        engine.is_available()
    assert probes == 1
    monkeypatch.setattr(engine_module, "AVAILABILITY_CACHE_SECONDS", 0)
    engine.is_available()
    assert probes == 2


@pytest.mark.parametrize("languages", ["eng;del", "eng --oem 0", "", "EN", "../eng"])
def test_language_list_cannot_inject_arguments(languages: str) -> None:
    with pytest.raises(ValueError, match="language"):
        TesseractEngine(None, languages)
