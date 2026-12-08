"""Fee types, fee plans and student discounts (FR-FEE-1…3).

Read: `invoices:read`; change: `fees:setup`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.fees import service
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
)
from app.modules.users.models import User

router = APIRouter(tags=["fees"])

Reader = Annotated[User, Depends(require(Permission.INVOICES_READ))]
Setup = Annotated[User, Depends(require(Permission.FEES_SETUP))]
Id = Annotated[int, Path(ge=1)]


# --- fee types --------------------------------------------------------------------------------


@router.get("/fee-types", response_model=Page[FeeTypeRead])
def list_fee_types(
    _: Reader, db: DbSession, params: Pagination, active: bool | None = None
) -> Page[FeeTypeRead]:
    """By name; `active` filters."""
    return service.list_fee_types(db, params, active=active)


@router.post("/fee-types", response_model=FeeTypeRead, status_code=status.HTTP_201_CREATED)
def create_fee_type(body: FeeTypeCreate, actor: Setup, db: DbSession) -> FeeTypeRead:
    return FeeTypeRead.model_validate(service.create_fee_type(db, actor=actor, data=body))


@router.get("/fee-types/{fee_type_id}", response_model=FeeTypeRead)
def read_fee_type(fee_type_id: Id, _: Reader, db: DbSession) -> FeeTypeRead:
    return FeeTypeRead.model_validate(service.get_fee_type(db, fee_type_id))


@router.patch("/fee-types/{fee_type_id}", response_model=FeeTypeRead)
def update_fee_type(
    fee_type_id: Id, body: FeeTypeUpdate, actor: Setup, db: DbSession
) -> FeeTypeRead:
    fee_type = service.update_fee_type(
        db, actor=actor, fee_type=service.get_fee_type(db, fee_type_id), changes=body
    )
    return FeeTypeRead.model_validate(fee_type)


@router.delete(
    "/fee-types/{fee_type_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete_fee_type(fee_type_id: Id, actor: Setup, db: DbSession) -> Response:
    """409 `has_dependents` when in use: deactivate it instead."""
    service.delete_fee_type(db, actor=actor, fee_type=service.get_fee_type(db, fee_type_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- fee plans --------------------------------------------------------------------------------


@router.get("/fee-plans", response_model=FeePlanMatrix)
def read_fee_plan(
    _: Reader, db: DbSession, academic_year_id: Annotated[int, Query(ge=1)]
) -> FeePlanMatrix:
    """The year's plan as grades by fee types."""
    return service.fee_plan(db, academic_year_id)


@router.put("/fee-plans", response_model=FeePlanMatrix)
def save_fee_plan(body: FeePlanSave, actor: Setup, db: DbSession) -> FeePlanMatrix:
    """Set the listed cells; `amount: null` removes one. Other cells are unchanged."""
    return service.save_fee_plan(db, actor=actor, data=body)


@router.post("/fee-plans/copy", response_model=FeePlanCopyResult)
def copy_fee_plan(body: FeePlanCopy, actor: Setup, db: DbSession) -> FeePlanCopyResult:
    """Copy one year's plan to another, keeping cells the target already has."""
    return service.copy_fee_plan(db, actor=actor, data=body)


# --- discounts --------------------------------------------------------------------------------


@router.get("/enrollments/{enrollment_id}/discounts", response_model=Page[DiscountRead])
def list_discounts(
    enrollment_id: Id, _: Reader, db: DbSession, params: Pagination
) -> Page[DiscountRead]:
    return service.list_discounts(db, service.get_enrollment(db, enrollment_id), params)


@router.post(
    "/enrollments/{enrollment_id}/discounts",
    response_model=DiscountRead,
    status_code=status.HTTP_201_CREATED,
)
def create_discount(
    enrollment_id: Id, body: DiscountCreate, actor: Setup, db: DbSession
) -> DiscountRead:
    """The user creating it is recorded as the approver."""
    discount = service.create_discount(
        db, actor=actor, enrollment=service.get_enrollment(db, enrollment_id), data=body
    )
    return service.discount_read(discount)


@router.patch("/discounts/{discount_id}", response_model=DiscountRead)
def update_discount(
    discount_id: Id, body: DiscountUpdate, actor: Setup, db: DbSession
) -> DiscountRead:
    discount = service.update_discount(
        db, actor=actor, discount=service.get_discount(db, discount_id), changes=body
    )
    return service.discount_read(discount)


@router.delete(
    "/discounts/{discount_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete_discount(discount_id: Id, actor: Setup, db: DbSession) -> Response:
    service.delete_discount(db, actor=actor, discount=service.get_discount(db, discount_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
