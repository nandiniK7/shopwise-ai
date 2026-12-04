"""OCR use case: image -> text -> suggestions, recorded in ``ocr_extractions``
(docs/architecture.md §6.1).

Nothing here saves shopping-list items: the user reviews the suggestions and
confirms them through POST /lists/{id}/items/bulk (source "ocr").

Image bytes live only in memory for the duration of the call; only the hash,
size and dimensions are stored.
"""

from __future__ import annotations

import dataclasses
import logging
import threading
import time
import uuid
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.exceptions import (
    AppError,
    NotFoundError,
    OcrTimeoutError,
    ServiceUnavailableError,
    UnprocessableImageError,
    UnsupportedMediaTypeError,
)
from app.models.ocr_extraction import OcrExtraction
from app.ocr.engine import OcrEngine, OcrError, OcrLine, OcrTimeoutExpiredError, OcrUnavailableError
from app.ocr.image import UnprocessableImageError as ImageUnprocessable
from app.ocr.image import UnsupportedImageError, decode_image
from app.ocr.preprocessing import PIPELINE_ID, preprocess
from app.parsing import RuleBasedParser, ShoppingTextParser
from app.parsing.base import Confidence, ParsedItem, ParseResult, ParseWarning, WarningCode
from app.repositories.ocr_extractions import OcrExtractionRepository
from app.repositories.shopping_lists import ShoppingListRepository
from app.schemas.lists import DiscardedLineOut, ParsedItemOut

logger = logging.getLogger(__name__)

LOW_LINE_CONFIDENCE = 60  # below this, a line is flagged for careful review
BUSY_RETRY_AFTER_SECONDS = 5
EXTRACTION_NOT_FOUND = "OCR extraction not found."


class OcrBusyError(ServiceUnavailableError):
    message = "OCR is busy right now. Please try again in a few seconds."

    def __init__(self) -> None:
        super().__init__(headers={"Retry-After": str(BUSY_RETRY_AFTER_SECONDS)})


@dataclasses.dataclass(frozen=True, slots=True)
class OcrLimits:
    max_pixels: int
    timeout_seconds: float
    queue_wait_seconds: float


def _line_for(raw_text: str, lines: tuple[OcrLine, ...]) -> OcrLine | None:
    """The OCR line an item came from (items are split out of lines, so the
    item's raw_text is a substring of exactly the line it was cut from)."""
    for line in lines:
        if raw_text in line.text:
            return line
    return None


def _with_ocr_confidence(
    result: ParseResult, lines: tuple[OcrLine, ...]
) -> list[tuple[ParsedItem, float | None]]:
    annotated: list[tuple[ParsedItem, float | None]] = []
    for item in result.items:
        line = _line_for(item.raw_text, lines)
        confidence = None if line is None or line.confidence is None else float(line.confidence)
        if confidence is not None and confidence < LOW_LINE_CONFIDENCE:
            warning = ParseWarning(
                WarningCode.LOW_OCR_CONFIDENCE,
                f"OCR wasn't sure about this line ({confidence:.0f}% confidence). Please check it.",
            )
            item = dataclasses.replace(
                item, warnings=(*item.warnings, warning), confidence=Confidence.LOW
            )
        annotated.append((item, confidence))
    return annotated


def _suggestions_json(result: ParseResult, lines: tuple[OcrLine, ...]) -> dict[str, object]:
    """What the user is shown; stored verbatim in parsed_items."""
    return {
        "parser_version": result.parser_version,
        "items": [
            {**ParsedItemOut.build(item).model_dump(mode="json"), "ocr_confidence": confidence}
            for item, confidence in _with_ocr_confidence(result, lines)
        ],
        "discarded_lines": [
            DiscardedLineOut(raw_text=d.raw_text, reason=d.reason.value).model_dump(mode="json")
            for d in result.discarded_lines
        ],
    }


class OcrService:
    def __init__(
        self,
        session: Session,
        engine: OcrEngine,
        slots: threading.BoundedSemaphore,
        limits: OcrLimits,
        *,
        parser: ShoppingTextParser | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._session = session
        self._engine = engine
        self._slots = slots
        self._limits = limits
        self._parser = parser or RuleBasedParser()
        self._clock = clock
        self._extractions = OcrExtractionRepository(session)
        self._lists = ShoppingListRepository(session)

    # ------------------------------------------------------------------ reads
    def get(self, owner_id: uuid.UUID, extraction_id: uuid.UUID) -> OcrExtraction:
        extraction = self._extractions.get(extraction_id, owner_id)
        if extraction is None:
            raise NotFoundError(EXTRACTION_NOT_FOUND)
        return extraction

    def page(
        self,
        owner_id: uuid.UUID,
        *,
        limit: int,
        offset: int,
        shopping_list_id: uuid.UUID | None,
    ) -> tuple[list[tuple[OcrExtraction, str | None]], int]:
        return self._extractions.page(
            owner_id, limit=limit, offset=offset, shopping_list_id=shopping_list_id
        )

    # ------------------------------------------------------------------ extract
    def extract(
        self,
        owner_id: uuid.UUID,
        *,
        data: bytes,
        filename: str,
        shopping_list_id: uuid.UUID | None,
    ) -> OcrExtraction:
        started = self._clock()
        if shopping_list_id is not None and self._lists.get(shopping_list_id, owner_id) is None:
            raise NotFoundError("Shopping list not found.")

        try:
            decoded = decode_image(data, max_pixels=self._limits.max_pixels)
        except UnsupportedImageError as exc:
            raise UnsupportedMediaTypeError(str(exc)) from None
        except ImageUnprocessable as exc:
            raise UnprocessableImageError(str(exc)) from None
        del data  # the upload is no longer needed; only its metadata is kept

        if not self._engine.is_available():
            # No OCR was attempted, so nothing is recorded.
            raise ServiceUnavailableError(
                "Text recognition is unavailable: Tesseract OCR is not installed on the server."
            )

        processed = preprocess(decoded.image)
        extraction = OcrExtraction(
            id=uuid.uuid4(),
            user_id=owner_id,
            shopping_list_id=shopping_list_id,
            original_filename=filename,
            mime_type=decoded.mime_type,
            file_size_bytes=decoded.size_bytes,
            image_sha256=decoded.sha256,
            image_width=decoded.width,
            image_height=decoded.height,
            engine=self._engine.name,
            engine_version=self._engine.version,
            languages=self._engine.languages,
            preprocessing=PIPELINE_ID,
        )

        if not self._slots.acquire(timeout=self._limits.queue_wait_seconds):
            raise OcrBusyError()
        try:
            result = self._engine.extract(processed, self._limits.timeout_seconds)
        except OcrError as exc:
            self._record_failure(extraction, exc, started)
            raise self._http_error(exc) from None
        finally:
            self._slots.release()
            del processed, decoded

        parsed = (
            self._parser.parse(result.text)
            if result.text.strip()
            else ParseResult(parser_version=self._parser.version)
        )
        extraction.status = "succeeded"
        extraction.raw_text = result.text  # stored exactly as returned
        extraction.lines = [
            {
                "text": line.text,
                "confidence": None if line.confidence is None else float(line.confidence),
            }
            for line in result.lines
        ]
        extraction.mean_confidence = result.mean_confidence
        extraction.parsed_items = _suggestions_json(parsed, result.lines)
        extraction.parser_version = parsed.parser_version
        extraction.processing_ms = self._elapsed_ms(started)
        self._extractions.add(extraction)
        self._session.commit()
        # Never log the OCR text itself: it is the user's data.
        logger.info(
            "ocr extraction succeeded",
            extra={
                "extraction_id": str(extraction.id),
                "lines": len(result.lines),
                "suggestions": len(parsed.items),
                "mean_confidence": float(result.mean_confidence)
                if result.mean_confidence
                else None,
                "processing_ms": extraction.processing_ms,
            },
        )
        return extraction

    # ------------------------------------------------------------------ helpers
    def _elapsed_ms(self, started: float) -> int:
        return max(0, round((self._clock() - started) * 1000))

    def _record_failure(self, extraction: OcrExtraction, exc: OcrError, started: float) -> None:
        extraction.status = "failed"
        extraction.error_code = exc.code
        extraction.processing_ms = self._elapsed_ms(started)
        self._extractions.add(extraction)
        self._session.commit()
        logger.warning(
            "ocr extraction failed",
            extra={"extraction_id": str(extraction.id), "error_code": exc.code},
        )

    @staticmethod
    def _http_error(exc: OcrError) -> AppError:
        if isinstance(exc, OcrTimeoutExpiredError):
            return OcrTimeoutError()
        if isinstance(exc, OcrUnavailableError):
            return ServiceUnavailableError("Text recognition is temporarily unavailable.")
        return ServiceUnavailableError("Text recognition failed. Please try another image.")
