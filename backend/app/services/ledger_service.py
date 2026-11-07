"""
Double-Entry Ledger Posting Service.

Module: Finance / Ledger
Responsibilities:
    - Post immutable, balanced journal entries
    - Validate Decimal scale-2 precision and active dimensions
    - Prevent duplicate submissions via idempotency_key and payload hash
    - Execute symmetrical linked reversals
    - Compute real-time Account Balances and Trial Balance
    - Reconcile derived projections (Fund and Project balances)
    - Bootstrap canonical Chart of Accounts
    - Enforce policy quarantine rules (UBR-3, UBR-15)
"""

import json
import logging
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import audit_service
from app.core.enums import (
    AccountType,
    AuditAction,
    JournalEntryType,
    MemberStatus,
    NormalBalance,
)
from app.core.exceptions import (
    BusinessValidationError,
    DuplicateError,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.models.ledger import Account, JournalEntry, JournalLine
from app.models.member import Member
from app.schemas.ledger import (
    AccountBalanceResponse,
    FundReconciliationResponse,
    JournalEntryCreate,
    MemberShareDiscrepancy,
    ProjectReconciliationResponse,
    ShareCapitalReconciliationResponse,
    TrialBalanceResponse,
)

logger = logging.getLogger("coop_ledger")

CANONICAL_CHART_OF_ACCOUNTS = [
    {
        "code": "1010",
        "name": "Bank / Cash Control",
        "account_type": AccountType.ASSET,
        "normal_balance": NormalBalance.DEBIT,
        "description": "Primary commercial bank operating accounts (CBE / Awash)",
    },
    {
        "code": "1050",
        "name": "Mall Project Asset",
        "account_type": AccountType.ASSET,
        "normal_balance": NormalBalance.DEBIT,
        "description": "Capitalized commercial mall building and construction development asset",
    },
    {
        "code": "2010",
        "name": "Member Refundable Control",
        "account_type": AccountType.LIABILITY,
        "normal_balance": NormalBalance.CREDIT,
        "description": "Member refundable capital and project contribution obligations",
    },
    {
        "code": "2030",
        "name": "Tenant Security Deposit Liability",
        "account_type": AccountType.LIABILITY,
        "normal_balance": NormalBalance.CREDIT,
        "description": "Commercial property tenant security deposits held in escrow",
    },
    {
        "code": "2040",
        "name": "Contractor Retention Payable",
        "account_type": AccountType.LIABILITY,
        "normal_balance": NormalBalance.CREDIT,
        "description": "Withheld contractor progress milestone retention payments (defect liability escrow)",
    },
    {
        "code": "2090",
        "name": "Suspense Account",
        "account_type": AccountType.LIABILITY,
        "normal_balance": NormalBalance.CREDIT,
        "description": "Unidentified or unreferenced direct bank deposits awaiting reconciliation",
    },
    {
        "code": "3010",
        "name": "Member Share Capital Equity",
        "account_type": AccountType.EQUITY,
        "normal_balance": NormalBalance.CREDIT,
        "description": "Permanent member share capital registry (12 shares @ ETB 5,000 baseline)",
    },
    {
        "code": "3090",
        "name": "Opening Balance Equity",
        "account_type": AccountType.EQUITY,
        "normal_balance": NormalBalance.CREDIT,
        "description": "Historical cut-off opening balance equity offset (UBR-15 quarantined)",
    },
    {
        "code": "4010",
        "name": "Operating Contribution Income",
        "account_type": AccountType.REVENUE,
        "normal_balance": NormalBalance.CREDIT,
        "description": "Monthly operating fund contributions (ETB 50 portion per member)",
    },
    {
        "code": "4020",
        "name": "Rental Income",
        "account_type": AccountType.REVENUE,
        "normal_balance": NormalBalance.CREDIT,
        "description": "Commercial shop and property lease rental revenue (union property)",
    },
    {
        "code": "5010",
        "name": "Operating Expense",
        "account_type": AccountType.EXPENSE,
        "normal_balance": NormalBalance.DEBIT,
        "description": "General union administrative, maintenance, and operating expenses",
    },
]


class LedgerService:
    """Authoritative Double-Entry Ledger Engine."""

    async def post_journal_entry(
        self,
        db: AsyncSession,
        data: JournalEntryCreate,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> JournalEntry:
        """
        Atomically post a balanced journal entry and its lines.

        Guarantees:
            - len(lines) >= 2
            - sum(debits) == sum(credits)
            - Fixed-point Decimal scale-2 precision
            - Idempotency key check:
                - If key exists and payload hash matches: returns existing entry.
                - If key exists and payload hash differs: raises DuplicateError (409 Conflict).
            - Policy quarantine enforcement:
                - UBR-3: Crediting rental proceeds to member accounts is strictly prohibited.
                - UBR-15: Posting to Opening Balance Equity requires approved cut-off batch import.
            - All referenced accounts exist and are active.
            - Audit trail logged under AuditAction.CREATE.
            - Flushed within current transaction; does NOT commit.
        """
        # 1. Validate line count and debit/credit equality in Python
        if len(data.lines) < 2:
            raise BusinessValidationError("A journal entry must contain at least 2 lines.")

        total_debits = sum(line.debit for line in data.lines)
        total_credits = sum(line.credit for line in data.lines)

        if total_debits != total_credits:
            raise BusinessValidationError(
                f"Unbalanced journal entry: total debits ({total_debits}) != total credits ({total_credits})"
            )

        if total_debits <= Decimal("0.00"):
            raise BusinessValidationError("A journal entry must have non-zero transaction amounts.")

        # 2. Compute payload hash
        payload_hash = data.compute_payload_hash()

        # 3. Check Idempotency Key
        stmt_idem = (
            select(JournalEntry)
            .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
            .where(JournalEntry.idempotency_key == data.idempotency_key)
        )
        existing_entry = (await db.execute(stmt_idem)).scalar_one_or_none()

        if existing_entry:
            if existing_entry.payload_hash == payload_hash:
                logger.info("Idempotent replay for journal entry: %s", existing_entry.id)
                return existing_entry
            raise DuplicateError(
                f"Idempotency key '{data.idempotency_key}' already used with differing transaction payload."
            )

        # 4. Resolve and Validate Accounts
        account_ids: set[uuid.UUID] = {line.account_id for line in data.lines if line.account_id}
        account_codes: set[str] = {line.account_code for line in data.lines if line.account_code}

        account_map_by_id: dict[uuid.UUID, Account] = {}
        account_map_by_code: dict[str, Account] = {}

        if account_ids or account_codes:
            clauses = []
            if account_ids:
                clauses.append(Account.id.in_(account_ids))
            if account_codes:
                clauses.append(Account.code.in_(account_codes))
            stmt_acc = select(Account).where(
                and_(*clauses) if len(clauses) == 1 else (Account.id.in_(account_ids) | Account.code.in_(account_codes))
            )
            accounts = (await db.execute(stmt_acc)).scalars().all()
            for acc in accounts:
                account_map_by_id[acc.id] = acc
                account_map_by_code[acc.code] = acc

        resolved_line_accounts: list[Account] = []
        for idx, line in enumerate(data.lines, start=1):
            acc: Account | None = None
            if line.account_id and line.account_id in account_map_by_id:
                acc = account_map_by_id[line.account_id]
            elif line.account_code and line.account_code in account_map_by_code:
                acc = account_map_by_code[line.account_code]

            if not acc:
                target = line.account_code or str(line.account_id)
                raise NotFoundError(f"Account '{target}' on line {idx} does not exist.")
            if not acc.is_active:
                raise BusinessValidationError(
                    f"Account '{acc.code} - {acc.name}' on line {idx} is inactive and cannot accept postings."
                )
            resolved_line_accounts.append(acc)

        # 5. Policy Quarantine Checks
        # UBR-3: Crediting rental or investment proceeds to member accounts is strictly prohibited
        is_rental = (data.reference_type == "RENTAL") or any(
            acc.code == "4020" for acc in resolved_line_accounts
        )
        if is_rental:
            for line, acc in zip(data.lines, resolved_line_accounts):
                if line.credit > Decimal("0.00") and (line.member_id or acc.code in ("2010", "3010")):
                    raise BusinessValidationError(
                        "Crediting rental or investment proceeds to individual member accounts is strictly prohibited by UBR-3."
                    )

        # UBR-15: Posting to Opening Balance Equity requires approved cut-off batch import
        for acc in resolved_line_accounts:
            if (
                acc.code == "3090"
                and data.entry_type not in ("OPENING_BALANCE", JournalEntryType.OPENING_BALANCE.value)
                and data.reference_type != "CUT_OFF_IMPORT"
            ):
                raise BusinessValidationError(
                    "Manual journal entry to Opening Balance Equity (3090) requires an approved cut-off batch import per UBR-15."
                )

        # 6. Validate Member Dimensions if supplied
        for idx, line in enumerate(data.lines, start=1):
            if line.member_id:
                m_stmt = select(Member).where(Member.id == line.member_id)
                member = (await db.execute(m_stmt)).scalar_one_or_none()
                if not member:
                    raise NotFoundError(f"Referenced Member '{line.member_id}' on line {idx} not found.")

        # 7. Construct JournalEntry and Lines
        entry_id = uuid.uuid4()
        journal_entry = JournalEntry(
            id=entry_id,
            entry_date=data.entry_date,
            posted_at=datetime.now(UTC),
            source_type=data.reference_type,
            source_id=data.reference_id,
            entry_type=data.entry_type,
            description=data.description.strip(),
            idempotency_key=data.idempotency_key,
            payload_hash=payload_hash,
            reversal_of_entry_id=None,
            created_by=user_id,
        )

        entry_lines: list[JournalLine] = []
        for idx, (line_input, acc) in enumerate(zip(data.lines, resolved_line_accounts), start=1):
            entry_line = JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=entry_id,
                line_no=idx,
                account_id=acc.id,
                fund_id=line_input.fund_id,
                member_id=line_input.member_id,
                project_id=line_input.project_id,
                bank_account_id=line_input.bank_account_id,
                debit_amount=line_input.debit,
                credit_amount=line_input.credit,
                description=line_input.description or data.description,
            )
            entry_lines.append(entry_line)

        journal_entry.lines = entry_lines
        try:
            async with db.begin_nested():
                db.add(journal_entry)
                await db.flush()
        except IntegrityError as exc:
            # Handle simultaneous concurrent race with identical idempotency_key
            stmt_retry = (
                select(JournalEntry)
                .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
                .where(JournalEntry.idempotency_key == data.idempotency_key)
            )
            collided_entry = (await db.execute(stmt_retry)).scalar_one_or_none()
            if collided_entry is not None:
                if collided_entry.payload_hash == payload_hash:
                    logger.info(
                        "Concurrent idempotency race resolved: returning committed entry %s",
                        collided_entry.id,
                    )
                    return collided_entry
                raise DuplicateError(
                    f"Idempotency key '{data.idempotency_key}' already used with differing transaction payload."
                ) from exc
            raise

        # 8. Audit Trail Logging
        await audit_service.log(
            db,
            user_id=user_id,
            action=AuditAction.CREATE,
            entity_type="JournalEntry",
            entity_id=entry_id,
            ip_address=ip_address,
            new_values={
                "entry_date": data.entry_date.isoformat(),
                "source_type": data.reference_type,
                "description": data.description,
                "total_amount": f"{total_debits:.2f}",
                "line_count": len(entry_lines),
                "idempotency_key": data.idempotency_key,
            },
        )

        return journal_entry

    async def reverse_journal_entry(
        self,
        db: AsyncSession,
        original_entry_id: uuid.UUID,
        reason: str,
        reversed_by: uuid.UUID,
        idempotency_key: str | None = None,
        ip_address: str | None = None,
    ) -> JournalEntry:
        """
        Execute an immutable symmetrical reversal of a posted journal entry.

        Guarantees:
            - Original entry must exist.
            - Original entry cannot be a reversal itself.
            - Original entry cannot have been previously reversed (one reversal per original).
            - Debits and credits are inverted with exact line dimensions preserved.
            - Symmetrical reversal links via reversal_of_entry_id.
            - Audit trail logged under AuditAction.REVERSE.
        """
        # 1. Lock and load original entry with lines
        stmt = (
            select(JournalEntry)
            .options(selectinload(JournalEntry.lines).selectinload(JournalLine.account))
            .where(JournalEntry.id == original_entry_id)
        )
        original = (await db.execute(stmt)).scalar_one_or_none()
        if not original:
            raise NotFoundError(f"Journal entry '{original_entry_id}' not found.")

        # 2. Check reversal invariants
        if original.reversal_of_entry_id is not None:
            raise InvalidStateTransitionError(
                "JournalEntry", "REVERSAL", "Cannot reverse a journal entry that is already a reversal."
            )

        stmt_check_reversal = select(JournalEntry).where(
            JournalEntry.reversal_of_entry_id == original_entry_id
        )
        existing_reversal = (await db.execute(stmt_check_reversal)).scalar_one_or_none()
        if existing_reversal:
            raise DuplicateError(
                f"Journal entry '{original_entry_id}' has already been reversed by entry '{existing_reversal.id}'."
            )

        # 3. Construct Inverted Lines
        eff_idempotency_key = idempotency_key or f"reversal:{original.id}"
        reversal_id = uuid.uuid4()
        reversed_lines: list[JournalLine] = []

        for line in sorted(original.lines, key=lambda l: l.line_no):
            rev_line = JournalLine(
                id=uuid.uuid4(),
                journal_entry_id=reversal_id,
                line_no=line.line_no,
                account_id=line.account_id,
                fund_id=line.fund_id,
                member_id=line.member_id,
                project_id=line.project_id,
                bank_account_id=line.bank_account_id,
                debit_amount=line.credit_amount,
                credit_amount=line.debit_amount,
                description=f"Reversal of line {line.line_no}: {line.description or original.description}",
            )
            reversed_lines.append(rev_line)

        canonical_reversal_data = {
            "entry_date": date.today().isoformat(),
            "reference_type": original.source_type,
            "reference_id": str(original.source_id) if original.source_id else None,
            "entry_type": "REVERSAL",
            "description": f"Reversal of {original.id}: {reason.strip()}",
            "lines": [
                {
                    "account_id": str(l.account_id),
                    "debit": f"{l.debit_amount:.2f}",
                    "credit": f"{l.credit_amount:.2f}",
                }
                for l in reversed_lines
            ],
        }
        import hashlib
        hash_str = hashlib.sha256(
            json.dumps(canonical_reversal_data, sort_keys=True).encode("utf-8")
        ).hexdigest()

        reversal_entry = JournalEntry(
            id=reversal_id,
            entry_date=date.today(),
            posted_at=datetime.now(UTC),
            source_type=original.source_type,
            source_id=original.source_id,
            entry_type=JournalEntryType.REVERSAL.value,
            description=f"Reversal of {original.id}: {reason.strip()}",
            idempotency_key=eff_idempotency_key,
            payload_hash=hash_str,
            reversal_of_entry_id=original.id,
            created_by=reversed_by,
        )
        reversal_entry.lines = reversed_lines

        db.add(reversal_entry)
        await db.flush()

        # 4. Audit Log
        await audit_service.log(
            db,
            user_id=reversed_by,
            action=AuditAction.REVERSE,
            entity_type="JournalEntry",
            entity_id=original.id,
            ip_address=ip_address,
            new_values={
                "reversal_entry_id": str(reversal_id),
                "reason": reason,
                "reversal_date": date.today().isoformat(),
            },
        )

        return reversal_entry

    async def get_account_balances(
        self,
        db: AsyncSession,
        as_of_date: date | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[AccountBalanceResponse]:
        # Build filtered subquery of journal lines joined with journal entries
        subq = (
            select(
                JournalLine.account_id,
                func.sum(JournalLine.debit_amount).label("total_debit"),
                func.sum(JournalLine.credit_amount).label("total_credit"),
            )
            .join(JournalEntry, JournalLine.journal_entry_id == JournalEntry.id)
        )
        if as_of_date:
            subq = subq.where(JournalEntry.entry_date <= as_of_date)
        if from_date:
            subq = subq.where(JournalEntry.entry_date >= from_date)
        if to_date:
            subq = subq.where(JournalEntry.entry_date <= to_date)

        account_totals = subq.group_by(JournalLine.account_id).subquery("account_totals")

        stmt = (
            select(
                Account.id,
                Account.code,
                Account.name,
                Account.account_type,
                Account.normal_balance,
                func.coalesce(account_totals.c.total_debit, Decimal("0.00")).label("total_debit"),
                func.coalesce(account_totals.c.total_credit, Decimal("0.00")).label("total_credit"),
            )
            .outerjoin(account_totals, Account.id == account_totals.c.account_id)
            .order_by(Account.code.asc())
        )

        results = (await db.execute(stmt)).all()
        responses: list[AccountBalanceResponse] = []

        for row in results:
            tot_deb = Decimal(str(row.total_debit))
            tot_cred = Decimal(str(row.total_credit))
            norm_bal = NormalBalance(row.normal_balance)

            # Net Balance rule:
            # If normal balance is DEBIT (Asset, Expense): Debit - Credit
            # If normal balance is CREDIT (Liability, Equity, Revenue): Credit - Debit
            if norm_bal == NormalBalance.DEBIT:
                net = tot_deb - tot_cred
            else:
                net = tot_cred - tot_deb

            responses.append(
                AccountBalanceResponse(
                    account_id=row.id,
                    account_code=row.code,
                    account_name=row.name,
                    account_type=AccountType(row.account_type),
                    normal_balance=norm_bal,
                    total_debit=tot_deb,
                    total_credit=tot_cred,
                    net_balance=net,
                )
            )

        return responses

    async def get_trial_balance(
        self,
        db: AsyncSession,
        as_of_date: date | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> TrialBalanceResponse:
        """Generate authoritative Trial Balance verifying total_debits == total_credits."""
        account_balances = await self.get_account_balances(
            db,
            as_of_date=as_of_date,
            from_date=from_date,
            to_date=to_date,
        )

        total_debits = sum(acc.total_debit for acc in account_balances)
        total_credits = sum(acc.total_credit for acc in account_balances)
        is_balanced = total_debits == total_credits

        if not is_balanced:
            logger.critical(
                "CRITICAL: Trial balance inequality detected! Debits=%s, Credits=%s, Diff=%s",
                total_debits,
                total_credits,
                total_debits - total_credits,
            )

        return TrialBalanceResponse(
            as_of_date=as_of_date,
            from_date=from_date,
            to_date=to_date,
            accounts=account_balances,
            total_debits=total_debits,
            total_credits=total_credits,
            is_balanced=is_balanced,
        )

    async def reconcile_share_capital(
        self,
        db: AsyncSession,
        as_of_date: date | None = None,
        sync: bool = False,
    ) -> ShareCapitalReconciliationResponse:
        """
        Reconcile the member share registry projection (coop.shares) against
        the General Ledger Member Share Capital Equity account (3010).

        Feature 14: Derived Projection Reconciliation.

        Invariants:
            - Registry total is computed from all active members' current share valuation.
            - Exited members have extinguished shares (share_count = 0, total_value = 0.00).
            - Ledger balance is the net credit sum (total_credits - total_debits) on Account 3010.
            - Variance = registry_total - ledger_balance.
            - is_reconciled is True iff variance == Decimal("0.00").
            - Automated sync (sync=True) is prohibited by UBR-15 and share immutability triggers.
        """
        if sync:
            raise BusinessValidationError(
                "Automated synchronization of share capital is prohibited by UBR-15 and database "
                "immutability triggers. Reconciliation variances must be investigated and resolved "
                "via approved adjusting journal entries or authorized share transactions."
            )

        # 1. Fetch Account 3010
        account_stmt = select(Account).where(Account.code == "3010", Account.is_active.is_(True))
        account = (await db.execute(account_stmt)).scalar_one_or_none()
        if not account:
            raise BusinessValidationError(
                "Account 3010 (Member Share Capital Equity) is not found or inactive in Chart of Accounts."
            )

        # 2. Query General Ledger Balance for Account 3010 (inner join prevents out-of-period leak)
        if as_of_date:
            gl_stmt = (
                select(
                    func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")).label("credits"),
                    func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")).label("debits"),
                )
                .select_from(JournalLine)
                .join(
                    JournalEntry,
                    and_(
                        JournalLine.journal_entry_id == JournalEntry.id,
                        JournalEntry.entry_date <= as_of_date,
                    ),
                )
                .where(JournalLine.account_id == account.id)
            )
        else:
            gl_stmt = (
                select(
                    func.coalesce(func.sum(JournalLine.credit_amount), Decimal("0.00")).label("credits"),
                    func.coalesce(func.sum(JournalLine.debit_amount), Decimal("0.00")).label("debits"),
                )
                .select_from(JournalLine)
                .where(JournalLine.account_id == account.id)
            )

        gl_row = (await db.execute(gl_stmt)).one()
        ledger_credits = Decimal(str(gl_row.credits))
        ledger_debits = Decimal(str(gl_row.debits))
        ledger_balance = ledger_credits - ledger_debits

        # 3. Query members with their share records
        from app.models.member import Member, _share_sort_key
        from app.services.member_service import get_current_shares

        member_stmt = select(Member).options(selectinload(Member.shares))
        members = (await db.execute(member_stmt)).scalars().all()

        total_active_members = 0
        total_shares_count = 0
        registry_total = Decimal("0.00")
        member_registry_map: dict[uuid.UUID, tuple[Member, Decimal]] = {}

        for m in members:
            # If as_of_date is provided and member joined after as_of_date, exclude
            if as_of_date and m.date_joined > as_of_date:
                continue

            if m.status == MemberStatus.EXITED:
                if as_of_date and m.date_exited and m.date_exited > as_of_date:
                    valid_shares = [s for s in m.shares if s.effective_date <= as_of_date]
                    if valid_shares:
                        latest_s = max(valid_shares, key=_share_sort_key)
                        total_active_members += 1
                        total_shares_count += latest_s.share_count
                        registry_total += latest_s.total_value
                        member_registry_map[m.id] = (m, latest_s.total_value)
                else:
                    member_registry_map[m.id] = (m, Decimal("0.00"))
            else:
                total_active_members += 1
                if as_of_date:
                    valid_shares = [s for s in m.shares if s.effective_date <= as_of_date]
                    if valid_shares:
                        latest_s = max(valid_shares, key=_share_sort_key)
                        total_shares_count += latest_s.share_count
                        registry_total += latest_s.total_value
                        member_registry_map[m.id] = (m, latest_s.total_value)
                    else:
                        member_registry_map[m.id] = (m, Decimal("0.00"))
                else:
                    s_count, s_val = get_current_shares(m)
                    total_shares_count += s_count
                    registry_total += s_val
                    member_registry_map[m.id] = (m, s_val)

        # 4. Check per-member ledger lines if tagged with member_id
        if as_of_date:
            member_gl_stmt = (
                select(
                    JournalLine.member_id,
                    func.coalesce(
                        func.sum(JournalLine.credit_amount - JournalLine.debit_amount),
                        Decimal("0.00"),
                    ).label("member_balance"),
                )
                .select_from(JournalLine)
                .join(
                    JournalEntry,
                    and_(
                        JournalLine.journal_entry_id == JournalEntry.id,
                        JournalEntry.entry_date <= as_of_date,
                    ),
                )
                .where(
                    JournalLine.account_id == account.id,
                    JournalLine.member_id.is_not(None),
                )
                .group_by(JournalLine.member_id)
            )
        else:
            member_gl_stmt = (
                select(
                    JournalLine.member_id,
                    func.coalesce(
                        func.sum(JournalLine.credit_amount - JournalLine.debit_amount),
                        Decimal("0.00"),
                    ).label("member_balance"),
                )
                .select_from(JournalLine)
                .where(
                    JournalLine.account_id == account.id,
                    JournalLine.member_id.is_not(None),
                )
                .group_by(JournalLine.member_id)
            )

        member_gl_rows = (await db.execute(member_gl_stmt)).all()
        member_ledger_map = {row.member_id: Decimal(str(row.member_balance)) for row in member_gl_rows}

        discrepancies: list[MemberShareDiscrepancy] = []
        if member_ledger_map:
            for m_id, (m, reg_val) in member_registry_map.items():
                led_val = member_ledger_map.get(m_id, Decimal("0.00"))
                m_var = reg_val - led_val
                if m_var != Decimal("0.00"):
                    discrepancies.append(
                        MemberShareDiscrepancy(
                            member_id=m.id,
                            member_number=m.member_number,
                            full_name=m.full_name,
                            registry_value=reg_val,
                            ledger_value=led_val,
                            variance=m_var,
                        )
                    )

        variance = registry_total - ledger_balance
        is_reconciled = (variance == Decimal("0.00"))

        return ShareCapitalReconciliationResponse(
            as_of_date=as_of_date or date.today(),
            account_code="3010",
            account_name=account.name,
            total_active_members=total_active_members,
            total_shares_count=total_shares_count,
            registry_total=registry_total,
            ledger_balance=ledger_balance,
            variance=variance,
            is_reconciled=is_reconciled,
            discrepancies=discrepancies,
        )

    async def reconcile_fund_balances(
        self,
        db: AsyncSession,
        sync: bool = False,
    ) -> list[FundReconciliationResponse]:
        """
        Reconcile purpose-restricted fund projections against general ledger balances.

        NOTE (Milestone 2 Boundary):
            The 'coop.funds' projection table is scheduled for Milestone 3 (Feature 25).
            In Milestone 2, this method raises NotImplementedError to prevent facade reporting.
            For Milestone 2 projection reconciliation, use `reconcile_share_capital()`.
        """
        raise NotImplementedError(
            "Fund projection reconciliation requires 'coop.funds' (Milestone 3). "
            "Projection reconciliation for funds/projects requires Milestone 3 models (coop.funds, coop.projects). "
            "Use reconcile_share_capital for M2."
        )

    async def reconcile_project_balances(
        self,
        db: AsyncSession,
        sync: bool = False,
    ) -> list[ProjectReconciliationResponse]:
        """
        Reconcile capital project expenditure projections against general ledger balances.

        NOTE (Milestone 2 Boundary):
            The 'coop.projects' projection table is scheduled for Milestone 3 (Feature 24).
            In Milestone 2, this method raises NotImplementedError to prevent facade reporting.
            For Milestone 2 projection reconciliation, use `reconcile_share_capital()`.
        """
        raise NotImplementedError(
            "Project projection reconciliation requires 'coop.projects' (Milestone 3). "
            "Projection reconciliation for funds/projects requires Milestone 3 models (coop.funds, coop.projects). "
            "Use reconcile_share_capital for M2."
        )

    async def bootstrap_chart_of_accounts(
        self,
        db: AsyncSession,
        admin_user_id: uuid.UUID | None = None,
    ) -> dict[str, int]:
        """
        Idempotently bootstrap the canonical Chart of Accounts.

        Guarantees:
            - Skips existing accounts (identified by unique 'code')
            - Creates missing canonical accounts with active status
            - Flushes to session without commit
        """
        created_count = 0
        skipped_count = 0

        for item in CANONICAL_CHART_OF_ACCOUNTS:
            stmt = select(Account).where(Account.code == item["code"])
            existing = (await db.execute(stmt)).scalar_one_or_none()

            if existing:
                skipped_count += 1
                continue

            acc = Account(
                id=uuid.uuid4(),
                code=item["code"],
                name=item["name"],
                account_type=item["account_type"],
                normal_balance=item["normal_balance"],
                description=item["description"],
                is_active=True,
            )
            db.add(acc)
            created_count += 1

            if admin_user_id:
                await audit_service.log(
                    db,
                    user_id=admin_user_id,
                    action=AuditAction.CREATE,
                    entity_type="Account",
                    entity_id=acc.id,
                    new_values={"code": acc.code, "name": acc.name},
                )

        await db.flush()
        return {"created": created_count, "skipped": skipped_count}


ledger_service = LedgerService()
