"""Test doubles and synthetic images for OCR tests (no Tesseract needed)."""

from __future__ import annotations

import io
import threading
import time
from decimal import Decimal

from PIL import Image, ImageDraw

from app.ocr.engine import OcrError, OcrLine, OcrResult, OcrTimeoutExpiredError

DEFAULT_LINES: tuple[tuple[str, Decimal | None], ...] = (
    ("Aashirvad ata 5kg", Decimal("91.50")),
    ("tata salt 1 kg", Decimal("88.00")),
    ("milk 2", Decimal("42.25")),
    ("TOTAL 450", Decimal("95.00")),
)


def result_from(lines: tuple[tuple[str, Decimal | None], ...]) -> OcrResult:
    confidences = [c for _, c in lines if c is not None]
    mean = (
        (sum(confidences, Decimal(0)) / len(confidences)).quantize(Decimal("0.01"))
        if confidences
        else None
    )
    return OcrResult(
        text="\n".join(text for text, _ in lines),
        lines=tuple(OcrLine(text=text, confidence=c) for text, c in lines),
        mean_confidence=mean,
    )


class FakeOcrEngine:
    """Deterministic stand-in for TesseractEngine; records what it was given."""

    name = "fake"
    languages = "eng"

    def __init__(
        self,
        lines: tuple[tuple[str, Decimal | None], ...] = DEFAULT_LINES,
        *,
        available: bool = True,
        error: OcrError | None = None,
        delay_seconds: float = 0.0,
    ) -> None:
        self.result = result_from(lines)
        self.available = available
        self.error = error
        self.delay_seconds = delay_seconds
        self.calls: list[Image.Image] = []
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    @property
    def version(self) -> str:
        return "0.0-fake"

    def is_available(self) -> bool:
        return self.available

    def extract(self, image: Image.Image, timeout_seconds: float) -> OcrResult:
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            self.calls.append(image)
        try:
            if self.delay_seconds:
                time.sleep(self.delay_seconds)
            if self.error is not None:
                raise self.error
            return self.result
        finally:
            with self._lock:
                self.active -= 1


def timeout_engine() -> FakeOcrEngine:
    return FakeOcrEngine(error=OcrTimeoutExpiredError("slow"))


# ------------------------------------------------------------------ images
def image_bytes(
    fmt: str = "PNG",
    size: tuple[int, int] = (400, 200),
    *,
    mode: str = "RGB",
    color: object = "white",
    text: str | None = "milk 2 l",
    exif_orientation: int | None = None,
) -> bytes:
    image = Image.new(mode, size, color)  # type: ignore[arg-type]
    if text:
        ImageDraw.Draw(image).text((10, 10), text, fill="black" if mode != "1" else 0)
    buffer = io.BytesIO()
    save_args: dict[str, object] = {}
    if exif_orientation is not None:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation  # Orientation tag
        save_args["exif"] = exif
    image.save(buffer, format=fmt, **save_args)
    return buffer.getvalue()


def huge_png_header(width: int, height: int) -> bytes:
    """A tiny, valid PNG whose header declares width x height pixels
    (a decompression bomb: claims gigapixels, contains almost nothing)."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)  # 1-bit grayscale
    row = b"\x00" + b"\x00" * ((width + 7) // 8)
    compressed = zlib.compress(row * 4)  # far less data than declared: never decoded
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )
