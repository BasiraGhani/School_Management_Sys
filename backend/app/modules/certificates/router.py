"""Certificates (FR-RPT-2): templates are edited with `settings:manage`; issuing one for a
student needs `students:write`."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.core.db import DbSession
from app.core.permissions import Permission, require
from app.modules.certificates import service
from app.modules.certificates.schemas import CertificateIssue, CertificateRead, CertificateTemplates
from app.modules.students.service import get_student
from app.modules.users.models import User

router = APIRouter(tags=["certificates"])

SettingsManager = Annotated[User, Depends(require(Permission.SETTINGS_MANAGE))]
Writer = Annotated[User, Depends(require(Permission.STUDENTS_WRITE))]


@router.get("/settings/certificate-templates", response_model=CertificateTemplates)
def read_templates(_: SettingsManager, db: DbSession) -> CertificateTemplates:
    """The certificate number format and each certificate's text per language."""
    return service.get_templates(db)


@router.put("/settings/certificate-templates", response_model=CertificateTemplates)
def save_templates(
    body: CertificateTemplates, actor: SettingsManager, db: DbSession
) -> CertificateTemplates:
    """Replace them. A `{{…}}` that is not a known placeholder is 422 `unknown_placeholder`."""
    return service.save_templates(db, actor=actor, templates=body)


@router.post(
    "/students/{student_id}/certificates",
    response_model=CertificateRead,
    status_code=status.HTTP_201_CREATED,
)
def issue_certificate(
    student_id: Annotated[int, Path(ge=1)],
    body: CertificateIssue,
    actor: Writer,
    db: DbSession,
) -> CertificateRead:
    """Issue an enrollment certificate or a leaving letter in a language, with the next
    certificate number; audited. The body is plain text."""
    return service.issue(db, actor=actor, student=get_student(db, student_id), data=body)
