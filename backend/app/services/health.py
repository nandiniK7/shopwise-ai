"""Health checks for the application's dependencies."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.ocr.engine import OcrEngine

logger = logging.getLogger(__name__)


class ComponentStatus(StrEnum):
    OK = "ok"
    UNAVAILABLE = "unavailable"
    # The component is planned but not built yet. Reported honestly instead of "ok".
    NOT_IMPLEMENTED = "not_implemented"


@dataclass(frozen=True)
class HealthReport:
    status: ComponentStatus
    database: ComponentStatus
    ocr_engine: ComponentStatus
    version: str

    @property
    def is_healthy(self) -> bool:
        return self.status is ComponentStatus.OK


def check_database(engine: Engine) -> ComponentStatus:
    """Run ``SELECT 1``; any connection or query failure means unavailable."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        # Log the error type only: the message can include the connection URL.
        logger.warning("database health check failed", extra={"error_type": type(exc).__name__})
        return ComponentStatus.UNAVAILABLE
    return ComponentStatus.OK


def check_ocr_engine(ocr_engine: OcrEngine) -> ComponentStatus:
    """Whether the Tesseract binary can actually be run (cached by the engine)."""
    return ComponentStatus.OK if ocr_engine.is_available() else ComponentStatus.UNAVAILABLE


def build_health_report(engine: Engine, ocr_engine: OcrEngine) -> HealthReport:
    """Overall status follows the database only.

    OCR is reported truthfully but is an *optional* component: without
    Tesseract, everything except image upload still works, so the service must
    not be marked down (a load balancer would otherwise take the whole API out
    of rotation). OCR requests themselves answer 503 in that case.
    """
    database = check_database(engine)
    overall = ComponentStatus.OK if database is ComponentStatus.OK else ComponentStatus.UNAVAILABLE
    return HealthReport(
        status=overall,
        database=database,
        ocr_engine=check_ocr_engine(ocr_engine),
        version=__version__,
    )
