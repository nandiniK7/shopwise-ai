"""OCR engines behind the ``OcrEngine`` interface (docs/architecture.md §4.5).

``TesseractEngine`` runs the Tesseract 5 binary as a subprocess:

* the image goes in on **stdin** and the result comes back on **stdout**: no
  temporary files, nothing written to disk (``pytesseract`` was considered but
  it writes every image to a temp file);
* arguments are passed as a list, never through a shell;
* a hard timeout kills the process (default 30 s);
* the output is Tesseract's TSV, which carries a confidence (0-100) per word.
  Lines and their confidences are built from it; words Tesseract reports with
  confidence -1 (no estimate) are excluded from averages, never guessed.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Protocol

from PIL import Image

ENGINE_NAME = "tesseract"
# Page segmentation mode 6: "assume a single uniform block of text", a good fit
# for shopping lists (one item per line). See roadmap Sprint 5, exercise 2.
PAGE_SEGMENTATION_MODE = "6"
VERSION_TIMEOUT_SECONDS = 5
AVAILABILITY_CACHE_SECONDS = 60
LANGUAGES_PATTERN = re.compile(r"^[a-z_]{3,8}(\+[a-z_]{3,8})*$")


class OcrError(Exception):
    """Base for engine failures (``code`` is stored as the extraction's error_code)."""

    code = "ocr_failed"


class OcrUnavailableError(OcrError):
    code = "ocr_unavailable"


class OcrTimeoutExpiredError(OcrError):
    code = "ocr_timeout"


@dataclass(frozen=True, slots=True)
class OcrLine:
    text: str
    confidence: Decimal | None  # mean word confidence; None if Tesseract gave none


@dataclass(frozen=True, slots=True)
class OcrResult:
    text: str  # the recognised lines joined with "\n" (exact engine words)
    lines: tuple[OcrLine, ...]
    mean_confidence: Decimal | None


class OcrEngine(Protocol):
    name: str
    languages: str

    @property
    def version(self) -> str: ...

    def is_available(self) -> bool: ...

    def extract(self, image: Image.Image, timeout_seconds: float) -> OcrResult: ...


# ------------------------------------------------------------------ TSV parsing
def _round_confidence(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_tsv(tsv: str) -> OcrResult:
    """Turn Tesseract's TSV into text, lines and confidences.

    Columns: level page_num block_num par_num line_num word_num left top width
    height conf text. Level 5 rows are words; words are grouped into lines by
    (page, block, paragraph, line) in the order Tesseract emits them.
    """
    lines: dict[tuple[str, str, str, str], tuple[list[str], list[float]]] = {}
    all_confidences: list[float] = []
    for row in tsv.splitlines()[1:]:  # first row is the header
        columns = row.split("\t")
        if len(columns) < 12 or columns[0] != "5":
            continue
        word = columns[11].strip()
        if not word:
            continue
        key = (columns[1], columns[2], columns[3], columns[4])
        words, confidences = lines.setdefault(key, ([], []))
        words.append(word)
        try:
            confidence = float(columns[10])
        except ValueError:
            continue
        if 0 <= confidence <= 100:  # -1 means "no estimate": excluded, not invented
            confidences.append(confidence)
            all_confidences.append(confidence)

    result_lines = tuple(
        OcrLine(
            text=" ".join(words),
            confidence=_round_confidence(sum(c) / len(c)) if c else None,
        )
        for words, c in lines.values()
    )
    text = "\n".join(line.text for line in result_lines)
    mean = (
        _round_confidence(sum(all_confidences) / len(all_confidences)) if all_confidences else None
    )
    return OcrResult(text=text, lines=result_lines, mean_confidence=mean)


# ------------------------------------------------------------------ Tesseract
class TesseractEngine:
    name = ENGINE_NAME

    def __init__(self, command: str | None, languages: str) -> None:
        if not LANGUAGES_PATTERN.fullmatch(languages):
            raise ValueError(f"invalid OCR language list: {languages!r}")
        self.languages = languages
        self._configured_command = command or None
        self._lock = threading.Lock()
        self._version: str | None = None
        self._checked_at = float("-inf")

    def _command(self) -> str | None:
        """TESSERACT_CMD if it points at a file, else ``tesseract`` from PATH."""
        configured = self._configured_command
        if configured:
            return configured if Path(configured).is_file() else shutil.which(configured)
        return shutil.which("tesseract")

    def _probe(self) -> str | None:
        command = self._command()
        if command is None:
            return None
        try:
            completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
                [command, "--version"],
                capture_output=True,
                timeout=VERSION_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        output = (completed.stdout or completed.stderr).decode("utf-8", "replace")
        match = re.search(r"tesseract\s+v?(\d+\.\d+(?:\.\d+)?)", output, re.IGNORECASE)
        return match.group(1) if completed.returncode == 0 and match else None

    def _refresh(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now - self._checked_at >= AVAILABILITY_CACHE_SECONDS:
                self._version = self._probe()
                self._checked_at = now

    def is_available(self) -> bool:
        """Cached for a minute: health checks must not spawn a process each time."""
        self._refresh()
        return self._version is not None

    @property
    def version(self) -> str:
        self._refresh()
        return self._version or "unknown"

    def extract(self, image: Image.Image, timeout_seconds: float) -> OcrResult:
        command = self._command()
        if command is None or not self.is_available():
            raise OcrUnavailableError("Tesseract is not installed or not on PATH.")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")  # lossless, in memory
        try:
            argv = [command, "stdin", "stdout", "-l", self.languages]
            argv += ["--psm", PAGE_SEGMENTATION_MODE, "tsv"]
            completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
                argv,
                input=buffer.getvalue(),
                capture_output=True,
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            # subprocess.run kills the child before raising.
            message = f"Tesseract took longer than {timeout_seconds} s."
            raise OcrTimeoutExpiredError(message) from None
        except OSError:
            raise OcrUnavailableError("Tesseract could not be started.") from None
        if completed.returncode != 0:
            # stderr may contain paths; it is never shown to the user.
            raise OcrError(f"Tesseract exited with status {completed.returncode}.")
        return parse_tsv(completed.stdout.decode("utf-8", "replace"))
