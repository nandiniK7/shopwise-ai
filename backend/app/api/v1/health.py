"""GET /api/v1/health — liveness plus dependency checks."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.schemas.health import HealthResponse
from app.services.health import build_health_report

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "A required component is down"}},
)
def get_health(request: Request) -> JSONResponse:
    """Report application, database and OCR engine status.

    A plain ``def`` endpoint: FastAPI runs it in a worker thread, so the blocking
    database ping does not stall the event loop.
    """
    report = build_health_report(request.app.state.engine, request.app.state.ocr_engine)
    body = HealthResponse(
        status=report.status.value,
        database=report.database.value,
        ocr_engine=report.ocr_engine.value,
        version=report.version,
    )
    return JSONResponse(body.model_dump(), status_code=200 if report.is_healthy else 503)
