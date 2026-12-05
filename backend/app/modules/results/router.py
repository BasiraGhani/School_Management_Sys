"""Annual results (FR-RES-1…3, FR-RES-7).

Read: `results:read` (teachers: their sections only); compute, finalise: `results:compute`;
reopen and override: admins, with `results:compute`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.core.db import DbSession
from app.core.permissions import Permission, require
from app.modules.classes.service import get_section
from app.modules.results import service
from app.modules.results.schemas import ResultOverride, ResultRead, ResultsReopen, SectionResults
from app.modules.users.models import User

router = APIRouter(tags=["results"])

Reader = Annotated[User, Depends(require(Permission.RESULTS_READ))]
Computer = Annotated[User, Depends(require(Permission.RESULTS_COMPUTE))]
SectionId = Annotated[int, Path(ge=1)]
EnrollmentId = Annotated[int, Path(ge=1)]


@router.post("/sections/{section_id}/results/compute", response_model=SectionResults)
def compute(section_id: SectionId, actor: Computer, db: DbSession) -> SectionResults:
    """Compute and store the section's results, replacing earlier ones. 409 `sheets_not_locked`
    lists the sheets that are missing or not locked."""
    return service.compute(db, actor=actor, section=get_section(db, section_id))


@router.get("/sections/{section_id}/results", response_model=SectionResults)
def section_results(section_id: SectionId, user: Reader, db: DbSession) -> SectionResults:
    """By rank (unranked last), then roll number and name."""
    return service.read_section(db, user=user, section=get_section(db, section_id))


@router.get("/enrollments/{enrollment_id}/result", response_model=ResultRead)
def enrollment_result(enrollment_id: EnrollmentId, user: Reader, db: DbSession) -> ResultRead:
    return service.read_result(db, user=user, enrollment_id=enrollment_id)


@router.post("/sections/{section_id}/results/finalize", response_model=SectionResults)
def finalize(section_id: SectionId, actor: Computer, db: DbSession) -> SectionResults:
    """Make the results final: no recompute and no mark-sheet unlock until reopened."""
    return service.finalize(db, actor=actor, section=get_section(db, section_id))


@router.post("/sections/{section_id}/results/reopen", response_model=SectionResults)
def reopen(
    section_id: SectionId, actor: Computer, db: DbSession, body: ResultsReopen | None = None
) -> SectionResults:
    """Admins only."""
    return service.reopen(
        db, actor=actor, section=get_section(db, section_id), reason=body.reason if body else None
    )


@router.post("/enrollments/{enrollment_id}/result/override", response_model=ResultRead)
def override(
    enrollment_id: EnrollmentId, body: ResultOverride, actor: Computer, db: DbSession
) -> ResultRead:
    """Set the outcome by hand, with a reason. Admins only."""
    return service.override(
        db, actor=actor, enrollment_id=enrollment_id, outcome=body.outcome, reason=body.reason
    )


@router.post("/sections/{section_id}/results/apply-retake", response_model=SectionResults)
def apply_retake(section_id: SectionId, actor: Computer, db: DbSession) -> SectionResults:
    """Store the conditional students' retake marks and final outcome. Needs final results and
    every retake sheet locked."""
    return service.apply_retake(db, actor=actor, section=get_section(db, section_id))
