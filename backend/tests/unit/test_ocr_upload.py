"""In-memory multipart parsing and filename sanitising (app/ocr/upload.py)."""

from __future__ import annotations

import pytest

from app.ocr.upload import MalformedUploadError, parse_multipart, sanitize_filename

BOUNDARY = "----shopwiseboundary"
CONTENT_TYPE = f"multipart/form-data; boundary={BOUNDARY}"


def body(*parts: tuple[str, str | None, bytes]) -> bytes:
    chunks = []
    for name, filename, data in parts:
        disposition = f'form-data; name="{name}"' + (
            f'; filename="{filename}"' if filename is not None else ""
        )
        chunks.append(
            f"--{BOUNDARY}\r\nContent-Disposition: {disposition}\r\n"
            "Content-Type: application/octet-stream\r\n\r\n".encode()
            + data
            + b"\r\n"
        )
    return b"".join(chunks) + f"--{BOUNDARY}--\r\n".encode()


def test_reads_the_file_and_fields_into_memory() -> None:
    payload = bytes(range(256)) * 4  # binary, including CR/LF and NUL bytes
    form = parse_multipart(
        CONTENT_TYPE,
        body(("file", "list.jpg", payload), ("shopping_list_id", None, b"abc")),
    )
    assert form.file_bytes == payload
    assert form.filename == "list.jpg"
    assert form.fields == {"shopping_list_id": "abc"}


def test_no_file_part_leaves_file_empty() -> None:
    assert parse_multipart(CONTENT_TYPE, body(("other", None, b"x"))).file_bytes is None


def test_two_files_are_rejected() -> None:
    with pytest.raises(MalformedUploadError):
        parse_multipart(CONTENT_TYPE, body(("file", "a.png", b"1"), ("file", "b.png", b"2")))


def test_oversized_fields_are_rejected() -> None:
    with pytest.raises(MalformedUploadError):
        parse_multipart(CONTENT_TYPE, body(("shopping_list_id", None, b"x" * 2000)))


@pytest.mark.parametrize(
    "content_type", [None, "application/json", "multipart/form-data", "text/plain; boundary=x"]
)
def test_non_multipart_requests_are_rejected(content_type: str | None) -> None:
    with pytest.raises(MalformedUploadError):
        parse_multipart(content_type, b"whatever")


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("list.jpg", "list.jpg"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\asha\\Pictures\\list.png", "list.png"),
        ("evil\x00name.jpg", "evilname.jpg"),
        ("line\nbreak.png", "linebreak.png"),
        ("", "upload"),
        ("...", "upload"),
        (None, "upload"),
        ("a" * 300 + ".png", "a" * 255),
        ("किराना सूची.jpg", "किराना सूची.jpg"),
    ],
)
def test_filenames_are_sanitised_for_display(raw: str | None, clean: str) -> None:
    assert sanitize_filename(raw) == clean
