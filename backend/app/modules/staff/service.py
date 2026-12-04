"""Staff (FR-STF-1…4). Services never commit.

Rules:
- the staff number comes from the school's format (`next_number("staff")`) unless an unused
  one is given;
- the salary is read and written only by users with `staff:read_salary`; anyone else gets the
  record without it, and setting it is refused (403);
- a user account belongs to at most one staff record (unique `user_id`);
- setting the status to `left` is refused while the person is class teacher or teaches in
  the current year (409 `still_teaching`); otherwise it deactivates the linked user account.
"""

from pathlib import PurePosixPath
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import QueryableAttribute, Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.config import API_PREFIX
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.images import prepare_photo
from app.core.pagination import Page, PageParams, paginate, sort_order
from app.core.permissions import Permission, permissions_for
from app.core.storage import Storage
from app.core.text import LIKE_ESCAPE, contains_pattern, normalize_search_text
from app.modules.academics.service import get_current_year
from app.modules.classes.models import Section
from app.modules.settings.service import next_number
from app.modules.staff.models import Staff, StaffStatus, StaffType
from app.modules.staff.schemas import (
    LinkedUser,
    StaffCreate,
    StaffRead,
    StaffReadWithSalary,
    StaffStatusChange,
    StaffUpdate,
    StaffUserCreate,
)
from app.modules.teaching.models import TeachingAssignment
from app.modules.users.models import User
from app.modules.users.schemas import UserCreate
from app.modules.users.service import admin_create_user, set_active

FIELDS = (
    "staff_no",
    "first_name",
    "last_name",
    "father_name",
    "gender",
    "phone",
    "email",
    "address",
    "tazkira_no",
    "staff_type",
    "qualification",
    "hire_date",
    "status",
)
SALARY = "base_salary"
REQUIRED = ("staff_no", "first_name", "gender", "staff_type")
SORTABLE: dict[str, QueryableAttribute[Any]] = {
    "name": Staff.first_name,
    "staff_no": Staff.staff_no,
    "hire_date": Staff.hire_date,
}


def can_see_salary(user: User) -> bool:
    return Permission.STAFF_READ_SALARY in permissions_for(user)


def staff_name(staff: Staff) -> str:
    return " ".join(part for part in (staff.first_name, staff.last_name) if part)


def _search_text(staff: Staff) -> str:
    parts = (staff.first_name, staff.last_name, staff.father_name, staff.staff_no, staff.phone)
    return normalize_search_text(" ".join(p for p in parts if p))[:400]


def photo_url(staff: Staff) -> str | None:
    if not staff.photo_path:
        return None
    return f"{API_PREFIX}/staff/{staff.id}/photo?v={PurePosixPath(staff.photo_path).stem[:12]}"


def staff_read(staff: Staff, *, with_salary: bool) -> StaffRead:
    """The record as the caller may see it: with the salary only if they may read it."""
    values = {field: getattr(staff, field) for field in FIELDS}
    common = dict(
        values,
        id=staff.id,
        user=LinkedUser.model_validate(staff.user) if staff.user else None,
        photo_url=photo_url(staff),
        created_at=staff.created_at,
        updated_at=staff.updated_at,
    )
    if with_salary:
        return StaffReadWithSalary(**common, base_salary=staff.base_salary)
    return StaffRead(**common)


def _audit_fields(actor: User) -> tuple[str, ...]:
    # The salary is audited only for those who may see it anyway (the audit log is admin only).
    return (*FIELDS, SALARY) if can_see_salary(actor) else FIELDS


def _check_salary_permission(actor: User, fields_set: set[str]) -> None:
    if SALARY in fields_set and not can_see_salary(actor):
        raise Forbidden("You may not set the salary.", code="forbidden", details={"field": SALARY})


def _number_taken(db: Session, number: str, exclude_id: int | None = None) -> bool:
    stmt = select(Staff.id).where(Staff.staff_no == number)
    if exclude_id is not None:
        stmt = stmt.where(Staff.id != exclude_id)
    return db.scalars(stmt).first() is not None


def _duplicate_number() -> Conflict:
    return Conflict(
        "A staff member with this number exists.", code="duplicate", details={"field": "staff_no"}
    )


# --- reading ----------------------------------------------------------------------------------


def get_staff(db: Session, staff_id: int) -> Staff:
    staff = db.scalars(
        select(Staff).where(Staff.id == staff_id).options(selectinload(Staff.user))
    ).one_or_none()
    if staff is None:
        raise NotFound("Staff member not found.")
    return staff


def list_staff(
    db: Session,
    params: PageParams,
    *,
    with_salary: bool,
    q: str | None = None,
    staff_type: StaffType | None = None,
    status: StaffStatus | None = None,
    sort: str | None = None,
) -> Page[StaffRead]:
    """Every word of `q` must appear in the names, staff number or phone (digit and letter
    variants match, FR-I18N-4)."""
    stmt = select(Staff).options(selectinload(Staff.user))
    for word in normalize_search_text(q or "").split():
        stmt = stmt.where(Staff.search_text.ilike(contains_pattern(word), escape=LIKE_ESCAPE))
    if staff_type is not None:
        stmt = stmt.where(Staff.staff_type == staff_type)
    if status is not None:
        stmt = stmt.where(Staff.status == status)
    stmt = stmt.order_by(*sort_order(sort, SORTABLE, default="name"), Staff.last_name, Staff.id)
    return paginate(db, stmt, params).map(lambda s: staff_read(s, with_salary=with_salary))


# --- writing ----------------------------------------------------------------------------------


def create_staff(db: Session, *, actor: User, data: StaffCreate) -> Staff:
    _check_salary_permission(actor, data.model_fields_set)
    if data.staff_no is not None:
        if _number_taken(db, data.staff_no):
            raise _duplicate_number()
        number = data.staff_no
    else:
        number = next_number(db, "staff", taken=lambda n: _number_taken(db, n))
    staff = Staff(
        **data.model_dump(exclude={"staff_no"}),
        staff_no=number,
        status=StaffStatus.ACTIVE,
        search_text="",
    )
    staff.search_text = _search_text(staff)
    db.add(staff)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "staff",
        staff.id,
        f"Added staff member {staff_name(staff)} ({staff.staff_no})",
        audit.diff({}, audit.snapshot(staff, _audit_fields(actor))),
    )
    return get_staff(db, staff.id)


def update_staff(db: Session, *, actor: User, staff: Staff, changes: StaffUpdate) -> Staff:
    _check_salary_permission(actor, changes.model_fields_set)
    data = changes.model_dump(exclude_unset=True)
    missing = [
        {"field": f, "code": "required"}
        for f in (*REQUIRED, SALARY)
        if f in data and data[f] is None
    ]
    if missing:
        raise ValidationFailed(missing)
    if "staff_no" in data and _number_taken(db, data["staff_no"], staff.id):
        raise _duplicate_number()
    fields = _audit_fields(actor)
    before = audit.snapshot(staff, fields)
    for field, value in data.items():
        setattr(staff, field, value)
    staff.search_text = _search_text(staff)
    db.flush()
    changed = audit.diff(before, audit.snapshot(staff, fields))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "staff",
            staff.id,
            f"Updated staff member {staff_name(staff)} ({staff.staff_no})",
            changed,
        )
    return staff


def _teaches_this_year(db: Session, staff: Staff) -> bool:
    """Class teacher of a section, or a teaching assignment, in the current year."""
    year = get_current_year(db)
    if year is None:
        return False
    class_teacher = db.scalars(
        select(Section.id).where(
            Section.academic_year_id == year.id, Section.class_teacher_id == staff.id
        )
    ).first()
    teaches = db.scalars(
        select(TeachingAssignment.id)
        .join(TeachingAssignment.section)
        .where(Section.academic_year_id == year.id, TeachingAssignment.staff_id == staff.id)
    ).first()
    return class_teacher is not None or teaches is not None


def change_status(db: Session, *, actor: User, staff: Staff, change: StaffStatusChange) -> Staff:
    """Active, on leave or left (FR-STF-4). Leaving deactivates the linked user account."""
    if change.status == staff.status:
        raise ValidationFailed([{"field": "status", "code": "unchanged"}])
    if change.status == StaffStatus.LEFT and _teaches_this_year(db, staff):
        raise Conflict(
            "This person is a class teacher or teaches in the current year; "
            "assign their classes to someone else first.",
            code="still_teaching",
        )
    before = staff.status
    staff.status = change.status
    staff.left_on = clock.today() if change.status == StaffStatus.LEFT else None
    db.flush()
    reason = f": {change.reason}" if change.reason else ""
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "staff",
        staff.id,
        f"Changed the status of {staff_name(staff)} to {change.status.value}{reason}",
        {"status": [before.value, change.status.value]},
    )
    if change.status == StaffStatus.LEFT and staff.user is not None and staff.user.is_active:
        set_active(db, actor=actor, user=staff.user, active=False)
    return staff


# --- photo ------------------------------------------------------------------------------------


def save_photo(db: Session, storage: Storage, *, actor: User, staff: Staff, data: bytes) -> str:
    """Store a new photo (checked and re-encoded like student photos); remove the old file."""
    jpeg = prepare_photo(data)
    previous = staff.photo_path
    staff.photo_path = storage.save(jpeg, suffix=".jpg")
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "staff",
        staff.id,
        f"{'Replaced' if previous else 'Added'} the photo of {staff_name(staff)}",
        {"photo": [previous is not None, True]},
    )
    if previous:
        storage.delete(previous)
    url = photo_url(staff)
    assert url is not None
    return url


def read_photo(storage: Storage, staff: Staff) -> bytes:
    if not staff.photo_path:
        raise NotFound("This staff member has no photo.")
    try:
        return storage.open(staff.photo_path)
    except FileNotFoundError:
        raise NotFound("The photo file is missing.") from None


def delete_photo(db: Session, storage: Storage, *, actor: User, staff: Staff) -> None:
    if not staff.photo_path:
        raise NotFound("This staff member has no photo.")
    previous = staff.photo_path
    staff.photo_path = None
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "staff",
        staff.id,
        f"Removed the photo of {staff_name(staff)}",
        {"photo": [True, False]},
    )
    storage.delete(previous)


# --- user account -----------------------------------------------------------------------------


def create_user_for(
    db: Session, *, actor: User, staff: Staff, data: StaffUserCreate
) -> tuple[User, str]:
    """A user account for the staff member (FR-STF-2), named after them, with a temporary
    password. A staff member has at most one account."""
    if staff.user_id is not None:
        raise Conflict("This staff member already has a user account.", code="already_linked")
    user, password = admin_create_user(
        db,
        actor,
        UserCreate(
            username=data.username,
            full_name=staff_name(staff),
            email=staff.email,
            phone=staff.phone,
            roles=data.roles,
            preferred_language=data.preferred_language,
        ),
    )
    staff.user_id = user.id
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "staff",
        staff.id,
        f"Gave {staff_name(staff)} the user account '{user.username}'",
        {"user": [None, user.username]},
    )
    return user, password


def unlink_user(db: Session, *, actor: User, staff: Staff) -> Staff:
    """Detach the user account from the staff record; the account itself stays as it is."""
    if staff.user is None:
        raise NotFound("This staff member has no user account.")
    username = staff.user.username
    staff.user_id = None
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "staff",
        staff.id,
        f"Unlinked the user account '{username}' from {staff_name(staff)}",
        {"user": [username, None]},
    )
    db.expire(staff)
    return get_staff(db, staff.id)
