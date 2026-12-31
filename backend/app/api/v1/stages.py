"""Operational reviews only. No posting, spending or access authority."""

from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.enterprise import dispatch, ensure, maker, reader, session
from app.api.v1.onboarding import admin, staff_directory
from app.services.trade import accepted, register
from app.models import Control, User
from app.services.controls import lock, record, today

router = APIRouter()


class Stage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    owner: UUID
    title: str = Field(min_length=3, max_length=80)
    days: int = Field(ge=1, le=90)


class Template(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=3, max_length=100)
    stages: list[Stage] = Field(min_length=2, max_length=6)


class Start(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    template: UUID
    subject: str = Field(min_length=5, max_length=200)


class BranchRequest(Start):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch: UUID
    officer: UUID
    event: str = Field(pattern=r"^[0-9a-f]{32}$")


class Review(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    previous: UUID
    action: Literal["Approve", "Decline", "Withdraw"]
    note: str = Field(min_length=5, max_length=300)


async def reviewers(db):
    return {
        str(p.id): p.username
        for p in await db.scalars(
            select(User)
            .where(User.is_active.is_(True), User.role.in_(["TREASURER", "ADMIN", "OFFICER"]))
            .order_by(User.username)
        )
    }


def view(case, steps, actor, names):
    stages = case.payload["stages"]
    index = len(steps)
    previous = steps[-1] if steps else case
    status = "Pending"
    if steps and previous.payload["action"] != "Approve":
        status = {"Withdraw": "Withdrawn", "Decline": "Declined"}[previous.payload["action"]]
    elif index == len(stages):
        status = "Approved"
    actions = []
    deadline = None
    current = None
    if status == "Pending":
        stage = stages[index]
        current = names.get(stage["owner"])
        deadline = previous.through + timedelta(days=stage["days"])
        if actor.id == case.author and str(actor.id) in names:
            actions = ["Withdraw"]
        elif current and str(actor.id) == stage["owner"]:
            actions = ["Approve", "Decline"]
    return dict(
        id=str(case.id),
        subject=(f'[{case.payload["branch_name"]}] ' if "branch_name" in case.payload else "")
        + case.payload["subject"],
        branch=case.payload.get("branch"),
        title=case.payload["title"],
        actions=actions,
        status=status,
        previous=str(previous.id),
        deadline=deadline,
        late=bool(deadline and deadline < today()),
        owner=current,
        index=index,
        stages=stages,
        author=names.get(str(case.author), "Inactive submitter"),
        history=[
            dict(
                action=x.payload["action"],
                note=x.payload["note"],
                day=x.through,
                actor=x.payload["actor"],
            )
            for x in steps
        ],
    )


@router.get("")
async def workspace(db: AsyncSession = session, user: User = reader):
    names = await reviewers(db)
    history = {}
    items, templates = [], []
    rows = list(
        await db.scalars(
            select(Control)
            .where(
                Control.kind.in_(["stage-template", "stage-case", "stage-action", "stage-retire"])
            )
            .order_by(Control.created_at, Control.id)
        )
    )
    retired = {r.payload["template"] for r in rows if r.kind == "stage-retire"}
    for row in rows:
        if row.kind == "stage-action":
            history.setdefault(row.payload["case"], []).append(row)
    for row in reversed(rows):
        if row.kind == "stage-template" and str(row.id) not in retired:
            templates.append(dict(id=str(row.id), **row.payload))
        if row.kind == "stage-case" and (
            user.role == "AUDITOR"
            or user.id == row.author
            or any(s["owner"] == str(user.id) for s in row.payload["stages"])
        ):
            items.append(view(row, history.get(str(row.id), []), user, names))
    return dict(items=items, templates=templates, names=names)


@router.post("/template")
async def configure(p: Template, db: AsyncSession = session, user: User = admin):
    names = await reviewers(db)
    ensure(len({s.owner for s in p.stages}) == len(p.stages), "Choose distinct reviewers")
    ensure(all(str(s.owner) in names for s in p.stages), "Choose active reviewers")
    row = await record(db, "stage-template", user.id, p.model_dump(mode="json"))
    key = str(row.id)
    await db.commit()
    return {"id": key}


async def active_template(db, key):
    row = await db.get(Control, key)
    ensure(
        row
        and row.kind == "stage-template"
        and not await db.scalar(select(Control.id).where(Control.key == f"retire-template/{key}")),
        "Template unavailable",
    )
    return row


@router.post("/retire/{key}")
async def retire(key: UUID, db: AsyncSession = session, user: User = admin):
    await lock(db, exclusive=True)
    await active_template(db, key)
    await record(db, "stage-retire", user.id, {"template": str(key)}, f"retire-template/{key}")
    await db.commit()
    return {"saved": True}


@router.post("/start")
async def start(p: Start, db: AsyncSession = session, user: User = dispatch):
    await lock(db, exclusive=True)
    return await submit_case(p, db, user)


async def branch_for(db, user):
    _, posts = await staff_directory(db)
    unit = posts.get(str(user.id), {}).get("unit")
    branches = [u for u in accepted(await register(db)) if u["kind"] == "Branch"]
    for branch in branches:
        if branch["id"] == unit:
            return branch
    raise HTTPException(403, "An active branch position is required")


@router.get("/branch")
async def branch_config(db: AsyncSession = session, user: User = maker):
    branch = await branch_for(db, user)
    data = await workspace(db, user)
    templates = {
        t["id"]: t["title"] for t in data["templates"]
        if all(s["owner"] != str(user.id) and s["owner"] in data["names"] for s in t["stages"])
    }
    return {"branch": branch["id"], "officer": str(user.id), "templates": templates}


@router.post("/branch")
async def submit_branch(p: BranchRequest, db: AsyncSession = session, user: User = maker):
    await lock(db, exclusive=True)
    branch = await branch_for(db, user)
    if p.officer != user.id or branch["id"] != str(p.branch):
        raise HTTPException(403, "Branch assignment changed")
    key = f"branch-case/{p.event}"
    existing = await db.scalar(select(Control).where(Control.key == key))
    if existing:
        ensure(
            existing.author == user.id and existing.kind == "stage-case"
            and all(existing.payload.get(k) == v for k, v in p.model_dump(mode="json").items()),
            "Conflicting delivery",
        )
        return {"id": str(existing.id), "event": p.event}
    result = await submit_case(p, db, user, key, branch["description"])
    return {**result, "event": p.event}


async def submit_case(p: Start, db, user, delivery_key=None, branch_name=None):
    template = await active_template(db, p.template)
    names = await reviewers(db)
    ensure(
        all(s["owner"] in names and s["owner"] != str(user.id) for s in template.payload["stages"]),
        "Select independent active reviewers",
    )
    payload = dict(**p.model_dump(mode="json"), **template.payload)
    if branch_name:
        payload["branch_name"] = branch_name
    item = await record(db, "stage-case", user.id, payload, key=delivery_key)
    key = str(item.id)
    await db.commit()
    return {"id": key}


@router.post("/review/{key}")
async def decide(key: UUID, p: Review, db: AsyncSession = session, user: User = reader):
    await lock(db, exclusive=True)
    row = await db.get(Control, key)
    ensure(row and row.kind == "stage-case", "Case unavailable")
    steps = list(
        await db.scalars(
            select(Control)
            .where(Control.kind == "stage-action", Control.payload["case"].as_string() == str(key))
            .order_by(Control.created_at, Control.id)
        )
    )
    names = await reviewers(db)
    state = view(row, steps, user, names)
    if str(user.id) not in names or p.action not in state["actions"]:
        raise HTTPException(403, "Only the current reviewer or submitter can perform this action")
    ensure(str(p.previous) == state["previous"], "Decision changed. Refresh the case.")
    await record(
        db,
        "stage-action",
        user.id,
        dict(case=str(key), actor=user.username, **p.model_dump(mode="json")),
        key=f"stage/{p.previous}",
    )
    await db.commit()
    return {"saved": True}
