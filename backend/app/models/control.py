"""Append-only policy, period and board-report register."""
import uuid
from datetime import date
from sqlalchemy import Date, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import CoopBase


class Control(CoopBase):
    __tablename__ = "control_register"
    kind: Mapped[str] = mapped_column(String(32), index=True)
    key: Mapped[str] = mapped_column(String(128), unique=True)
    through: Mapped[date] = mapped_column(Date)
    author: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("coop.users.id"))
    payload: Mapped[dict] = mapped_column(JSON)
