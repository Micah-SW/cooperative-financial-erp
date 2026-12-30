"""
Bank Statement Ingestion, Heuristic Matching & Split Reconciliation Engine.

Implements statement batch parsing, multi-factor 5-rule heuristic matching,
and split reconciliation workflows.
Strictly quarantines UBR-9 and UBR-16: match suggestions are non-binding
until confirmed by an authorized human operator.
"""

import csv
import hashlib
import io
import re
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import log_audit_event
from app.core.exceptions import NotFoundException, ValidationError
from app.models.bank_account import BankAccount
from app.models.bank_statement_batch import BankStatementBatch, BankStatementSplit
from app.models.bank_statement_line import BankStatementLine
from app.models.contribution import Contribution
from app.models.member import Member
from app.models.rental import RentalIncome
from app.schemas.capability_expansion import (
    BankStatementSplitCreate,
    StatementMatchSuggestionResponse,
)


class BankMatchingService:
    """Service for bank statement ingestion and heuristic candidate reconciliation."""

    async def preview(self, db: AsyncSession, content: bytes) -> list[dict]:
        """Validate all rows with the same rules used at commit. No writes."""
        if len(content) > 2_000_000:
            raise ValidationError("Upload a UTF-8 CSV smaller than 2 MB.")
        try:
            reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")), strict=True)
            headers = [key.strip().lower() for key in reader.fieldnames or []]
            if not headers or len(headers) != len(set(headers)):
                raise ValidationError("A unique CSV header row is required.")
            aliases = {
                "date": ("date", "transaction_date", "statement_date"),
                "reference": ("reference", "ref", "bank_reference"),
                "amount": ("amount", "credit", "deposit"),
                "narrative": ("narrative", "description"), "balance": ("balance",),
            }
            columns = {}
            for field, names in aliases.items():
                matches = [key for key in headers if key in names]
                if len(matches) > 1 or (not matches and field in ("date", "reference", "amount")):
                    raise ValidationError(f"Expected one {field} column.")
                columns[field] = matches[0] if matches else None
            rows = []
            seen = set()
            for raw in reader:
                if len(rows) >= 2000 or None in raw or None in raw.values():
                    raise ValidationError("Use at most 2,000 rows with consistent column counts.")
                values = {key.strip().lower(): value.strip() for key, value in raw.items()}
                row = {key: values.get(column, "") for key, column in columns.items()}
                errors = []
                try:
                    if date.fromisoformat(row["date"]).isoformat() != row["date"]:
                        raise ValueError
                except ValueError:
                    errors.append("Use YYYY-MM-DD")
                ref = row["reference"]
                if not ref or len(ref) > 100:
                    errors.append("Reference required (max 100)")
                elif ref in seen:
                    errors.append("Duplicate reference")
                seen.add(ref)
                for key in ("amount", "balance"):
                    value = row[key]
                    if key == "balance" and not value:
                        continue
                    number = value.replace(",", "")
                    if (not re.fullmatch(r"-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:[.][0-9]{1,2})?", value)
                            or len(number.split(".")[0].lstrip("-")) > 13):
                        errors.append(f"Invalid {key}")
                    elif key == "amount" and Decimal(number) <= 0:
                        errors.append("Only positive credits are accepted")
                    else:
                        row[key] = number
                rows.append({**row, "errors": errors})
        except (UnicodeError, csv.Error) as exc:
            raise ValidationError("Check UTF-8 encoding, delimiters and quotes.") from exc
        if not rows:
            raise ValidationError("The CSV has no transaction rows.")
        existing = set((await db.scalars(select(BankStatementLine.bank_reference).where(
            BankStatementLine.bank_reference.in_(seen)
        ))).all())
        for row in rows:
            if row["reference"] in existing:
                row["errors"].append("Reference already imported")
        return rows

    async def create_statement_batch(
        self,
        db: AsyncSession,
        bank_account_id: uuid.UUID,
        filename: str,
        content: bytes,
        file_format: str,
        uploaded_by: uuid.UUID,
    ) -> BankStatementBatch:
        """Parse and ingest a commercial bank statement file."""
        # Validate bank account
        acc_stmt = select(BankAccount).where(BankAccount.id == bank_account_id)
        bank_acc = (await db.execute(acc_stmt)).scalar_one_or_none()
        if not bank_acc or not bank_acc.is_active:
            raise NotFoundException("Bank account not found.")

        # Compute SHA-256 hash to prevent duplicate uploads
        file_hash = hashlib.sha256(content).hexdigest()
        dup_stmt = select(BankStatementBatch).where(
            BankStatementBatch.bank_account_id == bank_account_id,
            BankStatementBatch.file_hash == file_hash,
        )
        if (await db.execute(dup_stmt)).scalar_one_or_none():
            raise ValidationError("This bank statement file has already been uploaded.")

        rows = await self.preview(db, content)
        lines_data = []
        for index, row in enumerate(rows, start=2):
            if row["errors"]:
                raise ValidationError(f"Row {index}: " + ", ".join(row["errors"]))
            lines_data.append({
                "date": date.fromisoformat(row["date"]), "amount": Decimal(row["amount"]),
                "ref": row["reference"], "narrative": row["narrative"],
            })
        min_date = min(item["date"] for item in lines_data)
        max_date = max(item["date"] for item in lines_data)
        opening_bal = Decimal(rows[0]["balance"]) - lines_data[0]["amount"] if rows[0]["balance"] else Decimal("0")
        closing_bal = Decimal(rows[-1]["balance"] or "0")

        batch_id = uuid.uuid4()
        now = datetime.now(UTC)
        if min_date:
            from app.services.controls import check_open
            await check_open(db,min_date)
        batch = BankStatementBatch(
            id=batch_id,
            bank_account_id=bank_account_id,
            filename=filename,
            file_hash=file_hash,
            file_format=file_format.upper(),
            statement_start_date=min_date or date.today(),
            statement_end_date=max_date or date.today(),
            opening_balance=opening_bal,
            closing_balance=closing_bal,
            total_lines=len(lines_data),
            matched_lines=0,
            suspense_lines=0,
            status="PARSED",
            uploaded_by=uploaded_by,
            created_at=now,
        )
        db.add(batch)
        await db.flush()

        for ld in lines_data:
            line = BankStatementLine(
                id=uuid.uuid4(),
                bank_account_id=bank_account_id,
                batch_id=batch_id,
                statement_date=ld["date"],
                amount=ld["amount"],
                bank_reference=ld["ref"],
                narrative=ld["narrative"],
                status="UNRECONCILED",
                created_by=uploaded_by,
                created_at=now,
            )
            db.add(line)

        await db.flush()
        await log_audit_event(
            db,
            user_id=uploaded_by,
            action="CREATE",
            entity_type="BankStatementBatch",
            entity_id=batch.id,
            new_values={"filename": filename, "total_lines": len(lines_data)},
        )
        return batch

    async def run_matching_engine(
        self, db: AsyncSession, batch_id: uuid.UUID
    ) -> list[StatementMatchSuggestionResponse]:
        """
        Execute 5-tier heuristic candidate matching for statement lines in a batch.
        UBR-9 & UBR-16 Quarantine: Generates non-binding candidate suggestions.
        """
        lines_stmt = select(BankStatementLine).where(
            BankStatementLine.batch_id == batch_id,
            BankStatementLine.status == "UNRECONCILED",
        )
        lines = (await db.execute(lines_stmt)).scalars().all()

        # Cache active members and recent unlinked contributions/rent
        from app.services.controls import rules
        policy = await rules(db)
        dues = policy.refundable + policy.operating
        members_stmt = select(Member).where(Member.status == "ACTIVE")
        active_members = (await db.execute(members_stmt)).scalars().all()

        references = {line.bank_reference.strip().upper() for line in lines}
        candidates = {}
        for query in (
            select(Contribution).options(selectinload(Contribution.member)).where(
                func.upper(Contribution.bank_reference).in_(references), Contribution.status != "DISPUTED"),
            select(RentalIncome).where(func.upper(RentalIncome.bank_reference).in_(references)),
        ):
            for record in await db.scalars(query):
                key = record.bank_reference.strip().upper()
                candidates[key] = record if key not in candidates else None

        suggestions: list[StatementMatchSuggestionResponse] = []
        for line in lines:
            confidence = Decimal("0.00")
            rule = suggested_type = suggested_id = suggested_label = None
            narr_norm = (line.narrative or "").strip().upper()
            record = candidates.get(line.bank_reference.strip().upper())
            contrib_match = record if isinstance(record, Contribution) and record.total_amount == line.amount else None
            if contrib_match:
                confidence = Decimal("100.00")
                rule = "TIER_1_EXACT_REFERENCE"
                suggested_type = "CONTRIBUTION"
                suggested_id = contrib_match.id
                suggested_label = f"Contribution by {contrib_match.member.full_name} ({contrib_match.member.member_number})"
            else:
                rent_match = record if isinstance(record, RentalIncome) and record.amount == line.amount else None
                if rent_match:
                    confidence = Decimal("100.00")
                    rule = "TIER_1_EXACT_REFERENCE"
                    suggested_type = "COMMERCIAL_RENT"
                    suggested_id = rent_match.id
                    suggested_label = f"Commercial Rent: {rent_match.tenant_name}"

            # --- Tier 2: Member Number in Narrative ---
            if confidence == Decimal("0.00"):
                mem_match = re.search(r"MEM-(\d{4})", narr_norm)
                if mem_match:
                    mem_num = f"MEM-{mem_match.group(1)}"
                    found_member = next((m for m in active_members if m.member_number == mem_num), None)
                    if found_member:
                        confidence = Decimal("95.00")
                        rule = "TIER_2_MEMBER_NUMBER"
                        suggested_type = "MEMBER"
                        suggested_id = found_member.id
                        suggested_label = f"Member: {found_member.full_name} ({found_member.member_number})"

            # --- Tier 3: Phone Number in Narrative ---
            if confidence == Decimal("0.00"):
                for m in active_members:
                    if m.phone and len(m.phone) >= 9 and m.phone in narr_norm:
                        confidence = Decimal("90.00")
                        rule = "TIER_3_PHONE_NUMBER_IN_NARRATIVE"
                        suggested_type = "MEMBER"
                        suggested_id = m.id
                        suggested_label = f"Member: {m.full_name} ({m.member_number})"
                        break

            # --- Tier 4: Member Name Token Match in Narrative ---
            if confidence == Decimal("0.00"):
                for m in active_members:
                    name_tokens = [tok for tok in m.full_name.upper().split() if len(tok) > 2]
                    matches = sum(1 for tok in name_tokens if tok in narr_norm)
                    if matches >= 2:
                        confidence = Decimal("75.00")
                        rule = "TIER_4_MEMBER_NAME_TOKEN_MATCH"
                        suggested_type = "MEMBER"
                        suggested_id = m.id
                        suggested_label = f"Member: {m.full_name} ({m.member_number})"
                        break

            # --- Tier 5: Configured Contribution Multiple ---
            if confidence == Decimal("0.00") and line.amount > 0 and (line.amount % dues == Decimal("0.00")):
                confidence = Decimal("60.00")
                rule = "TIER_5_STANDARD_CONTRIBUTION_MULTIPLE"
                suggested_type = "CONTRIBUTION"
                suggested_label = (
                    f"Standard Contribution Multiple ({int(line.amount // dues)} cycles)"
                )

            # Save suggestion to DB line
            line.match_confidence = confidence if confidence > 0 else None
            line.match_rule_applied = rule
            line.suggested_entity_type = suggested_type
            line.suggested_entity_id = suggested_id

            suggestions.append(
                StatementMatchSuggestionResponse(
                    line_id=line.id,
                    bank_reference=line.bank_reference,
                    amount=line.amount,
                    statement_date=line.statement_date,
                    narrative=line.narrative,
                    match_confidence=line.match_confidence,
                    match_rule_applied=line.match_rule_applied,
                    suggested_entity_type=line.suggested_entity_type,
                    suggested_entity_id=line.suggested_entity_id,
                    suggested_entity_label=suggested_label,
                )
            )

        # Update batch status
        batch_stmt = select(BankStatementBatch).where(BankStatementBatch.id == batch_id)
        batch = (await db.execute(batch_stmt)).scalar_one_or_none()
        if batch:
            batch.status = "MATCHING"
            batch.matched_lines = sum(1 for s in suggestions if (s.match_confidence or 0) >= Decimal("90.00"))
            batch.suspense_lines = sum(1 for s in suggestions if (s.match_confidence or 0) < Decimal("90.00"))

        await db.flush()
        return suggestions

    async def create_split_reconciliation(
        self,
        db: AsyncSession,
        statement_line_id: uuid.UUID | None = None,
        splits: list[BankStatementSplitCreate] | None = None,
        user_id: uuid.UUID | None = None,
        line_id: uuid.UUID | None = None,
        splits_in: list[BankStatementSplitCreate] | None = None,
    ) -> list[BankStatementSplit]:
        """
        Record a multi-split reconciliation allocation for a statement line.
        Enforces sum(split.amount) == statement_line.amount.
        """
        actual_line_id = line_id or statement_line_id
        actual_splits = splits or splits_in
        if actual_line_id is None:
            raise ValidationError("statement_line_id or line_id is required.")
        if not actual_splits:
            raise ValidationError("At least one split allocation is required.")
        line_stmt = select(BankStatementLine).where(BankStatementLine.id == actual_line_id).with_for_update()
        line = (await db.execute(line_stmt)).scalar_one_or_none()
        if not line:
            raise NotFoundException("Statement line not found.")

        if line.status != "UNRECONCILED":
            raise ValidationError("Only an unreconciled line can be allocated.")
        if len({item.split_index for item in actual_splits}) != len(actual_splits):
            raise ValidationError("Split indices must be unique.")
        if any(item.amount != item.amount.quantize(Decimal("0.01")) for item in actual_splits):
            raise ValidationError("Each split must use at most two decimal places.")
        splits = actual_splits
        total_split = sum((s.amount for s in splits), Decimal("0.00"))
        if total_split != line.amount:
            raise ValidationError(
                f"Sum of split allocations ({total_split}) does not equal line amount ({line.amount})."
            )

        # Remove existing splits if re-allocating
        del_stmt = select(BankStatementSplit).where(BankStatementSplit.statement_line_id == line.id)
        existing_splits = (await db.execute(del_stmt)).scalars().all()
        for es in existing_splits:
            await db.delete(es)

        created: list[BankStatementSplit] = []
        now = datetime.now(UTC)
        for s in splits:
            split_obj = BankStatementSplit(
                id=uuid.uuid4(),
                statement_line_id=line.id,
                split_index=s.split_index,
                amount=s.amount,
                target_type=s.target_type,
                target_entity_id=s.target_entity_id,
                period_label=s.period_label,
                notes=s.notes,
                created_by=user_id,
                created_at=now,
            )
            db.add(split_obj)
            created.append(split_obj)

        line.status = "MATCHED"
        await db.flush()

        await log_audit_event(
            db,
            user_id=user_id,
            action="UPDATE",
            entity_type="BankStatementSplit",
            entity_id=actual_line_id,
            new_values={"splits_count": len(created), "total_amount": f"{total_split:.2f}"},
        )
        return created


bank_matching_service = BankMatchingService()
