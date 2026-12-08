"""Promotion and year rollover (FR-PRO-1…4). Everything needs `promotion:manage`."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.core.db import DbSession
from app.core.permissions import Permission, require
from app.modules.academics.service import get_year
from app.modules.promotion import service
from app.modules.promotion.schemas import (
    CopyResult,
    CopyStructure,
    RolloverApply,
    RolloverPreview,
    RolloverRequest,
    RolloverResult,
)
from app.modules.users.models import User

router = APIRouter(prefix="/academic-years", tags=["promotion"])

Manager = Annotated[User, Depends(require(Permission.PROMOTION_MANAGE))]
YearId = Annotated[int, Path(ge=1)]


@router.post("/{year_id}/copy-structure", response_model=CopyResult)
def copy_structure(
    year_id: YearId, body: CopyStructure, actor: Manager, db: DbSession
) -> CopyResult:
    """Create the sections (and optionally class teachers and teaching assignments) the target
    year does not have yet."""
    return service.copy_structure(db, actor=actor, source=get_year(db, year_id), data=body)


@router.post("/{year_id}/rollover/preview", response_model=RolloverPreview)
def rollover_preview(
    year_id: YearId, body: RolloverRequest, _: Manager, db: DbSession
) -> RolloverPreview:
    """Each section's students with their outcome, proposed action and target section."""
    return service.preview(db, source=get_year(db, year_id), target_year_id=body.target_year_id)


@router.post("/{year_id}/rollover/apply", response_model=RolloverResult)
def rollover_apply(
    year_id: YearId, body: RolloverApply, actor: Manager, db: DbSession
) -> RolloverResult:
    """Enroll the listed sections' students in the target year and complete their enrollments;
    graduate passing last-grade students. All or nothing; safe to run again."""
    return service.apply(db, actor=actor, source=get_year(db, year_id), data=body)
