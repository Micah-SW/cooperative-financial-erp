import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.schemas.member import MemberSummary


class MemberStatementTransaction(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    reference: str
    description: str
    debit: Decimal = Decimal("0.00")
    credit: Decimal = Decimal("0.00")
    running_balance: Decimal = Decimal("0.00")


class MemberStatementResponse(BaseModel):
    member: MemberSummary
    contributions: list[dict]
    withdrawals: list[dict] = []
    net_balance: str
    share_equity: str
    total_holding: str
    is_reconciled_to_gl: bool = True
    as_of_date: date


class MemberComplianceItem(BaseModel):
    member_id: uuid.UUID
    member_number: str
    full_name: str
    prompt_payer: bool
    cycles_paid: int
    arrears_count: int
    total_paid: Decimal
    total_arrears: Decimal


class MemberComplianceReport(BaseModel):
    items: list[MemberComplianceItem]
    total_members: int
    compliant_count: int
    arrears_count: int


class IncomeStatementReport(BaseModel):
    start_date: date
    end_date: date
    revenues: list[dict] = []
    total_revenue: Decimal = Decimal("0.00")
    expenses: list[dict] = []
    total_expenses: Decimal = Decimal("0.00")
    net_surplus_deficit: Decimal = Decimal("0.00")


# Backwards compatibility and schema aliases
MemberStatementReport = MemberStatementResponse

