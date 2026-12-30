"""Synthetic two-year company. Kept outside shipped images and web routes."""

import asyncio
import os
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from random import Random
from uuid import uuid4

from sqlalchemy import select

from app.core.security import hash_password
from app.models import (
    BankAccount,
    BankStatementLine,
    ContractorContract,
    Contribution,
    ContributionSchedule,
    Expense,
    Fund,
    JournalEntry,
    Lease,
    MaintenanceWorkOrder,
    Member,
    MemberKYC,
    Project,
    Property,
    RentalIncome,
    RentalUnit,
    RentInvoice,
    Share,
    User,
)
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.board import report
from app.services.controls import lock, reconciliation, record, today
from app.services.ledger_service import ledger_service


def shift(day, offset):
    year, m = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, m + 1, 1)


async def populate(db, secret, as_of, months=24, size=48):
    await lock(db, exclusive=True)
    for model in (
        Member,
        JournalEntry,
        BankAccount,
        Property,
        Project,
        Expense,
        ContributionSchedule,
    ):
        if await db.scalar(select(model.id).limit(1)):
            raise RuntimeError("Company fixture needs an empty rehearsal database")
    rng = Random(142)
    start = shift(as_of, -months)
    end = shift(as_of, 0) - timedelta(days=1)

    def add(model, **values):
        x = model(id=uuid4(), **values)
        db.add(x)
        return x

    def login(role, member_id=None):
        name = "demo" + role.lower()
        return add(
            User,
            username=name,
            full_name="Wanza Demo " + role.title(),
            role=role,
            email=name + "@example.invalid",
            hashed_password=hash_password(secret),
            member_id=member_id,
        )

    maker = login("OFFICER").id
    checker = login("TREASURER").id
    login("CASHIER")
    login("AUDITOR")
    await db.flush()
    await ledger_service.bootstrap_chart_of_accounts(db, maker)
    bank = add(
        BankAccount,
        bank_name="Simulation Bank",
        account_holder="Wanza Demo",
        branch="Central",
        account_number="SIM0001",
    )
    funds = {f.fund_type: f for f in await db.scalars(select(Fund))}
    for t in ("OPERATING", "MEMBER_EQUITY", "RENTAL_INCOME"):
        if t not in funds:
            funds[t] = add(
                Fund,
                name=t.title().replace("_", " "),
                fund_type=t,
                current_balance=Decimal(0),
                description="Simulated fund",
            )
    await db.flush()
    site = add(
        Property,
        name="Wanza Arcade",
        address="Demo district, Addis Ababa",
        created_by=maker,
        total_units=12,
    )
    project = add(
        Project,
        name="Arcade annex",
        budget=450000,
        spent=0,
        start_date=shift(start, 1),
        target_completion_date=shift(as_of, 5),
        created_by=maker,
        status="UNDER_CONSTRUCTION",
        fund_id=funds["RENTAL_INCOME"].id,
    )
    await db.flush()
    add(
        ContractorContract,
        contract_number="SIM-C-01",
        contractor_name="Sample Construction",
        contractor_phone="0900000000",
        contractor_tin="0000000000",
        scope_of_work="Annex construction",
        total_contract_value=450000,
        signed_date=start,
        project_id=project.id,
        created_by=maker,
    )
    people = []
    for n in range(size):
        name = (
            ["Almaz", "Hana", "Tigist", "Rahel", "Selam", "Mekdes", "Liya", "Birtukan"][n % 8]
            + " Demo "
            + str(n + 1)
        )
        person = add(
            Member,
            member_number=f"SIM-{n + 1:04}",
            full_name=name,
            phone=f"09000{n:05}",
            date_joined=start,
            address="Sample district " + str(n % 4 + 1),
            created_by=maker,
            status="ACTIVE",
        )
        people.append(person)
    await db.flush()
    login("MEMBER", people[0].id)
    leases = []
    for n in range(12):
        rent = 4200 + n * 350
        unit = add(
            RentalUnit,
            property_id=site.id,
            unit_number=f"{1 + n // 6}-{1 + n % 6:02}",
            unit_type="Retail",
            floor_area_sqm=40 + n * 2,
            monthly_rent=rent,
            is_occupied=n < 10,
        )
        await record(
            db,
            "unit-plan",
            maker,
            {
                "site": str(site.id),
                "unit": str(unit.id),
                "column": 1 + (n % 3) * 4,
                "row": 1 + (n % 6 // 3) * 3,
                "width": 4,
                "height": 3,
                "floor": str(1 + n // 6),
            },
        )
        if n < 10:
            unit.tenant_name = "Sample shop " + str(n + 1)
            unit.tenant_phone = f"09001000{n:02}"
            unit.lease_start = start
            unit.lease_end = shift(as_of, n + 1)
            leases.append(
                add(
                    Lease,
                    lease_number=f"SIM-L-{n + 1}",
                    rental_unit_id=unit.id,
                    tenant_name=unit.tenant_name,
                    tenant_phone=unit.tenant_phone,
                    monthly_rent=rent,
                    lease_start=start,
                    lease_end=unit.lease_end,
                    created_by=maker,
                )
            )
    await db.flush()
    totals = {
        "members": size,
        "months": months,
        "contributions": 0,
        "rentals": 0,
        "expenses": 0,
        "missed": 0,
    }

    async def post(source, kind, ref, day, legs):
        lines = [
            JournalLineInput(
                account_code=code,
                debit=Decimal(max(amount, 0)),
                credit=Decimal(max(-amount, 0)),
                bank_account_id=bank.id if code == "1010" else None,
                **meta,
            )
            for code, amount, meta in legs
        ]
        data = JournalEntryCreate(
            entry_date=day,
            reference_type=kind,
            reference_id=source.id,
            description="Wanza simulation · " + ref,
            idempotency_key=ref,
            lines=lines,
        )
        entry = await ledger_service.post_journal_entry(db, data=data, user_id=checker)
        if kind in ("RENTAL", "CONTRIBUTION"):
            add(
                BankStatementLine,
                bank_account_id=bank.id,
                statement_date=day,
                amount=legs[0][1],
                bank_reference=ref,
                narrative="Simulation " + ref,
                status="RECONCILED",
                matched_entity_type=kind,
                matched_entity_id=source.id,
                reconciled_to_type=kind,
                reconciled_to_id=source.id,
                reconciled_by=checker,
                reconciled_at=datetime.combine(day, datetime.min.time(), UTC),
                reconciled_journal_entry_id=entry.id,
                created_by=maker,
            )
        return entry.id

    for n, m in enumerate(people):
        add(
            MemberKYC,
            member_id=m.id,
            id_type="NATIONAL_ID",
            id_number=f"SIM-ID-{n:04}",
            emergency_contact_name="Demo contact",
            emergency_contact_phone="0900000000",
            emergency_contact_relationship="Family",
        )
        share = add(
            Share,
            member_id=m.id,
            share_count=12,
            value_per_share=5000,
            total_value=60000,
            effective_date=start,
            created_by=maker,
        )
        await post(
            share,
            "SHARE",
            "SIM-S-" + str(n),
            start,
            [("1010", 60000, {}), ("3010", -60000, {"member_id": m.id})],
        )
    for i in range(months):
        first = shift(start, i)
        last = first.replace(day=monthrange(first.year, first.month)[1])
        period = first.isoformat()[:7]
        schedule = add(
            ContributionSchedule,
            fiscal_year=first.year,
            cycle_index=first.month,
            cycle_label=period,
            period_start_date=first,
            period_end_date=last,
            due_date=first.replace(day=25),
            created_by=maker,
        )
        await db.flush()
        for n, m in enumerate(people):
            if rng.randrange(100) < (12 if i % 6 == 4 else 4):
                totals["missed"] += 1
                continue
            day = first.replace(day=rng.randint(2, 25))
            ref = f"SIM-D-{period}-{n}"
            c = add(
                Contribution,
                member_id=m.id,
                contribution_date=day,
                member_amount=300,
                operating_amount=50,
                total_amount=350,
                bank_reference=ref,
                bank_account_id=bank.id,
                period_label=period,
                schedule_id=schedule.id,
                status="VERIFIED",
                created_by=maker,
                verified_by=checker,
                verified_at=datetime.combine(day, datetime.min.time(), UTC),
            )
            c.journal_entry_id = await post(
                c,
                "CONTRIBUTION",
                ref,
                day,
                [("1010", 350, {}), ("2010", -300, {"member_id": m.id}), ("4010", -50, {})],
            )
            funds["MEMBER_EQUITY"].current_balance += 300
            funds["OPERATING"].current_balance += 50
            from app.services.receipt_service import receipt_service

            await db.flush()
            await receipt_service.generate_digital_receipt(db, c.id, checker)
            totals["contributions"] += 1
        for n, l in enumerate(leases):
            ref = f"SIM-R-{period}-{n}"
            rent = l.monthly_rent
            paid = (
                0
                if i >= months - 2 and n == 8
                else rent // 2
                if i == months - 1 and n == 4
                else rent
            )
            due = first.replace(day=10)
            add(
                RentInvoice,
                invoice_number=ref,
                lease_id=l.id,
                rental_unit_id=l.rental_unit_id,
                property_id=site.id,
                period_label=period,
                rent_amount=rent,
                paid_amount=paid,
                due_date=due,
                status="PAID" if paid == rent else "PARTIALLY_PAID" if paid else "OVERDUE",
                created_by=maker,
            )
            if paid:
                x = add(
                    RentalIncome,
                    property_id=site.id,
                    rental_unit_id=l.rental_unit_id,
                    lease_id=l.id,
                    tenant_name=l.tenant_name,
                    amount=paid,
                    payment_date=due,
                    bank_reference=ref,
                    bank_account_id=bank.id,
                    period_label=period,
                    created_by=maker,
                )
                x.journal_entry_id = await post(
                    x, "RENTAL", ref, due, [("1010", paid, {}), ("4020", -paid, {})]
                )
                funds["RENTAL_INCOME"].current_balance += paid
                totals["rentals"] += 1
        for category, cost in [
            ("UTILITIES", rng.randint(1600, 3900)),
            ("MAINTENANCE", rng.randint(2100, 5700)),
            ("ADMINISTRATIVE", rng.randint(500, 1100)),
            ("CONSTRUCTION", rng.randint(11500, 16300) if i else 0),
        ]:
            if not cost:
                continue
            ref = f"SIM-{category}-{period}"
            capital = category == "CONSTRUCTION"
            fund = funds["OPERATING" if category == "ADMINISTRATIVE" else "RENTAL_INCOME"]
            stamp = datetime.combine(last, datetime.min.time(), UTC)
            dims = {"fund_id": fund.id, "project_id": project.id if capital else None}
            e = add(
                Expense,
                **dims,
                voucher_number=ref,
                category=category,
                amount=cost,
                expense_date=last,
                vendor="Sample " + category.title(),
                description="Simulated monthly cost",
                created_by=maker,
                submitted_by=maker,
                submitted_at=stamp,
                approved_by=checker,
                approved_at=stamp,
                disbursed_by=maker,
                disbursed_at=stamp,
                status="DISBURSED",
                bank_account_id=bank.id,
            )
            e.journal_entry_id = await post(
                e,
                "EXPENSE",
                ref,
                last,
                [("1050" if capital else "5010", cost, dims), ("1010", -cost, {})],
            )
            if capital:
                project.spent += cost
            fund.current_balance -= cost
            totals["expenses"] += 1
            if category == "MAINTENANCE":
                closed = i < months - 2
                add(
                    MaintenanceWorkOrder,
                    work_order_number="SIM-M-" + period,
                    property_id=site.id,
                    rental_unit_id=leases[i % 4].rental_unit_id,
                    title="Inspect water supply",
                    description="Scheduled inspection and repairs",
                    category="PLUMBING",
                    priority="MEDIUM" if closed else "HIGH",
                    status="COMPLETED" if closed else "REPORTED",
                    actual_cost=cost if closed else 0,
                    estimated_cost=cost,
                    created_by=maker,
                    completed_at=stamp if closed else None,
                )
        await db.flush()
        board = await report(db, first, last)
        if not board["balanced"]:
            raise RuntimeError("Unbalanced month " + period)
        await record(db, "board", None, board, "Month/" + str(last), last)
    await db.flush()
    checks = await reconciliation(db)
    if any(not x.is_reconciled for group in checks for x in group):
        raise RuntimeError("Reconciliation failed " + str(checks))
    await record(
        db,
        "survey",
        maker,
        {
            "project": str(project.id),
            "budget": str(project.budget),
            "spent": str(project.spent),
            "percent": "68",
            "remaining": "155000.00",
            "certificate": "SIM-ENG-24",
        },
        through=end,
    )
    totals.update(start=str(start), end=str(end), cash=board["summary"]["Closing cash"])
    await record(db, "simulation", None, totals, "wanza-fixture", end)
    return totals


async def main():
    from sqlalchemy import text

    from app.database import async_session_factory

    async with async_session_factory() as db:
        target = await db.scalar(text("select current_database()"))
        if target != "wanza_disposable" or os.environ.get("COOP_DISPOSABLE") != "yes":
            raise RuntimeError("Use the dedicated simulation launcher")
        print(await populate(db, os.environ["WANZA_PASSWORD"], today()))
        from uuid import UUID

        from app.api.v1.enterprise import Decision, Proposal, propose, review

        officer = await db.scalar(select(User).where(User.username == "demoofficer"))
        treasurer = await db.scalar(select(User).where(User.username == "demotreasurer"))

        async def submit(kind, ref, title, amount=0, parent=None, **fields):
            p = Proposal(
                kind=kind,
                reference=ref,
                description=title,
                amount=amount,
                parent=parent,
                effective=today(),
                due=today() + timedelta(days=365 if kind == "Budget" else 14),
                **fields,
            )
            i = UUID((await propose(p, db, officer))["id"])
            await review(
                i, Decision(approve=True, reason="Fictional company rehearsal"), db, treasurer
            )
            return i

        branch = await submit("Branch", "BR01", "Addis Ababa")
        dept = await submit("Department", "OPS01", "Facilities", parent=branch)
        budget = await submit("Budget", "FY01", "Facilities allocation", 400000, dept)
        promise = await submit("Commitment", "PO01", "Annex lighting", 95000, budget)
        await submit("Bill", "SUP01", "Lighting supplier", 37500, promise)
        await submit(
            "Asset", "EQ01", "Maintenance equipment", 56000, budget, months=48, residual=8000
        )
        await submit("Subscription", "SV01", "Quarterly service pilot", 2400, budget, months=3)
        await submit("Invoice", "INV01", "Exhibition space hire", 15000)
        await submit("Invoice", "INV02", "Training room hire", 8500)
        await submit("Decision", "BD01", "Evaluate cost savings after the lighting upgrade")
        await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
