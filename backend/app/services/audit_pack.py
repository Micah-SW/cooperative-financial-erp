"""Period export. Keep transaction and evidence links explicit and scope vault access to the caller."""

import csv
import io
import json
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy import select, or_

from app.core.exceptions import BusinessValidationError
from app.models import (
    Account,
    ApprovalRequest,
    AuditLog,
    BankStatementLine,
    Control,
    Contribution,
    DocumentVault,
    Expense,
    FundTransfer,
    JournalEntry,
    JournalLine,
    MemberSettlement,
    ProjectMilestone,
    ContractorRetention,
    Lease,
    RentInvoice,
)
from app.services.document_vault_service import document_vault_service
from app.services.board import report
from app.services.controls import record


def sheet(rows):
    def cell(value):
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    out = io.StringIO(newline="")
    csv.writer(out).writerows([cell(v) for v in row] for row in rows)
    return out.getvalue().encode("utf-8-sig")


async def export_period(db, start, end, user):
    journals = list(
        await db.scalars(
            select(JournalEntry)
            .where(JournalEntry.entry_date.between(start, end))
            .order_by(JournalEntry.entry_date, JournalEntry.id)
            .limit(5001)
        )
    )
    transfers = list(
        await db.scalars(
            select(FundTransfer)
            .where(FundTransfer.transfer_date.between(start, end))
            .order_by(FundTransfer.transfer_date, FundTransfer.id)
            .limit(5001)
        )
    )
    if len(journals) + len(transfers) > 5000:
        raise BusinessValidationError("Choose a shorter range for up to 5,000 transactions.")
    ids = {r.id for r in journals + transfers}
    sources = {r.source_id for r in journals if r.source_id}
    related = ids | sources
    records = [["journal", "date", "source", "source_id", "reversal_of", "actor", "description"]]
    records.extend(
        [
            r.id,
            r.entry_date,
            r.source_type,
            r.source_id,
            r.reversal_of_entry_id,
            r.created_by,
            r.description,
        ]
        for r in journals
    )
    allocations = [["transfer", "date", "from", "to", "amount", "actor", "reason"]]
    allocations.extend(
        [
            r.id,
            r.transfer_date,
            r.source_fund_id,
            r.destination_fund_id,
            r.amount,
            r.created_by,
            r.description,
        ]
        for r in transfers
    )
    lines = [
        [
            "journal",
            "line",
            "code",
            "account",
            "debit",
            "credit",
            "fund",
            "project",
            "bank",
            "member",
        ]
    ]
    for l, a in await db.execute(
        select(JournalLine, Account)
        .join(Account, Account.id == JournalLine.account_id)
        .where(JournalLine.journal_entry_id.in_(ids))
        .order_by(JournalLine.journal_entry_id, JournalLine.line_no)
    ):
        lines.append(
            [
                l.journal_entry_id,
                l.line_no,
                a.code,
                a.name,
                l.debit_amount,
                l.credit_amount,
                l.fund_id,
                l.project_id,
                l.bank_account_id,
                l.member_id,
            ]
        )
    evidence = [["type", "id", "journal", "reference", "status", "approver_or_verifier"]]
    trade_ids = {j.source_id: j.id for j in journals if j.source_type == "TRADE"}
    trade_reviews = {
        x.payload["id"]: x
        for x in await db.scalars(
            select(Control).where(Control.key.in_([f"trade-review:{i}" for i in trade_ids]))
        )
    }
    for src in await db.scalars(
        select(Control).where(Control.id.in_(trade_ids.keys()), Control.kind == "trade")
    ):
        review = trade_reviews.get(str(src.id))
        if review:
            related.add(review.id)
            evidence.append(
                [
                    src.payload["kind"],
                    src.id,
                    trade_ids[src.id],
                    src.payload["reference"],
                    review.payload["reason"],
                    review.author,
                ]
            )

    for table, field in [
        (Contribution, "receipt_number"),
        (Expense, "voucher_number"),
        (MemberSettlement, "settlement_type"),
    ]:
        for item in await db.scalars(
            select(table).where(or_(table.id.in_(sources), table.journal_entry_id.in_(ids)))
        ):
            related.add(item.id)
            evidence.append(
                [
                    table.__name__,
                    item.id,
                    item.journal_entry_id,
                    getattr(item, field),
                    item.status,
                    getattr(item, "approved_by", None) or getattr(item, "verified_by", None),
                ]
            )
    for b in await db.scalars(
        select(BankStatementLine).where(
            or_(
                BankStatementLine.journal_entry_id.in_(ids),
                BankStatementLine.reconciled_journal_entry_id.in_(ids),
            )
        )
    ):
        related.add(b.id)
        for j in (b.journal_entry_id, b.reconciled_journal_entry_id):
            if j in ids:
                evidence.append(["Bank", b.id, j, b.bank_reference, b.status, b.reconciled_by])
    leases = set(
        await db.scalars(select(Lease.id).where(Lease.security_deposit_journal_id.in_(ids)))
    )
    for inv in await db.scalars(select(RentInvoice).where(RentInvoice.id.in_(sources))):
        evidence.append(["Invoice", inv.id, None, inv.invoice_number, inv.status, None])
        leases.add(inv.lease_id)
    contracts = set()
    for model in [ProjectMilestone, ContractorRetention]:
        for item in await db.scalars(select(model).where(model.id.in_(sources))):
            contracts.add(item.contract_id)
            evidence.append(
                [
                    model.__name__,
                    item.id,
                    None,
                    getattr(item, "engineer_certificate_ref", None) or item.contract_id,
                    item.status,
                    getattr(item, "approved_by", None),
                ]
            )
    related.update(leases | contracts)
    approvals = [["target", "approval", "amount", "state", "requester", "first", "second"]]
    for a in await db.scalars(
        select(ApprovalRequest).where(ApprovalRequest.entity_id.in_(related))
    ):
        related.add(a.id)
        approvals.append(
            [
                a.entity_id,
                a.id,
                a.amount,
                a.current_status,
                a.created_by,
                a.l1_approver_id,
                a.l2_approver_id,
            ]
        )
    bindings = {
        UUID(r.payload["request"]): r
        for r in await db.scalars(
            select(Control).where(Control.key.in_([f"authorized/{i}" for i in ids]))
        )
    }
    decisions = {
        r.key: r
        for r in await db.scalars(
            select(Control).where(Control.key.in_([f"decision/{i}" for i in bindings]))
        )
    }
    for req in await db.scalars(select(Control).where(Control.id.in_(bindings))):
        binding = bindings[req.id]
        decision = decisions[f"decision/{req.id}"]
        related.update((binding.id, decision.id, req.id))
        approvals.append(
            [
                binding.key.split("/")[1],
                req.id,
                req.payload["amount"],
                "Used",
                req.author,
                decision.author,
                None,
            ]
        )
    history = [["sequence", "timestamp", "entity", "id", "action", "actor"]]
    for event in await db.scalars(
        select(AuditLog).where(AuditLog.entity_id.in_(related)).order_by(AuditLog.sequence_number)
    ):
        history.append(
            [
                event.sequence_number,
                event.created_at,
                event.entity_type,
                event.entity_id,
                event.action,
                event.user_id,
            ]
        )
    # Only agreements directly linked to the selected financial records are eligible.
    docs = list(
        await db.scalars(
            select(DocumentVault).where(
                or_(
                    (DocumentVault.entity_type == "LEASE_AGREEMENT")
                    & DocumentVault.entity_id.in_(leases),
                    (DocumentVault.entity_type == "CONTRACTOR_CONTRACT")
                    & DocumentVault.entity_id.in_(contracts),
                )
            )
        )
    )
    if sum(d.file_size_bytes for d in docs) > 32 * 1024 * 1024:
        raise BusinessValidationError("More than 32 MiB of evidence. Export a shorter range.")
    data = io.BytesIO()
    manifest = []
    with ZipFile(data, "w", compression=ZIP_DEFLATED) as package:
        for name, rows in [
            ("journals", records),
            ("lines", lines),
            ("transfers", allocations),
            ("evidence", evidence),
            ("approvals", approvals),
            ("history", history),
        ]:
            package.writestr(name + ".csv", sheet(rows))
        for doc in docs:
            _, payload = await document_vault_service.retrieve_document(db, doc.id, user)
            path = f"agreements/{doc.id}.bin"
            package.writestr(path, payload)
            manifest.append(
                dict(
                    path=path,
                    original=doc.filename,
                    source=str(doc.entity_id),
                    type=doc.content_type,
                )
            )
        package.writestr(
            "manifest.json",
            json.dumps(
                dict(
                    generated=datetime.now(UTC).isoformat(),
                    agreements=manifest,
                    note="Period postings with current evidence and source history. Only linked lease and contractor agreements are included.",
                    board=await report(db, start, end),
                ),
                ensure_ascii=False,
                indent=2,
            ),
        )
    await record(
        db,
        "export",
        user.id,
        dict(start=str(start), end=str(end), journals=len(journals), agreements=len(docs)),
    )
    await db.commit()
    return data.getvalue()
