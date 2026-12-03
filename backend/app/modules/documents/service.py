"""Student photo and scanned documents (FR-STU-5, NFR-SEC-3). Services never commit.

Rules:
- the type is recognised from the content (`core.files.detect_type`), never from the name or
  the browser's content type; photos are JPEG, PNG or WebP up to 2 MB, documents PDF, JPEG or
  PNG up to 5 MB;
- a photo is re-encoded as JPEG of at most 600 px (`core.images.reencode_photo`);
- files are stored under random names (`core.storage`); the original name is kept only in
  the database, so a name such as `../../etc/passwd` has no effect on where a file goes;
- replacing a photo or deleting a document removes the old file; deleting a student removes
  their files.
"""

import re
import unicodedata
from pathlib import PurePosixPath, PureWindowsPath
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.audit import AuditAction
from app.core.config import API_PREFIX
from app.core.errors import NotFound, ValidationFailed
from app.core.files import (
    DOCUMENT_MAX_BYTES,
    DOCUMENT_TYPES,
    IMAGE_MAX_BYTES,
    IMAGE_TYPES,
    SUFFIXES,
    detect_type,
)
from app.core.images import NotAnImage, reencode_photo
from app.core.pagination import Page, PageParams, paginate
from app.core.storage import Storage
from app.modules.documents.models import DocumentKind, StudentDocument
from app.modules.documents.schemas import DocumentRead
from app.modules.students.models import Student
from app.modules.students.service import delete_student, student_name
from app.modules.users.models import User

PHOTO_MAX_SIDE = 600
_UNSAFE = re.compile(r"[\x00-\x1f\x7f]")


def _check(data: bytes, *, max_bytes: int, allowed: frozenset[str]) -> str:
    """The detected MIME type, or 422 on `file` (`required`, `file_too_large`,
    `unsupported_file_type`)."""
    if not data:
        raise ValidationFailed([{"field": "file", "code": "required"}])
    if len(data) > max_bytes:
        raise ValidationFailed([{"field": "file", "code": "file_too_large"}])
    mime = detect_type(data)
    if mime not in allowed:
        raise ValidationFailed([{"field": "file", "code": "unsupported_file_type"}])
    return mime


def display_name(name: str | None, mime: str) -> str:
    """The name to show and offer on download: the last path part only, without control
    characters, at most 255 characters. It is never used as a storage path."""
    raw = name or ""
    base = PureWindowsPath(PurePosixPath(raw).name).name
    clean = _UNSAFE.sub("", unicodedata.normalize("NFC", base)).strip(" .")
    return (clean or f"document{SUFFIXES[mime]}")[:255]


# --- photo ------------------------------------------------------------------------------------


def photo_url(student: Student) -> str | None:
    """Versioned URL of the photo (the random file name changes with each upload)."""
    if not student.photo_path:
        return None
    version = PurePosixPath(student.photo_path).stem[:12]
    return f"{API_PREFIX}/students/{student.id}/photo?v={version}"


def save_photo(db: Session, storage: Storage, *, actor: User, student: Student, data: bytes) -> str:
    """Store a new photo (re-encoded, at most 600 px) and remove the old file."""
    _check(data, max_bytes=IMAGE_MAX_BYTES, allowed=IMAGE_TYPES)
    try:
        jpeg = reencode_photo(data, max_side=PHOTO_MAX_SIDE)
    except NotAnImage:
        raise ValidationFailed([{"field": "file", "code": "unsupported_file_type"}]) from None
    previous = student.photo_path
    student.photo_path = storage.save(jpeg, suffix=".jpg")
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "student",
        student.id,
        f"{'Replaced' if previous else 'Added'} the photo of {student_name(student)}",
        {"photo": [previous is not None, True]},
    )
    if previous:
        storage.delete(previous)
    url = photo_url(student)
    assert url is not None
    return url


def read_photo(storage: Storage, student: Student) -> bytes:
    if not student.photo_path:
        raise NotFound("This student has no photo.")
    try:
        return storage.open(student.photo_path)
    except FileNotFoundError:
        raise NotFound("The photo file is missing.") from None


def delete_photo(db: Session, storage: Storage, *, actor: User, student: Student) -> None:
    if not student.photo_path:
        raise NotFound("This student has no photo.")
    previous = student.photo_path
    student.photo_path = None
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "student",
        student.id,
        f"Removed the photo of {student_name(student)}",
        {"photo": [True, False]},
    )
    storage.delete(previous)


# --- documents --------------------------------------------------------------------------------


def document_read(document: StudentDocument) -> DocumentRead:
    return DocumentRead(
        id=document.id,
        student_id=document.student_id,
        kind=document.kind,
        original_name=document.original_name,
        mime_type=document.mime_type,
        size_bytes=document.size_bytes,
        uploaded_by_name=document.uploader.full_name,
        created_at=document.created_at,
        download_url=(
            f"{API_PREFIX}/students/{document.student_id}/documents/{document.id}/download"
        ),
    )


def list_documents(db: Session, student: Student, params: PageParams) -> Page[DocumentRead]:
    """Newest first."""
    stmt = (
        select(StudentDocument)
        .where(StudentDocument.student_id == student.id)
        .options(selectinload(StudentDocument.uploader))
        .order_by(StudentDocument.created_at.desc(), StudentDocument.id.desc())
    )
    return paginate(db, stmt, params).map(document_read)


def get_document(db: Session, student: Student, document_id: int) -> StudentDocument:
    document = db.scalars(
        select(StudentDocument)
        .where(StudentDocument.id == document_id, StudentDocument.student_id == student.id)
        .options(selectinload(StudentDocument.uploader))
    ).one_or_none()
    if document is None:
        raise NotFound("Document not found.")
    return document


def add_document(
    db: Session,
    storage: Storage,
    *,
    actor: User,
    student: Student,
    kind: DocumentKind,
    data: bytes,
    filename: str | None,
) -> StudentDocument:
    mime = _check(data, max_bytes=DOCUMENT_MAX_BYTES, allowed=DOCUMENT_TYPES)
    document = StudentDocument(
        student_id=student.id,
        kind=kind,
        file_path=storage.save(data, suffix=SUFFIXES[mime]),
        original_name=display_name(filename, mime),
        mime_type=mime,
        size_bytes=len(data),
        uploaded_by=actor.id,
    )
    db.add(document)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "student",
        student.id,
        f"Added a document ({kind.value}) to {student_name(student)}",
        {"document": [None, f"{kind.value}: {document.original_name}"]},
    )
    return get_document(db, student, document.id)


def read_document(storage: Storage, document: StudentDocument) -> bytes:
    try:
        return storage.open(document.file_path)
    except FileNotFoundError:
        raise NotFound("The document file is missing.") from None


def delete_document(
    db: Session, storage: Storage, *, actor: User, student: Student, document: StudentDocument
) -> None:
    path, label = document.file_path, f"{document.kind.value}: {document.original_name}"
    db.delete(document)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "student",
        student.id,
        f"Removed a document ({document.kind.value}) from {student_name(student)}",
        {"document": [label, None]},
    )
    storage.delete(path)


def delete_student_with_files(
    db: Session, storage: Storage, *, actor: User, student: Student
) -> None:
    """Delete the student (documents go with them, ON DELETE CASCADE), then their files."""
    paths = list(
        db.scalars(
            select(StudentDocument.file_path).where(StudentDocument.student_id == student.id)
        )
    )
    if student.photo_path:
        paths.append(student.photo_path)
    delete_student(db, actor=actor, student=student)
    for path in paths:
        storage.delete(path)


def content_disposition(name: str) -> str:
    """`attachment` with an ASCII fallback name and the exact name in RFC 5987 form."""
    fallback = "".join(c if c.isascii() and c not in '"\\' else "_" for c in name) or "document"
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name, safe='')}"
