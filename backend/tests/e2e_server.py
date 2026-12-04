"""TEST-ONLY server for Playwright on machines without Tesseract.

    uv run python -m tests.e2e_server     # instead of `python -m app`

Everything is the real application (PostgreSQL, auth, upload limits, image
decoding/validation, preprocessing, the rules-v1 parser, storage, bulk save,
ownership checks) except the OCR binary: a deterministic stand-in returns a
fixed recognised text for any valid image. Results obtained with this server
say nothing about OCR accuracy; they test the workflow around it.
The production entry point (`python -m app`) never uses it.
"""

from __future__ import annotations

from decimal import Decimal

import uvicorn

from app.core.config import get_settings
from app.main import create_app
from tests.fakes import FakeOcrEngine

E2E_OCR_LINES = (
    ("Aashirvad ata 5kg", Decimal("91.50")),
    ("tata salt 1 kg", Decimal("88.00")),
    ("milk 2", Decimal("42.25")),
    ("TOTAL 450", Decimal("95.00")),
)


def main() -> None:
    # Every browser request in a Playwright run comes from 127.0.0.1, so repeated
    # runs would hit the per-IP auth (60/min) and OCR (5/min) limits. Raised for this test
    # server only; the limiter itself is covered by backend tests.
    settings = get_settings().model_copy(
        update={
            "rate_limit_auth_per_minute": 1000,
            "rate_limit_default_per_minute": 5000,
            "rate_limit_ocr_per_minute": 1000,
        }
    )
    app = create_app(settings, ocr_engine=FakeOcrEngine(E2E_OCR_LINES))
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False, log_level="warning")


if __name__ == "__main__":
    main()
