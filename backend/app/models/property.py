import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.project import Project
    from app.models.rental import RentalUnit
    from app.models.user import User


class Property(CoopBase):
    __tablename__ = "properties"
    __table_args__ = (
        CheckConstraint("total_units >= 0", name="ck_properties_total_units"),
        CheckConstraint("acquisition_cost >= 0", name="ck_properties_cost"),
        CheckConstraint("acquisition_cost = round(acquisition_cost, 2)", name="ck_properties_cost_scale_2"),
        CheckConstraint("current_valuation >= 0", name="ck_properties_valuation"),
        CheckConstraint("current_valuation = round(current_valuation, 2)", name="ck_properties_valuation_scale_2"),
        Index("ix_properties_project_id", "project_id"),
        Index("ix_properties_is_active", "is_active"),
        {"schema": "coop"},
    )

    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.projects.id", ondelete="RESTRICT"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    property_type: Mapped[str] = mapped_column(
        String(50), default="COMMERCIAL", server_default=text("'COMMERCIAL'"), nullable=False
    )
    address: Mapped[str] = mapped_column(Text, nullable=False)
    total_units: Mapped[int] = mapped_column(
        Integer, default=1, server_default=text("1"), nullable=False
    )
    acquisition_cost: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    acquisition_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    current_valuation: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=Decimal("0.00"), server_default=text("0.00"), nullable=False
    )
    valuation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coop.users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped["Project | None"] = relationship("Project")
    units: Mapped[list["RentalUnit"]] = relationship("RentalUnit", back_populates="property")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
