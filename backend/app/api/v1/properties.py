import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.core.pagination import PaginatedResult
from app.models.user import User
from app.models.property import Property
from app.models.rental import RentalUnit
from sqlalchemy import select
from app.schemas.property import (
    PropertyCreate,
    PropertyResponse,
    RentalIncomeCreate,
    RentalIncomeResponse,
    RentalUnitCreate,
    RentalUnitResponse,
)
from app.services.property_service import property_service

router = APIRouter()


@router.get("/unit-directory")
async def unit_directory(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Lease picker and occupancy totals without tenant contact data."""
    query = select(
        RentalUnit.id, RentalUnit.unit_number, RentalUnit.unit_type, RentalUnit.is_occupied,
        Property.name.label("property_name"), Property.is_active,
    ).join(Property, Property.id == RentalUnit.property_id).order_by(Property.name, RentalUnit.unit_number)
    return [dict(row) for row in (await db.execute(query)).mappings()]


@router.get("", response_model=PaginatedResult[PropertyResponse])
async def list_properties(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    project_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResult[PropertyResponse]:
    paged = await property_service.list_properties(db, project_id=project_id, page=page, per_page=per_page)
    return PaginatedResult[PropertyResponse](
        items=[PropertyResponse.model_validate(p) for p in paged.items],
        total=paged.total,
        page=paged.page,
        per_page=paged.per_page,
        pages=paged.pages,
    )


@router.post("", response_model=PropertyResponse, status_code=status.HTTP_201_CREATED)
async def create_property(
    payload: PropertyCreate,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> PropertyResponse:
    client_ip = request.client.host if request.client else None
    prop = await property_service.create_property(
        db, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return PropertyResponse.model_validate(prop)


@router.get("/{id}", response_model=PropertyResponse)
async def get_property(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PropertyResponse:
    prop = await property_service.get_property(db, id)
    return PropertyResponse.model_validate(prop)


@router.get("/{id}/units", response_model=list[RentalUnitResponse])
async def list_units(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RentalUnitResponse]:
    units = await property_service.list_units(db, id)
    return [RentalUnitResponse.model_validate(u) for u in units]


@router.post("/{id}/units", response_model=RentalUnitResponse, status_code=status.HTTP_201_CREATED)
async def create_unit(
    id: uuid.UUID,
    payload: RentalUnitCreate,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> RentalUnitResponse:
    client_ip = request.client.host if request.client else None
    unit = await property_service.create_unit(
        db, property_id=id, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return RentalUnitResponse.model_validate(unit)


@router.post(
    "/rental-income",
    response_model=RentalIncomeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_rental_income(
    payload: RentalIncomeCreate,
    request: Request,
    current_user: User = Depends(
        require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.CASHIER, UserRole.TREASURER)
    ),
    db: AsyncSession = Depends(get_db),
) -> RentalIncomeResponse:
    client_ip = request.client.host if request.client else None
    income = await property_service.record_rental_income(
        db, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return RentalIncomeResponse.model_validate(income)
