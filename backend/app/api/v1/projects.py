import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_role
from app.core.enums import UserRole
from app.core.pagination import PaginatedResult
from app.models.user import User
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services.project_service import project_service

router = APIRouter()


@router.get("", response_model=PaginatedResult[ProjectResponse])
async def list_projects(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResult[ProjectResponse]:
    paged = await project_service.list_projects(db, status=status_filter, page=page, per_page=per_page)
    return PaginatedResult[ProjectResponse](
        items=[ProjectResponse.model_validate(p) for p in paged.items],
        total=paged.total,
        page=paged.page,
        per_page=paged.per_page,
        pages=paged.pages,
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    client_ip = request.client.host if request.client else None
    project = await project_service.create_project(
        db, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return ProjectResponse.model_validate(project)


@router.get("/{id}", response_model=ProjectResponse)
async def get_project(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    project = await project_service.get_project(db, id)
    return ProjectResponse.model_validate(project)


@router.patch("/{id}", response_model=ProjectResponse)
async def update_project(
    id: uuid.UUID,
    payload: ProjectUpdate,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN, UserRole.OFFICER, UserRole.TREASURER)),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    client_ip = request.client.host if request.client else None
    project = await project_service.update_project(
        db, project_id=id, data=payload, user_id=current_user.id, ip_address=client_ip
    )
    await db.commit()
    return ProjectResponse.model_validate(project)
