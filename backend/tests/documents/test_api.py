"""Student photo and documents (P3-03)."""

import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.images import NotAnImage, reencode_photo
from app.core.permissions import Role
from app.modules.documents.service import display_name
from tests.academics.helpers import field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import STUDENTS, admit

H = dict[Role, dict[str, str]]
PDF = b"%PDF-1.7\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"


def image(fmt: str, size: tuple[int, int] = (1200, 800), mode: str = "RGB", **save: Any) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, (200, 30, 30) if mode == "RGB" else None).save(out, format=fmt, **save)
    return out.getvalue()


def stored_files(settings: Any) -> list[str]:
    return sorted(
        str(p.relative_to(settings.UPLOAD_DIR))
        for p in settings.UPLOAD_DIR.rglob("*")
        if p.is_file()
    )


@pytest.fixture
def student(client: TestClient, headers: H) -> dict[str, Any]:
    return admit(client, headers[Role.REGISTRAR])


def upload_photo(
    client: TestClient,
    headers: dict[str, str],
    student: dict[str, Any],
    data: bytes,
    name: str = "photo.png",
) -> Any:
    return client.post(
        f"{STUDENTS}/{student['id']}/photo",
        headers=headers,
        files={"file": (name, data, "image/png")},
    )


def upload_document(
    client: TestClient,
    headers: dict[str, str],
    student: dict[str, Any],
    data: bytes,
    name: str = "tazkira.pdf",
    kind: str = "tazkira",
) -> Any:
    return client.post(
        f"{STUDENTS}/{student['id']}/documents",
        headers=headers,
        data={"kind": kind},
        files={"file": (name, data, "application/pdf")},
    )


# --- photo ------------------------------------------------------------------------------------


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_a_photo_is_reencoded_as_jpeg_of_at_most_600px(
    client: TestClient, headers: H, student: dict[str, Any], fmt: str
) -> None:
    response = upload_photo(client, headers[Role.REGISTRAR], student, image(fmt))

    assert response.status_code == 200
    url = response.json()["photo_url"]
    assert url.startswith(f"/api/v1/students/{student['id']}/photo?v=")
    photo = client.get(url, headers=headers[Role.ACCOUNTANT])
    assert photo.status_code == 200
    assert photo.headers["content-type"] == "image/jpeg"
    assert photo.headers["x-content-type-options"] == "nosniff"
    with Image.open(io.BytesIO(photo.content)) as stored:
        assert stored.format == "JPEG"
        assert stored.size == (600, 400)


def test_a_transparent_png_and_a_small_photo(
    client: TestClient, headers: H, student: dict[str, Any]
) -> None:
    response = upload_photo(
        client, headers[Role.REGISTRAR], student, image("PNG", (120, 160), "RGBA")
    )

    photo = client.get(response.json()["photo_url"], headers=headers[Role.REGISTRAR])
    with Image.open(io.BytesIO(photo.content)) as stored:
        assert stored.size == (120, 160)  # never enlarged


@pytest.mark.parametrize(
    ("data", "name", "code"),
    [
        (b"just text, not an image", "photo.png", "unsupported_file_type"),
        (
            b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>",
            "photo.jpg",
            "unsupported_file_type",
        ),
        (PDF, "photo.png", "unsupported_file_type"),
        (
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
            "photo.png",
            "unsupported_file_type",
        ),  # PNG header only
        (b"", "photo.png", "required"),
        (image("PNG") + b"\x00" * (2 * 1024 * 1024), "big.png", "file_too_large"),
    ],
)
def test_a_photo_must_really_be_a_small_image(
    client: TestClient,
    headers: H,
    student: dict[str, Any],
    settings: Any,
    data: bytes,
    name: str,
    code: str,
) -> None:
    response = upload_photo(client, headers[Role.REGISTRAR], student, data, name)

    assert response.status_code == 422
    assert field_codes(response) == {("file", code)}
    assert stored_files(settings) == []


def test_replacing_a_photo_removes_the_old_file(
    client: TestClient, headers: H, student: dict[str, Any], settings: Any, db_session: Session
) -> None:
    first = upload_photo(client, headers[Role.REGISTRAR], student, image("PNG")).json()["photo_url"]
    files_after_first = stored_files(settings)

    second = upload_photo(client, headers[Role.REGISTRAR], student, image("JPEG")).json()[
        "photo_url"
    ]

    files_after_second = stored_files(settings)
    assert len(files_after_first) == len(files_after_second) == 1
    assert files_after_first != files_after_second
    assert first != second
    summaries = [
        e.summary
        for e in db_session.scalars(select(AuditLog).where(AuditLog.summary.contains("photo")))
    ]
    assert any(s.startswith("Added the photo") for s in summaries)
    assert any(s.startswith("Replaced the photo") for s in summaries)


def test_deleting_the_photo(
    client: TestClient, headers: H, student: dict[str, Any], settings: Any
) -> None:
    url = f"{STUDENTS}/{student['id']}/photo"
    upload_photo(client, headers[Role.REGISTRAR], student, image("PNG"))

    assert client.delete(url, headers=headers[Role.REGISTRAR]).status_code == 204
    assert stored_files(settings) == []
    assert client.get(url, headers=headers[Role.REGISTRAR]).status_code == 404
    assert client.delete(url, headers=headers[Role.REGISTRAR]).status_code == 404


def test_reencoding_refuses_what_is_not_an_image() -> None:
    with pytest.raises(NotAnImage):
        reencode_photo(b"\xff\xd8\xff" + b"garbage" * 10)


# --- documents --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "mime"),
    [(PDF, "application/pdf"), (image("JPEG"), "image/jpeg"), (image("PNG"), "image/png")],
)
def test_upload_list_and_download_a_document(
    client: TestClient, headers: H, student: dict[str, Any], data: bytes, mime: str
) -> None:
    created = upload_document(client, headers[Role.REGISTRAR], student, data, name="تذکره ۱.pdf")

    assert created.status_code == 201
    doc = created.json()
    assert (doc["kind"], doc["original_name"], doc["mime_type"], doc["size_bytes"]) == (
        "tazkira",
        "تذکره ۱.pdf",
        mime,
        len(data),
    )
    assert doc["uploaded_by_name"].startswith("Test User")  # the registrar who uploaded it
    listed = client.get(
        f"{STUDENTS}/{student['id']}/documents", headers=headers[Role.ACCOUNTANT]
    ).json()
    assert [d["id"] for d in listed["items"]] == [doc["id"]]

    download = client.get(doc["download_url"], headers=headers[Role.ACCOUNTANT])
    assert download.status_code == 200
    assert download.content == data
    assert download.headers["content-type"] == mime
    assert download.headers["x-content-type-options"] == "nosniff"
    disposition = download.headers["content-disposition"]
    assert disposition.startswith('attachment; filename="')
    assert "filename*=UTF-8''%D8%AA%D8%B0%DA%A9%D8%B1%D9%87" in disposition


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"MZ\x90\x00 an exe renamed to pdf", "unsupported_file_type"),
        (image("WEBP"), "unsupported_file_type"),  # documents: PDF, JPEG, PNG only
        (b"", "required"),
        (PDF + b"\x00" * (5 * 1024 * 1024), "file_too_large"),
    ],
)
def test_a_document_is_checked_by_content_and_size(
    client: TestClient, headers: H, student: dict[str, Any], settings: Any, data: bytes, code: str
) -> None:
    response = upload_document(client, headers[Role.REGISTRAR], student, data)

    assert response.status_code == 422
    assert field_codes(response) == {("file", code)}
    assert stored_files(settings) == []


def test_a_document_kind_is_required(
    client: TestClient, headers: H, student: dict[str, Any]
) -> None:
    response = upload_document(client, headers[Role.REGISTRAR], student, PDF, kind="passport")

    assert ("kind", "enum") in field_codes(response)


def test_path_traversal_in_the_name_has_no_effect(
    client: TestClient, headers: H, student: dict[str, Any], settings: Any
) -> None:
    doc = upload_document(
        client, headers[Role.REGISTRAR], student, PDF, name="../../../etc/passwd"
    ).json()

    assert doc["original_name"] == "passwd"
    files = stored_files(settings)
    assert len(files) == 1
    assert "passwd" not in files[0] and ".." not in files[0]
    assert (settings.UPLOAD_DIR / files[0]).resolve().is_relative_to(settings.UPLOAD_DIR.resolve())


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("..\\..\\windows\\win.ini", "win.ini"),
        ("report\x00.pdf", "report.pdf"),
        ("   ", "document.pdf"),
        (None, "document.pdf"),
        ("a" * 300 + ".pdf", "a" * 255),
    ],
)
def test_display_names_are_cleaned(name: str | None, expected: str) -> None:
    assert display_name(name, "application/pdf") == expected


def test_deleting_a_document_removes_its_file(
    client: TestClient, headers: H, student: dict[str, Any], settings: Any, db_session: Session
) -> None:
    doc = upload_document(client, headers[Role.REGISTRAR], student, PDF).json()
    url = f"{STUDENTS}/{student['id']}/documents/{doc['id']}"

    assert client.delete(url, headers=headers[Role.REGISTRAR]).status_code == 204
    assert stored_files(settings) == []
    assert client.get(f"{url}/download", headers=headers[Role.REGISTRAR]).status_code == 404
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.summary.startswith("Removed a document"))
    ).one()
    assert entry.changes == {"document": ["tazkira: tazkira.pdf", None]}


def test_deleting_a_student_removes_their_files(
    client: TestClient, headers: H, student: dict[str, Any], settings: Any
) -> None:
    upload_photo(client, headers[Role.REGISTRAR], student, image("PNG"))
    upload_document(client, headers[Role.REGISTRAR], student, PDF)
    assert len(stored_files(settings)) == 2

    assert (
        client.delete(f"{STUDENTS}/{student['id']}", headers=headers[Role.ADMIN]).status_code == 204
    )

    assert stored_files(settings) == []


def test_a_document_of_another_student_is_not_found(
    client: TestClient, headers: H, student: dict[str, Any]
) -> None:
    other = admit(client, headers[Role.REGISTRAR], first_name="زهرا")
    doc = upload_document(client, headers[Role.REGISTRAR], other, PDF).json()

    url = f"{STUDENTS}/{student['id']}/documents/{doc['id']}"
    assert client.get(f"{url}/download", headers=headers[Role.ADMIN]).status_code == 404
    assert client.delete(url, headers=headers[Role.ADMIN]).status_code == 404


# --- rule 28 ----------------------------------------------------------------------------------


def test_downloads_need_students_read(
    client: TestClient, headers: H, student: dict[str, Any]
) -> None:
    upload_photo(client, headers[Role.REGISTRAR], student, image("PNG"))
    doc = upload_document(client, headers[Role.REGISTRAR], student, PDF).json()
    base = f"{STUDENTS}/{student['id']}"

    for url in (f"{base}/photo", doc["download_url"], f"{base}/documents"):
        assert client.get(url).status_code == 401, url
        assert client.get(url, headers=headers[Role.TEACHER]).status_code == 403, url


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_uploads_and_deletes_need_students_write(
    client: TestClient, headers: H, student: dict[str, Any], role: Role
) -> None:
    doc = upload_document(client, headers[Role.REGISTRAR], student, PDF).json()
    base = f"{STUDENTS}/{student['id']}"

    assert upload_photo(client, headers[role], student, image("PNG")).status_code == 403
    assert client.delete(f"{base}/photo", headers=headers[role]).status_code == 403
    assert upload_document(client, headers[role], student, PDF).status_code == 403
    assert client.delete(f"{base}/documents/{doc['id']}", headers=headers[role]).status_code == 403


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/9999/photo"),
        ("delete", "/9999/photo"),
        ("get", "/9999/documents"),
        ("get", "/{id}/documents/9999/download"),
        ("delete", "/{id}/documents/9999"),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, headers: H, student: dict[str, Any], method: str, path: str
) -> None:
    response = client.request(
        method, STUDENTS + path.format(id=student["id"]), headers=headers[Role.ADMIN]
    )

    assert response.status_code == 404
    assert error_code(response) == "not_found"


def test_uploading_for_an_unknown_student_is_404(client: TestClient, headers: H) -> None:
    response = client.post(
        f"{STUDENTS}/9999/photo",
        headers=headers[Role.ADMIN],
        files={"file": ("p.png", image("PNG"), "image/png")},
    )
    assert response.status_code == 404


def test_reencoding_grayscale_and_refusing_huge_dimensions() -> None:
    gray = reencode_photo(image("PNG", (900, 300), "L"))
    with Image.open(io.BytesIO(gray)) as stored:
        assert (stored.mode, stored.size) == ("RGB", (600, 200))

    # A tiny file that claims 8000 x 6000 pixels is refused before it is decoded.
    huge = io.BytesIO()
    Image.new("1", (8000, 6000)).save(huge, format="PNG")
    assert len(huge.getvalue()) < 2 * 1024 * 1024
    with pytest.raises(NotAnImage):
        reencode_photo(huge.getvalue())


def test_a_missing_file_is_404_not_500(
    client: TestClient, headers: H, student: dict[str, Any], settings: Any
) -> None:
    upload_photo(client, headers[Role.REGISTRAR], student, image("PNG"))
    doc = upload_document(client, headers[Role.REGISTRAR], student, PDF).json()
    for path in settings.UPLOAD_DIR.rglob("*"):
        if path.is_file():
            path.unlink()

    assert (
        client.get(f"{STUDENTS}/{student['id']}/photo", headers=headers[Role.ADMIN]).status_code
        == 404
    )
    assert client.get(doc["download_url"], headers=headers[Role.ADMIN]).status_code == 404


def test_student_responses_carry_the_photo_url(
    client: TestClient, headers: H, student: dict[str, Any]
) -> None:
    assert (
        client.get(f"{STUDENTS}/{student['id']}", headers=headers[Role.REGISTRAR]).json()[
            "photo_url"
        ]
        is None
    )

    url = upload_photo(client, headers[Role.REGISTRAR], student, image("PNG")).json()["photo_url"]

    assert (
        client.get(f"{STUDENTS}/{student['id']}", headers=headers[Role.REGISTRAR]).json()[
            "photo_url"
        ]
        == url
    )
    listed = client.get(STUDENTS, headers=headers[Role.REGISTRAR]).json()["items"]
    assert [s["photo_url"] for s in listed] == [url]
