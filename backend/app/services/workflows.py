"""Dual control for privileged access and routing of unassigned exceptions."""

from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, text

from app.models import Control, Review, User
from app.services.controls import latest, lock, record, rules, today


async def authorize_account(db, admin, payload, target=None):
    await lock(db, exclusive=True)
    if not (await rules(db)).review_access:
        return
    prior = await db.get(User, target) if target else None
    if target and not prior:
        return
    role = payload.role or prior.role
    if role in ("MEMBER", "VIEWER") and not prior:
        return
    if (
        prior
        and payload.role is None
        and payload.is_active is not True
        and payload.member_number is None
    ):
        return
    if target == admin.id:
        raise HTTPException(409, "Another administrator must request this access change.")
    policy = await latest(db, "policy")
    detail = {
        "target": str(target or ""),
        "username": prior.username if prior else payload.username,
        "before": prior.role if prior else None,
        "policy": str(policy.id),
        "request": payload.model_dump(mode="json", exclude={"password"}, exclude_unset=True),
    }
    for row in await db.scalars(
        select(Control)
        .where(
            Control.kind == "access-request", Control.author == admin.id, Control.through == today()
        )
        .order_by(Control.created_at.desc())
    ):
        if row.payload != detail:
            continue
        decision = await db.scalar(
            select(Control).where(Control.key == "access-decision/" + str(row.id))
        )
        if not decision:
            raise HTTPException(409, "Waiting for treasury review in Enterprise desk.")
        if not decision.payload["approve"]:
            raise HTTPException(409, "Access change declined. Review the requested terms.")
        signer = await db.get(User, decision.author)
        if not signer.is_active or signer.role != "TREASURER":
            raise HTTPException(409, "Reviewer no longer eligible.")
        key = "access-used/" + str(row.id)
        if await db.scalar(select(Control.id).where(Control.key == key)):
            raise HTTPException(409, "Decision already used.")
        await record(db, "access-used", admin.id, {"request": str(row.id)}, key)
        return
    await record(db, "access-request", admin.id, detail)
    await db.commit()
    raise HTTPException(
        409,
        "Access change submitted. Retry with the same details after treasury signs in Enterprise desk.",
    )


async def routes(db):
    current = {}
    for x in await db.scalars(
        select(Control).where(Control.kind == "route").order_by(Control.created_at.desc())
    ):
        current.setdefault(x.payload["category"], x.payload)
    return current


async def route_open(db):
    from app.api.v1.reviews import owners, sources

    if not await latest(db, "route"):
        return 0
    await lock(db, exclusive=True)
    cfg = await routes(db)
    permitted = await owners(db)
    tasks = await sources(db, str(today())[:7])
    saved = set(await db.scalars(select(Review.key)))
    count = 0
    for key in sorted(tasks):
        rule = cfg.get(key.split("/")[0])
        if key in saved or not rule or not rule["owner"] or UUID(rule["owner"]) not in permitted:
            continue
        if db.get_bind().dialect.name == "postgresql":
            await db.execute(
                text("SELECT pg_advisory_xact_lock(4171,hashtext(:key))"), {"key": key}
            )
        if await db.scalar(select(Review.id).where(Review.key == key)):
            continue
        row = Review(key=key, owner=UUID(rule["owner"]), due=today() + timedelta(days=rule["days"]))
        db.add(row)
        await db.flush()
        await record(
            db,
            "routed",
            None,
            {"review": str(row.id), "task": key, "owner": rule["owner"], "due": str(row.due)},
        )
        count += 1
        if count >= 100:
            break
    return count


async def assurance(db):
    from sqlalchemy import func

    from app.models import Contribution, DocumentVault, MemberKYC
    from app.services.controls import reconciliation
    from app.services.ledger_verification_service import ledger_verification_service

    key = "assurance/" + str(today())
    q = select(Control).where(Control.key == key)
    previous = await db.scalar(q)
    if previous:
        return previous.payload
    await lock(db, exclusive=True)
    previous = await db.scalar(q)
    if previous:
        return previous.payload
    result = await ledger_verification_service.verify_ledger_integrity(db)
    checks = {k: v["status"] for k, v in result["checks"].items()}
    funds, projects = await reconciliation(db)
    issues = {
        "potential_duplicate_groups": len(await duplicate_groups(db)),
        "fund_variances": sum(not x.is_reconciled for x in funds),
        "project_variances": sum(not x.is_reconciled for x in projects),
        "expired_identity": await db.scalar(
            select(func.count(MemberKYC.id)).where(MemberKYC.id_expiry_date < today())
        ),
        "verified_without_document": await db.scalar(
            select(func.count(MemberKYC.id)).where(
                MemberKYC.verification_status == "VERIFIED",
                ~MemberKYC.member_id.in_(
                    select(DocumentVault.entity_id).where(DocumentVault.entity_type == "MEMBER_KYC")
                ),
            )
        ),
        "unposted_verified_contributions": await db.scalar(
            select(func.count(Contribution.id)).where(
                Contribution.status == "VERIFIED", Contribution.journal_entry_id.is_(None)
            )
        ),
        "overdue_reviews": await db.scalar(
            select(func.count(Review.id)).where(
                Review.due < today(),
                Review.completed_by.is_(None),
                Review.key.in_(await active_keys(db)),
            )
        ),
    }
    out = {"day": str(today()), "checks": checks, "issues": issues}
    await record(db, "assurance", None, out, key)
    return out


async def active_keys(db):
    from app.api.v1.reviews import sources

    return list(await sources(db, str(today())[:7]))


async def duplicate_groups(db):
    """Return internal member references only. Shared contact details can be legitimate."""
    from collections import defaultdict
    from app.models import Member, MemberKYC
    from app.services.remittance import normalize, phones

    groups = defaultdict(dict)
    stmt = (select(Member.id, Member.member_number, Member.phone, Member.email,
                   MemberKYC.id_type, MemberKYC.id_number)
            .outerjoin(MemberKYC, MemberKYC.member_id == Member.id)
            .order_by(Member.member_number))
    for member, number, phone, email, kind, identity in await db.execute(stmt):
        keys = [("Phone", p) for p in phones(phone)]
        if email and email.strip():
            keys.append(("Email", normalize(email.strip())))
        if kind and identity and identity.strip():
            keys.append(("Identity", (normalize(kind.strip()), normalize(identity.strip()))))
        for key in keys:
            groups[key][member] = number
    return [dict(reason=key[0], members=[dict(id=str(i), number=n) for i,n in people.items()])
            for key, people in groups.items() if len(people) > 1]
