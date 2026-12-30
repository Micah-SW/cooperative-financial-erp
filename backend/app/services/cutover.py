"""Validate historical journals independently at preview, submission and sign-off."""

import re
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select

from app.models import Account, BankAccount, JournalEntry
from app.schemas.ledger import JournalEntryCreate, JournalLineInput
from app.services.controls import check_open, today


async def historical_journals(db, rows, bank, total):
    account = await db.get(BankAccount, bank)
    if not account or not account.is_active:
        raise HTTPException(409, "Select an active bank")
    codes = set(await db.scalars(select(Account.code).where(Account.is_active.is_(True))))
    # Subledger-backed accounts require the corresponding operational import.
    allowed = codes.intersection({"1010", "2090", "4010", "4020", "5010"})
    groups = {}
    for n, (ref, day, description, code, debit, credit) in enumerate(rows, 2):
        ref = ref.upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9._/-]{1,59}", ref):
            raise HTTPException(422, f"Invalid source reference on row {n}")
        if code not in allowed:
            raise HTTPException(422, f"Unsupported or inactive account on row {n}")
        try:
            when = date.fromisoformat(day)
            if when > today() or not description or len(description) > 300:
                raise ValueError
            if not all(re.fullmatch(r"[0-9]{1,13}(?:[.][0-9]{1,2})?", v) for v in (debit, credit)):
                raise ValueError
            line = JournalLineInput(
                account_code=code,
                debit=debit,
                credit=credit,
                bank_account_id=bank if code == "1010" else None,
            )
        except ValueError as exc:
            raise HTTPException(422, f"Invalid journal data on row {n}") from exc
        group = groups.setdefault(ref, (when, description, []))
        if group[:2] != (when, description):
            raise HTTPException(409, f"Inconsistent date or description on row {n}")
        group[2].append(line)

    entries = []
    for ref, (day, description, lines) in groups.items():
        if len({x.account_code for x in lines}) < 2:
            raise HTTPException(409, f"Journal {ref} needs distinct accounts")
        try:
            entries.append(
                JournalEntryCreate(
                    entry_date=day,
                    description=f"{ref} · {description}",
                    reference_type="HISTORY",
                    idempotency_key="history/" + ref,
                    lines=lines,
                )
            )
        except ValueError as exc:
            raise HTTPException(409, f"Check debit and credit totals for {ref}") from exc
    if sum(line.debit for entry in entries for line in entry.lines) != total:
        raise HTTPException(409, "Debits must equal the signed source total")
    if await db.scalar(
        select(JournalEntry.id).where(
            JournalEntry.idempotency_key.in_([x.idempotency_key for x in entries])
        )
    ):
        raise HTTPException(409, "Source journal already imported")
    await check_open(db, min(x.entry_date for x in entries))
    return entries
