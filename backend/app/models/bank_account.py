import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CoopBase

if TYPE_CHECKING:
    from app.models.ledger import Account


class BankAccount(CoopBase):
    __tablename__ = "bank_accounts"
    __table_args__ = (
        UniqueConstraint("bank_name", "account_number", name="uq_bank_accounts_number"),
        Index("ix_bank_accounts_bank_name", "bank_name"),
        Index("ix_bank_accounts_account_number", "account_number"),
        Index("ix_bank_accounts_is_active", "is_active"),
        {"schema": "coop"},
    )

    bank_name: Mapped[str] = mapped_column(String(100), nullable=False)
    account_number: Mapped[str] = mapped_column(String(50), nullable=False)
    account_holder: Mapped[str] = mapped_column(String(100), nullable=False)
    branch: Mapped[str] = mapped_column(String(100), nullable=False)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("coop.accounts.id", ondelete="RESTRICT"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )

    account: Mapped["Account | None"] = relationship("Account")
