from datetime import date
from decimal import Decimal

import pytest

from app.models.ledger import Account, JournalEntry, JournalLine
from app.services.report_service import report_service


@pytest.mark.asyncio
async def test_income_period_includes_both_boundaries(db_session, admin_user):
    revenue = Account(code="4991", name="Income", account_type="REVENUE", normal_balance="CREDIT")
    expense = Account(code="5991", name="Cost", account_type="EXPENSE", normal_balance="DEBIT")
    db_session.add_all([revenue, expense])
    await db_session.flush()
    for day in range(1, 5):
        entry = JournalEntry(
            entry_date=date(2025, 1, day), source_type="GENERAL", entry_type="GENERAL",
            description="Period test", idempotency_key=f"period-{day}", payload_hash="0" * 64,
            created_by=admin_user.id,
        )
        db_session.add(entry)
        await db_session.flush()
        amount = Decimal(day)
        db_session.add_all([
            JournalLine(journal_entry_id=entry.id, line_no=1, account_id=expense.id,
                        debit_amount=amount, credit_amount=Decimal(0)),
            JournalLine(journal_entry_id=entry.id, line_no=2, account_id=revenue.id,
                        credit_amount=amount, debit_amount=Decimal(0)),
        ])
    await db_session.flush()
    report = await report_service.income_statement(db_session, date(2025, 1, 2), date(2025, 1, 3))
    assert report["total_revenue"] == report["total_expenses"] == "5.00"
    assert report["daily"] == [
        {"date": "2025-01-02", "revenue": "2.00", "expense": "2.00"},
        {"date": "2025-01-03", "revenue": "3.00", "expense": "3.00"},
    ]
    assert report["revenues"][0]["amount"] == "5.00"
    empty = await report_service.income_statement(db_session, date(2025, 1, 5))
    assert empty["daily"] == []
