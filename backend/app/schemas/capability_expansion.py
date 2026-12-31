"""
Pydantic Schemas for Milestone 8 Capability Expansion Modules.

Covers:
  1. Member Self-Service Portal & KYC
  2. Contribution Scheduling & Arrears Engine
  3. Digital Receipts & Verification
  4. Bank Statement Ingestion, Heuristic Matching & Splits
  5. Commercial Property Leases, Rent Invoices & Maintenance Work Orders
  6. Capital Project Portfolio, Milestones & Retentions
  7. Multi-Level Maker-Checker Approval Policies & Requests
  8. Board Governance Meetings, Resolutions & Encrypted Vault
  9. Advanced Financial Comparative Reports, Cash Flow & Equilibrium
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# 1. Member Self-Service Portal & KYC
# ---------------------------------------------------------------------------

class KYCSubmitRequest(BaseModel):
    id_type: str = Field(..., pattern=r"^(NATIONAL_ID|KEBELE_ID|PASSPORT|DRIVERS_LICENSE)$")
    id_number: str = Field(..., min_length=2, max_length=100)
    id_issue_date: date | None = None
    id_expiry_date: date | None = None
    id_document_url: str | None = Field(None, max_length=500)
    emergency_contact_name: str = Field(..., min_length=2, max_length=150)
    emergency_contact_phone: str = Field(..., min_length=5, max_length=50)
    emergency_contact_relationship: str = Field(..., min_length=2, max_length=50)
    payout_bank_name: str | None = Field(None, max_length=100)
    payout_account_number: str | None = Field(None, max_length=50)
    payout_account_holder: str | None = Field(None, max_length=150)


class KYCVerifyRequest(BaseModel):
    revision: str | None = None
    verification_status: str = Field(..., pattern=r"^(VERIFIED|REJECTED)$")
    verification_notes: str | None = None


class KYCResponse(BaseModel):
    renewal_status: str | None = None
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    member_id: uuid.UUID
    id_type: str
    id_number: str
    id_issue_date: date | None
    id_expiry_date: date | None
    id_document_url: str | None
    emergency_contact_name: str
    emergency_contact_phone: str
    emergency_contact_relationship: str
    payout_bank_name: str | None
    payout_account_number: str | None
    payout_account_holder: str | None
    verification_status: str
    verified_by: uuid.UUID | None
    verified_at: datetime | None
    verification_notes: str | None
    created_at: datetime
    updated_at: datetime | None


class PassbookEntryResponse(BaseModel):
    entry_number: int
    entry_date: date
    reference: str
    description: str
    account_code: str
    deposit_amount: Decimal
    withdrawal_amount: Decimal
    running_balance: Decimal
    verification_seal: str


class MemberPassbookResponse(BaseModel):
    member_id: uuid.UUID
    member_number: str
    full_name: str
    total_entries: int
    current_balance: Decimal
    entries: list[PassbookEntryResponse]


class MemberPortalProfileResponse(BaseModel):
    member_id: uuid.UUID
    member_number: str
    full_name: str
    phone: str
    email: str | None
    date_joined: date
    status: str
    share_count: int
    total_share_value: Decimal
    total_contributions: Decimal
    current_balance: Decimal
    kyc: KYCResponse | None = None


# ---------------------------------------------------------------------------
# 2. Contribution Scheduling, Arrears Monitoring & Digital Receipts
# ---------------------------------------------------------------------------

class ContributionScheduleCreate(BaseModel):
    fiscal_year: int
    cycle_index: int
    cycle_label: str = Field(..., min_length=2, max_length=50)
    period_start_date: date
    period_end_date: date
    due_date: date
    grace_period_days: int = 15
    equity_amount: Decimal = Field(Decimal("300.00"),gt=0,max_digits=15,decimal_places=2)
    operating_amount: Decimal = Field(Decimal("50.00"),ge=0,max_digits=15,decimal_places=2)


class ContributionScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fiscal_year: int
    cycle_index: int
    cycle_label: str
    period_start_date: date
    period_end_date: date
    due_date: date
    grace_period_days: int
    equity_amount: Decimal
    operating_amount: Decimal
    total_amount: Decimal
    is_active: bool
    created_by: uuid.UUID
    created_at: datetime


class ScheduleGenerateRequest(BaseModel):
    fiscal_year: int


class ArrearsBucket(BaseModel):
    current_due: Decimal
    days_31_60: Decimal
    days_61_90: Decimal
    days_90_plus: Decimal


class MemberArrearsResponse(BaseModel):
    member_id: uuid.UUID
    member_number: str
    full_name: str
    total_arrears: Decimal
    overdue_cycles_count: int
    aging_buckets: ArrearsBucket
    is_quarantined_informational: bool = True
    notes: str = "Informational arrears calculation per UBR-2; zero penalties or interest accrued."


class ArrearsSummaryResponse(BaseModel):
    as_of_date: date
    total_members_in_arrears: int
    total_arrears_amount: Decimal
    aging_summary: dict[str, Decimal]
    member_details: list[MemberArrearsResponse]


class DigitalReceiptResponse(BaseModel):
    receipt_number: str
    contribution_id: uuid.UUID
    member_id: uuid.UUID
    member_number: str
    member_name: str
    total_amount: Decimal
    equity_amount: Decimal
    operating_amount: Decimal
    contribution_date: date
    bank_reference: str
    receipt_hash: str
    qr_payload: str
    verification_url: str


class ReceiptVerifyResponse(BaseModel):
    is_valid: bool
    receipt_number: str
    member_number: str | None = None
    member_name: str | None = None
    amount: Decimal | None = None
    contribution_date: date | None = None
    bank_reference: str | None = None
    verified_at: datetime | None = None
    status: str


# ---------------------------------------------------------------------------
# 3. Bank Statement Reconciliation & Suspense Matching
# ---------------------------------------------------------------------------

class BankStatementBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bank_account_id: uuid.UUID
    filename: str
    file_hash: str
    file_format: str
    statement_start_date: date
    statement_end_date: date
    opening_balance: Decimal
    closing_balance: Decimal
    total_lines: int
    matched_lines: int
    suspense_lines: int
    status: str
    uploaded_by: uuid.UUID
    created_at: datetime


class StatementMatchSuggestionResponse(BaseModel):
    line_id: uuid.UUID
    bank_reference: str
    amount: Decimal
    statement_date: date
    narrative: str | None
    match_confidence: Decimal | None
    match_rule_applied: str | None
    suggested_entity_type: str | None
    suggested_entity_id: uuid.UUID | None
    suggested_entity_label: str | None = None


class BankStatementSplitCreate(BaseModel):
    split_index: int = Field(ge=0, le=2000)
    amount: Decimal = Field(..., gt=0, max_digits=15, decimal_places=2)
    target_type: str = Field(..., pattern=r"^(MEMBER_CONTRIBUTION|COMMERCIAL_RENT|OPERATING_INCOME|SUSPENSE_REMAINDER)$")
    target_entity_id: uuid.UUID | None = None
    period_label: str | None = None
    notes: str | None = None


class BankStatementSplitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    statement_line_id: uuid.UUID
    split_index: int
    amount: Decimal
    target_type: str
    target_entity_id: uuid.UUID | None
    period_label: str | None
    notes: str | None
    created_by: uuid.UUID
    created_at: datetime


class SplitReconciliationRequest(BaseModel):
    splits: list[BankStatementSplitCreate]


# ---------------------------------------------------------------------------
# 4. Commercial Property, Leases & Maintenance Work Orders
# ---------------------------------------------------------------------------

class LeaseCreate(BaseModel):
    rental_unit_id: uuid.UUID
    tenant_name: str = Field(..., min_length=2, max_length=100)
    tenant_phone: str = Field(..., min_length=5, max_length=20)
    tenant_email: str | None = None
    monthly_rent: Decimal = Field(..., ge=0, max_digits=15, decimal_places=2)
    deposit_amount: Decimal = Field(Decimal("0.00"), ge=0, max_digits=15, decimal_places=2)
    lease_start: date
    lease_end: date | None = None
    annual_escalation_pct: Decimal = Field(Decimal("0.00"), ge=0, le=100, max_digits=15, decimal_places=2)
    terms: str | None = None


class LeaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lease_number: str
    rental_unit_id: uuid.UUID
    tenant_name: str
    tenant_phone: str
    tenant_email: str | None
    monthly_rent: Decimal
    deposit_amount: Decimal
    annual_escalation_pct: Decimal
    next_escalation_date: date | None
    security_deposit_status: str
    security_deposit_journal_id: uuid.UUID | None
    lease_start: date
    lease_end: date | None
    status: str
    terms: str | None
    created_by: uuid.UUID
    created_at: datetime


class SecurityDepositRecordRequest(BaseModel):
    bank_account_id: uuid.UUID
    payment_date: date
    bank_reference: str


class RentInvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invoice_number: str
    lease_id: uuid.UUID
    rental_unit_id: uuid.UUID
    property_id: uuid.UUID
    period_label: str
    rent_amount: Decimal
    due_date: date
    status: str
    paid_amount: Decimal
    created_by: uuid.UUID
    created_at: datetime


class RentInvoicePayRequest(BaseModel):
    amount: Decimal = Field(..., gt=0, decimal_places=2, max_digits=15)
    payment_date: date
    bank_reference: str
    bank_account_id: uuid.UUID | None = None


class MaintenanceWorkOrderCreate(BaseModel):
    property_id: uuid.UUID
    title: str = Field(..., min_length=2, max_length=150)
    description: str = Field(..., min_length=2)
    category: str = Field(..., pattern=r"^(PLUMBING|ELECTRICAL|STRUCTURAL|HVAC|PAINTING|CLEANING|OTHER)$")
    priority: str = Field("MEDIUM", pattern=r"^(LOW|MEDIUM|HIGH|EMERGENCY)$")
    estimated_cost: Decimal = Field(Decimal("0.00"), ge=0, max_digits=15, decimal_places=2)
    contractor_name: str | None = None
    contractor_phone: str | None = None
    rental_unit_id: uuid.UUID | None = None


class MaintenanceWorkOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    work_order_number: str
    property_id: uuid.UUID
    rental_unit_id: uuid.UUID | None
    title: str
    description: str
    category: str
    priority: str
    status: str
    estimated_cost: Decimal
    actual_cost: Decimal
    contractor_name: str | None
    contractor_phone: str | None
    expense_id: uuid.UUID | None
    created_by: uuid.UUID
    approved_by: uuid.UUID | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime | None


class WorkOrderCompleteRequest(BaseModel):
    actual_cost: Decimal = Field(..., ge=0, max_digits=15, decimal_places=2)
    bank_account_id: uuid.UUID
    notes: str | None = None


# ---------------------------------------------------------------------------
# 5. Capital Project Portfolio, Milestones & Retentions
# ---------------------------------------------------------------------------

class ProjectPhaseCreate(BaseModel):
    phase_number: int = Field(..., ge=1)
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = None
    budget: Decimal = Field(..., ge=0, max_digits=15, decimal_places=2)
    start_date: date
    target_completion_date: date | None = None


class ProjectPhaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    phase_number: int
    name: str
    description: str | None
    budget: Decimal
    spent: Decimal
    start_date: date
    target_completion_date: date | None
    actual_completion_date: date | None
    status: str
    created_at: datetime


class ContractorContractCreate(BaseModel):
    contract_number: str = Field(..., min_length=2, max_length=50)
    contractor_name: str = Field(..., min_length=2, max_length=150)
    contractor_tin: str = Field(..., min_length=2, max_length=50)
    contractor_phone: str = Field(..., min_length=5, max_length=50)
    scope_of_work: str = Field(..., min_length=2)
    total_contract_value: Decimal = Field(..., gt=0, max_digits=15, decimal_places=2)
    retention_pct: Decimal = Field(Decimal("5.00"), ge=0, le=20, max_digits=15, decimal_places=2)
    signed_date: date
    phase_id: uuid.UUID | None = None


class ContractorContractResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    phase_id: uuid.UUID | None
    contract_number: str
    contractor_name: str
    contractor_tin: str
    contractor_phone: str
    scope_of_work: str
    total_contract_value: Decimal
    retention_pct: Decimal
    signed_date: date
    status: str
    created_by: uuid.UUID
    created_at: datetime


class ProjectMilestoneCreate(BaseModel):
    milestone_number: int = Field(..., ge=1)
    title: str = Field(..., min_length=2, max_length=150)
    deliverable_description: str = Field(..., min_length=2)
    gross_amount: Decimal = Field(..., gt=0, max_digits=15, decimal_places=2)
    engineer_certificate_ref: str | None = None


class ProjectMilestoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_id: uuid.UUID
    milestone_number: int
    title: str
    deliverable_description: str
    gross_amount: Decimal
    retention_amount: Decimal
    net_payable_amount: Decimal
    engineer_certificate_ref: str | None
    status: str
    certified_by: str | None
    certified_at: datetime | None
    approved_by: uuid.UUID | None
    expense_id: uuid.UUID | None
    created_at: datetime


class MilestoneCertifyRequest(BaseModel):
    engineer_certificate_ref: str
    certified_by: str


class MilestoneDisburseRequest(BaseModel):
    bank_account_id: uuid.UUID


class ContractorRetentionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_id: uuid.UUID
    milestone_id: uuid.UUID
    retention_amount: Decimal
    defect_liability_period_months: int
    release_due_date: date
    status: str
    release_expense_id: uuid.UUID | None
    notes: str | None
    created_at: datetime


class RetentionReleaseRequest(BaseModel):
    bank_account_id: uuid.UUID
    notes: str | None = None


# ---------------------------------------------------------------------------
# 6. Multi-Level Maker-Checker Approval Policies & Requests
# ---------------------------------------------------------------------------

class ApprovalPolicyCreate(BaseModel):
    transaction_category: str = Field(..., pattern=r"^(EXPENSE|SETTLEMENT|FUND_TRANSFER|CONTRACT_MILESTONE)$")
    min_amount: Decimal = Field(Decimal("0.00"), ge=0, max_digits=15, decimal_places=2)
    max_amount: Decimal | None = Field(None,ge=0,max_digits=15,decimal_places=2)
    required_role_level_1: str = Field(..., min_length=2, max_length=20)
    required_role_level_2: str | None = None
    requires_dual_approval: bool = False


class ApprovalPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transaction_category: str
    min_amount: Decimal
    max_amount: Decimal | None
    required_role_level_1: str
    required_role_level_2: str | None
    requires_dual_approval: bool
    is_active: bool
    created_by: uuid.UUID
    created_at: datetime


class ApprovalRequestCreate(BaseModel):
    entity_type: str = Field(..., min_length=2, max_length=50)
    entity_id: uuid.UUID
    amount: Decimal = Field(..., gt=0, max_digits=15, decimal_places=2)
    category: str = Field(..., pattern=r"^(EXPENSE|SETTLEMENT|FUND_TRANSFER|CONTRACT_MILESTONE)$")


class ApprovalRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    amount: Decimal
    policy_id: uuid.UUID
    current_status: str
    created_by: uuid.UUID
    l1_approver_id: uuid.UUID | None
    l1_approved_at: datetime | None
    l1_notes: str | None
    l2_approver_id: uuid.UUID | None
    l2_approved_at: datetime | None
    l2_notes: str | None
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime | None


class ApprovalActionRequest(BaseModel):
    notes: str | None = None


class ApprovalRejectRequest(BaseModel):
    rejection_reason: str = Field(..., min_length=2)


# ---------------------------------------------------------------------------
# 7. Board Governance Meetings, Resolutions & Encrypted Vault
# ---------------------------------------------------------------------------

class BoardMeetingCreate(BaseModel):
    meeting_number: str = Field(..., min_length=2, max_length=50)
    meeting_date: date
    meeting_type: str = Field(..., pattern=r"^(REGULAR_BOARD|EXTRAORDINARY_BOARD|ANNUAL_GENERAL_ASSEMBLY)$")
    location: str = "Cooperative Headquarters, Addis Ababa"
    total_eligible_members: int = Field(..., gt=0)
    members_present_count: int = Field(..., ge=0)
    agenda: str = Field(..., min_length=2)
    meeting_minutes: str = Field(..., min_length=2)
    presided_by: str = Field(..., min_length=2, max_length=150)


class BoardMeetingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    meeting_number: str
    meeting_date: date
    meeting_type: str
    location: str
    total_eligible_members: int
    members_present_count: int
    quorum_percentage: Decimal
    is_quorum_met: bool
    agenda: str
    meeting_minutes: str
    presided_by: str
    status: str
    created_by: uuid.UUID
    created_at: datetime


class BoardResolutionCreate(BaseModel):
    meeting_id: uuid.UUID
    resolution_number: str = Field(..., min_length=2, max_length=50)
    title: str = Field(..., min_length=2, max_length=200)
    category: str = Field(..., pattern=r"^(POLICY_AMENDMENT|BUDGET_APPROVAL|SETTLEMENT_AUTHORIZATION|CAPITAL_PROJECT|UBR_RESOLUTION|OFFICER_APPOINTMENT)$")
    resolution_text: str = Field(..., min_length=2)
    votes_in_favor: int = Field(..., ge=0)
    votes_against: int = Field(0, ge=0)
    votes_abstained: int = Field(0, ge=0)
    effective_date: date
    signatories: list[Any] | None = None


class BoardResolutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    meeting_id: uuid.UUID
    resolution_number: str
    title: str
    category: str
    resolution_text: str
    votes_in_favor: int
    votes_against: int
    votes_abstained: int
    effective_date: date
    status: str
    signatories: list[Any] | None
    created_by: uuid.UUID
    created_at: datetime


class DocumentVaultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    filename: str
    content_type: str
    file_size_bytes: int
    sha256_checksum: str
    encryption_algorithm: str
    is_confidential: bool
    uploaded_by: uuid.UUID
    uploaded_at: datetime


# ---------------------------------------------------------------------------
# 8. Advanced Financial Comparative Reports, Cash Flow & Equilibrium
# ---------------------------------------------------------------------------

class ComparativeReportItem(BaseModel):
    account_code: str
    account_name: str
    account_type: str
    period_a_amount: Decimal
    period_b_amount: Decimal
    variance_amount: Decimal
    variance_pct: Decimal


class ComparativeReportResponse(BaseModel):
    period_a_label: str
    period_b_label: str
    items: list[ComparativeReportItem]
    total_variance_revenue: Decimal
    total_variance_expense: Decimal


class CashFlowActivityGroup(BaseModel):
    category_name: str
    items: list[dict[str, Any]]
    net_amount: Decimal


class CashFlowStatementResponse(BaseModel):
    start_date: date
    end_date: date
    opening_cash: Decimal
    operating_activities: CashFlowActivityGroup
    investing_activities: CashFlowActivityGroup
    financing_activities: CashFlowActivityGroup
    net_cash_change: Decimal
    closing_cash: Decimal
    is_reconciled: bool


class FundSummaryRow(BaseModel):
    fund_id: uuid.UUID
    fund_name: str
    fund_type: str
    opening_balance: Decimal
    inflows: Decimal
    outflows: Decimal
    transfers: Decimal
    closing_balance: Decimal
    gl_control_balance: Decimal
    is_balanced: bool


class FundSummaryMatrixResponse(BaseModel):
    as_of_date: date
    rows: list[FundSummaryRow]


class TrialBalanceEquilibriumResponse(BaseModel):
    total_debits: Decimal
    total_credits: Decimal
    is_balanced: bool
    discrepancy: Decimal
    assets: Decimal
    liabilities: Decimal
    equity: Decimal
    revenue: Decimal
    expenses: Decimal
    balance_sheet_equation_holds: bool
    ledger_health_score: Decimal
