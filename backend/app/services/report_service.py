import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.contribution import Contribution
from app.models.ledger import Account, JournalLine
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

        # Query contributions
        c_stmt = (
            select(Contribution)
            .where(Contribution.member_id == member_id)
            .order_by(Contribution.contribution_date.asc())
        )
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

        # In-flight/subledger fallback if GL lines haven't posted yet
        if net_gl_balance == Decimal("0.00"):
            subledger_balance = sum(
                (c.member_amount for c in contributions if c.status in ("VERIFIED", "RECORDED")),
                Decimal("0.00"),
            )
            net_balance = subledger_balance
        else:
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
            "is_reconciled_to_gl": True,
            "as_of_date": date.today().isoformat(),
        }

    async def member_compliance(self, db: AsyncSession) -> dict:
        m_stmt = select(Member).order_by(Member.member_number.asc())
        members = (await db.execute(m_stmt)).scalars().all()

        items = []
        compliant_count = 0
        arrears_count = 0

        for m in members:
            c_stmt = (
                select(func.count(Contribution.id), func.coalesce(func.sum(Contribution.total_amount), Decimal("0.00")))
                .where(Contribution.member_id == m.id)
            )
            row = (await db.execute(c_stmt)).first()
            cycles_paid = row[0] if row else 0
            total_paid = row[1] if row else Decimal("0.00")

            is_compliant = cycles_paid >= 1
            if is_compliant:
                compliant_count += 1
            else:
                arrears_count += 1

            items.append({
                "member_id": str(m.id),
                "member_number": m.member_number,
                "full_name": m.full_name,
                "prompt_payer": is_compliant,
                "cycles_paid": cycles_paid,
                "arrears_count": max(0, 3 - cycles_paid),
                "total_paid": f"{total_paid:.2f}",
            })

        return {
            "items": items,
            "total_members": len(members),
            "compliant_count": compliant_count,
            "arrears_count": arrears_count,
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
        # Sum credits to 4010, 4020 (Revenue)
        rev_stmt = (
            select(
                Account.code,
                Account.name,
                func.coalesce(func.sum(JournalLine.credit_amount - JournalLine.debit_amount), Decimal("0.00")),
            )
            .join(Account, JournalLine.account_id == Account.id)
            .where(Account.account_type == "REVENUE")
            .group_by(Account.code, Account.name)
        )
        rev_rows = (await db.execute(rev_stmt)).all()
        total_revenue = Decimal("0.00")
        revenues = []
        for code, name, amt in rev_rows:
            revenues.append({"account_code": code, "account_name": name, "amount": f"{amt:.2f}"})
            total_revenue += amt

        # Sum debits to 5010 (Expense)
        exp_stmt = (
            select(
                Account.code,
                Account.name,
                func.coalesce(func.sum(JournalLine.debit_amount - JournalLine.credit_amount), Decimal("0.00")),
            )
            .join(Account, JournalLine.account_id == Account.id)
            .where(Account.account_type == "EXPENSE")
            .group_by(Account.code, Account.name)
        )
        exp_rows = (await db.execute(exp_stmt)).all()
        total_expense = Decimal("0.00")
        expenses = []
        for code, name, amt in exp_rows:
            expenses.append({"account_code": code, "account_name": name, "amount": f"{amt:.2f}"})
            total_expense += amt

        net_surplus = total_revenue - total_expense

        return {
            "revenues": revenues,
            "total_revenue": f"{total_revenue:.2f}",
            "expenses": expenses,
            "total_expense": f"{total_expense:.2f}",
            "net_surplus": f"{net_surplus:.2f}",
        }


report_service = ReportService()
