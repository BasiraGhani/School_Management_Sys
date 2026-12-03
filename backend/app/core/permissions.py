"""Roles, permissions and the `require()` dependency (ARCHITECTURE.md §4.2, D-005).

The role → permission map is code, not data. `tests/core/test_permissions.py` reads the table
in ARCHITECTURE.md §4.2 and checks every cell against ROLE_PERMISSIONS, so the two cannot
drift apart.

    @router.post("/students", dependencies=[Depends(require(Permission.STUDENTS_WRITE))])
    def create_student(...): ...

    @router.get("/students/{id}")
    def read_student(user: Annotated[User, Depends(require(Permission.STUDENTS_READ))]): ...

"(own)" permissions in the table are granted here like any other; the row-level restriction
for teachers is applied by services (ARCHITECTURE.md §4.3, `core/scope.py` from P4-02).
"""

from collections.abc import Callable, Iterable, Mapping
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from app.core.errors import Forbidden

if TYPE_CHECKING:
    from app.modules.users.models import User


class Role(StrEnum):
    ADMIN = "admin"
    REGISTRAR = "registrar"
    ACCOUNTANT = "accountant"
    TEACHER = "teacher"


class Permission(StrEnum):
    USERS_MANAGE = "users:manage"
    AUDIT_READ = "audit:read"
    SETTINGS_MANAGE = "settings:manage"
    SYSTEM_MANAGE = "system:manage"
    ACADEMICS_READ = "academics:read"
    ACADEMICS_MANAGE = "academics:manage"
    STUDENTS_READ = "students:read"
    STUDENTS_READ_OWN = "students:read_own"
    STUDENTS_WRITE = "students:write"
    ENROLLMENT_MANAGE = "enrollment:manage"
    STAFF_READ = "staff:read"
    STAFF_READ_SALARY = "staff:read_salary"
    STAFF_WRITE = "staff:write"
    TIMETABLE_READ = "timetable:read"
    TIMETABLE_MANAGE = "timetable:manage"
    ATTENDANCE_READ = "attendance:read"
    ATTENDANCE_MARK = "attendance:mark"
    ATTENDANCE_MANAGE = "attendance:manage"
    STAFF_ATTENDANCE_MANAGE = "staff_attendance:manage"
    EXAMS_MANAGE = "exams:manage"
    MARKS_ENTER = "marks:enter"
    MARKS_LOCK = "marks:lock"
    RESULTS_READ = "results:read"
    RESULTS_COMPUTE = "results:compute"
    PROMOTION_MANAGE = "promotion:manage"
    FEES_SETUP = "fees:setup"
    INVOICES_READ = "invoices:read"
    INVOICES_MANAGE = "invoices:manage"
    PAYMENTS_COLLECT = "payments:collect"
    PAYMENTS_VOID = "payments:void"
    EXPENSES_MANAGE = "expenses:manage"
    PAYROLL_MANAGE = "payroll:manage"
    FINANCE_REPORTS_READ = "finance_reports:read"
    REPORTS_READ = "reports:read"
    ANNOUNCEMENTS_MANAGE = "announcements:manage"


P = Permission

ROLE_PERMISSIONS: Mapping[Role, frozenset[Permission]] = {
    # The admin can do everything.
    Role.ADMIN: frozenset(Permission),
    Role.REGISTRAR: frozenset(
        {
            P.ACADEMICS_READ,
            P.ACADEMICS_MANAGE,
            P.STUDENTS_READ,
            P.STUDENTS_READ_OWN,
            P.STUDENTS_WRITE,
            P.ENROLLMENT_MANAGE,
            P.STAFF_READ,
            P.STAFF_WRITE,
            P.TIMETABLE_READ,
            P.TIMETABLE_MANAGE,
            P.ATTENDANCE_READ,
            P.ATTENDANCE_MARK,
            P.ATTENDANCE_MANAGE,
            P.STAFF_ATTENDANCE_MANAGE,
            P.RESULTS_READ,
            P.PROMOTION_MANAGE,
            P.INVOICES_READ,
            P.REPORTS_READ,
            P.ANNOUNCEMENTS_MANAGE,
        }
    ),
    Role.ACCOUNTANT: frozenset(
        {
            P.ACADEMICS_READ,
            P.STUDENTS_READ,
            P.STUDENTS_READ_OWN,
            P.STAFF_READ,
            P.STAFF_READ_SALARY,
            P.FEES_SETUP,
            P.INVOICES_READ,
            P.INVOICES_MANAGE,
            P.PAYMENTS_COLLECT,
            P.EXPENSES_MANAGE,
            P.PAYROLL_MANAGE,
            P.FINANCE_REPORTS_READ,
            P.REPORTS_READ,
        }
    ),
    # Starred in the matrix as "(own)": limited to the teacher's sections by services.
    Role.TEACHER: frozenset(
        {
            P.ACADEMICS_READ,
            P.STUDENTS_READ_OWN,
            P.TIMETABLE_READ,
            P.ATTENDANCE_READ,  # own
            P.ATTENDANCE_MARK,  # own
            P.MARKS_ENTER,  # own
            P.RESULTS_READ,  # own
        }
    ),
}


class HasRoles(Protocol):
    @property
    def roles(self) -> set[Role]: ...


def permissions_for(user: HasRoles) -> frozenset[Permission]:
    """Every permission the user has: the union over their roles."""
    granted: set[Permission] = set()
    for role in user.roles:
        granted |= ROLE_PERMISSIONS[role]
    return frozenset(granted)


def _check(permissions: Iterable[Permission], *, any_of: bool) -> Callable[..., "User"]:
    needed = tuple(permissions)
    if not needed:
        raise ValueError("require()/require_any() need at least one permission")

    # Imported here, not at module level: users/models.py imports Role from this module,
    # so a top-level import of the auth dependencies would be circular.
    from app.modules.auth.dependencies import CurrentUser
    from app.modules.users.models import User

    def dependency(user: CurrentUser) -> User:
        granted = permissions_for(user)
        ok = any(p in granted for p in needed) if any_of else all(p in granted for p in needed)
        if not ok:
            raise Forbidden(
                details={"required": sorted(needed), "match": "any" if any_of else "all"}
            )
        return user

    dependency.__name__ = f"require_{'any' if any_of else 'all'}_{'_'.join(sorted(needed))}"
    return dependency


def require(*permissions: Permission) -> Callable[..., "User"]:
    """Dependency: a signed-in user (see `CurrentUser`) who holds *all* `permissions`."""
    return _check(permissions, any_of=False)


def require_any(*permissions: Permission) -> Callable[..., "User"]:
    """Dependency: a signed-in user who holds *at least one* of `permissions`."""
    return _check(permissions, any_of=True)
