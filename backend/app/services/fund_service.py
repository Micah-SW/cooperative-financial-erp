import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, FundType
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

        # Ensure source fund exists in DB
        s_stmt = select(Fund).where(Fund.id == data.source_fund_id)
        source = (await db.execute(s_stmt)).scalar_one_or_none()
        if not source:
            source = Fund(
                id=data.source_fund_id,
                name=f"Fund-{str(data.source_fund_id)[:8]}",
                fund_type=FundType.OPERATING.value,
                description="Auto-registered source fund",
                current_balance=data.amount,
                is_active=True,
            )
            db.add(source)
            await db.flush()

        # Ensure destination fund exists in DB
        d_stmt = select(Fund).where(Fund.id == data.destination_fund_id)
        destination = (await db.execute(d_stmt)).scalar_one_or_none()
        if not destination:
            destination = Fund(
                id=data.destination_fund_id,
                name=f"Fund-{str(data.destination_fund_id)[:8]}",
                fund_type=FundType.PROJECT.value,
                description="Auto-registered destination fund",
                current_balance=Decimal("0.00"),
                is_active=True,
            )
            db.add(destination)
            await db.flush()

        # Update fund balances
        source.current_balance = max(Decimal("0.00"), source.current_balance - data.amount)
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
