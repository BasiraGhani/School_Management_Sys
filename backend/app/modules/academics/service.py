"""Academic years and terms (FR-ACA-1, FR-ACA-2). Services never commit.

Rules:
- end date after start date; years do not overlap; terms lie inside their year and do not
  overlap each other;
- whenever any year exists, exactly one is current and it is not closed: the first year
  becomes current, set-current moves the flag, and the current year cannot be closed, or
  deleted while other years exist;
- a closed year (and its terms) cannot be changed until it is reopened (`ensure_year_open`);
- deleting a year or term that other records point to is refused (`has_dependents`); the
  database's ON DELETE RESTRICT decides, so tables added later are covered automatically.
"""

from datetime import date
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import QueryableAttribute, Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate, sort_order
from app.modules.academics.models import AcademicYear, Term, YearStatus
from app.modules.academics.schemas import (
    TermCreate,
    TermRead,
    TermUpdate,
    YearCreate,
    YearRead,
    YearUpdate,
)
from app.modules.users.models import User

YEAR_FIELDS = ("name", "start_date", "end_date", "is_current", "status")
TERM_FIELDS = ("name", "sort_order", "start_date", "end_date")
YEAR_SORT: dict[str, QueryableAttribute[Any]] = {
    "name": AcademicYear.name,
    "start_date": AcademicYear.start_date,
}


# --- shared helpers (used by later modules) -------------------------------------------------


def get_year(db: Session, year_id: int) -> AcademicYear:
    year = db.get(AcademicYear, year_id)
    if year is None:
        raise NotFound("Academic year not found.")
    return year


def get_current_year(db: Session) -> AcademicYear | None:
    return db.scalars(select(AcademicYear).where(AcademicYear.is_current.is_(True))).one_or_none()


def ensure_year_open(year: AcademicYear) -> None:
    """409 `year_closed` when the year is closed. Call before changing anything in a year."""
    if year.status == YearStatus.CLOSED:
        raise Conflict(f"Academic year '{year.name}' is closed.", code="year_closed")


def _delete_or_conflict(db: Session, obj: object, what: str) -> None:
    """Delete, or 409 `has_dependents` when the database refuses (ON DELETE RESTRICT)."""
    try:
        with db.begin_nested():
            db.delete(obj)
            db.flush()
    except IntegrityError:
        raise Conflict(
            f"This {what} is still in use and cannot be deleted.", code="has_dependents"
        ) from None


def _overlapping(start: date, end: date, starts: Any, ends: Any) -> Any:
    """SQL condition: [start, end] overlaps [starts, ends] (inclusive)."""
    return (starts <= end) & (ends >= start)


# --- years ------------------------------------------------------------------------------------


def list_years(
    db: Session,
    params: PageParams,
    *,
    status: YearStatus | None = None,
    is_current: bool | None = None,
    sort: str | None = None,
) -> Page[YearRead]:
    stmt = select(AcademicYear)
    if status is not None:
        stmt = stmt.where(AcademicYear.status == status)
    if is_current is not None:
        stmt = stmt.where(AcademicYear.is_current.is_(is_current))
    stmt = stmt.order_by(*sort_order(sort, YEAR_SORT, default="-start_date"), AcademicYear.id)
    return paginate(db, stmt, params).map(YearRead.model_validate)


def _check_year(db: Session, *, name: str, start: date, end: date, exclude_id: int | None) -> None:
    if end <= start:
        raise ValidationFailed([{"field": "end_date", "code": "end_before_start"}])
    others = select(AcademicYear)
    if exclude_id is not None:
        others = others.where(AcademicYear.id != exclude_id)
    if db.scalars(others.where(AcademicYear.name == name)).first() is not None:
        raise Conflict(
            "An academic year with this name exists.", code="duplicate", details={"field": "name"}
        )
    clash = db.scalars(
        others.where(_overlapping(start, end, AcademicYear.start_date, AcademicYear.end_date))
    ).first()
    if clash is not None:
        raise Conflict(
            f"The dates overlap academic year '{clash.name}'.",
            code="date_overlap",
            details={"field": "start_date", "other_id": clash.id, "other_name": clash.name},
        )


def create_year(db: Session, *, actor: User, data: YearCreate) -> AcademicYear:
    """Create a year. The very first year becomes the current (and active) one."""
    _check_year(db, name=data.name, start=data.start_date, end=data.end_date, exclude_id=None)
    first = db.scalar(select(func.count()).select_from(AcademicYear)) == 0
    year = AcademicYear(
        name=data.name,
        start_date=data.start_date,
        end_date=data.end_date,
        is_current=first,
        status=YearStatus.ACTIVE if first else YearStatus.PLANNING,
    )
    db.add(year)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "academic_year",
        year.id,
        f"Created academic year '{year.name}'",
        audit.diff({}, audit.snapshot(year, YEAR_FIELDS)),
    )
    return year


def update_year(
    db: Session, *, actor: User, year: AcademicYear, changes: YearUpdate
) -> AcademicYear:
    ensure_year_open(year)
    data = changes.model_dump(exclude_unset=True)
    for required in ("name", "start_date", "end_date"):
        if required in data and data[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    before = audit.snapshot(year, YEAR_FIELDS)
    name = data.get("name", year.name)
    start = data.get("start_date", year.start_date)
    end = data.get("end_date", year.end_date)
    _check_year(db, name=name, start=start, end=end, exclude_id=year.id)
    outside = [t for t in year.terms if t.start_date < start or t.end_date > end]
    if outside:
        raise Conflict(
            "Some terms would fall outside the new dates.",
            code="terms_outside_year",
            details={"term_ids": [t.id for t in outside]},
        )
    year.name, year.start_date, year.end_date = name, start, end
    db.flush()
    changed = audit.diff(before, audit.snapshot(year, YEAR_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "academic_year",
            year.id,
            f"Updated academic year '{year.name}'",
            changed,
        )
    return year


def delete_year(db: Session, *, actor: User, year: AcademicYear) -> None:
    ensure_year_open(year)
    others = db.scalar(
        select(func.count()).select_from(AcademicYear).where(AcademicYear.id != year.id)
    )
    if year.is_current and others:
        raise Conflict(
            "This is the current year; make another year current first.", code="year_is_current"
        )
    year_id, name = year.id, year.name
    _delete_or_conflict(db, year, "academic year")
    audit.record(
        db, actor, AuditAction.DELETE, "academic_year", year_id, f"Deleted academic year '{name}'"
    )


def set_current(db: Session, *, actor: User, year: AcademicYear) -> AcademicYear:
    """Make `year` the one current year. A closed year cannot be made current."""
    ensure_year_open(year)
    if year.is_current:
        return year
    previous = get_current_year(db)
    # Lock every year row (PostgreSQL) so two requests cannot both make a year current.
    db.scalars(select(AcademicYear.id).with_for_update()).all()
    # Clear the old flag in its own statement first, so the "one current year" index never
    # sees two current rows in the middle of the change.
    db.execute(
        update(AcademicYear)
        .where(AcademicYear.is_current.is_(True))
        .values(is_current=False)
        .execution_options(synchronize_session="fetch")
    )
    year.is_current = True
    if year.status == YearStatus.PLANNING:
        year.status = YearStatus.ACTIVE
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "academic_year",
        year.id,
        f"Made '{year.name}' the current academic year",
        {"current_year": [previous.name if previous else None, year.name]},
    )
    return year


def close_year(db: Session, *, actor: User, year: AcademicYear) -> AcademicYear:
    if year.status == YearStatus.CLOSED:
        return year
    if year.is_current:
        raise Conflict(
            "The current year cannot be closed; make another year current first.",
            code="year_is_current",
        )
    before = year.status
    year.status = YearStatus.CLOSED
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.LOCK,
        "academic_year",
        year.id,
        f"Closed academic year '{year.name}'",
        {"status": [before.value, YearStatus.CLOSED.value]},
    )
    return year


def reopen_year(db: Session, *, actor: User, year: AcademicYear) -> AcademicYear:
    if year.status != YearStatus.CLOSED:
        return year
    year.status = YearStatus.ACTIVE
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UNLOCK,
        "academic_year",
        year.id,
        f"Reopened academic year '{year.name}'",
        {"status": [YearStatus.CLOSED.value, YearStatus.ACTIVE.value]},
    )
    return year


# --- terms ------------------------------------------------------------------------------------


def get_term(db: Session, year: AcademicYear, term_id: int) -> Term:
    term = db.get(Term, term_id)
    if term is None or term.academic_year_id != year.id:
        raise NotFound("Term not found.")
    return term


def list_terms(db: Session, year: AcademicYear, params: PageParams) -> Page[TermRead]:
    stmt = (
        select(Term)
        .where(Term.academic_year_id == year.id)
        .order_by(Term.sort_order, Term.start_date, Term.id)
    )
    return paginate(db, stmt, params).map(TermRead.model_validate)


def _check_term(
    db: Session, year: AcademicYear, *, name: str, start: date, end: date, exclude_id: int | None
) -> None:
    if end <= start:
        raise ValidationFailed([{"field": "end_date", "code": "end_before_start"}])
    outside = []
    if start < year.start_date:
        outside.append({"field": "start_date", "code": "outside_year"})
    if end > year.end_date:
        outside.append({"field": "end_date", "code": "outside_year"})
    if outside:
        raise ValidationFailed(outside)
    siblings = select(Term).where(Term.academic_year_id == year.id)
    if exclude_id is not None:
        siblings = siblings.where(Term.id != exclude_id)
    if db.scalars(siblings.where(Term.name == name)).first() is not None:
        raise Conflict(
            "This year already has a term with this name.",
            code="duplicate",
            details={"field": "name"},
        )
    clash = db.scalars(
        siblings.where(_overlapping(start, end, Term.start_date, Term.end_date))
    ).first()
    if clash is not None:
        raise Conflict(
            f"The dates overlap term '{clash.name}'.",
            code="date_overlap",
            details={"field": "start_date", "other_id": clash.id, "other_name": clash.name},
        )


def create_term(db: Session, *, actor: User, year: AcademicYear, data: TermCreate) -> Term:
    ensure_year_open(year)
    _check_term(db, year, name=data.name, start=data.start_date, end=data.end_date, exclude_id=None)
    position = data.sort_order
    if position is None:
        last = db.scalar(select(func.max(Term.sort_order)).where(Term.academic_year_id == year.id))
        position = 1 if last is None else last + 1
    term = Term(
        academic_year_id=year.id,
        name=data.name,
        sort_order=position,
        start_date=data.start_date,
        end_date=data.end_date,
    )
    db.add(term)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "term",
        term.id,
        f"Created term '{term.name}' in '{year.name}'",
        audit.diff({}, audit.snapshot(term, TERM_FIELDS)),
    )
    return term


def update_term(
    db: Session, *, actor: User, year: AcademicYear, term: Term, changes: TermUpdate
) -> Term:
    ensure_year_open(year)
    data = changes.model_dump(exclude_unset=True)
    for required in TERM_FIELDS:
        if required in data and data[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    before = audit.snapshot(term, TERM_FIELDS)
    name = data.get("name", term.name)
    start = data.get("start_date", term.start_date)
    end = data.get("end_date", term.end_date)
    _check_term(db, year, name=name, start=start, end=end, exclude_id=term.id)
    term.name, term.start_date, term.end_date = name, start, end
    term.sort_order = data.get("sort_order", term.sort_order)
    db.flush()
    changed = audit.diff(before, audit.snapshot(term, TERM_FIELDS))
    if changed:
        audit.record(
            db, actor, AuditAction.UPDATE, "term", term.id, f"Updated term '{term.name}'", changed
        )
    return term


def delete_term(db: Session, *, actor: User, year: AcademicYear, term: Term) -> None:
    ensure_year_open(year)
    term_id, name = term.id, term.name
    _delete_or_conflict(db, term, "term")
    audit.record(
        db, actor, AuditAction.DELETE, "term", term_id, f"Deleted term '{name}' from '{year.name}'"
    )
