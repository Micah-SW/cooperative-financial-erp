import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessValidationError, NotFoundError
from app.models.contribution import Contribution
from app.models.contribution_schedule import ContributionSchedule
from app.models.ledger import Account, JournalEntry, JournalLine
from app.models.member import Member
from app.schemas.member import MemberSummary
from app.services.ledger_service import ledger_service


class ReportService:
    """Read-only reporting, member statements, compliance, and GL financial reports."""

    async def member_statement(
        self,
        db: AsyncSession,
        member_id: uuid.UUID,
        *,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> dict:
        stmt = select(Member).where(Member.id == member_id)
        member = (await db.execute(stmt)).scalar_one_or_none()
        if not member:
            raise NotFoundError(f"Member '{member_id}' not found.")

        if from_date and to_date and from_date > to_date:
            raise BusinessValidationError("Start date must be on or before end date.")

        # Date filters scope the activity list. Holdings always reflect current ledger balances.
        c_stmt = (
            select(Contribution)
            .where(Contribution.member_id == member_id)
            .order_by(Contribution.contribution_date, Contribution.created_at, Contribution.id)
        )
        if from_date:
            c_stmt = c_stmt.where(Contribution.contribution_date >= from_date)
        if to_date:
            c_stmt = c_stmt.where(Contribution.contribution_date <= to_date)
        contributions = (await db.execute(c_stmt)).scalars().all()

        # Query General Ledger lines on Account 2010 (Member Refundable Control)
        gl_stmt = (
            select(
                func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")).label("credits"),
                func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")).label("debits"),
            )
            .join(Account, JournalLine.account_id == Account.id)
            .where(Account.code == "2010", JournalLine.member_id == member_id)
        )
        row = (await db.execute(gl_stmt)).first()
        gl_credits = row[0] if row else Decimal("0.00")
        gl_debits = row[1] if row else Decimal("0.00")
        net_gl_balance = gl_credits - gl_debits

        net_balance = net_gl_balance
        share_val = member.current_share_value or Decimal("0.00")
        total_holding = net_balance + share_val

        contrib_list = [
            {
                "id": str(c.id),
                "contribution_date": c.contribution_date.isoformat(),
                "member_amount": f"{c.member_amount:.2f}",
                "operating_amount": f"{c.operating_amount:.2f}",
                "total_amount": f"{c.total_amount:.2f}",
                "bank_reference": c.bank_reference,
                "period_label": c.period_label,
                "status": c.status,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in contributions
        ]

        return {
            "member": MemberSummary.model_validate(member).model_dump(),
            "contributions": contrib_list,
            "withdrawals": [],
            "net_balance": f"{net_balance:.2f}",
            "share_equity": f"{share_val:.2f}",
            "total_holding": f"{total_holding:.2f}",
            "is_reconciled_to_gl": None,
            "as_of_date": date.today().isoformat(),
        }

    async def member_compliance(self, db: AsyncSession) -> dict:
        m_stmt = select(Member).order_by(Member.member_number.asc())
        members = (await db.execute(m_stmt)).scalars().all()

        # Follow the arrears service's oldest-first allocation. This is informational only.
        today = date.today()
        schedules = (await db.scalars(
            select(ContributionSchedule).where(
                ContributionSchedule.is_active.is_(True), ContributionSchedule.due_date <= today
            ).order_by(ContributionSchedule.due_date, ContributionSchedule.id)
        )).all()
        totals = dict((await db.execute(
            select(Contribution.member_id, func.sum(Contribution.total_amount))
            .where(Contribution.status == "VERIFIED", Contribution.contribution_date <= today)
            .group_by(Contribution.member_id)
        )).all())

        items = []
        for member in members:
            paid = totals.get(member.id, Decimal("0.00"))
            remaining = paid
            due = Decimal("0.00")
            cycles = covered = 0
            if member.status == "ACTIVE":
                for cycle in schedules:
                    if cycle.due_date < member.date_joined:
                        continue
                    cycles += 1
                    due += cycle.total_amount
                    if remaining >= cycle.total_amount:
                        covered += 1
                    remaining = max(Decimal("0.00"), remaining - cycle.total_amount)

            items.append({
                "member_id": str(member.id),
                "member_number": member.member_number,
                "full_name": member.full_name,
                "prompt_payer": bool(cycles and cycles == covered),
                "cycles_due": cycles,
                "cycles_paid": covered,
                "arrears_count": cycles - covered,
                "total_arrears": f"{max(Decimal('0.00'), due - paid):.2f}" if cycles else None,
                "total_paid": f"{paid:.2f}",
            })

        return {
            "items": items,
            "total_members": len(members),
            "compliant_count": sum(row["prompt_payer"] for row in items),
            "arrears_count": sum(row["arrears_count"] > 0 for row in items),
        }

    async def trial_balance(self, db: AsyncSession, as_of_date: date | None = None) -> dict:
        tb = await ledger_service.get_trial_balance(db, as_of_date=as_of_date)
        return tb.model_dump()

    async def income_statement(
        self,
        db: AsyncSession,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> dict:
        if start_date and end_date and start_date > end_date:
            raise BusinessValidationError("Start date must be on or before end date.")
        filters = []
        if start_date:
            filters.append(JournalEntry.entry_date >= start_date)
        if end_date:
            filters.append(JournalEntry.entry_date <= end_date)

        # Account totals and the chart must reflect the same database snapshot.
        statement = (
            select(
                JournalEntry.entry_date, Account.account_type, Account.code, Account.name,
                func.sum(JournalLine.credit_amount - JournalLine.debit_amount),
            )
            .select_from(JournalLine)
            .join(Account, JournalLine.account_id == Account.id)
            .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
            .where(*filters, Account.account_type.in_(["REVENUE", "EXPENSE"]))
            .group_by(JournalEntry.entry_date, Account.account_type, Account.code, Account.name)
            .order_by(JournalEntry.entry_date, Account.code)
        )
        accounts = {"REVENUE": {}, "EXPENSE": {}}
        daily = {}
        for day, kind, code, name, credit in await db.execute(statement):
            amount = credit if kind == "REVENUE" else -credit
            group = accounts[kind]
            group[code, name] = group.get((code, name), Decimal(0)) + amount
            totals = daily.setdefault(day, {"REVENUE": Decimal(0), "EXPENSE": Decimal(0)})
            totals[kind] += amount

        def breakdown(kind):
            return [
                {"account_code": code, "account_name": name, "amount": f"{amount:.2f}"}
                for (code, name), amount in sorted(accounts[kind].items())
            ]

        revenues, expenses = breakdown("REVENUE"), breakdown("EXPENSE")
        total_revenue = sum(accounts["REVENUE"].values(), Decimal(0))
        total_expense = sum(accounts["EXPENSE"].values(), Decimal(0))
        net_surplus = total_revenue - total_expense

        return {
            "start_date": start_date,
            "end_date": end_date,
            "daily": [
                {"date": day.isoformat(), "revenue": f"{row['REVENUE']:.2f}", "expense": f"{row['EXPENSE']:.2f}"}
                for day, row in daily.items()
            ],
            "total_expenses": f"{total_expense:.2f}",
            "net_surplus_deficit": f"{net_surplus:.2f}",
            "revenues": revenues,
            "total_revenue": f"{total_revenue:.2f}",
            "expenses": expenses,
            "total_expense": f"{total_expense:.2f}",
            "net_surplus": f"{net_surplus:.2f}",
        }


report_service = ReportService()
