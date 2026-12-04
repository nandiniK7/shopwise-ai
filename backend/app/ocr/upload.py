"""Read a multipart upload into memory, with a hard size limit while streaming.

Why not FastAPI's ``UploadFile``? Starlette spools file parts larger than 1 MB
to a temporary file on disk, and reads the whole body before any size check.
Here the body is counted chunk by chunk and rejected as soon as it passes the
limit, and nothing ever touches the filesystem (NFR-SEC-08).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from python_multipart.multipart import MultipartParser, parse_options_header
from starlette.requests import ClientDisconnect, Request

from app.core.exceptions import AppError, PayloadTooLargeError

# Room for the multipart boundaries, part headers and the shopping_list_id field.
MULTIPART_OVERHEAD_BYTES = 64 * 1024
MAX_FIELD_BYTES = 1024
FILENAME_MAX_LENGTH = 255


class MalformedUploadError(AppError):
    status_code = 400
    code = "bad_request"
    message = "The upload could not be read. Send multipart/form-data with a 'file' part."


@dataclass(slots=True)
class UploadedForm:
    file_bytes: bytes | None = None
    filename: str = "upload"
    fields: dict[str, str] = field(default_factory=dict)


def sanitize_filename(raw: str | None) -> str:
    """Display-only name: no directories, no control characters, bounded length.

    The result is shown to the user and stored; it is NEVER used as a path.
    """
    name = unicodedata.normalize("NFC", raw or "")
    name = re.split(r"[\\/]", name)[-1]  # drop any directory part ("../../x.jpg" -> "x.jpg")
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip(" .")
    return name[:FILENAME_MAX_LENGTH] or "upload"


async def read_limited_body(request: Request, limit: int) -> bytes:
    """The request body, or 413 as soon as it exceeds ``limit`` bytes."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise PayloadTooLargeError(f"The upload must be at most {limit // (1024 * 1024)} MB.")
    chunks: list[bytes] = []
    total = 0
    try:
        async for chunk in request.stream():
            total += len(chunk)
            if total > limit:
                raise PayloadTooLargeError(
                    f"The upload must be at most {limit // (1024 * 1024)} MB."
                )
            chunks.append(chunk)
    except ClientDisconnect:
        raise MalformedUploadError("The upload was interrupted.") from None
    return b"".join(chunks)


def parse_multipart(content_type: str | None, body: bytes) -> UploadedForm:
    """Parse ``multipart/form-data`` held in memory (one file part + small fields)."""
    media_type, params = parse_options_header(content_type or "")
    boundary = params.get(b"boundary")
    if media_type != b"multipart/form-data" or not boundary:
        raise MalformedUploadError()

    form = UploadedForm()
    state: dict[str, object] = {}

    def on_part_begin() -> None:
        state.update(headers={}, field=b"", value=b"", data=bytearray())

    def on_header_field(data: bytes, start: int, end: int) -> None:
        state["field"] = state["field"] + data[start:end]  # type: ignore[operator]

    def on_header_value(data: bytes, start: int, end: int) -> None:
        state["value"] = state["value"] + data[start:end]  # type: ignore[operator]

    def on_header_end() -> None:
        headers: dict[bytes, bytes] = state["headers"]  # type: ignore[assignment]
        headers[bytes(state["field"]).lower()] = bytes(state["value"])  # type: ignore[arg-type]
        state.update(field=b"", value=b"")

    def on_part_data(data: bytes, start: int, end: int) -> None:
        state["data"].extend(data[start:end])  # type: ignore[attr-defined]

    def on_part_end() -> None:
        headers: dict[bytes, bytes] = state["headers"]  # type: ignore[assignment]
        _, disposition = parse_options_header(headers.get(b"content-disposition", b""))
        name = disposition.get(b"name", b"").decode("utf-8", "replace")
        data = bytes(state["data"])  # type: ignore[arg-type]
        if name == "file":
            if form.file_bytes is not None:
                raise MalformedUploadError("Send exactly one file.")
            form.file_bytes = data
            form.filename = sanitize_filename(
                disposition.get(b"filename", b"").decode("utf-8", "replace")
            )
        elif name:
            if len(data) > MAX_FIELD_BYTES:
                raise MalformedUploadError(f"The '{name}' field is too long.")
            form.fields[name] = data.decode("utf-8", "replace")

    parser = MultipartParser(
        boundary,
        {
            "on_part_begin": on_part_begin,
            "on_header_field": on_header_field,
            "on_header_value": on_header_value,
            "on_header_end": on_header_end,
            "on_part_data": on_part_data,
            "on_part_end": on_part_end,
        },
    )
    try:
        parser.write(body)
        parser.finalize()
    except MalformedUploadError:
        raise
    except Exception:  # python-multipart raises several error types for bad input
        raise MalformedUploadError() from None
    return form
