"""/api/v1/ocr/extractions against real PostgreSQL, with a fake OCR engine
(no Tesseract needed; the real binary is exercised in test_ocr_tesseract.py)."""

from __future__ import annotations

import builtins
import tempfile
import threading
import uuid
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import OcrExtraction, ShoppingListItem
from app.ocr.engine import OcrError
from app.services.ocr import OcrBusyError, OcrLimits, OcrService
from tests.fakes import FakeOcrEngine, huge_png_header, image_bytes, timeout_engine
from tests.helpers import auth_headers

pytestmark = pytest.mark.db

H = dict[str, str]
URL = "/api/v1/ocr/extractions"


@pytest.fixture
def alice(db_client: TestClient) -> H:
    return auth_headers(db_client)


@pytest.fixture
def bob(db_client: TestClient) -> H:
    return auth_headers(db_client)


def upload(
    client: TestClient,
    headers: H,
    data: bytes | None = None,
    *,
    filename: str = "list.jpg",
    content_type: str = "image/jpeg",
    shopping_list_id: str | None = None,
):  # type: ignore[no-untyped-def]
    files = {"file": (filename, image_bytes("JPEG") if data is None else data, content_type)}
    form = {"shopping_list_id": shopping_list_id} if shopping_list_id else {}
    return client.post(URL, files=files, data=form, headers=headers)


def new_list(client: TestClient, headers: H, name: str = "Weekly") -> str:
    return client.post("/api/v1/lists", json={"name": name}, headers=headers).json()["id"]


def count(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(OcrExtraction)) or 0)


# ------------------------------------------------------------------ success
def test_upload_returns_text_lines_confidence_and_suggestions(
    db_client: TestClient, alice: H, db_session: Session, ocr_engine: FakeOcrEngine
) -> None:
    list_id = new_list(db_client, alice)
    response = upload(db_client, alice, shopping_list_id=list_id)
    assert response.status_code == 201, response.text
    body = response.json()

    assert body["status"] == "succeeded"
    assert body["shopping_list_id"] == list_id
    assert body["original_filename"] == "list.jpg"
    assert body["image"] == {
        "mime_type": "image/jpeg",
        "size_bytes": body["image"]["size_bytes"],
        "width": 400,
        "height": 200,
    }
    assert (body["engine"], body["engine_version"], body["languages"]) == (
        "fake",
        "0.0-fake",
        "eng",
    )
    assert body["preprocessing"] == "gray-autocontrast-upscale-binarize-v1"
    assert body["raw_text"] == "Aashirvad ata 5kg\ntata salt 1 kg\nmilk 2\nTOTAL 450"
    assert body["lines"][0] == {"text": "Aashirvad ata 5kg", "confidence": 91.5}
    assert body["mean_confidence"] == 79.19
    assert body["reliability_notice"].startswith("OCR results may contain errors")
    assert body["processing_ms"] >= 0
    assert body["error_code"] is None

    items = body["parsed"]["items"]
    assert body["parsed"]["parser_version"] == "rules-v1"
    atta = items[0]
    assert (atta["raw_text"], atta["name"], atta["quantity"], atta["unit"]) == (
        "Aashirvad ata 5kg",
        "ata",
        "5",
        "kg",
    )
    assert atta["brand"] == "Aashirvaad"
    assert atta["ocr_confidence"] == 91.5
    milk = next(i for i in items if i["raw_text"] == "milk 2")
    assert {w["code"] for w in milk["warnings"]} == {"missing_unit", "low_ocr_confidence"}
    assert milk["confidence"] == "low"

    # The engine was given the preprocessed image (black and white), not the upload.
    sent = ocr_engine.calls[0]
    assert sent.mode == "L" and set(sent.get_flattened_data()) <= {0, 255}
    assert count(db_session) == 1


def test_raw_text_is_stored_exactly(
    db_app: FastAPI, db_client: TestClient, alice: H, db_session: Session
) -> None:
    odd = "  Spaced   line  \n\nTAB\there\n१ किलो चावल\n"
    db_app.state.ocr_engine = FakeOcrEngine(((odd, Decimal("80")),))
    extraction_id = upload(db_client, alice).json()["id"]
    stored = db_session.scalar(select(OcrExtraction.raw_text))
    assert stored == odd
    assert db_client.get(f"{URL}/{extraction_id}", headers=alice).json()["raw_text"] == odd


def test_image_is_never_stored(db_client: TestClient, alice: H, db_session: Session) -> None:
    upload(db_client, alice)
    columns = {
        c["name"]
        for c in db_session.execute(
            text(
                "SELECT column_name AS name, data_type FROM information_schema.columns "
                "WHERE table_name = 'ocr_extractions'"
            )
        ).mappings()
    }
    assert not {"image", "image_data", "data", "bytes"} & columns
    assert db_session.scalar(select(OcrExtraction.image_sha256)) is not None  # only a hash


def test_no_file_is_written_to_disk_during_an_upload(
    db_client: TestClient, alice: H, monkeypatch: pytest.MonkeyPatch
) -> None:
    writes: list[str] = []
    real_open = builtins.open

    def guarded_open(file, mode="r", *args, **kwargs):  # type: ignore[no-untyped-def]
        if any(flag in mode for flag in "wax+"):
            writes.append(str(file))
        return real_open(file, mode, *args, **kwargs)

    def forbidden(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        writes.append("tempfile")
        raise AssertionError("temporary file created during upload")

    monkeypatch.setattr(builtins, "open", guarded_open)
    for name in ("SpooledTemporaryFile", "NamedTemporaryFile", "TemporaryFile", "mkstemp"):
        monkeypatch.setattr(tempfile, name, forbidden)

    big = image_bytes("PNG", (1800, 1800))  # > 1 MB would spool to disk with UploadFile
    assert (
        upload(db_client, alice, big, filename="big.png", content_type="image/png").status_code
        == 201
    )
    assert writes == []


def test_no_text_detected_is_a_valid_recorded_result(
    db_app: FastAPI, db_client: TestClient, alice: H, db_session: Session
) -> None:
    db_app.state.ocr_engine = FakeOcrEngine(())
    response = upload(db_client, alice)
    assert response.status_code == 201
    body = response.json()
    assert (body["raw_text"], body["lines"], body["mean_confidence"]) == ("", [], None)
    assert body["parsed"]["items"] == []
    assert [w["code"] for w in body["warnings"]] == ["no_text_detected"]
    assert count(db_session) == 1


def test_low_overall_confidence_is_warned(db_app: FastAPI, db_client: TestClient, alice: H) -> None:
    db_app.state.ocr_engine = FakeOcrEngine((("rlce 5kq", Decimal("31.4")),))
    body = upload(db_client, alice).json()
    assert [w["code"] for w in body["warnings"]] == ["low_ocr_confidence"]
    assert body["parsed"]["items"][0]["confidence"] == "low"


def test_missing_confidence_is_reported_as_null_not_invented(
    db_app: FastAPI, db_client: TestClient, alice: H
) -> None:
    db_app.state.ocr_engine = FakeOcrEngine((("salt", None),))
    body = upload(db_client, alice).json()
    assert body["lines"] == [{"text": "salt", "confidence": None}]
    assert body["mean_confidence"] is None
    assert body["parsed"]["items"][0]["ocr_confidence"] is None


# ------------------------------------------------------------------ validation
def test_mime_type_comes_from_the_content_not_the_client(db_client: TestClient, alice: H) -> None:
    response = upload(
        db_client,
        alice,
        image_bytes("PNG"),
        filename="photo.exe",
        content_type="application/octet-stream",
    )
    assert response.status_code == 201
    assert response.json()["image"]["mime_type"] == "image/png"
    assert response.json()["original_filename"] == "photo.exe"  # display only


def test_renamed_executable_is_415(db_client: TestClient, alice: H, db_session: Session) -> None:
    exe = b"MZ\x90\x00" + b"\x00" * 5000
    response = upload(db_client, alice, exe, filename="list.jpg", content_type="image/jpeg")
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"
    assert count(db_session) == 0


def test_gif_is_415(db_client: TestClient, alice: H) -> None:
    response = upload(
        db_client, alice, image_bytes("GIF"), filename="a.gif", content_type="image/gif"
    )
    assert response.status_code == 415


def test_six_megabytes_is_413(db_client: TestClient, alice: H, db_session: Session) -> None:
    response = upload(db_client, alice, b"\xff" * (6 * 1024 * 1024))
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
    assert count(db_session) == 0


def test_decompression_bomb_is_422(db_client: TestClient, alice: H) -> None:
    response = upload(
        db_client,
        alice,
        huge_png_header(30_000, 30_000),
        filename="bomb.png",
        content_type="image/png",
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable_image"


def test_truncated_image_is_422(db_client: TestClient, alice: H) -> None:
    data = image_bytes("JPEG", (900, 900))
    assert upload(db_client, alice, data[: len(data) // 2]).status_code == 422


def test_missing_file_is_422(db_client: TestClient, alice: H) -> None:
    response = db_client.post(
        URL,
        data={"shopping_list_id": str(uuid.uuid4())},
        files={"other": ("x.txt", b"x", "text/plain")},
        headers=alice,
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"] == [
        {"field": "file", "issue": "an image file is required"}
    ]


def test_non_multipart_body_is_400(db_client: TestClient, alice: H) -> None:
    response = db_client.post(URL, json={"file": "x"}, headers=alice)
    assert response.status_code == 400


def test_malformed_list_id_is_422(db_client: TestClient, alice: H) -> None:
    assert upload(db_client, alice, shopping_list_id="not-a-uuid").status_code == 422


def test_upload_requires_authentication(db_client: TestClient) -> None:
    response = db_client.post(URL, files={"file": ("a.jpg", image_bytes("JPEG"), "image/jpeg")})
    assert response.status_code == 401


# ------------------------------------------------------------------ engine failures
def test_missing_tesseract_is_503_and_nothing_is_recorded(
    db_app: FastAPI, db_client: TestClient, alice: H, db_session: Session
) -> None:
    db_app.state.ocr_engine = FakeOcrEngine(available=False)
    response = upload(db_client, alice)
    assert response.status_code == 503
    assert "Tesseract" in response.json()["error"]["message"]
    assert count(db_session) == 0
    assert db_client.get("/api/v1/lists", headers=alice).status_code == 200  # app still works


def test_timeout_is_504_and_recorded_as_failed(
    db_app: FastAPI, db_client: TestClient, alice: H, db_session: Session
) -> None:
    db_app.state.ocr_engine = timeout_engine()
    response = upload(db_client, alice)
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "ocr_timeout"
    row = db_session.scalars(select(OcrExtraction)).one()
    assert (row.status, row.error_code, row.raw_text, row.parsed_items) == (
        "failed",
        "ocr_timeout",
        None,
        None,
    )


def test_engine_crash_is_503_without_leaking_details(
    db_app: FastAPI, db_client: TestClient, alice: H, db_session: Session
) -> None:
    db_app.state.ocr_engine = FakeOcrEngine(error=OcrError("C:/secret/path/tesseract.exe crashed"))
    response = upload(db_client, alice)
    assert response.status_code == 503
    assert "secret" not in response.text and "C:/" not in response.text
    assert db_session.scalars(select(OcrExtraction.error_code)).one() == "ocr_failed"


def test_ocr_uploads_are_rate_limited(db_app: FastAPI, db_client: TestClient, alice: H) -> None:
    statuses = [upload(db_client, alice).status_code for _ in range(6)]
    assert statuses == [201] * 5 + [429]
    assert db_client.get(URL, headers=alice).status_code == 200  # reading history isn't limited


def test_concurrency_is_capped(db_app: FastAPI, alice: H, db_client: TestClient) -> None:
    engine = FakeOcrEngine(delay_seconds=0.3)
    slots = threading.BoundedSemaphore(2)
    user_id = db_client.get("/api/v1/auth/me", headers=alice).json()["id"]
    errors: list[BaseException] = []

    def run() -> None:
        session = db_app.state.session_factory()
        try:
            OcrService(session, engine, slots, OcrLimits(25_000_000, 30, 30)).extract(
                uuid.UUID(user_id), data=image_bytes("PNG"), filename="a.png", shopping_list_id=None
            )
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=run) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert engine.max_active == 2  # never more than the cap at once


def test_busy_server_answers_503_with_retry_after(
    db_app: FastAPI, db_session: Session, db_client: TestClient, alice: H
) -> None:
    user_id = uuid.UUID(db_client.get("/api/v1/auth/me", headers=alice).json()["id"])
    slots = threading.BoundedSemaphore(1)
    slots.acquire()  # another OCR job holds the only slot
    service = OcrService(db_session, FakeOcrEngine(), slots, OcrLimits(25_000_000, 30, 0))
    with pytest.raises(OcrBusyError) as info:
        service.extract(user_id, data=image_bytes("PNG"), filename="a.png", shopping_list_id=None)
    assert info.value.headers["Retry-After"] == "5"


# ------------------------------------------------------------------ ownership + history
def test_other_users_cannot_see_or_use_an_extraction(
    db_client: TestClient, alice: H, bob: H
) -> None:
    list_id = new_list(db_client, alice)
    extraction_id = upload(db_client, alice, shopping_list_id=list_id).json()["id"]

    assert db_client.get(f"{URL}/{extraction_id}", headers=bob).status_code == 404
    assert db_client.get(URL, headers=bob).json()["total"] == 0
    assert db_client.get(f"{URL}?shopping_list_id={list_id}", headers=bob).json()["total"] == 0
    bob_list = new_list(db_client, bob)
    bulk = {
        "source": "ocr",
        "ocr_extraction_id": extraction_id,
        "items": [{"raw_text": "salt", "name": "salt"}],
    }
    response = db_client.post(f"/api/v1/lists/{bob_list}/items/bulk", json=bulk, headers=bob)
    assert response.status_code == 404
    # Nor upload into someone else's list.
    assert upload(db_client, bob, shopping_list_id=list_id).status_code == 404


def test_history_is_paginated_newest_first_and_filterable(db_client: TestClient, alice: H) -> None:
    list_id = new_list(db_client, alice, "Diwali")
    first = upload(db_client, alice, filename="one.jpg").json()["id"]
    second = upload(db_client, alice, filename="two.jpg", shopping_list_id=list_id).json()["id"]
    third = upload(db_client, alice, filename="three.jpg").json()["id"]

    page = db_client.get(f"{URL}?limit=2", headers=alice).json()
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 0)
    assert [e["id"] for e in page["items"]] == [third, second]
    assert [
        e["id"] for e in db_client.get(f"{URL}?limit=2&offset=2", headers=alice).json()["items"]
    ] == [first]

    summary = next(e for e in page["items"] if e["id"] == second)
    assert summary["shopping_list_name"] == "Diwali"
    assert summary["text_preview"].startswith("Aashirvad ata 5kg · tata salt 1 kg")
    assert summary["suggestion_count"] == 4
    assert "lines" not in summary and "parsed" not in summary

    filtered = db_client.get(f"{URL}?shopping_list_id={list_id}", headers=alice).json()
    assert [e["id"] for e in filtered["items"]] == [second]
    assert db_client.get(f"{URL}?limit=101", headers=alice).status_code == 422


def test_get_extraction_returns_the_stored_result(db_client: TestClient, alice: H) -> None:
    created = upload(db_client, alice).json()
    fetched = db_client.get(f"{URL}/{created['id']}", headers=alice).json()
    assert fetched == created
    assert db_client.get(f"{URL}/{uuid.uuid4()}", headers=alice).status_code == 404


# ------------------------------------------------------------------ saving confirmed items
def test_confirmed_items_are_saved_as_ocr_items_linked_to_the_extraction(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    list_id = new_list(db_client, alice)
    extraction = upload(db_client, alice).json()  # scanned without choosing a list
    bulk = {
        "source": "ocr",
        "ocr_extraction_id": extraction["id"],
        "items": [
            # corrected by the user: "ata" -> "atta"; raw_text stays the OCR line
            {
                "raw_text": "Aashirvad ata 5kg",
                "name": "atta",
                "brand": "Aashirvaad",
                "quantity": "5",
                "unit": "kg",
            },
            {"raw_text": "milk 2", "name": "milk", "quantity": "2", "unit": "l"},
        ],
    }
    response = db_client.post(f"/api/v1/lists/{list_id}/items/bulk", json=bulk, headers=alice)
    assert response.status_code == 201
    saved = response.json()["items"]
    assert [(i["source"], i["ocr_extraction_id"], i["raw_text"]) for i in saved] == [
        ("ocr", extraction["id"], "Aashirvad ata 5kg"),
        ("ocr", extraction["id"], "milk 2"),
    ]
    # The scan is now attached to the list it was saved into.
    assert (
        db_client.get(f"{URL}/{extraction['id']}", headers=alice).json()["shopping_list_id"]
        == list_id
    )


def test_items_cannot_be_saved_from_a_failed_scan(
    db_app: FastAPI, db_client: TestClient, alice: H
) -> None:
    db_app.state.ocr_engine = timeout_engine()
    upload(db_client, alice)
    failed_id = db_client.get(URL, headers=alice).json()["items"][0]["id"]
    list_id = new_list(db_client, alice)
    bulk = {
        "source": "ocr",
        "ocr_extraction_id": failed_id,
        "items": [{"raw_text": "salt", "name": "salt"}],
    }
    response = db_client.post(f"/api/v1/lists/{list_id}/items/bulk", json=bulk, headers=alice)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_ocr_extraction"


# ------------------------------------------------------------------ cascades
def test_deleting_a_list_keeps_the_scan_history_unlinked(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    list_id = new_list(db_client, alice)
    extraction_id = upload(db_client, alice, shopping_list_id=list_id).json()["id"]
    bulk = {
        "source": "ocr",
        "ocr_extraction_id": extraction_id,
        "items": [{"raw_text": "salt", "name": "salt"}],
    }
    db_client.post(f"/api/v1/lists/{list_id}/items/bulk", json=bulk, headers=alice)

    assert db_client.delete(f"/api/v1/lists/{list_id}", headers=alice).status_code == 204
    kept = db_client.get(f"{URL}/{extraction_id}", headers=alice).json()
    assert kept["shopping_list_id"] is None  # ON DELETE SET NULL
    assert db_session.scalar(select(func.count()).select_from(ShoppingListItem)) == 0


def test_deleting_a_user_deletes_their_extractions(
    db_client: TestClient, alice: H, db_session: Session
) -> None:
    upload(db_client, alice)
    db_session.execute(text("DELETE FROM users"))
    db_session.commit()
    assert count(db_session) == 0
