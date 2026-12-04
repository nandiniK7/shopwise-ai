"""Bodies for /ocr/extractions (docs/api-specification.md §7)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel

from app.models.ocr_extraction import OcrExtraction
from app.schemas.lists import DiscardedLineOut, ParsedItemOut, ParseWarningOut

RELIABILITY_NOTICE = (
    "OCR results may contain errors, especially for handwriting. "
    "Please review every item before saving."
)
LOW_MEAN_CONFIDENCE = 60
TEXT_PREVIEW_LENGTH = 160


class ImageInfoOut(BaseModel):
    mime_type: str
    size_bytes: int
    width: int
    height: int


class OcrLineOut(BaseModel):
    text: str
    confidence: float | None  # 0-100 from Tesseract; null when it gave no estimate


class OcrSuggestionOut(ParsedItemOut):
    """A parser suggestion plus the OCR confidence of the line it came from."""

    ocr_confidence: float | None


class OcrParsedOut(BaseModel):
    parser_version: str
    items: list[OcrSuggestionOut]
    discarded_lines: list[DiscardedLineOut]


def _confidence(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def extraction_warnings(extraction: OcrExtraction) -> list[ParseWarningOut]:
    """Warnings about the whole extraction, derived from what was stored."""
    warnings: list[ParseWarningOut] = []
    if extraction.status == "succeeded" and not (extraction.raw_text or "").strip():
        warnings.append(
            ParseWarningOut(
                code="no_text_detected",
                message="No text was found in the image. Try a clearer, well-lit photo.",
            )
        )
    elif (
        extraction.mean_confidence is not None and extraction.mean_confidence < LOW_MEAN_CONFIDENCE
    ):
        warnings.append(
            ParseWarningOut(
                code="low_ocr_confidence",
                message=(
                    f"The text was hard to read (average confidence "
                    f"{extraction.mean_confidence:.0f}%). Check every item carefully."
                ),
            )
        )
    return warnings


class _ExtractionBase(BaseModel):
    id: uuid.UUID
    status: str
    shopping_list_id: uuid.UUID | None
    original_filename: str
    image: ImageInfoOut
    engine: str
    engine_version: str
    languages: str
    preprocessing: str
    mean_confidence: float | None
    error_code: str | None
    warnings: list[ParseWarningOut]
    reliability_notice: str
    processing_ms: int
    created_at: datetime

    @staticmethod
    def _common(extraction: OcrExtraction) -> dict[str, Any]:
        return {
            "id": extraction.id,
            "status": extraction.status,
            "shopping_list_id": extraction.shopping_list_id,
            "original_filename": extraction.original_filename,
            "image": ImageInfoOut(
                mime_type=extraction.mime_type,
                size_bytes=extraction.file_size_bytes,
                width=extraction.image_width,
                height=extraction.image_height,
            ),
            "engine": extraction.engine,
            "engine_version": extraction.engine_version,
            "languages": extraction.languages,
            "preprocessing": extraction.preprocessing,
            "mean_confidence": _confidence(extraction.mean_confidence),
            "error_code": extraction.error_code,
            "warnings": extraction_warnings(extraction),
            "reliability_notice": RELIABILITY_NOTICE,
            "processing_ms": extraction.processing_ms,
            "created_at": extraction.created_at,
        }


class OcrExtractionOut(_ExtractionBase):
    raw_text: str | None  # exactly as the engine returned it
    lines: list[OcrLineOut]
    parsed: OcrParsedOut | None

    @classmethod
    def build(cls, extraction: OcrExtraction) -> Self:
        return cls(
            **cls._common(extraction),
            raw_text=extraction.raw_text,
            lines=[OcrLineOut(**line) for line in extraction.lines or []],
            parsed=OcrParsedOut(**extraction.parsed_items) if extraction.parsed_items else None,
        )


class OcrExtractionSummaryOut(_ExtractionBase):
    """History entry: no lines or suggestions (spec §7.2), plus a short preview."""

    shopping_list_name: str | None
    text_preview: str
    suggestion_count: int

    @classmethod
    def build(cls, extraction: OcrExtraction, shopping_list_name: str | None) -> Self:
        text = " · ".join(
            line.strip() for line in (extraction.raw_text or "").splitlines() if line.strip()
        )
        items = (extraction.parsed_items or {}).get("items", [])
        return cls(
            **cls._common(extraction),
            shopping_list_name=shopping_list_name,
            text_preview=text[:TEXT_PREVIEW_LENGTH],
            suggestion_count=len(items),
        )
