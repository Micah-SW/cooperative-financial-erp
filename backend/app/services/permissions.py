"""Restrictions narrow the existing role check. No event grants a different role."""

from fastapi import HTTPException
from sqlalchemy import select

from app.models import Control

CAPABILITIES = {
    "OFFICER": ["trade.submit", "history.submit"],
    "TREASURER": ["trade.review", "history.post", "cash.review", "period.close"],
    "CASHIER": ["cash.record"],
}


async def restrictions(db):
    result = {}
    for row in await db.scalars(
        select(Control)
        .where(Control.kind == "restriction")
        .order_by(Control.created_at, Control.id)
    ):
        data = row.payload
        k = (data["target"], data["capability"])
        if data["action"] == "restore":
            result.pop(k, None)
        else:
            result[k] = dict(
                **data, id=str(row.id), author=str(row.author), changed=row.created_at.isoformat()
            )
    return result


async def enforce(db, actor, capability):
    if (str(actor), capability) in await restrictions(db):
        raise HTTPException(
            403, "This action is restricted for your account. Contact administration."
        )
