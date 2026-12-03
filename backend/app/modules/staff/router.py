"""/staff (FR-STF-1…4).

Read: `staff:read`; write: `staff:write`. The salary appears only for users with
`staff:read_salary`, who are also the only ones who may set it. Creating or unlinking a user
account needs `users:manage`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Path, Query, Response, UploadFile, status

from app.core.db import DbSession
from app.core.deps import get_storage
from app.core.files import IMAGE_MAX_BYTES
from app.core.pagination import Page, Pagination, SortParam
from app.core.permissions import Permission, require
from app.core.storage import Storage
from app.modules.staff import service
from app.modules.staff.models import StaffStatus, StaffType
from app.modules.staff.schemas import (
    StaffCreate,
    StaffPhoto,
    StaffRead,
    StaffReadWithSalary,
    StaffStatusChange,
    StaffUpdate,
    StaffUserCreate,
)
from app.modules.users.models import User
from app.modules.users.schemas import UserCreated
from app.modules.users.service import user_read

router = APIRouter(prefix="/staff", tags=["staff"])

Reader = Annotated[User, Depends(require(Permission.STAFF_READ))]
Writer = Annotated[User, Depends(require(Permission.STAFF_WRITE))]
UserManager = Annotated[User, Depends(require(Permission.USERS_MANAGE))]
FileStorage = Annotated[Storage, Depends(get_storage)]
StaffId = Annotated[int, Path(ge=1)]
# Both shapes in the schema; each response is the one the caller may see.
StaffOut = StaffReadWithSalary | StaffRead


@router.get("", response_model=Page[StaffReadWithSalary] | Page[StaffRead])
def list_staff(
    user: Reader,
    db: DbSession,
    params: Pagination,
    q: Annotated[
        str | None, Query(max_length=100, description="Names, staff number or phone")
    ] = None,
    staff_type: StaffType | None = None,
    status: StaffStatus | None = None,
    sort: SortParam = None,
) -> Page[StaffRead]:
    """By name by default; sortable by `name`, `staff_no` or `hire_date`."""
    return service.list_staff(
        db,
        params,
        with_salary=service.can_see_salary(user),
        q=q,
        staff_type=staff_type,
        status=status,
        sort=sort,
    )


@router.post("", response_model=StaffOut, status_code=status.HTTP_201_CREATED)
def create_staff(body: StaffCreate, actor: Writer, db: DbSession) -> StaffRead:
    staff = service.create_staff(db, actor=actor, data=body)
    return service.staff_read(staff, with_salary=service.can_see_salary(actor))


@router.get("/{staff_id}", response_model=StaffOut)
def read_staff(staff_id: StaffId, user: Reader, db: DbSession) -> StaffRead:
    return service.staff_read(
        service.get_staff(db, staff_id), with_salary=service.can_see_salary(user)
    )


@router.patch("/{staff_id}", response_model=StaffOut)
def update_staff(staff_id: StaffId, body: StaffUpdate, actor: Writer, db: DbSession) -> StaffRead:
    staff = service.update_staff(
        db, actor=actor, staff=service.get_staff(db, staff_id), changes=body
    )
    return service.staff_read(staff, with_salary=service.can_see_salary(actor))


@router.post("/{staff_id}/status", response_model=StaffOut)
def change_status(
    staff_id: StaffId, body: StaffStatusChange, actor: Writer, db: DbSession
) -> StaffRead:
    """Active, on leave or left. Leaving deactivates the linked user account."""
    staff = service.change_status(
        db, actor=actor, staff=service.get_staff(db, staff_id), change=body
    )
    return service.staff_read(staff, with_salary=service.can_see_salary(actor))


# --- photo ------------------------------------------------------------------------------------


@router.post("/{staff_id}/photo", response_model=StaffPhoto)
def upload_photo(
    staff_id: StaffId,
    actor: Writer,
    db: DbSession,
    storage: FileStorage,
    file: Annotated[UploadFile, File(description="JPEG, PNG or WebP, at most 2 MB")],
) -> StaffPhoto:
    data = file.file.read(IMAGE_MAX_BYTES + 1)
    url = service.save_photo(
        db, storage, actor=actor, staff=service.get_staff(db, staff_id), data=data
    )
    return StaffPhoto(photo_url=url)


@router.get(
    "/{staff_id}/photo", response_class=Response, responses={200: {"content": {"image/jpeg": {}}}}
)
def read_photo(staff_id: StaffId, _: Reader, db: DbSession, storage: FileStorage) -> Response:
    return Response(
        content=service.read_photo(storage, service.get_staff(db, staff_id)),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{staff_id}/photo", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_photo(staff_id: StaffId, actor: Writer, db: DbSession, storage: FileStorage) -> Response:
    service.delete_photo(db, storage, actor=actor, staff=service.get_staff(db, staff_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- user account -----------------------------------------------------------------------------


@router.post("/{staff_id}/user", response_model=UserCreated, status_code=status.HTTP_201_CREATED)
def create_user(
    staff_id: StaffId, body: StaffUserCreate, actor: UserManager, db: DbSession
) -> UserCreated:
    """A user account named after the staff member, with a temporary password shown once.
    409 `already_linked` if they have one; 409 `duplicate` for a taken username."""
    user, password = service.create_user_for(
        db, actor=actor, staff=service.get_staff(db, staff_id), data=body
    )
    return UserCreated(user=user_read(user), temporary_password=password)


@router.delete("/{staff_id}/user", response_model=StaffOut)
def unlink_user(staff_id: StaffId, actor: UserManager, db: DbSession) -> StaffRead:
    """The account stays as it is; it is only no longer this staff member's."""
    staff = service.unlink_user(db, actor=actor, staff=service.get_staff(db, staff_id))
    return service.staff_read(staff, with_salary=service.can_see_salary(actor))
