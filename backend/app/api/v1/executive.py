"""Board snapshots, independent decisions, trace and planning."""

from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.reviews import READ, CHECKS
from app.services.permissions import enforce
from app.core.dependencies import get_db, require_role
from app.core.enums import UserRole
from app.models import (
    Account,
    ApprovalRequest,
    AuditLog,
    BankStatementLine,
    Control,
    Contribution,
    Expense,
    JournalEntry,
    JournalLine,
    Review,
    User,
    MemberSettlement,
    RentInvoice,
    Lease,
    ProjectMilestone,
    ContractorRetention,
    ContractorContract,
)
from app.services.board import report, money
from app.services.controls import Rules, today, lock, closed_through, record, rules, latest
from app.services.rehearsal import simulate, Scenario

reader = Depends(require_role(*READ))
signer = Depends(require_role(UserRole.ADMIN, UserRole.TREASURER))
session = Depends(get_db)
router = APIRouter()


def check(condition, message):
    if not condition:
        raise HTTPException(409, message)


@router.get("/state")
async def state(user: User = reader, db: AsyncSession = session):
    version = await latest(db, "policy")
    base = str(version.id) if version else "default"
    pending = []
    decided = set(await db.scalars(select(Control.key).where(Control.kind == "decision")))
    for r, name in await db.execute(
        select(Control, User.full_name)
        .join(User, User.id == Control.author)
        .where(Control.kind.in_(["proposal", "payment"]))
        .order_by(Control.created_at.desc())
    ):
        if f"decision/{r.id}" in decided or r.payload.get("base", r.payload.get("policy")) != base:
            continue
        if r.kind == "payment" and (
            r.through != today()
            or (user.id != r.author and user.role not in ("AUDITOR", "TREASURER"))
        ):
            continue
        pending.append(
            dict(id=r.id, kind=r.kind, author=name, mine=r.author == user.id, detail=r.payload)
        )
    archive = await db.execute(
        select(Control.id, Control.key, Control.created_at)
        .where(Control.kind.in_(["board", "close"]))
        .order_by(Control.created_at.desc())
    )
    return dict(
        version=base,
        rules=await rules(db),
        closed=await closed_through(db),
        today=today(),
        pending=pending,
        archive=[dict(id=i, key=k, at=t) for i, k, t in archive],
    )


@router.post("/propose/{base}")
async def propose(base: str, policy: Rules, user: User = signer, db: AsyncSession = session):
    check(policy.quorum_numerator <= policy.quorum_denominator, "Quorum cannot exceed 100%.")
    await lock(db, exclusive=True)
    current = await latest(db, "policy")
    check(
        base == (str(current.id) if current else "default"),
        "Rules changed. Reload before submitting.",
    )
    await record(db, "proposal", user.id, dict(base=base, rules=policy.model_dump(mode="json")))
    await db.commit()
    return {"saved": True}


@router.post("/decide/{item}")
async def decide(item: UUID, accept: bool, user: User = signer, db: AsyncSession = session):
    await lock(db, exclusive=True)
    r = await db.get(Control, item)
    check(r and r.kind in ("proposal", "payment"), "Unknown request.")
    check(user.id != r.author, "A different signer is required.")
    current = await latest(db, "policy")
    check(
        r.payload.get("base", r.payload.get("policy"))
        == (str(current.id) if current else "default"),
        "Rules changed.",
    )
    check(
        not await db.scalar(select(Control.id).where(Control.key == f"decision/{item}")),
        "Already decided.",
    )
    if r.kind == "payment":
        check(user.role == "TREASURER" and r.through == today(), "A treasurer must decide today.")
    await record(db, "decision", user.id, dict(accepted=accept), f"decision/{item}")
    if accept and r.kind == "proposal":
        await record(db, "policy", user.id, dict(proposal=str(item), rules=r.payload["rules"]))
    await db.commit()
    return {"saved": True}


@router.get("/report")
async def live(start: date, end: date, user: User = reader, db: AsyncSession = session):
    check(start <= end <= today(), "Choose a completed date range through today.")
    return await report(db, start, end)


@router.get("/archive/{item}")
async def archive(item: UUID, user: User = reader, db: AsyncSession = session):
    r = await db.get(Control, item)
    check(r and r.kind in ("board", "close"), "Snapshot unavailable.")
    return r.payload


@router.post("/close/{end}")
async def close(
    end: date, user: User = Depends(require_role(UserRole.TREASURER)), db: AsyncSession = session
):
    check(end < today() and (end + timedelta(days=1)).day == 1, "Choose a completed month.")
    await lock(db, exclusive=True)
    await enforce(db, user.id, "period.close")
    cutoff = await closed_through(db)
    start = end.replace(day=1)
    check(not cutoff or cutoff + timedelta(days=1) == start, "Close the next open month in order.")
    key = f"close/{end:%Y-%m}"
    checks = list(
        await db.scalars(
            select(Review).where(Review.key.in_([key + "/" + code for code in CHECKS]))
        )
    )
    check(
        len(checks) == len(CHECKS)
        and all(
            x.completed_by and x.completed_by != user.id and x.evidence.strip() for x in checks
        ),
        "Other reviewers must complete all five checklist items with evidence.",
    )
    check(
        not await db.scalar(
            select(BankStatementLine.id).where(
                BankStatementLine.statement_date <= end,
                BankStatementLine.status.in_(["UNRECONCILED", "MATCHED", "SUSPENSE"]),
            )
        ),
        "Resolve outstanding statement lines first.",
    )
    check(
        not await db.scalar(
            select(Contribution.id).where(
                Contribution.contribution_date <= end, Contribution.status == "RECORDED"
            )
        ),
        "Resolve pending contributions before closing.",
    )
    data = await report(db, start, end)
    check(data["balanced"] and not data["exceptions"], "Resolve ledger differences before closing.")
    data["signed"] = user.full_name
    data["evidence"] = [[x.key, str(x.completed_by), x.evidence] for x in checks]
    await record(db, "close", user.id, data, key, end)
    await db.commit()
    return {"saved": True}


@router.post("/simulate")
async def rehearsal(inputs: Scenario, user: User = reader, db: AsyncSession = session):
    return simulate(inputs, await rules(db))


@router.get("/entries")
async def entries(
    end: date,
    start: date = date.min,
    account: str = "",
    offset: int = 0,
    user: User = reader,
    db: AsyncSession = session,
):
    query = select(JournalEntry).where(JournalEntry.entry_date.between(start, end))
    if account:
        query = query.where(
            JournalEntry.id.in_(
                select(JournalLine.journal_entry_id)
                .join(Account, Account.id == JournalLine.account_id)
                .where(Account.code == account)
            )
        )
    rows = await db.scalars(
        query.order_by(JournalEntry.entry_date.desc(), JournalEntry.id)
        .limit(50)
        .offset(max(0, offset))
    )
    return [
        dict(id=r.id, date=r.entry_date, source=r.source_type, title=r.description) for r in rows
    ]


@router.get("/trace/{item}")
async def trace(item: UUID, user: User = reader, db: AsyncSession = session):
    entry = await db.get(JournalEntry, item)
    if not entry:
        raise HTTPException(404, "Journal not found.")
    ids = {entry.id}
    if entry.source_id:
        ids.add(entry.source_id)
    lines = [
        [
            a.code,
            a.name,
            money(l.debit_amount),
            money(l.credit_amount),
            str(l.fund_id or l.project_id or l.member_id or l.bank_account_id or "—"),
        ]
        for l, a in await db.execute(
            select(JournalLine, Account)
            .join(Account, Account.id == JournalLine.account_id)
            .where(JournalLine.journal_entry_id == item)
            .order_by(JournalLine.line_no)
        )
    ]
    from app.services.document_vault_service import document_vault_service

    evidence = []
    documents = []
    targets = set()
    for table, label, field, link in [
        (Contribution, "Receipt", "receipt_number", Contribution.journal_entry_id),
        (Expense, "Voucher", "voucher_number", Expense.journal_entry_id),
        (MemberSettlement, "Settlement", "settlement_type", MemberSettlement.journal_entry_id),
        (Lease, "Lease", "lease_number", Lease.security_deposit_journal_id),
    ]:
        for row in await db.scalars(
            select(table).where(or_(link == item, table.id == entry.source_id))
        ):
            ids.add(row.id)
            if table == Lease:
                targets.add(("LEASE_AGREEMENT", row.id))
            evidence.append([label, getattr(row, field) or "Not issued", row.status])
    if entry.source_id and (invoice := await db.get(RentInvoice, entry.source_id)):
        evidence.append(["Invoice", invoice.invoice_number, invoice.status])
        targets.add(("LEASE_AGREEMENT", invoice.lease_id))
    if entry.source_id and entry.source_type == "PROJECT_EXPENSE":
        cost = await db.get(ProjectMilestone, entry.source_id) or await db.get(
            ContractorRetention, entry.source_id
        )
        if cost:
            contract = await db.get(ContractorContract, cost.contract_id)
            evidence.append(["Contract", contract.contract_number, contract.status])
            evidence.append(
                [
                    "Milestone" if isinstance(cost, ProjectMilestone) else "Retention",
                    getattr(cost, "engineer_certificate_ref", None) or str(cost.id),
                    cost.status,
                ]
            )
            targets.add(("CONTRACTOR_CONTRACT", contract.id))
    for kind, source_id in targets:
        ids.add(source_id)
        for doc in await document_vault_service.list_documents_for_entity(
            db, kind, source_id, user
        ):
            documents.append(dict(id=doc.id, name=doc.filename))
            ids.add(doc.id)
    for row in await db.scalars(
        select(BankStatementLine).where(
            or_(
                BankStatementLine.journal_entry_id == item,
                BankStatementLine.reconciled_journal_entry_id == item,
                BankStatementLine.id == entry.source_id,
            )
        )
    ):
        evidence.append(["Bank", row.bank_reference, row.status])
        ids.add(row.id)
    approvals = []
    network = None
    connections = []
    if entry.source_type == "TRADE" and entry.source_id:
        from app.services.trade import register

        trade = await register(db)
        row = trade.get(str(entry.source_id))
        if row and (row["review"] or {}).get("approve"):
            network = trace_network(trade, row)
            decision = await db.scalar(
                select(Control).where(Control.key == f"trade-review:{entry.source_id}")
            )
            ids.add(decision.id)
            approvals.append(
                [row["kind"], row["amount"], "Approved", row["author"], row["review"]["reviewer"]]
            )
            evidence.append([row["kind"], row["reference"], row["review"]["reason"]])
            for link in [trade.get(row["parent"]), *trade.tree[row["id"]]]:
                if link and (link["review"] or {}).get("approve"):
                    ids.add(UUID(link["id"]))
                    evidence.append([link["kind"], link["reference"], link["description"]])
                    if link["review"].get("entry"):
                        ids.add(UUID(link["review"]["entry"]))
                        if link["review"]["entry"]!=str(item):
                            connections.append({"id":link["review"]["entry"],"label":link["kind"]+" "+link["reference"]})
    authorization = await db.scalar(select(Control).where(Control.key == f"authorized/{item}"))
    if authorization:
        req = await db.get(Control, UUID(authorization.payload["request"]))
        decision = await db.scalar(select(Control).where(Control.key == f"decision/{req.id}"))
        ids.update([req.id, decision.id, authorization.id])
        approvals.append(
            [
                req.payload["operation"],
                req.payload["amount"],
                "Approved and used",
                (await db.get(User, req.author)).full_name,
                (await db.get(User, decision.author)).full_name,
            ]
        )
    for a in await db.scalars(select(ApprovalRequest).where(ApprovalRequest.entity_id.in_(ids))):
        ids.add(a.id)
        approvals.append(
            [
                a.entity_type,
                money(a.amount),
                a.current_status,
                str(a.l1_approver_id or "—"),
                str(a.l2_approver_id or "—"),
            ]
        )
    history = [
        [log.sequence_number, str(log.created_at), name or "System", log.entity_type, log.action]
        for log, name in await db.execute(
            select(AuditLog, User.full_name)
            .outerjoin(User, User.id == AuditLog.user_id)
            .where(AuditLog.entity_id.in_(ids))
            .order_by(AuditLog.sequence_number)
        )
    ]
    related = list(
        await db.scalars(select(JournalEntry.id).where(JournalEntry.reversal_of_entry_id == item))
    )
    if entry.reversal_of_entry_id:
        related.append(entry.reversal_of_entry_id)
    return dict(
        id=item,
        source=entry.source_type,
        reference=entry.source_id,
        posted=entry.posted_at,
        author=await db.scalar(select(User.full_name).where(User.id == entry.created_by)),
        title=entry.description,
        lines=lines,
        history=history,
        documents=documents,
        evidence=evidence,
        approvals=approvals,
        related=related, connections=connections, network=network,
    )


@router.get("/audit-pack")
async def audit_pack(
    start: date,
    end: date,
    user: User = Depends(require_role(UserRole.TREASURER, UserRole.AUDITOR)),
    db: AsyncSession = session,
):
    from fastapi import Response
    from app.services.audit_pack import export_period

    check(
        start <= end <= today() and (end - start).days <= 365,
        "Choose a period of up to 366 days ending by today.",
    )
    content = await export_period(db, start, end, user)
    return Response(
        content,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="audit-{start}-{end}.zip"',
            "Cache-Control": "no-store",
        },
    )


def trace_network(rows, root, limit=80):
    """Walk approved source and application links without inferring links from equal amounts."""
    from collections import deque

    queue = deque([(root, None, 0)])
    seen = set()
    nodes = []
    while queue:
        row, via, depth = queue.popleft()
        if not row or row["id"] in seen or not (row["review"] or {}).get("approve"):
            continue
        if len(nodes) == limit:
            return {"nodes": nodes, "partial": True}
        seen.add(row["id"])
        nodes.append(dict(id=row["id"], via=via, depth=depth, parent=row["parent"],
                          kind=row["kind"], reference=row["reference"], amount=row["amount"],
                          entry=row["review"].get("entry"), reversed=bool(row.get("reversed"))))
        if row["parent"]:
            queue.append((rows.get(row["parent"]), row["id"], depth+1))
        for child in rows.tree[row["id"]]:
            queue.append((child, row["id"], depth+1))
    return {"nodes":nodes, "partial":False}
