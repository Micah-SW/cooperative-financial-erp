"""
Capital Project Portfolio, Contractor Milestones & Retention Accounting Service.

Manages capital construction phases, contractor contracts, engineer-certified milestones,
and double-entry retention accounting:
  - Milestone Disbursement:
      Dr 1050 Mall Project Asset (Gross Value)
      Cr 2040 Contractor Retention Payable (Retained Escrow)
      Cr 1010 Bank / Cash Control (Net Disbursed)
  - Retention Release:
      Dr 2040 Contractor Retention Payable
      Cr 1010 Bank / Cash Control
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select, func
from calendar import monthrange
from app.models.bank_account import BankAccount
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import log_audit_event
from app.core.exceptions import AuthorizationError, NotFoundException, ValidationError
from app.models.fund import Fund
from app.models.ledger import Account
from app.models.project import (
    ContractorContract,
    ContractorRetention,
    Project,
    ProjectMilestone,
    ProjectPhase,
)
from app.schemas.capability_expansion import (
    ContractorContractCreate,
    ProjectMilestoneCreate,
    ProjectPhaseCreate,
)
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.ledger_service import ledger_service


class ProjectMilestoneService:
    """Service for managing capital construction projects, milestones, and retentions."""

    async def create_phase(
        self, db: AsyncSession, project_id: uuid.UUID, phase_in: ProjectPhaseCreate, user_id: uuid.UUID
    ) -> ProjectPhase:
        """Create a new project construction phase."""
        proj_stmt = select(Project).where(Project.id == project_id)
        proj = (await db.execute(proj_stmt)).scalar_one_or_none()
        if not proj:
            raise NotFoundException("Project not found.")

        # Check duplicate phase number
        dup_stmt = select(ProjectPhase).where(
            ProjectPhase.project_id == project_id,
            ProjectPhase.phase_number == phase_in.phase_number,
        )
        if (await db.execute(dup_stmt)).scalar_one_or_none():
            raise ValidationError(f"Phase number {phase_in.phase_number} already exists for this project.")

        phase = ProjectPhase(
            id=uuid.uuid4(),
            project_id=project_id,
            phase_number=phase_in.phase_number,
            name=phase_in.name,
            description=phase_in.description,
            budget=phase_in.budget,
            spent=Decimal("0.00"),
            start_date=phase_in.start_date,
            target_completion_date=phase_in.target_completion_date,
            status="NOT_STARTED",
            created_at=datetime.now(UTC),
        )
        db.add(phase)
        await db.flush()

        await log_audit_event(
            db,
            user_id=user_id,
            action="CREATE",
            entity_type="ProjectPhase",
            entity_id=phase.id,
            new_values={"phase_number": phase.phase_number, "name": phase.name},
        )
        return phase

    async def create_contract(
        self,
        db: AsyncSession,
        project_id: uuid.UUID,
        contract_in: ContractorContractCreate,
        user_id: uuid.UUID,
    ) -> ContractorContract:
        """Register a contractor construction contract."""
        proj_stmt = select(Project).where(Project.id == project_id)
        proj = (await db.execute(proj_stmt)).scalar_one_or_none()
        if not proj:
            raise NotFoundException("Project not found.")

        if contract_in.phase_id:
            ph_stmt = select(ProjectPhase).where(ProjectPhase.id == contract_in.phase_id, ProjectPhase.project_id == project_id)
            if not (await db.execute(ph_stmt)).scalar_one_or_none():
                raise NotFoundException("Project phase not found.")

        dup_stmt = select(ContractorContract).where(
            ContractorContract.contract_number == contract_in.contract_number
        )
        if (await db.execute(dup_stmt)).scalar_one_or_none():
            raise ValidationError(f"Contract number {contract_in.contract_number} already exists.")

        contract = ContractorContract(
            id=uuid.uuid4(),
            project_id=project_id,
            phase_id=contract_in.phase_id,
            contract_number=contract_in.contract_number,
            contractor_name=contract_in.contractor_name,
            contractor_tin=contract_in.contractor_tin,
            contractor_phone=contract_in.contractor_phone,
            scope_of_work=contract_in.scope_of_work,
            total_contract_value=contract_in.total_contract_value,
            retention_pct=contract_in.retention_pct,
            signed_date=contract_in.signed_date,
            status="ACTIVE",
            created_by=user_id,
            created_at=datetime.now(UTC),
        )
        db.add(contract)
        await db.flush()

        await log_audit_event(
            db,
            user_id=user_id,
            action="CREATE",
            entity_type="ContractorContract",
            entity_id=contract.id,
            new_values={"contract_number": contract.contract_number, "contractor": contract.contractor_name},
        )
        return contract

    async def create_milestone(
        self,
        db: AsyncSession,
        contract_id: uuid.UUID,
        m_in: ProjectMilestoneCreate,
        user_id: uuid.UUID,
    ) -> ProjectMilestone:
        """Define a project milestone with automated retention calculation."""
        c_stmt = select(ContractorContract).where(ContractorContract.id == contract_id).with_for_update()
        contract = (await db.execute(c_stmt)).scalar_one_or_none()
        if not contract:
            raise NotFoundException("Contract not found.")

        dup_stmt = select(ProjectMilestone).where(
            ProjectMilestone.contract_id == contract_id,
            ProjectMilestone.milestone_number == m_in.milestone_number,
        )
        if (await db.execute(dup_stmt)).scalar_one_or_none():
            raise ValidationError(f"Milestone {m_in.milestone_number} already exists for this contract.")

        assigned = await db.scalar(select(func.sum(ProjectMilestone.gross_amount)).where(
            ProjectMilestone.contract_id == contract_id
        ))
        if contract.status != "ACTIVE" or (assigned or 0) + m_in.gross_amount > contract.total_contract_value:
            raise ValidationError("Milestones require an active contract with sufficient unallocated value.")
        # Math: retention and net payable
        retention_rate = contract.retention_pct / Decimal("100.00")
        retention_amount = (m_in.gross_amount * retention_rate).quantize(Decimal("0.01"))
        net_payable = m_in.gross_amount - retention_amount

        milestone = ProjectMilestone(
            id=uuid.uuid4(),
            contract_id=contract_id,
            milestone_number=m_in.milestone_number,
            title=m_in.title,
            deliverable_description=m_in.deliverable_description,
            gross_amount=m_in.gross_amount,
            retention_amount=retention_amount,
            net_payable_amount=net_payable,
            engineer_certificate_ref=m_in.engineer_certificate_ref,
            status="PENDING",
            created_at=datetime.now(UTC),
        )
        db.add(milestone)
        await db.flush()

        await log_audit_event(
            db,
            user_id=user_id,
            action="CREATE",
            entity_type="ProjectMilestone",
            entity_id=milestone.id,
            new_values={"milestone_number": milestone.milestone_number, "gross_amount": f"{milestone.gross_amount:.2f}"},
        )
        return milestone

    async def certify_milestone(
        self,
        db: AsyncSession,
        milestone_id: uuid.UUID,
        engineer_certificate_ref: str,
        certified_by: str,
        user_id: uuid.UUID,
    ) -> ProjectMilestone:
        """Certify that a contractor milestone deliverable has passed engineering inspection."""
        m_stmt = select(ProjectMilestone).where(ProjectMilestone.id == milestone_id).with_for_update()
        milestone = (await db.execute(m_stmt)).scalar_one_or_none()
        if not milestone:
            raise NotFoundException("Milestone not found.")

        if milestone.status != "PENDING":
            raise ValidationError(f"Milestone cannot be certified from status {milestone.status}.")

        now = datetime.now(UTC)
        milestone.engineer_certificate_ref = engineer_certificate_ref
        milestone.certified_by = certified_by
        milestone.certified_at = now
        milestone.status = "CERTIFIED"
        await db.flush()

        await log_audit_event(
            db,
            user_id=user_id,
            action="VERIFY",
            entity_type="ProjectMilestoneCertify",
            entity_id=milestone.id,
            new_values={"certificate_ref": engineer_certificate_ref, "certified_by": certified_by},
        )
        return milestone

    async def disburse_milestone(
        self,
        db: AsyncSession,
        milestone_id: uuid.UUID,
        bank_account_id: uuid.UUID,
        approver_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
    ) -> ProjectMilestone:
        """
        Disburse milestone payment with contractor retention withholding.
        Strict Maker-Checker constraint: approver cannot be the contract creator.
        Double-Entry Posting:
          - Debit:  1050 Mall Project Asset (gross_amount)
          - Credit: 2040 Contractor Retention Payable (retention_amount)
          - Credit: 1010 Bank / Cash Control (net_payable_amount)
        """
        approver_id = approver_id or user_id
        if approver_id is None:
            raise ValidationError("approver_id or user_id is required.")
        m_stmt = (
            select(ProjectMilestone)
            .options(
                selectinload(ProjectMilestone.contract).selectinload(ContractorContract.project),
                selectinload(ProjectMilestone.contract).selectinload(ContractorContract.phase),
            )
            .where(ProjectMilestone.id == milestone_id).with_for_update()
        )
        milestone = (await db.execute(m_stmt)).scalar_one_or_none()
        if not milestone:
            raise NotFoundException("Milestone not found.")

        contract = milestone.contract
        if contract.created_by == approver_id:
            raise AuthorizationError("Maker-Checker violation: Contract creator cannot authorize milestone disbursement.")

        if milestone.status != "CERTIFIED":
            raise ValidationError(f"Milestone must be CERTIFIED before disbursement (current: {milestone.status}).")

        project = await db.get(Project, contract.project_id, with_for_update=True, populate_existing=True)
        if not project.fund_id or contract.status != "ACTIVE":
            raise ValidationError("An active contract and linked project fund are required.")
        if project.spent + milestone.gross_amount > project.budget:
            raise ValidationError("Payment exceeds the remaining project budget.")
        phase = None
        if contract.phase_id:
            phase = await db.get(ProjectPhase, contract.phase_id, with_for_update=True, populate_existing=True)
            if phase.project_id != project.id or phase.spent + milestone.gross_amount > phase.budget:
                raise ValidationError("Check the linked phase and its remaining budget.")
        from app.services.controls import require_signoff, bind_signoff
        approval = await require_signoff(db,approver_id,"Milestone",milestone.id,milestone.net_payable_amount,
                              bank=bank_account_id,contract=contract.id,gross=milestone.gross_amount)
        fund = await self._fund(db, project.fund_id, bank_account_id, milestone.net_payable_amount)

        # Ensure account 2040 exists
        acc_stmt = select(Account).where(Account.code == "2040")
        acc_2040 = (await db.execute(acc_stmt)).scalar_one_or_none()
        if not acc_2040:
            await ledger_service.bootstrap_chart_of_accounts(db, admin_user_id=approver_id)
            acc_2040 = (await db.execute(acc_stmt)).scalar_one()

        acc_1050 = (await db.execute(select(Account).where(Account.code == "1050"))).scalar_one()
        acc_1010 = (await db.execute(select(Account).where(Account.code == "1010"))).scalar_one()

        from app.services.controls import today

        now = datetime.now(UTC)
        business_day = today()
        je_lines = [
            JournalLineInput(
                account_id=acc_1050.id,
                debit=milestone.gross_amount,
                credit=Decimal("0.00"),
                project_id=contract.project_id,
                fund_id=fund.id,
                description=f"Capitalized construction milestone: {milestone.title}",
            ),
            JournalLineInput(
                account_id=acc_2040.id,
                debit=Decimal("0.00"),
                credit=milestone.retention_amount,
                fund_id=fund.id,
                project_id=contract.project_id,
                description=f"Retention withheld ({contract.retention_pct}%) - {contract.contractor_name}",
            ),
            JournalLineInput(
                account_id=acc_1010.id,
                debit=Decimal("0.00"),
                credit=milestone.net_payable_amount,
                bank_account_id=bank_account_id,
                description=f"Net contractor payment - {contract.contractor_name}",
            ),
        ]

        if not milestone.retention_amount:
            del je_lines[1]
        je_in = JournalEntryCreate(
            entry_date=business_day,
            description=f"Contractor milestone payment: {milestone.title} (Contract {contract.contract_number})",
            reference_type="PROJECT_EXPENSE",
            reference_id=milestone.id,
            idempotency_key=f"mlst-disb-{milestone.id}-{business_day.isoformat()}",
            lines=je_lines,
        )
        entry = await ledger_service.post_journal_entry(db, je_in, user_id=approver_id)
        await bind_signoff(db,approver_id,approval,entry.id)

        # Create ContractorRetention escrow record
        if milestone.retention_amount:
            retention_id = uuid.uuid4()
            from app.services.controls import rules
            months = (await rules(db)).retention_months
            year, month = divmod(business_day.year * 12 + business_day.month - 1 + months, 12)
            release_due = date(year, month+1, min(business_day.day, monthrange(year, month+1)[1]))
            retention = ContractorRetention(
                id=retention_id,
                contract_id=contract.id,
                milestone_id=milestone.id,
                retention_amount=milestone.retention_amount,
                defect_liability_period_months=months,
                release_due_date=release_due,
                status="HELD",
                notes=f"Retention withheld from milestone {milestone.milestone_number}",
                created_at=now,
            )
            db.add(retention)

        # Update spent tallies
        project.spent += milestone.gross_amount
        if phase:
            phase.spent += milestone.gross_amount

        fund.current_balance -= milestone.net_payable_amount

        milestone.status = "DISBURSED"
        milestone.approved_by = approver_id
        await db.flush()

        await log_audit_event(
            db,
            user_id=approver_id,
            action="APPROVE",
            entity_type="ProjectMilestoneDisburse",
            entity_id=milestone.id,
            new_values={
                "gross": f"{milestone.gross_amount:.2f}",
                "retention": f"{milestone.retention_amount:.2f}",
                "net": f"{milestone.net_payable_amount:.2f}",
            },
        )
        return milestone

    @staticmethod
    async def _fund(db, fund_id, bank_id, amount):
        fund = await db.get(Fund, fund_id, with_for_update=True, populate_existing=True) if fund_id else None
        if not fund or not fund.is_active or fund.fund_type != "PROJECT" or fund.current_balance < amount:
            raise ValidationError("Choose a funded, active project fund with sufficient balance.")
        if not await db.scalar(select(BankAccount.id).where(BankAccount.id == bank_id, BankAccount.is_active.is_(True))):
            raise ValidationError("Select an active bank account.")
        return fund

    async def release_retention(
        self,
        db: AsyncSession,
        retention_id: uuid.UUID,
        approver_id: uuid.UUID,
        bank_account_id: uuid.UUID,
        notes: str | None = None,
    ) -> ContractorRetention:
        """
        Release withheld contractor retention funds after defect liability period.
        Double-Entry Posting:
          - Debit:  2040 Contractor Retention Payable
          - Credit: 1010 Bank / Cash Control
        """
        r_stmt = select(ContractorRetention).options(selectinload(ContractorRetention.contract)).where(ContractorRetention.id == retention_id).with_for_update()
        retention = (await db.execute(r_stmt)).scalar_one_or_none()
        if not retention:
            raise NotFoundException("Retention record not found.")

        if retention.status != "HELD":
            raise ValidationError(f"Retention cannot be released from status {retention.status}.")

        from app.services.controls import today

        business_day = today()
        if retention.release_due_date > business_day:
            raise ValidationError("Retention is still within its defect liability period.")
        project = await db.get(Project, retention.contract.project_id, with_for_update=True, populate_existing=True)
        from app.services.controls import require_signoff, bind_signoff
        approval = await require_signoff(db,approver_id,"Retention",retention.id,retention.retention_amount,bank=bank_account_id,contract=retention.contract_id)
        fund = await self._fund(db, project.fund_id, bank_account_id, retention.retention_amount)
        acc_2040 = (await db.execute(select(Account).where(Account.code == "2040"))).scalar_one()
        acc_1010 = (await db.execute(select(Account).where(Account.code == "1010"))).scalar_one()

        je_in = JournalEntryCreate(
            entry_date=business_day,
            description=f"Retention release for Contract {retention.contract.contract_number} ({retention.contract.contractor_name})",
            reference_type="PROJECT_EXPENSE",
            reference_id=retention.id,
            idempotency_key=f"ret-rel-{retention.id}-{business_day.isoformat()}",
            lines=[
                JournalLineInput(
                    account_id=acc_2040.id,
                    debit=retention.retention_amount,
                    credit=Decimal("0.00"),
                    project_id=retention.contract.project_id,
                    fund_id=fund.id,
                    description=f"Retention liability released - {retention.contract.contractor_name}",
                ),
                JournalLineInput(
                    account_id=acc_1010.id,
                    debit=Decimal("0.00"),
                    credit=retention.retention_amount,
                    bank_account_id=bank_account_id,
                    description="Retention disbursement from bank",
                ),
            ],
        )
        entry = await ledger_service.post_journal_entry(db, je_in, user_id=approver_id)
        await bind_signoff(db,approver_id,approval,entry.id)

        fund.current_balance -= retention.retention_amount
        retention.status = "RELEASED"
        retention.notes = f"{retention.notes or ''} | Released: {notes or 'Defect liability satisfied'}"
        await db.flush()

        await log_audit_event(
            db,
            user_id=approver_id,
            action="APPROVE",
            entity_type="ContractorRetentionRelease",
            entity_id=retention.id,
            new_values={"retention_amount": f"{retention.retention_amount:.2f}", "status": "RELEASED"},
        )
        return retention


project_milestone_service = ProjectMilestoneService()
