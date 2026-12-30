"""
Double-Entry Ledger Pydantic Schemas.

Module: Finance / Ledger
See: ADR-0001 (Option A: Balanced Journal)
See: docs/archive/planning/project.md (Interface Contracts #1)
"""

import hashlib
import json
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.core.enums import AccountType, NormalBalance

MAX_MONETARY_VALUE = Decimal("999999999999.99")
SCALE_2_TOLERANCE = Decimal("0.01")


def validate_decimal_scale_2(v: Any, field_name: str) -> Decimal:
    """Strictly validate that a monetary value is a finite, non-negative Decimal with scale <= 2."""
    if v is None:
        return Decimal("0.00")
    if isinstance(v, float):
        raise ValueError(f"Float type forbidden for monetary field '{field_name}'. Use string or Decimal.")  # noqa: TRY004
    try:
        d = Decimal(str(v).strip())
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid monetary value for '{field_name}': '{v}'") from exc

    if not d.is_finite():
        raise ValueError(f"Monetary value for '{field_name}' must be finite, got '{v}'")
    if d < Decimal("0.00"):
        raise ValueError(f"Monetary value for '{field_name}' cannot be negative, got '{d}'")
    if d.as_tuple().exponent < -2:
        raise ValueError(f"Monetary value for '{field_name}' exceeds 2 decimal places: '{d}'")
    if d > MAX_MONETARY_VALUE:
        raise ValueError(f"Monetary value for '{field_name}' exceeds NUMERIC(15,2) limit: '{d}'")
    return d.quantize(SCALE_2_TOLERANCE)


class JournalLineInput(BaseModel):
    """Input representation of a single debit or credit line within a journal entry."""

    model_config = ConfigDict(extra="forbid")

    account_id: uuid.UUID | None = Field(
        default=None,
        description="Target account UUID (optional if account_code is provided)",
    )
    account_code: str | None = Field(
        default=None,
        max_length=30,
        description="Target account canonical code (e.g. '1010', resolved if account_id is omitted)",
    )
    fund_id: uuid.UUID | None = Field(
        default=None,
        description="Optional purpose-restricted fund dimension",
    )
    member_id: uuid.UUID | None = Field(
        default=None,
        description="Optional member party subledger dimension",
    )
    project_id: uuid.UUID | None = Field(
        default=None,
        description="Optional capital project / cost-center dimension",
    )
    bank_account_id: uuid.UUID | None = Field(
        default=None,
        description="Optional cooperative bank account dimension",
    )
    debit: Decimal = Field(
        default=Decimal("0.00"),
        description="Debit amount in ETB (NUMERIC(15,2), non-negative)",
    )
    credit: Decimal = Field(
        default=Decimal("0.00"),
        description="Credit amount in ETB (NUMERIC(15,2), non-negative)",
    )
    description: str | None = Field(
        default=None,
        max_length=500,
        description="Optional line-level memo / description",
    )

    @field_validator("debit", mode="before")
    @classmethod
    def validate_debit(cls, v: Any) -> Decimal:
        return validate_decimal_scale_2(v, "debit")

    @field_validator("credit", mode="before")
    @classmethod
    def validate_credit(cls, v: Any) -> Decimal:
        return validate_decimal_scale_2(v, "credit")

    @model_validator(mode="after")
    def validate_line_mutually_exclusive_sides(self) -> "JournalLineInput":
        if not self.account_id and not self.account_code:
            raise ValueError("Either 'account_id' or 'account_code' must be provided for every journal line.")

        has_debit = self.debit > Decimal("0.00")
        has_credit = self.credit > Decimal("0.00")

        if has_debit and has_credit:
            raise ValueError("A journal line cannot have both debit > 0 and credit > 0.")
        if not has_debit and not has_credit:
            raise ValueError("A journal line must have either debit > 0 or credit > 0.")
        return self


class JournalEntryCreate(BaseModel):
    """Input payload to post a balanced double-entry journal entry."""

    model_config = ConfigDict(extra="forbid")

    entry_date: date = Field(description="Accounting / transaction date")
    reference_type: str = Field(
        default="GENERAL",
        min_length=1,
        max_length=50,
        description="Source document classification (e.g. CONTRIBUTION, EXPENSE, RENTAL, GENERAL)",
    )
    reference_id: uuid.UUID | None = Field(
        default=None,
        description="UUID of the originating source document, if applicable",
    )
    entry_type: str = Field(
        default="STANDARD",
        max_length=50,
        description="Type of entry: STANDARD, REVERSAL, OPENING_BALANCE, GENERAL",
    )
    description: str = Field(
        min_length=1,
        max_length=500,
        description="Business narrative explaining the entry",
    )
    idempotency_key: str = Field(
        min_length=1,
        max_length=100,
        description="Unique caller-supplied or deterministic idempotency key",
    )
    lines: list[JournalLineInput] = Field(
        min_length=2,
        description="Two or more balanced debit/credit lines",
    )

    @model_validator(mode="after")
    def validate_journal_entry_balance(self) -> "JournalEntryCreate":
        if len(self.lines) < 2:
            raise ValueError("A journal entry must contain at least 2 lines.")

        total_debits = sum(line.debit for line in self.lines)
        total_credits = sum(line.credit for line in self.lines)

        if total_debits != total_credits:
            raise ValueError(
                f"Unbalanced journal entry: total debits ({total_debits}) != total credits ({total_credits})"
            )
        return self

    def compute_payload_hash(self) -> str:
        """Generate a deterministic SHA-256 hash of the canonical posting content."""
        canonical_lines = []
        for line in self.lines:
            canonical_lines.append({
                "account_id": str(line.account_id) if line.account_id else None,
                "account_code": line.account_code,
                "fund_id": str(line.fund_id) if line.fund_id else None,
                "member_id": str(line.member_id) if line.member_id else None,
                "project_id": str(line.project_id) if line.project_id else None,
                "bank_account_id": str(line.bank_account_id) if line.bank_account_id else None,
                "debit": f"{line.debit:.2f}",
                "credit": f"{line.credit:.2f}",
                "description": line.description,
            })
        sorted_lines = sorted(
            canonical_lines,
            key=lambda x: (
                x["account_code"] or "",
                x["account_id"] or "",
                x["debit"],
                x["credit"],
                x["fund_id"] or "",
                x["member_id"] or "",
            ),
        )
        payload_dict = {
            "entry_date": self.entry_date.isoformat(),
            "reference_type": self.reference_type,
            "reference_id": str(self.reference_id) if self.reference_id else None,
            "entry_type": self.entry_type,
            "description": self.description.strip(),
            "lines": sorted_lines,
        }
        serialized = json.dumps(payload_dict, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class JournalLineResponse(BaseModel):
    """Output representation of a posted journal line."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    journal_entry_id: uuid.UUID
    line_no: int
    account_id: uuid.UUID
    account_code: str | None = None
    account_name: str | None = None
    fund_id: uuid.UUID | None = None
    member_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    bank_account_id: uuid.UUID | None = None
    debit_amount: Decimal
    credit_amount: Decimal
    description: str | None = None

    @field_serializer("debit_amount", "credit_amount", when_used="json")
    def serialize_decimal(self, v: Decimal) -> str:
        return f"{v:.2f}"


class JournalEntryResponse(BaseModel):
    """Output representation of a posted double-entry journal entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entry_date: date
    posted_at: datetime
    source_type: str
    source_id: uuid.UUID | None = None
    entry_type: str
    description: str
    idempotency_key: str
    payload_hash: str
    reversal_of_entry_id: uuid.UUID | None = None
    created_by: uuid.UUID
    total_amount: Decimal
    lines: list[JournalLineResponse] = Field(default_factory=list)

    @field_serializer("total_amount", when_used="json")
    def serialize_total_amount(self, v: Decimal) -> str:
        return f"{v:.2f}"


class JournalEntryReverseRequest(BaseModel):
    """Request payload to reverse an existing posted journal entry."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500, description="Audit justification for reversal")
    idempotency_key: str | None = Field(
        default=None,
        max_length=100,
        description="Optional client idempotency key; auto-derived if omitted",
    )


class AccountCreate(BaseModel):
    """Payload to register an account in the Chart of Accounts."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=30, description="Account code (e.g. '1010')")
    name: str = Field(min_length=1, max_length=100, description="Account display name")
    account_type: AccountType = Field(description="Economic classification")
    normal_balance: NormalBalance = Field(description="Normal balance side: DEBIT or CREDIT")
    description: str | None = Field(default=None, description="Detailed accounting purpose")
    is_active: bool = Field(default=True, description="Whether account accepts new postings")


class AccountResponse(BaseModel):
    """Output representation of an account in the Chart of Accounts."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    account_type: AccountType
    normal_balance: NormalBalance
    description: str | None = None
    is_active: bool
    created_at: datetime


class AccountBalanceResponse(BaseModel):
    """Balance summary for a specific account over a defined accounting period."""

    account_id: uuid.UUID
    account_code: str
    account_name: str
    account_type: AccountType
    normal_balance: NormalBalance
    total_debit: Decimal
    total_credit: Decimal
    net_balance: Decimal

    @field_serializer("total_debit", "total_credit", "net_balance", when_used="json")
    def serialize_money(self, v: Decimal) -> str:
        return f"{v:.2f}"


class TrialBalanceResponse(BaseModel):
    """Authoritative Trial Balance showing debit/credit equality across all accounts."""

    as_of_date: date | None = None
    from_date: date | None = None
    to_date: date | None = None
    accounts: list[AccountBalanceResponse]
    total_debits: Decimal
    total_credits: Decimal
    is_balanced: bool

    @field_serializer("total_debits", "total_credits", when_used="json")
    def serialize_totals(self, v: Decimal) -> str:
        return f"{v:.2f}"


# Alias for DISPATCH.md naming requirement
TrialBalanceReport = TrialBalanceResponse


class ReconciliationReport(BaseModel):
    """Generic projection reconciliation report for funds or projects."""

    entity_type: str  # FUND or PROJECT
    entity_id: uuid.UUID
    entity_name: str
    cached_balance: Decimal
    ledger_balance: Decimal
    variance: Decimal
    is_reconciled: bool

    @field_serializer("cached_balance", "ledger_balance", "variance", when_used="json")
    def serialize_variance(self, v: Decimal) -> str:
        return f"{v:.2f}"


class FundReconciliationResponse(BaseModel):
    """Projection reconciliation report for a purpose-restricted fund."""

    fund_id: uuid.UUID
    fund_name: str
    cached_balance: Decimal
    ledger_balance: Decimal
    variance: Decimal
    is_reconciled: bool

    @field_serializer("cached_balance", "ledger_balance", "variance", when_used="json")
    def serialize_variance(self, v: Decimal) -> str:
        return f"{v:.2f}"


class ProjectReconciliationResponse(BaseModel):
    """Projection reconciliation report for a capital project."""

    project_id: uuid.UUID
    project_name: str
    cached_spent: Decimal
    ledger_spent: Decimal
    variance: Decimal
    is_reconciled: bool

    @field_serializer("cached_spent", "ledger_spent", "variance", when_used="json")
    def serialize_variance(self, v: Decimal) -> str:
        return f"{v:.2f}"


class MemberShareDiscrepancy(BaseModel):
    """Detailed discrepancy for an individual member between share registry and ledger lines."""

    member_id: uuid.UUID
    member_number: str
    full_name: str
    registry_value: Decimal
    ledger_value: Decimal
    variance: Decimal

    @field_serializer("registry_value", "ledger_value", "variance", when_used="json")
    def serialize_decimals(self, v: Decimal) -> str:
        return f"{v:.2f}"


class ShareCapitalReconciliationResponse(BaseModel):
    """Authoritative projection reconciliation report for Member Share Capital Equity (Feature 14)."""

    as_of_date: date
    account_code: str = "3010"
    account_name: str = "Member Share Capital Equity"
    total_active_members: int
    total_shares_count: int
    registry_total: Decimal
    ledger_balance: Decimal
    variance: Decimal
    is_reconciled: bool
    discrepancies: list[MemberShareDiscrepancy] = Field(default_factory=list)

    @field_serializer("registry_total", "ledger_balance", "variance", when_used="json")
    def serialize_decimals(self, v: Decimal) -> str:
        return f"{v:.2f}"

