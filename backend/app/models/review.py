import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import CoopBase


class Review(CoopBase):
    """Shared follow-up metadata. Approval authority stays with each source workflow."""

    __tablename__ = "reviews"
    key: Mapped[str] = mapped_column(String(80), unique=True)
    owner: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("coop.users.id"))
    due: Mapped[date | None] = mapped_column(Date)
    evidence: Mapped[str] = mapped_column(String(160), default="")
    completed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("coop.users.id"))
    version: Mapped[int] = mapped_column(default=1)
