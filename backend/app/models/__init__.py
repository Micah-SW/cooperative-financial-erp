"""
SQLAlchemy ORM Models — Central Import Registry.

All models MUST be imported here so Alembic can discover them for migrations.
"""

from app.models.approval import ApprovalPolicy, ApprovalRequest
from app.models.review import Review
from app.models.control import Control
from app.models.audit_log import AuditLog
from app.models.bank_account import BankAccount
from app.models.bank_statement_batch import BankStatementBatch, BankStatementSplit
from app.models.bank_statement_line import BankStatementLine, BankSuspenseDeposit
from app.models.base import CoopBase
from app.models.break_glass import (
    BreakGlassApproval,
    BreakGlassIncident,
    Trustee,
    UserRecoveryCode,
)
from app.models.checkpoint import AuditCheckpoint
from app.models.contribution import Contribution
from app.models.contribution_schedule import ContributionSchedule
from app.models.document_vault import DocumentVault
from app.models.expense import Expense, ExpenseItem
from app.models.fund import Fund, FundTransfer
from app.models.governance import BoardMeeting, BoardResolution
from app.models.ledger import Account, JournalEntry, JournalLine
from app.models.member import Member
from app.models.member_kyc import MemberKYC
from app.models.project import (
    ContractorContract,
    ContractorRetention,
    Project,
    ProjectMilestone,
    ProjectPhase,
)
from app.models.property import Property
from app.models.rental import Lease, MaintenanceWorkOrder, RentalIncome, RentalUnit, RentInvoice
from app.models.settlement import MemberSettlement
from app.models.share import Share
from app.models.system_config import SystemConfig
from app.models.user import User

__all__ = [
    "Account",
    "ApprovalPolicy",
    "ApprovalRequest",
    "AuditCheckpoint",
    "AuditLog",
    "BankAccount",
    "BankStatementBatch",
    "BankStatementLine",
    "BankStatementSplit",
    "BankSuspenseDeposit",
    "BoardMeeting",
    "BoardResolution",
    "BreakGlassApproval",
    "BreakGlassIncident",
    "ContractorContract",
    "ContractorRetention",
    "Contribution",
    "ContributionSchedule",
    "CoopBase",
    "DocumentVault",
    "Expense",
    "ExpenseItem",
    "Fund",
    "FundTransfer",
    "JournalEntry",
    "JournalLine",
    "Lease",
    "MaintenanceWorkOrder",
    "Member",
    "MemberKYC",
    "MemberSettlement",
    "Project",
    "ProjectMilestone",
    "ProjectPhase",
    "Property",
    "RentInvoice",
    "RentalIncome",
    "RentalUnit",
    "Review",
    "Share",
    "SystemConfig",
    "Trustee",
    "User",
    "UserRecoveryCode",
]
