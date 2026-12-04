"""/students/{id}/photo and /students/{id}/documents (FR-STU-5, NFR-SEC-3).

Read and download need `students:read`; upload and delete need `students:write`. Files are
only ever served through these endpoints, never from the upload directory.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, Response, UploadFile, status

from app.core.db import DbSession
from app.core.deps import get_storage
from app.core.files import DOCUMENT_MAX_BYTES, IMAGE_MAX_BYTES
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require, require_any
from app.core.scope import ensure_student_in_scope, is_scoped
from app.core.storage import Storage
from app.modules.documents import service
from app.modules.documents.models import DocumentKind
from app.modules.documents.schemas import DocumentRead, PhotoRead
from app.modules.students.service import get_student
from app.modules.users.models import User

router = APIRouter(prefix="/students/{student_id}", tags=["student files"])

Reader = Annotated[User, Depends(require(Permission.STUDENTS_READ))]
OwnReader = Annotated[
    User, Depends(require_any(Permission.STUDENTS_READ, Permission.STUDENTS_READ_OWN))
]
Writer = Annotated[User, Depends(require(Permission.STUDENTS_WRITE))]
FileStorage = Annotated[Storage, Depends(get_storage)]
StudentId = Annotated[int, Path(ge=1)]
DocumentId = Annotated[int, Path(ge=1)]
PRIVATE = {"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"}


@router.post("/photo", response_model=PhotoRead)
def upload_photo(
    student_id: StudentId,
    actor: Writer,
    db: DbSession,
    storage: FileStorage,
    file: Annotated[UploadFile, File(description="JPEG, PNG or WebP, at most 2 MB")],
) -> PhotoRead:
    """Replaces any earlier photo. Stored as JPEG of at most 600 px."""
    data = file.file.read(IMAGE_MAX_BYTES + 1)  # one byte more is enough to know it is too big
    url = service.save_photo(
        db, storage, actor=actor, student=get_student(db, student_id), data=data
    )
    return PhotoRead(photo_url=url)


@router.get("/photo", response_class=Response, responses={200: {"content": {"image/jpeg": {}}}})
def read_photo(
    student_id: StudentId, user: OwnReader, db: DbSession, storage: FileStorage
) -> Response:
    """Teachers may see the photos of their own students (ARCHITECTURE.md §4.3)."""
    student = get_student(db, student_id)
    if is_scoped(user, Permission.STUDENTS_READ):
        ensure_student_in_scope(db, user, student.id)
    data = service.read_photo(storage, student)
    return Response(content=data, media_type="image/jpeg", headers=PRIVATE)


@router.delete("/photo", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_photo(
    student_id: StudentId, actor: Writer, db: DbSession, storage: FileStorage
) -> Response:
    service.delete_photo(db, storage, actor=actor, student=get_student(db, student_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/documents", response_model=Page[DocumentRead])
def list_documents(
    student_id: StudentId, _: Reader, db: DbSession, params: Pagination
) -> Page[DocumentRead]:
    """Newest first."""
    return service.list_documents(db, get_student(db, student_id), params)


@router.post("/documents", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def upload_document(
    student_id: StudentId,
    actor: Writer,
    db: DbSession,
    storage: FileStorage,
    kind: Annotated[DocumentKind, Form()],
    file: Annotated[UploadFile, File(description="PDF, JPEG or PNG, at most 5 MB")],
) -> DocumentRead:
    data = file.file.read(DOCUMENT_MAX_BYTES + 1)
    document = service.add_document(
        db,
        storage,
        actor=actor,
        student=get_student(db, student_id),
        kind=kind,
        data=data,
        filename=file.filename,
    )
    return service.document_read(document)


@router.get(
    "/documents/{document_id}/download",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}, "image/jpeg": {}, "image/png": {}}}},
)
def download_document(
    student_id: StudentId,
    document_id: DocumentId,
    _: Reader,
    db: DbSession,
    storage: FileStorage,
) -> Response:
    document = service.get_document(db, get_student(db, student_id), document_id)
    return Response(
        content=service.read_document(storage, document),
        media_type=document.mime_type,
        headers={
            **PRIVATE,
            "Content-Disposition": service.content_disposition(document.original_name),
        },
    )


@router.delete(
    "/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete_document(
    student_id: StudentId,
    document_id: DocumentId,
    actor: Writer,
    db: DbSession,
    storage: FileStorage,
) -> Response:
    student = get_student(db, student_id)
    service.delete_document(
        db,
        storage,
        actor=actor,
        student=student,
        document=service.get_document(db, student, document_id),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
