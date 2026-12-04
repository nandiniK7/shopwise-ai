"""/api/v1/ocr/extractions (docs/api-specification.md §7)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from starlette.concurrency import run_in_threadpool

from app.api.deps import CurrentUser, OcrServiceDep, SettingsDep, ocr_upload_rate_limit
from app.core.exceptions import AppError, PayloadTooLargeError
from app.ocr.upload import MULTIPART_OVERHEAD_BYTES, parse_multipart, read_limited_body
from app.schemas.lists import Page
from app.schemas.ocr import OcrExtractionOut, OcrExtractionSummaryOut

router = APIRouter(prefix="/ocr", tags=["ocr"])

_MULTIPART_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {
                            "type": "string",
                            "format": "binary",
                            "description": "JPEG, PNG or WebP; at most 5 MB and 25 megapixels.",
                        },
                        "shopping_list_id": {"type": "string", "format": "uuid"},
                    },
                }
            }
        },
    }
}


class FormValidationError(AppError):
    status_code = 422
    code = "validation_error"
    message = "Request validation failed."

    def __init__(self, field: str, issue: str) -> None:
        super().__init__(details=[{"field": field, "issue": issue}])


@router.post(
    "/extractions",
    status_code=status.HTTP_201_CREATED,
    response_model=OcrExtractionOut,
    dependencies=[Depends(ocr_upload_rate_limit)],
    openapi_extra=_MULTIPART_BODY,
    summary="Read a photo of a list: OCR text + suggestions (nothing is added to a list)",
)
async def create_extraction(
    request: Request, user: CurrentUser, service: OcrServiceDep, settings: SettingsDep
) -> OcrExtractionOut:
    limit = settings.ocr_max_upload_bytes
    body = await read_limited_body(request, limit + MULTIPART_OVERHEAD_BYTES)
    form = parse_multipart(request.headers.get("content-type"), body)
    del body
    if form.file_bytes is None:
        raise FormValidationError("file", "an image file is required")
    if len(form.file_bytes) > limit:
        raise PayloadTooLargeError(f"The image must be at most {limit // (1024 * 1024)} MB.")

    list_id: uuid.UUID | None = None
    raw_list_id = form.fields.get("shopping_list_id", "").strip()
    if raw_list_id:
        try:
            list_id = uuid.UUID(raw_list_id)
        except ValueError:
            raise FormValidationError("shopping_list_id", "must be a UUID") from None

    # OCR is CPU-bound and blocking: run it in the thread pool, not on the event loop.
    extraction = await run_in_threadpool(
        service.extract,
        user.id,
        data=form.file_bytes,
        filename=form.filename,
        shopping_list_id=list_id,
    )
    form.file_bytes = None  # drop the last reference to the upload
    return OcrExtractionOut.build(extraction)


@router.get("/extractions", response_model=Page[OcrExtractionSummaryOut])
def list_extractions(
    user: CurrentUser,
    service: OcrServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    shopping_list_id: uuid.UUID | None = None,
) -> Page[OcrExtractionSummaryOut]:
    rows, total = service.page(
        user.id, limit=limit, offset=offset, shopping_list_id=shopping_list_id
    )
    return Page[OcrExtractionSummaryOut](
        items=[OcrExtractionSummaryOut.build(row, name) for row, name in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/extractions/{extraction_id}", response_model=OcrExtractionOut)
def get_extraction(
    extraction_id: uuid.UUID, user: CurrentUser, service: OcrServiceDep
) -> OcrExtractionOut:
    return OcrExtractionOut.build(service.get(user.id, extraction_id))
