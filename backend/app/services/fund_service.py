import uuid

from sqlalchemy import select, text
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
        from app.services.controls import check_open, today

        posting = data.transfer_date or today()
        if data.request_id:
            if db.get_bind().dialect.name == "postgresql":
                await db.execute(
                    text("SELECT pg_advisory_xact_lock(4174,hashtext(:id))"),
                    {"id": str(data.request_id)},
                )
            previous = await db.get(FundTransfer, data.request_id)
            if previous:
                if (
                    previous.created_by == user_id
                    and previous.source_fund_id == data.source_fund_id
                    and previous.destination_fund_id == data.destination_fund_id
                    and previous.amount == data.amount
                    and previous.description == data.description
                    and (data.transfer_date is None or previous.transfer_date == posting)
                ):
                    return previous
                raise BusinessValidationError(
                    "Transfer reference already used for a different instruction."
                )
        await check_open(db, posting)
        if data.source_fund_id == data.destination_fund_id:
            raise BusinessValidationError("Source and destination funds must be distinct.")

        # Lock in stable order so opposite transfers cannot deadlock.
        statement = (
            select(Fund)
            .where(
                Fund.id.in_([data.source_fund_id, data.destination_fund_id]),
                Fund.is_active.is_(True),
            )
            .order_by(Fund.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        records = {row.id: row for row in await db.scalars(statement)}
        if len(records) != 2:
            raise BusinessValidationError("Choose two existing active funds.")
        source = records[data.source_fund_id]
        destination = records[data.destination_fund_id]
        if source.current_balance < data.amount:
            raise BusinessValidationError("Insufficient available source balance.")
        from app.services.controls import require_signoff, bind_signoff

        approval = await require_signoff(
            db,
            user_id,
            "Transfer",
            source.id,
            data.amount,
            destination=destination.id,
            description=data.description,
            posting=posting,
        )
        source.current_balance -= data.amount
        destination.current_balance += data.amount

        transfer_record = FundTransfer(
            id=data.request_id or uuid.uuid4(),
            source_fund_id=data.source_fund_id,
            destination_fund_id=data.destination_fund_id,
            amount=data.amount,
            transfer_date=posting,
            description=data.description,
            created_by=user_id,
        )
        await bind_signoff(db, user_id, approval, transfer_record.id)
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
