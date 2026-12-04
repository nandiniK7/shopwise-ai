"""Application entry point and factory.

Run locally with::

    uv run uvicorn app.main:app --reload

``create_app`` builds a fully configured application from ``Settings``. Tests
call it directly with their own settings (e.g. an unreachable database URL),
which is why nothing here relies on module-level globals.
"""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1 import api_router
from app.core.client_ip import parse_trusted_proxies
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.http_security import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.rate_limit import RateLimiter
from app.db.session import create_db_engine, create_session_factory
from app.ocr.engine import OcrEngine, TesseractEngine

API_V1_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None, *, ocr_engine: OcrEngine | None = None) -> FastAPI:
    """Build the FastAPI application.

    ``ocr_engine`` lets tests substitute a fake engine; by default Tesseract is
    used. A missing Tesseract binary never stops the app from starting.
    """
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    engine = create_db_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        # Close pooled connections cleanly on shutdown.
        engine.dispose()

    app = FastAPI(
        title="ShopWise AI API",
        version=__version__,
        debug=settings.debug,
        lifespan=lifespan,
        # The schema and Swagger UI are off in production unless API_DOCS_ENABLED=true.
        openapi_url=f"{API_V1_PREFIX}/openapi.json" if settings.docs_enabled else None,
        docs_url=f"{API_V1_PREFIX}/docs" if settings.docs_enabled else None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    # Per-app (not module-global) so each test app starts with fresh counters.
    app.state.rate_limiter = RateLimiter()
    app.state.trusted_proxies = parse_trusted_proxies(settings.trusted_proxy_ips)
    app.state.ocr_engine = ocr_engine or TesseractEngine(
        settings.tesseract_cmd, settings.ocr_languages
    )
    # Caps concurrent OCR work across all requests of this process.
    app.state.ocr_slots = threading.BoundedSemaphore(settings.ocr_max_concurrency)

    register_exception_handlers(app)

    # Middleware added last runs first: RequestContext wraps everything, so even
    # CORS rejections, oversized bodies and crashes get a request ID and an
    # access-log line; security headers are added to every response, errors included.
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_body_bytes=settings.max_request_body_bytes,
        upload_paths=(f"{API_V1_PREFIX}/ocr/",),
        # Multipart framing adds a little to the image itself; the exact image limit
        # is enforced by app/ocr/upload.py.
        max_upload_bytes=settings.ocr_max_upload_bytes + 64 * 1024,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContextMiddleware)
    # Outermost, so even the last-resort 500 from RequestContext gets the headers.
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_production)

    app.include_router(api_router, prefix=API_V1_PREFIX)
    return app


def __getattr__(name: str) -> FastAPI:
    # Lazily create `app` for `uvicorn app.main:app`, so importing this module
    # (e.g. in tests) does not require a configured environment.
    if name == "app":
        application = create_app()
        globals()["app"] = application
        return application
    raise AttributeError(name)
