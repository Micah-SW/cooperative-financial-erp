import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.exceptions import BusinessValidationError, NotFoundError
from app.models.fund import Fund, FundTransfer
from app.schemas.fund import FundTransferCreate
from app.services.audit_service import audit_service


class FundService:
    """Manages restricted funds, inter-fund allocations, and statutory reserves."""

    async def list_funds(self, db: AsyncSession) -> list[Fund]:
        stmt = select(Fund).where(Fund.is_active.is_(True)).order_by(Fund.name.asc())
        return list((await db.execute(stmt)).scalars().all())

    async def get_fund(self, db: AsyncSession, fund_id: uuid.UUID) -> Fund:
        stmt = select(Fund).where(Fund.id == fund_id)
        fund = (await db.execute(stmt)).scalar_one_or_none()
        if not fund:
            raise NotFoundError(f"Fund '{fund_id}' not found.")
        return fund

    async def transfer(
        self,
        db: AsyncSession,
        data: FundTransferCreate,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> FundTransfer:
        if data.source_fund_id == data.destination_fund_id:
            raise BusinessValidationError("Source and destination funds must be distinct.")

        # Lock in stable order so opposite transfers cannot deadlock.
        statement = select(Fund).where(
            Fund.id.in_([data.source_fund_id, data.destination_fund_id]), Fund.is_active.is_(True)
        ).order_by(Fund.id).with_for_update().execution_options(populate_existing=True)
        records = {row.id: row for row in await db.scalars(statement)}
        if len(records) != 2:
            raise BusinessValidationError("Choose two existing active funds.")
        source = records[data.source_fund_id]
        destination = records[data.destination_fund_id]
        if source.current_balance < data.amount:
            raise BusinessValidationError("Insufficient available source balance.")
        source.current_balance -= data.amount
        destination.current_balance += data.amount

        transfer_record = FundTransfer(
            id=uuid.uuid4(),
            source_fund_id=data.source_fund_id,
            destination_fund_id=data.destination_fund_id,
            amount=data.amount,
            transfer_date=data.transfer_date or date.today(),
            description=data.description,
            created_by=user_id,
        )
        db.add(transfer_record)
        await db.flush()

        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="FundTransfer",
            entity_id=transfer_record.id,
            ip_address=ip_address,
            new_values={
                "amount": str(data.amount),
                "source": str(data.source_fund_id),
                "dest": str(data.destination_fund_id),
            },
        )
        return transfer_record


fund_service = FundService()
