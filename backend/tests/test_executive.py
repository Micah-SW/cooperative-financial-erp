from datetime import date
from decimal import Decimal
from collections import defaultdict

import pytest
from sqlalchemy import select
from fastapi import HTTPException

from app.services.board import archive_due
from app.services.controls import Rules, check_open, require_signoff, rules
from app.services.rehearsal import simulate, Scenario
from app.models import Control
from app.core.exceptions import BusinessValidationError

ROOT = "/api/v1/executive"


def test_wanza_rehearsal():
    data = simulate(Scenario(), Rules(name="Wanza"))
    totals = defaultdict(Decimal)
    balances = defaultdict(Decimal)
    for day, ref, code, dr, cr in data["ledger"]:
        totals[ref] += Decimal(dr) - Decimal(cr)
        balances[code] += Decimal(dr) - Decimal(cr)
    assert not any(totals.values())
    assert balances["1010"] == Decimal(data["monthly"][-1][-2]) == Decimal("440400")
    assert balances["2010"] == -Decimal("205200")
    assert len(data["applications"]) == 60 and len(data["receipts"]) == 684
    assert data["reserve"] == "45000.00"
    assert simulate(Scenario(collection_percent=0, occupied_units=0), Rules())["reserve"] == "0.00"


@pytest.mark.asyncio
async def test_controls(
    client,
    db_session,
    admin_headers,
    treasurer_headers,
    viewer_headers,
    officer_user,
    seeded_accounts,
):
    assert (await client.get(ROOT + "/state", headers=viewer_headers)).status_code == 403

    async def state():
        return (await client.get(ROOT + "/state", headers=treasurer_headers)).json()

    initial = await state()
    policy = initial["rules"]
    policy.update(name="Wanza", strict=True)
    assert (
        await client.post(ROOT + "/propose/default", json=policy, headers=admin_headers)
    ).status_code == 200
    url = ROOT + "/decide/" + (await state())["pending"][0]["id"] + "?accept=true"
    assert (await client.post(url, headers=admin_headers)).status_code == 409
    assert (await client.post(url, headers=treasurer_headers)).status_code == 200
    assert (await rules(db_session)).name == "Wanza"
    actor = officer_user.id
    with pytest.raises(HTTPException):
        await require_signoff(db_session, actor, "Transfer", "A", Decimal("10"), destination="B")
    url = ROOT + "/decide/" + (await state())["pending"][0]["id"] + "?accept=true"
    assert (await client.post(url, headers=treasurer_headers)).status_code == 200
    await require_signoff(db_session, actor, "Transfer", "A", Decimal("10"), destination="B")
    await db_session.commit()
    with pytest.raises(BusinessValidationError):
        await require_signoff(db_session, actor, "Transfer", "A", Decimal("10"), destination="B")
    await archive_due(db_session)
    await archive_due(db_session)
    assert len((await state())["archive"]) == 2
    url = ROOT + "/close/2025-01-31"
    assert (await client.post(url, headers=treasurer_headers)).status_code == 409
    for code in ["bank", "dues", "expenses", "trial", "audit"]:
        result = await client.put(
            "/api/v1/reviews?period=2025-01",
            headers=admin_headers,
            json={
                "key": "close/2025-01/" + code,
                "evidence": "SIM-01",
                "version": 0,
                "complete": True,
            },
        )
        assert result.status_code == 200, result.text
    result = await client.post(url, headers=treasurer_headers)
    assert result.status_code == 200, result.text
    with pytest.raises(BusinessValidationError):
        await check_open(db_session, date(2025, 1, 31))
    await check_open(db_session, date(2025, 2, 1))
    row = await db_session.scalar(select(Control).where(Control.kind == "close"))
    assert row.payload["balanced"] and len(row.payload["evidence"]) == 5


@pytest.mark.asyncio
async def test_three_month_collection_run(
    client,
    db_session,
    seeded_accounts,
    admin_user,
    officer_headers,
    admin_headers,
    treasurer_headers,
):
    from app.models import Fund, Member
    from calendar import monthrange

    member = Member(
        member_number="SIM-1003",
        full_name="Wanza sample member",
        date_joined=date(2025, 1, 1),
        phone="+251911999833",
        status="ACTIVE",
        created_by=admin_user.id,
    )
    db_session.add(member)
    for kind in ["MEMBER_EQUITY", "OPERATING"]:
        db_session.add(
            Fund(
                name=kind,
                fund_type=kind,
                description="SIM",
                current_balance=Decimal(0),
                is_active=True,
            )
        )
    await db_session.commit()
    for month in range(1, 4):
        start = f"2025-{month:02}-01"
        end = f"2025-{month:02}-{monthrange(2025, month)[1]}"
        body = dict(
            member_id=str(member.id),
            member_amount="300.00",
            operating_amount="50.00",
            contribution_date=start,
            bank_reference="SIM-" + start,
        )
        response = await client.post("/api/v1/contributions", headers=officer_headers, json=body)
        assert response.status_code == 201, response.text
        pending = response.json()
        assert not pending["receipt_number"]
        url = "/api/v1/contributions/" + pending["id"] + "/verify"
        posted = (await client.post(url, headers=admin_headers, json={})).json()
        assert posted["receipt_number"] and posted["journal_entry_id"]
        assert (await client.post(url, headers=admin_headers, json={})).json()[
            "receipt_number"
        ] == posted["receipt_number"]
        view = (
            await client.get(ROOT + "/report?start=" + start + "&end=" + end, headers=admin_headers)
        ).json()
        assert view["balanced"] and not view["exceptions"]
        assert view["summary"]["Closing cash"] == f"{month * 350:,.2f}"
        assert view["summary"]["Net result"] == "50.00"
        for code in ["bank", "dues", "expenses", "trial", "audit"]:
            period = start[:7]
            response = await client.put(
                "/api/v1/reviews?period=" + period,
                headers=admin_headers,
                json=dict(
                    key=f"close/{period}/{code}", evidence="SIM-" + end, version=0, complete=True
                ),
            )
            assert response.status_code == 200
        closed = await client.post(ROOT + "/close/" + end, headers=treasurer_headers)
        assert closed.status_code == 200, closed.text
    state = (await client.get(ROOT + "/state", headers=admin_headers)).json()
    assert state["closed"] == "2025-03-31"
    first = (
        await client.get(ROOT + "/archive/" + state["archive"][-1]["id"], headers=admin_headers)
    ).json()
    assert first["summary"]["Closing cash"] == "350.00"


@pytest.mark.asyncio
async def test_transfer_retry(client, admin_headers, rehearsal_funds):
    from uuid import uuid4

    source, dest, *_ = rehearsal_funds
    body = dict(
        request_id=str(uuid4()),
        source_fund_id=source,
        destination_fund_id=dest,
        amount="45.00",
        description="Board allocation",
    )
    url = "/api/v1/funds/transfers"
    for _ in range(2):
        res = await client.post(url, headers=admin_headers, json=body)
        assert res.status_code == 201 and res.json()["id"] == body["request_id"]
    assert (
        await client.post(url, headers=admin_headers, json={**body, "amount": "90.00"})
    ).status_code == 422
    assert Decimal(
        (await client.get("/api/v1/funds/" + source, headers=admin_headers)).json()[
            "current_balance"
        ]
    ) == Decimal("59955")


@pytest.mark.asyncio
async def test_audit_pack(client, admin_headers, auditor_headers, rehearsal_funds):
    from io import BytesIO
    from zipfile import ZipFile
    import json

    endpoint = ROOT + "/audit-pack?start=2025-01-01&end=2025-01-31"
    assert (await client.get(endpoint, headers=admin_headers)).status_code == 403
    await client.post(
        "/api/v1/funds/transfers",
        headers=admin_headers,
        json=dict(
            source_fund_id=rehearsal_funds[0],
            destination_fund_id=rehearsal_funds[1],
            amount="25.00",
            transfer_date="2025-01-14",
            description="=SIMULATION",
        ),
    )
    result = await client.get(endpoint, headers=auditor_headers)
    assert result.status_code == 200 and "no-store" in result.headers["cache-control"]
    with ZipFile(BytesIO(result.content)) as exported:
        assert b"'=SIMULATION" in exported.read("transfers.csv")
        assert json.loads(exported.read("manifest.json"))["board"]["balanced"]
        assert "approvals.csv" in exported.namelist()


def test_weekly_cash_delay():
    stress = simulate(Scenario(collection_delay_days=35, overrun_percent=Decimal("20")), Rules())
    assert len(stress["weekly"]) == 13
    assert stress["weekly"][0][-1] == "48000.00"
    assert stress["weekly"][-1][-1] == "66450.00"
    assert stress["monthly"][0][-2] == "90450.00"


@pytest.mark.asyncio
async def test_backfill_skipped_intervals(db_session, seeded_accounts, monkeypatch):
    from app.services import board

    monkeypatch.setattr(board, "today", lambda: date(2025, 1, 6))
    await archive_due(db_session)
    monkeypatch.setattr(board, "today", lambda: date(2025, 2, 3))
    await archive_due(db_session)
    assert set(await db_session.scalars(select(Control.key).where(Control.kind == "board"))) == {
        "Week/2025-01-05",
        "Week/2025-01-12",
        "Week/2025-01-19",
        "Week/2025-01-26",
        "Week/2025-02-02",
        "Month/2024-12-31",
        "Month/2025-01-31",
    }


@pytest.mark.asyncio
async def test_strict_voucher_at_threshold(
    client, admin_headers, officer_headers, treasurer_headers, cashier_headers, rehearsal_funds
):
    async def pending():
        return (await client.get(ROOT + "/state", headers=treasurer_headers)).json()["pending"][0]

    async def approve():
        request = await pending()
        signed = await client.post(
            ROOT + "/decide/" + request["id"] + "?accept=true", headers=treasurer_headers
        )
        assert signed.status_code == 200, signed.text

    await client.post(
        ROOT + "/propose/default",
        headers=admin_headers,
        json={"strict": True, "dual_limit": "100.00"},
    )
    await approve()
    created = await client.post(
        "/api/v1/expenses",
        headers=officer_headers,
        json=dict(
            fund_id=rehearsal_funds[2],
            amount="100.00",
            vendor="SIM Supplier",
            description="Boundary voucher",
            expense_date="2025-01-01",
            category="ADMINISTRATIVE",
        ),
    )
    url = "/api/v1/expenses/" + created.json()["id"]
    assert (await client.post(url + "/approve", headers=admin_headers)).status_code == 403
    assert (await client.post(url + "/approve", headers=treasurer_headers)).status_code == 200

    async def pay(ref):
        return await client.post(
            url + "/disburse", headers=cashier_headers, json={"bank_reference": ref}
        )

    assert (await pay("SIM-100")).status_code == 409
    await approve()
    assert (await pay("SIM-CHANGED")).status_code == 409
    posted = await pay("SIM-100")
    assert posted.status_code == 200, posted.text
    journal = posted.json()["journal_entry_id"]
    trace = (await client.get(ROOT + "/trace/" + journal, headers=treasurer_headers)).json()
    assert trace["approvals"][0][2] == "Approved and used"
    assert (await pay("SIM-100")).status_code != 200
    pack = await client.get(
        ROOT + "/audit-pack?start=2025-01-01&end=2025-01-31", headers=treasurer_headers
    )
    from zipfile import ZipFile
    from io import BytesIO

    assert journal.encode() in ZipFile(BytesIO(pack.content)).read("approvals.csv")


@pytest.mark.asyncio
async def test_link_posted_credit_without_duplicate(
    client, admin_headers, officer_headers, db_session, seeded_accounts, admin_user
):
    from app.models import BankAccount, Member, JournalEntry

    member = Member(
        member_number="MEM-0123",
        full_name="Wanza Example",
        phone="+251911999833",
        date_joined=date(2024, 1, 1),
        status="ACTIVE",
        created_by=admin_user.id,
    )
    account = BankAccount(
        bank_name="Sample Bank",
        account_number="123456789",
        account_holder="Wanza",
        branch="SIM",
        is_active=True,
    )
    db_session.add_all([member, account])
    await db_session.commit()
    created = await client.post(
        "/api/v1/contributions",
        headers=officer_headers,
        json=dict(
            member_id=str(member.id),
            member_amount="300.00",
            operating_amount="50.00",
            bank_reference="SIM-456",
            contribution_date="2025-01-01",
        ),
    )
    ident = created.json()["id"]
    posted = await client.post(
        "/api/v1/contributions/" + ident + "/verify", headers=admin_headers, json={}
    )
    batch = await client.post(
        "/api/v1/bank/batches/upload",
        headers=admin_headers,
        data={"bank_account_id": str(account.id)},
        files={
            "file": (
                "sample.csv",
                b"date,reference,amount\n2025-01-01,SIM-456,350.00\n",
                "text/csv",
            )
        },
    )
    matches = await client.post(
        "/api/v1/bank/batches/" + batch.json()["id"] + "/match", headers=admin_headers
    )
    match = matches.json()[0]
    link = "/api/v1/bank/imports/" + match["line_id"] + "/link/" + ident
    res = await client.post(link, headers=admin_headers)
    assert res.status_code == 200 and res.json()["journal"] == posted.json()["journal_entry_id"], (
        res.text
    )
    assert (await client.post(link, headers=admin_headers)).status_code == 422
    assert len(list(await db_session.scalars(select(JournalEntry)))) == 1
