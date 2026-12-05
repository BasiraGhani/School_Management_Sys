"""Fee types, fee plans and student discounts (FR-FEE-1…3). Services never commit.

Rules:
- fee type codes are unique (409 `duplicate`, field `code`); a fee type in use cannot be
  deleted (409 `has_dependents`) but can be deactivated;
- fee plans are whole non-negative amounts, one per (year, grade, fee type); nothing changes in
  a closed year (409 `year_closed`); copying keeps cells the target year already has;
- a percent discount is 1 to 100, a fixed one a positive amount (422 `out_of_range`); `valid_to`
  is not before `valid_from` (422 `end_before_start`); whoever creates or changes a discount is
  recorded as its approver.

Plans and discounts are read when invoices are made (P7-02); invoices keep their own amounts,
so changing a plan or a discount never alters an invoice already issued.
"""

import datetime as dt
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.audit import AuditAction
from app.core.db import delete_or_conflict
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.languages import Language
from app.core.pagination import Page, PageParams, paginate
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import ensure_year_open
from app.modules.classes.models import GradeLevel
from app.modules.enrollments.models import Enrollment
from app.modules.fees.models import DiscountKind, FeeFrequency, FeePlan, FeeType, StudentDiscount
from app.modules.fees.schemas import (
    DiscountCreate,
    DiscountRead,
    DiscountUpdate,
    FeePlanCopy,
    FeePlanCopyResult,
    FeePlanMatrix,
    FeePlanSave,
    FeeTypeCreate,
    FeeTypeRead,
    FeeTypeUpdate,
    PlanCell,
    PlanGrade,
)
from app.modules.settings.service import get_school_settings
from app.modules.students.service import student_name
from app.modules.users.models import User

FEE_TYPE_FIELDS = ("name", "code", "frequency", "is_active")
DISCOUNT_FIELDS = (
    "fee_type_id",
    "kind",
    "value",
    "reason",
    "approved_by",
    "valid_from",
    "valid_to",
    "is_active",
)
MAX_FIXED = 1_000_000_000


# --- fee types --------------------------------------------------------------------------------


def get_fee_type(db: Session, fee_type_id: int) -> FeeType:
    fee_type = db.get(FeeType, fee_type_id)
    if fee_type is None:
        raise NotFound("Fee type not found.")
    return fee_type


def list_fee_types(db: Session, params: PageParams, *, active: bool | None) -> Page[FeeTypeRead]:
    """By name."""
    stmt = select(FeeType)
    if active is not None:
        stmt = stmt.where(FeeType.is_active.is_(active))
    stmt = stmt.order_by(FeeType.name, FeeType.id)
    return paginate(db, stmt, params).map(FeeTypeRead.model_validate)


def _check_code(db: Session, code: str, exclude_id: int | None = None) -> None:
    stmt = select(FeeType.id).where(FeeType.code == code)
    if exclude_id is not None:
        stmt = stmt.where(FeeType.id != exclude_id)
    if db.scalars(stmt).first() is not None:
        raise Conflict(
            "Another fee type has this code.", code="duplicate", details={"field": "code"}
        )


def create_fee_type(db: Session, *, actor: User | None, data: FeeTypeCreate) -> FeeType:
    _check_code(db, data.code)
    fee_type = FeeType(**data.model_dump(), is_active=True)
    db.add(fee_type)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "fee_type",
        fee_type.id,
        f"Created fee type '{fee_type.name}' ({fee_type.code})",
        audit.diff({}, audit.snapshot(fee_type, FEE_TYPE_FIELDS)),
    )
    return fee_type


def update_fee_type(
    db: Session, *, actor: User, fee_type: FeeType, changes: FeeTypeUpdate
) -> FeeType:
    values = changes.model_dump(exclude_unset=True)
    for required in ("name", "code", "frequency", "is_active"):
        if required in values and values[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    if "code" in values:
        _check_code(db, values["code"], fee_type.id)
    before = audit.snapshot(fee_type, FEE_TYPE_FIELDS)
    for field, value in values.items():
        setattr(fee_type, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(fee_type, FEE_TYPE_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "fee_type",
            fee_type.id,
            f"Updated fee type '{fee_type.name}'",
            changed,
        )
    return fee_type


def delete_fee_type(db: Session, *, actor: User, fee_type: FeeType) -> None:
    """409 `has_dependents` when a plan or discount uses it: deactivate it instead."""
    snapshot = audit.snapshot(fee_type, FEE_TYPE_FIELDS)
    fee_type_id, name = fee_type.id, fee_type.name
    delete_or_conflict(db, fee_type, "fee type")
    audit.record(
        db,
        actor,
        AuditAction.DELETE,
        "fee_type",
        fee_type_id,
        f"Deleted fee type '{name}'",
        audit.diff(snapshot, {}),
    )


_SEED: list[tuple[str, FeeFrequency, dict[Language, str]]] = [
    (
        "TUITION",
        FeeFrequency.MONTHLY,
        {Language.EN: "Tuition", Language.FA: "فیس ماهوار", Language.PS: "میاشتنی فیس"},
    ),
    (
        "ADMISSION",
        FeeFrequency.ONE_TIME,
        {Language.EN: "Admission", Language.FA: "فیس شمولیت", Language.PS: "د شمولیت فیس"},
    ),
    (
        "TRANSPORT",
        FeeFrequency.MONTHLY,
        {Language.EN: "Transport", Language.FA: "ترانسپورت", Language.PS: "ټرانسپورټ"},
    ),
    (
        "BOOKS",
        FeeFrequency.ANNUAL,
        {Language.EN: "Books", Language.FA: "کتاب‌ها", Language.PS: "کتابونه"},  # noqa: RUF001
    ),
    (
        "EXAM",
        FeeFrequency.TERM,
        {Language.EN: "Exam", Language.FA: "فیس امتحان", Language.PS: "د ازموینې فیس"},
    ),
]


def seed_fee_types(db: Session) -> int:
    """Tuition (monthly), Admission (one-time), Transport (monthly), Books (annual) and Exam
    (term), named in the school's default language; a code that exists is left alone. Returns
    how many were added."""
    language = get_school_settings(db).default_language
    codes = set(db.scalars(select(FeeType.code)))
    added = 0
    for code, frequency, names in _SEED:
        if code in codes:
            continue
        create_fee_type(
            db,
            actor=None,
            data=FeeTypeCreate(name=names[language], code=code, frequency=frequency),
        )
        added += 1
    return added


# --- fee plans --------------------------------------------------------------------------------


def _year(db: Session, year_id: int, field: str) -> AcademicYear:
    year = db.get(AcademicYear, year_id)
    if year is None:
        raise ValidationFailed([{"field": field, "code": "not_found"}])
    return year


def fee_plan(db: Session, year_id: int) -> FeePlanMatrix:
    """Every grade (by level) and fee type (active ones, and inactive ones that still have an
    amount), with the amounts set for the year."""
    _year(db, year_id, "academic_year_id")
    cells = list(
        db.scalars(
            select(FeePlan)
            .where(FeePlan.academic_year_id == year_id)
            .order_by(FeePlan.grade_level_id, FeePlan.fee_type_id)
        )
    )
    used = {c.fee_type_id for c in cells}
    fee_types = [
        f
        for f in db.scalars(select(FeeType).order_by(FeeType.name, FeeType.id))
        if f.is_active or f.id in used
    ]
    grades = db.scalars(select(GradeLevel).order_by(GradeLevel.level_number))
    return FeePlanMatrix(
        academic_year_id=year_id,
        grades=[PlanGrade(id=g.id, name=g.name, level_number=g.level_number) for g in grades],
        fee_types=[FeeTypeRead.model_validate(f) for f in fee_types],
        cells=[
            PlanCell(grade_level_id=c.grade_level_id, fee_type_id=c.fee_type_id, amount=c.amount)
            for c in cells
        ],
    )


def save_fee_plan(db: Session, *, actor: User, data: FeePlanSave) -> FeePlanMatrix:
    """Set (or with `null`, remove) the listed cells; others are unchanged."""
    year = _year(db, data.academic_year_id, "academic_year_id")
    ensure_year_open(year)
    grades = set(db.scalars(select(GradeLevel.id)))
    fee_types = set(db.scalars(select(FeeType.id)))
    errors: list[dict[str, str]] = []
    seen: set[tuple[int, int]] = set()
    for index, cell in enumerate(data.cells):
        key = (cell.grade_level_id, cell.fee_type_id)
        if cell.grade_level_id not in grades:
            errors.append({"field": f"cells.{index}.grade_level_id", "code": "not_found"})
        if cell.fee_type_id not in fee_types:
            errors.append({"field": f"cells.{index}.fee_type_id", "code": "not_found"})
        if key in seen:
            errors.append({"field": f"cells.{index}", "code": "duplicate"})
        seen.add(key)
    if errors:
        raise ValidationFailed(errors)
    existing = {
        (c.grade_level_id, c.fee_type_id): c
        for c in db.scalars(select(FeePlan).where(FeePlan.academic_year_id == year.id))
    }
    changes: list[list[Any]] = []
    for cell in data.cells:
        key = (cell.grade_level_id, cell.fee_type_id)
        row = existing.get(key)
        before = row.amount if row else None
        if cell.amount is None:
            if row is not None:
                db.delete(row)
        elif row is None:
            db.add(
                FeePlan(
                    academic_year_id=year.id,
                    grade_level_id=key[0],
                    fee_type_id=key[1],
                    amount=cell.amount,
                )
            )
        else:
            row.amount = cell.amount
        if before != cell.amount:
            changes.append([key[0], key[1], before, cell.amount])
    db.flush()
    if changes:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "fee_plan",
            year.id,
            f"Changed {len(changes)} fee plan amount(s) of {year.name}",
            {"cells": [None, changes]},
        )
    return fee_plan(db, year.id)


def copy_fee_plan(db: Session, *, actor: User, data: FeePlanCopy) -> FeePlanCopyResult:
    """Copy every cell of one year to another, keeping the cells the target already has."""
    source = _year(db, data.from_year_id, "from_year_id")
    target = _year(db, data.to_year_id, "to_year_id")
    if source.id == target.id:
        raise ValidationFailed([{"field": "to_year_id", "code": "same_year"}])
    ensure_year_open(target)
    taken = set(
        db.execute(
            select(FeePlan.grade_level_id, FeePlan.fee_type_id).where(
                FeePlan.academic_year_id == target.id
            )
        ).tuples()
    )
    copied = skipped = 0
    for cell in db.scalars(select(FeePlan).where(FeePlan.academic_year_id == source.id)):
        if (cell.grade_level_id, cell.fee_type_id) in taken:
            skipped += 1
            continue
        db.add(
            FeePlan(
                academic_year_id=target.id,
                grade_level_id=cell.grade_level_id,
                fee_type_id=cell.fee_type_id,
                amount=cell.amount,
            )
        )
        copied += 1
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "fee_plan",
        target.id,
        f"Copied the fee plan of {source.name} to {target.name}: {copied} copied, {skipped} kept",
        {"copied": [None, copied], "skipped": [None, skipped]},
    )
    return FeePlanCopyResult(copied=copied, skipped=skipped)


# --- discounts --------------------------------------------------------------------------------


def _discounts() -> Select[StudentDiscount]:
    return select(StudentDiscount).options(
        selectinload(StudentDiscount.fee_type), selectinload(StudentDiscount.approver)
    )


def discount_read(d: StudentDiscount) -> DiscountRead:
    return DiscountRead(
        id=d.id,
        enrollment_id=d.enrollment_id,
        fee_type_id=d.fee_type_id,
        fee_type_name=d.fee_type.name if d.fee_type else None,
        kind=d.kind,
        value=d.value,
        reason=d.reason,
        approved_by=d.approver.full_name,
        valid_from=d.valid_from,
        valid_to=d.valid_to,
        is_active=d.is_active,
        created_at=d.created_at,
        updated_at=d.updated_at,
    )


def get_enrollment(db: Session, enrollment_id: int) -> Enrollment:
    enrollment = db.scalars(
        select(Enrollment)
        .where(Enrollment.id == enrollment_id)
        .options(selectinload(Enrollment.student))
    ).one_or_none()
    if enrollment is None:
        raise NotFound("Enrollment not found.")
    return enrollment


def get_discount(db: Session, discount_id: int) -> StudentDiscount:
    discount = db.scalars(_discounts().where(StudentDiscount.id == discount_id)).one_or_none()
    if discount is None:
        raise NotFound("Discount not found.")
    return discount


def list_discounts(db: Session, enrollment: Enrollment, params: PageParams) -> Page[DiscountRead]:
    """Newest first."""
    stmt = (
        _discounts()
        .where(StudentDiscount.enrollment_id == enrollment.id)
        .order_by(StudentDiscount.created_at.desc(), StudentDiscount.id.desc())
    )
    return paginate(db, stmt, params).map(discount_read)


def _check_discount(
    db: Session,
    *,
    fee_type_id: int | None,
    kind: DiscountKind,
    value: int,
    valid_from: dt.date | None,
    valid_to: dt.date | None,
) -> None:
    errors: list[dict[str, str]] = []
    if fee_type_id is not None and db.get(FeeType, fee_type_id) is None:
        errors.append({"field": "fee_type_id", "code": "not_found"})
    low, high = (1, 100) if kind == DiscountKind.PERCENT else (1, MAX_FIXED)
    if not low <= value <= high:
        errors.append({"field": "value", "code": "out_of_range"})
    if valid_from is not None and valid_to is not None and valid_to < valid_from:
        errors.append({"field": "valid_to", "code": "end_before_start"})
    if errors:
        raise ValidationFailed(errors)


def create_discount(
    db: Session, *, actor: User, enrollment: Enrollment, data: DiscountCreate
) -> StudentDiscount:
    _check_discount(
        db,
        fee_type_id=data.fee_type_id,
        kind=data.kind,
        value=data.value,
        valid_from=data.valid_from,
        valid_to=data.valid_to,
    )
    discount = StudentDiscount(
        enrollment_id=enrollment.id, **data.model_dump(), approved_by=actor.id, is_active=True
    )
    db.add(discount)
    db.flush()
    unit = "%" if discount.kind == DiscountKind.PERCENT else ""
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "student_discount",
        discount.id,
        f"Gave {student_name(enrollment.student)} a discount of {discount.value}{unit}: "
        f"{discount.reason}",
        audit.diff({}, audit.snapshot(discount, DISCOUNT_FIELDS)),
    )
    return get_discount(db, discount.id)


def update_discount(
    db: Session, *, actor: User, discount: StudentDiscount, changes: DiscountUpdate
) -> StudentDiscount:
    values = changes.model_dump(exclude_unset=True)
    for required in ("kind", "value", "reason", "is_active"):
        if required in values and values[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    _check_discount(
        db,
        fee_type_id=values.get("fee_type_id", discount.fee_type_id),
        kind=values.get("kind", discount.kind),
        value=values.get("value", discount.value),
        valid_from=values.get("valid_from", discount.valid_from),
        valid_to=values.get("valid_to", discount.valid_to),
    )
    before = audit.snapshot(discount, DISCOUNT_FIELDS)
    for field, value in values.items():
        setattr(discount, field, value)
    discount.approved_by = actor.id
    db.flush()
    changed = audit.diff(before, audit.snapshot(discount, DISCOUNT_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "student_discount",
            discount.id,
            f"Changed a discount: {discount.reason}",
            changed,
        )
    db.expire(discount)
    return get_discount(db, discount.id)


def delete_discount(db: Session, *, actor: User, discount: StudentDiscount) -> None:
    snapshot = audit.snapshot(discount, DISCOUNT_FIELDS)
    discount_id, reason = discount.id, discount.reason
    delete_or_conflict(db, discount, "discount")
    audit.record(
        db,
        actor,
        AuditAction.DELETE,
        "student_discount",
        discount_id,
        f"Removed a discount: {reason}",
        audit.diff(snapshot, {}),
    )
