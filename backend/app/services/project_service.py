import uuid
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, ProjectStatus
from app.core.exceptions import DuplicateError, NotFoundError
from app.core.pagination import PaginatedResult, paginate
from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.services.audit_service import audit_service


class ProjectService:
    """Manages capital investment projects, phases, and budget tracking."""

    async def list_projects(
        self,
        db: AsyncSession,
        *,
        status: str | None = None,
        page: int = 1,
        per_page: int = 25,
    ) -> PaginatedResult:
        query = select(Project).order_by(Project.created_at.desc())
        if status:
            query = query.where(Project.status == status)
        return await paginate(db, query, page=page, per_page=per_page)

    async def get_project(self, db: AsyncSession, project_id: uuid.UUID) -> Project:
        stmt = select(Project).where(Project.id == project_id)
        project = (await db.execute(stmt)).scalar_one_or_none()
        if not project:
            raise NotFoundError(f"Project '{project_id}' not found.")
        return project

    async def create_project(
        self,
        db: AsyncSession,
        data: ProjectCreate,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Project:
        stmt_dup = select(Project).where(Project.name == data.name)
        if (await db.execute(stmt_dup)).scalar_one_or_none():
            raise DuplicateError(f"Project with name '{data.name}' already exists.")

        project = Project(
            id=uuid.uuid4(),
            name=data.name,
            description=data.description,
            budget=data.budget,
            status=data.status or ProjectStatus.PLANNING.value,
            fund_id=data.fund_id,
            start_date=data.start_date or date.today(),
            target_completion_date=data.target_completion_date,
            notes=data.notes,
            created_by=user_id,
        )
        db.add(project)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="Project",
            entity_id=project.id,
            ip_address=ip_address,
            new_values={"name": project.name, "budget": str(project.budget)},
        )
        return project

    async def update_project(
        self,
        db: AsyncSession,
        project_id: uuid.UUID,
        data: ProjectUpdate,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Project:
        project = await self.get_project(db, project_id)

        if data.name is not None and data.name != project.name:
            stmt_dup = select(Project).where(Project.name == data.name)
            if (await db.execute(stmt_dup)).scalar_one_or_none():
                raise DuplicateError(f"Project name '{data.name}' already taken.")
            project.name = data.name

        if data.description is not None:
            project.description = data.description
        if data.budget is not None:
            project.budget = data.budget
        if data.status is not None:
            project.status = data.status if isinstance(data.status, str) else data.status.value
        if data.target_completion_date is not None:
            project.target_completion_date = data.target_completion_date
        if data.completion_date is not None:
            project.completion_date = data.completion_date
        if data.notes is not None:
            project.notes = data.notes

        project.updated_at = datetime.now(UTC)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.UPDATE,
            entity_type="Project",
            entity_id=project.id,
            ip_address=ip_address,
            new_values={"status": project.status, "budget": str(project.budget)},
        )
        return project


project_service = ProjectService()
