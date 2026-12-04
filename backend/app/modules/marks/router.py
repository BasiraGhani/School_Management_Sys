"""Mark sheets and marks entry (FR-EXM-2…4).

Teachers (`marks:enter`) work on the sheets of the subjects they teach, while a sheet is a
draft; `marks:lock` reaches every sheet, edits submitted ones, and locks and unlocks.
"""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query

from app.core.db import DbSession
from app.core.permissions import Permission, require, require_any
from app.modules.classes.service import get_section
from app.modules.exams.service import get_exam
from app.modules.marks import service
from app.modules.marks.schemas import MarkIn, SectionSheets, SheetLock, SheetRead, SheetUnlock
from app.modules.users.models import User

router = APIRouter(tags=["marks"])

Enterer = Annotated[User, Depends(require_any(Permission.MARKS_ENTER, Permission.MARKS_LOCK))]
Locker = Annotated[User, Depends(require(Permission.MARKS_LOCK))]
SheetId = Annotated[int, Path(ge=1)]


@router.get("/exams/{exam_id}/mark-sheets", response_model=SectionSheets)
def section_sheets(
    exam_id: Annotated[int, Path(ge=1)],
    actor: Enterer,
    db: DbSession,
    section_id: Annotated[int, Query(ge=1)],
) -> SectionSheets:
    """One sheet per subject of the grade's curriculum (a teacher's own subjects only), created
    on first access, with entered / total counts."""
    return service.section_sheets(
        db, actor=actor, exam=get_exam(db, exam_id), section=get_section(db, section_id)
    )


@router.get("/mark-sheets/{sheet_id}", response_model=SheetRead)
def read_sheet(sheet_id: SheetId, user: Enterer, db: DbSession) -> SheetRead:
    """The section's active students with their marks; students who left keep theirs."""
    sheet = service.get_sheet(db, sheet_id)
    service.ensure_in_scope(db, user, sheet)
    return service.sheet_read(db, sheet)


@router.put("/mark-sheets/{sheet_id}/marks", response_model=SheetRead)
def save_marks(
    sheet_id: SheetId,
    items: Annotated[list[MarkIn], Body(max_length=1000)],
    actor: Enterer,
    db: DbSession,
) -> SheetRead:
    """Create or change the listed students' marks; all or nothing."""
    sheet = service.save_marks(db, actor=actor, sheet=service.get_sheet(db, sheet_id), items=items)
    return service.sheet_read(db, sheet)


@router.post("/mark-sheets/{sheet_id}/submit", response_model=SheetRead)
def submit(sheet_id: SheetId, actor: Enterer, db: DbSession) -> SheetRead:
    """draft → submitted; 422 `missing` lists students without a mark."""
    sheet = service.submit(db, actor=actor, sheet=service.get_sheet(db, sheet_id))
    return service.sheet_read(db, sheet)


@router.post("/mark-sheets/{sheet_id}/lock", response_model=SheetRead)
def lock(
    sheet_id: SheetId, actor: Locker, db: DbSession, body: SheetLock | None = None
) -> SheetRead:
    """submitted → locked."""
    reason = body.reason if body else None
    sheet = service.lock(db, actor=actor, sheet=service.get_sheet(db, sheet_id), reason=reason)
    return service.sheet_read(db, sheet)


@router.post("/mark-sheets/{sheet_id}/unlock", response_model=SheetRead)
def unlock(sheet_id: SheetId, body: SheetUnlock, actor: Locker, db: DbSession) -> SheetRead:
    """locked → draft, with a reason."""
    sheet = service.unlock(
        db, actor=actor, sheet=service.get_sheet(db, sheet_id), reason=body.reason
    )
    return service.sheet_read(db, sheet)
