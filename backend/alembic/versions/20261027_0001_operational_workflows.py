"""Create operational workflow tables: bank accounts, funds, projects, properties, rentals, contributions, bank statements, and expenses.

Revision ID: 20261027_0001
Revises: 20261026_0001
Create Date: 2026-10-27 10:00:00
"""

from collections.abc import Sequence
import uuid
from decimal import Decimal
import sqlalchemy as sa
from alembic import op

revision: str = "20261027_0001"
down_revision: str | None = "20261026_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Table: coop.bank_accounts
    op.create_table(
        "bank_accounts",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("bank_name", sa.String(length=100), nullable=False),
        sa.Column("account_number", sa.String(length=50), nullable=False),
        sa.Column("account_holder", sa.String(length=100), nullable=False),
        sa.Column("branch", sa.String(length=100), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bank_accounts"),
        sa.UniqueConstraint("bank_name", "account_number", name="uq_bank_accounts_number"),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["coop.accounts.id"],
            ondelete="RESTRICT",
            name="fk_bank_accounts_account_id",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_bank_accounts_bank_name",
        "bank_accounts",
        ["bank_name"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_bank_accounts_account_number",
        "bank_accounts",
        ["account_number"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_bank_accounts_is_active",
        "bank_accounts",
        ["is_active"],
        unique=False,
        schema="coop",
    )

    # 2. Table: coop.funds
    funds_table = op.create_table(
        "funds",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("fund_type", sa.String(length=30), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column(
            "current_balance",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_funds"),
        sa.UniqueConstraint("name", name="uq_funds_name"),
        sa.CheckConstraint(
            "fund_type IN ('MEMBER_EQUITY', 'OPERATING', 'PROJECT', 'RENTAL_INCOME', 'RESERVE')",
            name="ck_funds_type",
        ),
        sa.CheckConstraint(
            "current_balance >= 0",
            name="ck_funds_current_balance_non_negative",
        ),
        sa.CheckConstraint(
            "current_balance = round(current_balance, 2)",
            name="ck_funds_current_balance_scale_2",
        ),
        schema="coop",
    )
    op.create_index("ix_funds_name", "funds", ["name"], unique=False, schema="coop")
    op.create_index("ix_funds_type", "funds", ["fund_type"], unique=False, schema="coop")
    op.create_index("ix_funds_is_active", "funds", ["is_active"], unique=False, schema="coop")

    # Seed canonical funds
    op.bulk_insert(
        funds_table,
        [
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000001"),
                "name": "Member Refundable Equity Fund",
                "fund_type": "MEMBER_EQUITY",
                "description": "Restricted member refundable capital contributions fund (Account 2010)",
                "current_balance": Decimal("0.00"),
                "is_active": True,
            },
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000002"),
                "name": "Operating Fund",
                "fund_type": "OPERATING",
                "description": "General administrative and operating expenses fund (Account 4010/5010)",
                "current_balance": Decimal("0.00"),
                "is_active": True,
            },
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000003"),
                "name": "Mall Construction Capital Project Fund",
                "fund_type": "PROJECT",
                "description": "Purpose-restricted capital asset construction fund for Commercial Mall (Account 1050)",
                "current_balance": Decimal("0.00"),
                "is_active": True,
            },
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000004"),
                "name": "Union Rental Income Fund",
                "fund_type": "RENTAL_INCOME",
                "description": "Commercial property rental revenues segregated strictly for union use per UBR-3 (Account 4020)",
                "current_balance": Decimal("0.00"),
                "is_active": True,
            },
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000005"),
                "name": "Statutory General Reserve Fund",
                "fund_type": "RESERVE",
                "description": "Cooperative statutory reserve fund per Ethiopian Cooperative Proclamation",
                "current_balance": Decimal("0.00"),
                "is_active": True,
            },
        ],
    )

    # 3. Table: coop.fund_transfers
    op.create_table(
        "fund_transfers",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("source_fund_id", sa.Uuid(), nullable=False),
        sa.Column("destination_fund_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("transfer_date", sa.Date(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_fund_transfers"),
        sa.UniqueConstraint("journal_entry_id", name="uq_fund_transfers_journal_entry_id"),
        sa.CheckConstraint("amount > 0", name="ck_fund_transfers_amount"),
        sa.CheckConstraint("amount = round(amount, 2)", name="ck_fund_transfers_scale_2"),
        sa.CheckConstraint(
            "source_fund_id <> destination_fund_id",
            name="ck_fund_transfers_distinct",
        ),
        sa.ForeignKeyConstraint(
            ["source_fund_id"],
            ["coop.funds.id"],
            ondelete="RESTRICT",
            name="fk_fund_transfers_source",
        ),
        sa.ForeignKeyConstraint(
            ["destination_fund_id"],
            ["coop.funds.id"],
            ondelete="RESTRICT",
            name="fk_fund_transfers_dest",
        ),
        sa.ForeignKeyConstraint(
            ["journal_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_fund_transfers_journal",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_fund_transfers_creator",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_fund_transfers_source",
        "fund_transfers",
        ["source_fund_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_fund_transfers_destination",
        "fund_transfers",
        ["destination_fund_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_fund_transfers_date",
        "fund_transfers",
        [sa.text("transfer_date DESC")],
        unique=False,
        schema="coop",
    )

    # 4. Table: coop.projects
    op.create_table(
        "projects",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default=sa.text("'PLANNING'"),
            nullable=False,
        ),
        sa.Column("fund_id", sa.Uuid(), nullable=True),
        sa.Column(
            "budget",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column(
            "spent",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("target_completion_date", sa.Date(), nullable=True),
        sa.Column("completion_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
        sa.CheckConstraint(
            "status IN ('PLANNING', 'UNDER_CONSTRUCTION', 'OPERATIONAL', 'COMPLETED', 'SUSPENDED')",
            name="ck_projects_status",
        ),
        sa.CheckConstraint("budget >= 0", name="ck_projects_budget"),
        sa.CheckConstraint("budget = round(budget, 2)", name="ck_projects_budget_scale_2"),
        sa.CheckConstraint("spent >= 0", name="ck_projects_spent"),
        sa.CheckConstraint("spent = round(spent, 2)", name="ck_projects_spent_scale_2"),
        sa.CheckConstraint(
            "target_completion_date IS NULL OR target_completion_date >= start_date",
            name="ck_projects_dates",
        ),
        sa.ForeignKeyConstraint(
            ["fund_id"],
            ["coop.funds.id"],
            ondelete="RESTRICT",
            name="fk_projects_fund_id",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_projects_creator",
        ),
        schema="coop",
    )
    op.create_index("ix_projects_status", "projects", ["status"], unique=False, schema="coop")
    op.create_index("ix_projects_fund_id", "projects", ["fund_id"], unique=False, schema="coop")

    # 5. Table: coop.properties
    op.create_table(
        "properties",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column(
            "property_type",
            sa.String(length=50),
            server_default=sa.text("'COMMERCIAL'"),
            nullable=False,
        ),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("total_units", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "acquisition_cost",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column("acquisition_date", sa.Date(), nullable=True),
        sa.Column(
            "current_valuation",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column("valuation_date", sa.Date(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_properties"),
        sa.CheckConstraint("total_units >= 0", name="ck_properties_total_units"),
        sa.CheckConstraint("acquisition_cost >= 0", name="ck_properties_cost"),
        sa.CheckConstraint(
            "acquisition_cost = round(acquisition_cost, 2)",
            name="ck_properties_cost_scale_2",
        ),
        sa.CheckConstraint("current_valuation >= 0", name="ck_properties_valuation"),
        sa.CheckConstraint(
            "current_valuation = round(current_valuation, 2)",
            name="ck_properties_valuation_scale_2",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["coop.projects.id"],
            ondelete="RESTRICT",
            name="fk_properties_project_id",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_properties_creator",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_properties_project_id",
        "properties",
        ["project_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_properties_is_active",
        "properties",
        ["is_active"],
        unique=False,
        schema="coop",
    )

    # 6. Table: coop.rental_units
    op.create_table(
        "rental_units",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("unit_number", sa.String(length=50), nullable=False),
        sa.Column("unit_type", sa.String(length=50), nullable=True),
        sa.Column("floor_area_sqm", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column(
            "monthly_rent",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column(
            "is_occupied",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("tenant_name", sa.String(length=100), nullable=True),
        sa.Column("tenant_phone", sa.String(length=20), nullable=True),
        sa.Column("tenant_email", sa.String(length=255), nullable=True),
        sa.Column("lease_start", sa.Date(), nullable=True),
        sa.Column("lease_end", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_rental_units"),
        sa.UniqueConstraint("property_id", "unit_number", name="uq_rental_units_property_unit"),
        sa.CheckConstraint("monthly_rent >= 0", name="ck_rental_units_monthly_rent"),
        sa.CheckConstraint(
            "monthly_rent = round(monthly_rent, 2)",
            name="ck_rental_units_monthly_rent_scale_2",
        ),
        sa.CheckConstraint(
            "lease_end IS NULL OR lease_start IS NULL OR lease_end >= lease_start",
            name="ck_rental_units_lease_dates",
        ),
        sa.ForeignKeyConstraint(
            ["property_id"],
            ["coop.properties.id"],
            ondelete="RESTRICT",
            name="fk_rental_units_property_id",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_rental_units_property_id",
        "rental_units",
        ["property_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_rental_units_is_occupied",
        "rental_units",
        ["is_occupied"],
        unique=False,
        schema="coop",
    )

    # 7. Table: coop.leases
    op.create_table(
        "leases",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("rental_unit_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_name", sa.String(length=100), nullable=False),
        sa.Column("tenant_phone", sa.String(length=20), nullable=False),
        sa.Column("tenant_email", sa.String(length=255), nullable=True),
        sa.Column("monthly_rent", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column(
            "deposit_amount",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column("lease_start", sa.Date(), nullable=False),
        sa.Column("lease_end", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'ACTIVE'"),
            nullable=False,
        ),
        sa.Column("terms", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_leases"),
        sa.CheckConstraint("monthly_rent >= 0", name="ck_leases_monthly_rent"),
        sa.CheckConstraint("monthly_rent = round(monthly_rent, 2)", name="ck_leases_monthly_rent_scale_2"),
        sa.CheckConstraint("deposit_amount >= 0", name="ck_leases_deposit"),
        sa.CheckConstraint("deposit_amount = round(deposit_amount, 2)", name="ck_leases_deposit_scale_2"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'TERMINATED', 'EXPIRED')",
            name="ck_leases_status",
        ),
        sa.CheckConstraint("lease_end IS NULL OR lease_end >= lease_start", name="ck_leases_dates"),
        sa.ForeignKeyConstraint(
            ["rental_unit_id"],
            ["coop.rental_units.id"],
            ondelete="RESTRICT",
            name="fk_leases_rental_unit",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_leases_creator",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_leases_rental_unit_id",
        "leases",
        ["rental_unit_id"],
        unique=False,
        schema="coop",
    )
    op.create_index("ix_leases_status", "leases", ["status"], unique=False, schema="coop")
    op.create_index("ix_leases_tenant_name", "leases", ["tenant_name"], unique=False, schema="coop")

    # 8. Table: coop.rental_income
    op.create_table(
        "rental_income",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("rental_unit_id", sa.Uuid(), nullable=False),
        sa.Column("lease_id", sa.Uuid(), nullable=True),
        sa.Column("tenant_name", sa.String(length=100), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column(
            "payment_method",
            sa.String(length=50),
            server_default=sa.text("'BANK_DEPOSIT'"),
            nullable=False,
        ),
        sa.Column("bank_reference", sa.String(length=100), nullable=False),
        sa.Column("bank_account_id", sa.Uuid(), nullable=True),
        sa.Column("period_label", sa.String(length=50), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rental_income"),
        sa.UniqueConstraint("journal_entry_id", name="uq_rental_income_journal_entry_id"),
        sa.CheckConstraint("amount > 0", name="ck_rental_income_amount"),
        sa.CheckConstraint("amount = round(amount, 2)", name="ck_rental_income_scale_2"),
        sa.ForeignKeyConstraint(
            ["property_id"],
            ["coop.properties.id"],
            ondelete="RESTRICT",
            name="fk_rental_income_property",
        ),
        sa.ForeignKeyConstraint(
            ["rental_unit_id"],
            ["coop.rental_units.id"],
            ondelete="RESTRICT",
            name="fk_rental_income_unit",
        ),
        sa.ForeignKeyConstraint(
            ["lease_id"],
            ["coop.leases.id"],
            ondelete="RESTRICT",
            name="fk_rental_income_lease",
        ),
        sa.ForeignKeyConstraint(
            ["bank_account_id"],
            ["coop.bank_accounts.id"],
            ondelete="RESTRICT",
            name="fk_rental_income_bank_account",
        ),
        sa.ForeignKeyConstraint(
            ["journal_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_rental_income_journal",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_rental_income_creator",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_rental_income_property_id",
        "rental_income",
        ["property_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_rental_income_unit_id",
        "rental_income",
        ["rental_unit_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_rental_income_date",
        "rental_income",
        [sa.text("payment_date DESC")],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_rental_income_bank_ref",
        "rental_income",
        ["bank_reference"],
        unique=False,
        schema="coop",
    )

    # 9. Table: coop.contributions
    op.create_table(
        "contributions",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("member_id", sa.Uuid(), nullable=False),
        sa.Column("contribution_date", sa.Date(), nullable=False),
        sa.Column("member_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("operating_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("bank_reference", sa.String(length=100), nullable=False),
        sa.Column("bank_account_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'RECORDED'"),
            nullable=False,
        ),
        sa.Column("verified_by", sa.Uuid(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("period_label", sa.String(length=50), nullable=True),
        sa.Column("receipt_number", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_contributions"),
        sa.UniqueConstraint("bank_reference", name="uq_contributions_bank_reference"),
        sa.UniqueConstraint("journal_entry_id", name="uq_contributions_journal_entry_id"),
        sa.CheckConstraint("member_amount >= 0", name="ck_contributions_member_amount"),
        sa.CheckConstraint("operating_amount >= 0", name="ck_contributions_operating_amount"),
        sa.CheckConstraint("total_amount > 0", name="ck_contributions_total_positive"),
        sa.CheckConstraint(
            "total_amount = (member_amount + operating_amount)",
            name="ck_contributions_total_split",
        ),
        sa.CheckConstraint(
            "member_amount = round(member_amount, 2) AND operating_amount = round(operating_amount, 2) AND total_amount = round(total_amount, 2)",
            name="ck_contributions_scale_2",
        ),
        sa.CheckConstraint(
            "status IN ('RECORDED', 'VERIFIED', 'DISPUTED')",
            name="ck_contributions_status",
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["coop.members.id"],
            ondelete="RESTRICT",
            name="fk_contributions_member_id",
        ),
        sa.ForeignKeyConstraint(
            ["bank_account_id"],
            ["coop.bank_accounts.id"],
            ondelete="RESTRICT",
            name="fk_contributions_bank_account",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_contributions_verified_by",
        ),
        sa.ForeignKeyConstraint(
            ["journal_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_contributions_journal",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_contributions_creator",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_contributions_member_id",
        "contributions",
        ["member_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_contributions_date",
        "contributions",
        [sa.text("contribution_date DESC")],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_contributions_status",
        "contributions",
        ["status"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_contributions_bank_ref",
        "contributions",
        ["bank_reference"],
        unique=False,
        schema="coop",
    )

    # 10. Table: coop.bank_statement_lines
    op.create_table(
        "bank_statement_lines",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("bank_account_id", sa.Uuid(), nullable=True),
        sa.Column("statement_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("bank_reference", sa.String(length=100), nullable=False),
        sa.Column("narrative", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default=sa.text("'UNRECONCILED'"),
            nullable=False,
        ),
        sa.Column("matched_entity_type", sa.String(length=50), nullable=True),
        sa.Column("matched_entity_id", sa.Uuid(), nullable=True),
        sa.Column("reconciled_to_type", sa.String(length=20), nullable=True),
        sa.Column("reconciled_to_id", sa.Uuid(), nullable=True),
        sa.Column("resolved_by_slip", sa.String(length=100), nullable=True),
        sa.Column("reconciled_by", sa.Uuid(), nullable=True),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reconciliation_notes", sa.Text(), nullable=True),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=True),
        sa.Column("reconciled_journal_entry_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bank_statement_lines"),
        sa.UniqueConstraint(
            "journal_entry_id",
            name="uq_bank_statement_lines_journal_entry_id",
        ),
        sa.UniqueConstraint(
            "bank_reference",
            name="uq_bank_statement_lines_bank_reference",
        ),
        sa.CheckConstraint("amount > 0", name="ck_bank_statement_lines_amount"),
        sa.CheckConstraint("amount = round(amount, 2)", name="ck_bank_statement_lines_scale_2"),
        sa.CheckConstraint(
            "status IN ('UNRECONCILED', 'MATCHED', 'SUSPENSE', 'RESOLVED', 'RECONCILED')",
            name="ck_bank_statement_lines_status",
        ),
        sa.CheckConstraint(
            "matched_entity_type IS NULL OR matched_entity_type IN ('CONTRIBUTION', 'RENTAL', 'EXPENSE', 'TRANSFER', 'SUSPENSE', 'MEMBER', 'TENANT')",
            name="ck_bank_statement_lines_matched_type",
        ),
        sa.ForeignKeyConstraint(
            ["bank_account_id"],
            ["coop.bank_accounts.id"],
            ondelete="RESTRICT",
            name="fk_bank_statement_lines_bank_account",
        ),
        sa.ForeignKeyConstraint(
            ["reconciled_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_bank_statement_lines_reconciler",
        ),
        sa.ForeignKeyConstraint(
            ["journal_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_bank_statement_lines_journal",
        ),
        sa.ForeignKeyConstraint(
            ["reconciled_journal_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_bank_statement_lines_reconciled_journal",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_bank_statement_lines_creator",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_bank_statement_lines_bank_account",
        "bank_statement_lines",
        ["bank_account_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_bank_statement_lines_date",
        "bank_statement_lines",
        [sa.text("statement_date DESC")],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_bank_statement_lines_bank_ref",
        "bank_statement_lines",
        ["bank_reference"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_bank_statement_lines_status",
        "bank_statement_lines",
        ["status"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_bank_statement_lines_matched",
        "bank_statement_lines",
        ["matched_entity_type", "matched_entity_id"],
        unique=False,
        schema="coop",
    )

    # 11. Table: coop.expenses
    op.create_table(
        "expenses",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("voucher_number", sa.String(length=50), nullable=True),
        sa.Column("fund_id", sa.Uuid(), nullable=True),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("property_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("vendor", sa.String(length=150), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("receipt_reference", sa.String(length=100), nullable=True),
        sa.Column("receipt_url", sa.String(length=500), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default=sa.text("'DRAFT'"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("submitted_by", sa.Uuid(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disbursed_by", sa.Uuid(), nullable=True),
        sa.Column("disbursed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bank_account_id", sa.Uuid(), nullable=True),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_expenses"),
        sa.UniqueConstraint("voucher_number", name="uq_expenses_voucher_number"),
        sa.UniqueConstraint("journal_entry_id", name="uq_expenses_journal_entry_id"),
        sa.CheckConstraint("amount > 0", name="ck_expenses_amount"),
        sa.CheckConstraint("amount = round(amount, 2)", name="ck_expenses_scale_2"),
        sa.CheckConstraint(
            "category IN ('ADMINISTRATIVE', 'MAINTENANCE', 'UTILITIES', 'SALARY', 'TAX', 'LEGAL', 'CONSTRUCTION', 'OTHER')",
            name="ck_expenses_category",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'DISBURSED', 'REJECTED', 'CANCELLED')",
            name="ck_expenses_status",
        ),
        sa.CheckConstraint(
            "approved_by IS NULL OR approved_by <> created_by",
            name="ck_expenses_no_self_approval",
        ),
        sa.ForeignKeyConstraint(
            ["fund_id"],
            ["coop.funds.id"],
            ondelete="RESTRICT",
            name="fk_expenses_fund_id",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["coop.projects.id"],
            ondelete="RESTRICT",
            name="fk_expenses_project_id",
        ),
        sa.ForeignKeyConstraint(
            ["property_id"],
            ["coop.properties.id"],
            ondelete="RESTRICT",
            name="fk_expenses_property_id",
        ),
        sa.ForeignKeyConstraint(
            ["bank_account_id"],
            ["coop.bank_accounts.id"],
            ondelete="RESTRICT",
            name="fk_expenses_bank_account",
        ),
        sa.ForeignKeyConstraint(
            ["journal_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_expenses_journal",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_expenses_creator",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_expenses_submitter",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_expenses_approver",
        ),
        sa.ForeignKeyConstraint(
            ["disbursed_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_expenses_disburser",
        ),
        schema="coop",
    )
    op.create_index("ix_expenses_fund_id", "expenses", ["fund_id"], unique=False, schema="coop")
    op.create_index(
        "ix_expenses_project_id",
        "expenses",
        ["project_id"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_expenses_property_id",
        "expenses",
        ["property_id"],
        unique=False,
        schema="coop",
    )
    op.create_index("ix_expenses_category", "expenses", ["category"], unique=False, schema="coop")
    op.create_index("ix_expenses_status", "expenses", ["status"], unique=False, schema="coop")
    op.create_index(
        "ix_expenses_date",
        "expenses",
        [sa.text("expense_date DESC")],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_expenses_created_by",
        "expenses",
        ["created_by"],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_expenses_approved_by",
        "expenses",
        ["approved_by"],
        unique=False,
        schema="coop",
    )

    # 12. Table: coop.expense_items
    op.create_table(
        "expense_items",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("expense_id", sa.Uuid(), nullable=False),
        sa.Column("item_description", sa.String(length=255), nullable=False),
        sa.Column(
            "quantity",
            sa.Numeric(precision=10, scale=2),
            server_default=sa.text("1.00"),
            nullable=False,
        ),
        sa.Column("unit_price", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("total_price", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_expense_items"),
        sa.CheckConstraint("quantity > 0", name="ck_expense_items_quantity"),
        sa.CheckConstraint("unit_price >= 0", name="ck_expense_items_unit_price"),
        sa.CheckConstraint("total_price >= 0", name="ck_expense_items_total_price"),
        sa.CheckConstraint(
            "unit_price = round(unit_price, 2)",
            name="ck_expense_items_unit_price_scale_2",
        ),
        sa.CheckConstraint(
            "total_price = round(total_price, 2)",
            name="ck_expense_items_total_price_scale_2",
        ),
        sa.CheckConstraint(
            "total_price = round(quantity * unit_price, 2)",
            name="ck_expense_items_math",
        ),
        sa.ForeignKeyConstraint(
            ["expense_id"],
            ["coop.expenses.id"],
            ondelete="CASCADE",
            name="fk_expense_items_expense_id",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_expense_items_expense_id",
        "expense_items",
        ["expense_id"],
        unique=False,
        schema="coop",
    )


def downgrade() -> None:
    # Drop in strict reverse topological order
    op.drop_table("expense_items", schema="coop")
    op.drop_table("expenses", schema="coop")
    op.drop_table("bank_statement_lines", schema="coop")
    op.drop_table("contributions", schema="coop")
    op.drop_table("rental_income", schema="coop")
    op.drop_table("leases", schema="coop")
    op.drop_table("rental_units", schema="coop")
    op.drop_table("properties", schema="coop")
    op.drop_table("projects", schema="coop")
    op.drop_table("fund_transfers", schema="coop")
    op.drop_table("funds", schema="coop")
    op.drop_table("bank_accounts", schema="coop")
