"""Capability expansion, governance, and capital project accounting.

Revision ID: 20261103_0002
Revises: 20261103_0001
Create Date: 2026-11-03 12:00:00
"""

from collections.abc import Sequence
import uuid
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "20261103_0002"
down_revision: str | None = "20261103_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    schema = "coop" if is_postgres else None
    json_col = JSONB() if is_postgres else sa.JSON()

    users_fk = "coop.users.id" if is_postgres else "users.id"
    members_fk = "coop.members.id" if is_postgres else "members.id"
    bank_accounts_fk = "coop.bank_accounts.id" if is_postgres else "bank_accounts.id"
    properties_fk = "coop.properties.id" if is_postgres else "properties.id"
    rental_units_fk = "coop.rental_units.id" if is_postgres else "rental_units.id"
    leases_fk = "coop.leases.id" if is_postgres else "leases.id"
    expenses_fk = "coop.expenses.id" if is_postgres else "expenses.id"
    journal_entries_fk = "coop.journal_entries.id" if is_postgres else "journal_entries.id"
    projects_fk = "coop.projects.id" if is_postgres else "projects.id"

    # 1. Update coop.users with member_id FK and unique index
    if is_postgres:
        op.add_column("users", sa.Column("member_id", sa.Uuid(), nullable=True), schema="coop")
        op.create_foreign_key(
            "fk_users_member_id_members",
            "users",
            "members",
            ["member_id"],
            ["id"],
            source_schema="coop",
            referent_schema="coop",
            ondelete="RESTRICT",
        )
        op.create_index(
            "uq_users_member_id",
            "users",
            ["member_id"],
            unique=True,
            postgresql_where=sa.text("member_id IS NOT NULL"),
            schema="coop",
        )
    else:
        with op.batch_alter_table("users", schema=schema) as batch_op:
            batch_op.add_column(sa.Column("member_id", sa.Uuid(), nullable=True))
            batch_op.create_foreign_key(
                "fk_users_member_id_members",
                "members",
                ["member_id"],
                ["id"],
                ondelete="RESTRICT",
            )
            batch_op.create_index(
                "uq_users_member_id",
                ["member_id"],
                unique=True,
                sqlite_where=sa.text("member_id IS NOT NULL"),
            )

    # 2. Create coop.member_kyc
    op.create_table(
        "member_kyc",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("member_id", sa.Uuid(), nullable=False),
        sa.Column("id_type", sa.String(length=50), nullable=False),
        sa.Column("id_number", sa.String(length=100), nullable=False),
        sa.Column("id_issue_date", sa.Date(), nullable=True),
        sa.Column("id_expiry_date", sa.Date(), nullable=True),
        sa.Column("id_document_url", sa.String(length=500), nullable=True),
        sa.Column("emergency_contact_name", sa.String(length=150), nullable=False),
        sa.Column("emergency_contact_phone", sa.String(length=50), nullable=False),
        sa.Column("emergency_contact_relationship", sa.String(length=50), nullable=False),
        sa.Column("payout_bank_name", sa.String(length=100), nullable=True),
        sa.Column("payout_account_number", sa.String(length=50), nullable=True),
        sa.Column("payout_account_holder", sa.String(length=150), nullable=True),
        sa.Column("verification_status", sa.String(length=30), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("verified_by", sa.Uuid(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["member_id"], [members_fk], ondelete="RESTRICT", name="fk_member_kyc_member_id"),
        sa.ForeignKeyConstraint(["verified_by"], [users_fk], ondelete="RESTRICT", name="fk_member_kyc_verified_by"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("member_id", name="uq_member_kyc_member"),
        sa.CheckConstraint("id_type IN ('NATIONAL_ID', 'KEBELE_ID', 'PASSPORT', 'DRIVERS_LICENSE')", name="ck_member_kyc_id_type"),
        sa.CheckConstraint("verification_status IN ('PENDING', 'VERIFIED', 'REJECTED')", name="ck_member_kyc_status"),
        schema=schema,
    )
    op.create_index("ix_member_kyc_status", "member_kyc", ["verification_status"], schema=schema)

    # 3. Create coop.contribution_schedules
    op.create_table(
        "contribution_schedules",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("cycle_index", sa.Integer(), nullable=False),
        sa.Column("cycle_label", sa.String(length=50), nullable=False),
        sa.Column("period_start_date", sa.Date(), nullable=False),
        sa.Column("period_end_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("grace_period_days", sa.Integer(), server_default=sa.text("15"), nullable=False),
        sa.Column("equity_amount", sa.Numeric(precision=15, scale=2), server_default=sa.text("300.00"), nullable=False),
        sa.Column("operating_amount", sa.Numeric(precision=15, scale=2), server_default=sa.text("50.00"), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=15, scale=2), server_default=sa.text("350.00"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true") if is_postgres else sa.text("1"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_contribution_schedules_created_by"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fiscal_year", "cycle_index", name="uq_contribution_schedules_cycle"),
        sa.CheckConstraint("equity_amount >= 0 AND operating_amount >= 0 AND total_amount = equity_amount + operating_amount", name="ck_schedules_positive"),
        schema=schema,
    )
    op.create_index("ix_contribution_schedules_due", "contribution_schedules", ["due_date"], schema=schema)

    # 4. Update coop.contributions with schedule_id, receipt_hash, receipt_payload
    schedules_fk = "coop.contribution_schedules.id" if is_postgres else "contribution_schedules.id"
    if is_postgres:
        op.add_column("contributions", sa.Column("schedule_id", sa.Uuid(), nullable=True), schema="coop")
        op.add_column("contributions", sa.Column("receipt_hash", sa.String(length=64), nullable=True), schema="coop")
        op.add_column("contributions", sa.Column("receipt_payload", sa.Text(), nullable=True), schema="coop")
        op.add_column("contributions", sa.Column("qr_payload", sa.Text(), nullable=True), schema="coop")
        op.create_foreign_key(
            "fk_contributions_schedule_id",
            "contributions",
            "contribution_schedules",
            ["schedule_id"],
            ["id"],
            source_schema="coop",
            referent_schema="coop",
            ondelete="RESTRICT",
        )
        op.create_index(
            "uq_contributions_receipt_number",
            "contributions",
            ["receipt_number"],
            unique=True,
            postgresql_where=sa.text("receipt_number IS NOT NULL"),
            schema="coop",
        )
    else:
        with op.batch_alter_table("contributions", schema=schema) as batch_op:
            batch_op.add_column(sa.Column("schedule_id", sa.Uuid(), nullable=True))
            batch_op.add_column(sa.Column("receipt_hash", sa.String(length=64), nullable=True))
            batch_op.add_column(sa.Column("receipt_payload", sa.Text(), nullable=True))
            batch_op.add_column(sa.Column("qr_payload", sa.Text(), nullable=True))
            batch_op.create_foreign_key(
                "fk_contributions_schedule_id",
                "contribution_schedules",
                ["schedule_id"],
                ["id"],
                ondelete="RESTRICT",
            )
            batch_op.create_index(
                "uq_contributions_receipt_number",
                ["receipt_number"],
                unique=True,
                sqlite_where=sa.text("receipt_number IS NOT NULL"),
            )

    # 5. Create coop.bank_statement_batches
    op.create_table(
        "bank_statement_batches",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("bank_account_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("file_format", sa.String(length=20), nullable=False),
        sa.Column("statement_start_date", sa.Date(), nullable=False),
        sa.Column("statement_end_date", sa.Date(), nullable=False),
        sa.Column("opening_balance", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("closing_balance", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("total_lines", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("matched_lines", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("suspense_lines", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'UPLOADED'"), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["bank_account_id"], [bank_accounts_fk], ondelete="RESTRICT", name="fk_bank_batches_account"),
        sa.ForeignKeyConstraint(["uploaded_by"], [users_fk], ondelete="RESTRICT", name="fk_bank_batches_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bank_account_id", "file_hash", name="uq_bank_batches_hash"),
        sa.CheckConstraint("file_format IN ('CSV', 'XLSX', 'MT940', 'CAMT053')", name="ck_bank_batches_format"),
        sa.CheckConstraint("status IN ('UPLOADED', 'PARSED', 'MATCHING', 'RECONCILED')", name="ck_bank_batches_status"),
        schema=schema,
    )

    # 6. Update coop.bank_statement_lines
    batches_fk = "coop.bank_statement_batches.id" if is_postgres else "bank_statement_batches.id"
    if is_postgres:
        op.add_column("bank_statement_lines", sa.Column("batch_id", sa.Uuid(), nullable=True), schema="coop")
        op.add_column("bank_statement_lines", sa.Column("match_confidence", sa.Numeric(precision=5, scale=2), nullable=True), schema="coop")
        op.add_column("bank_statement_lines", sa.Column("match_rule_applied", sa.String(length=50), nullable=True), schema="coop")
        op.add_column("bank_statement_lines", sa.Column("suggested_entity_type", sa.String(length=50), nullable=True), schema="coop")
        op.add_column("bank_statement_lines", sa.Column("suggested_entity_id", sa.Uuid(), nullable=True), schema="coop")
        op.create_foreign_key(
            "fk_bank_statement_lines_batch_id",
            "bank_statement_lines",
            "bank_statement_batches",
            ["batch_id"],
            ["id"],
            source_schema="coop",
            referent_schema="coop",
            ondelete="RESTRICT",
        )
    else:
        with op.batch_alter_table("bank_statement_lines", schema=schema) as batch_op:
            batch_op.add_column(sa.Column("batch_id", sa.Uuid(), nullable=True))
            batch_op.add_column(sa.Column("match_confidence", sa.Numeric(precision=5, scale=2), nullable=True))
            batch_op.add_column(sa.Column("match_rule_applied", sa.String(length=50), nullable=True))
            batch_op.add_column(sa.Column("suggested_entity_type", sa.String(length=50), nullable=True))
            batch_op.add_column(sa.Column("suggested_entity_id", sa.Uuid(), nullable=True))
            batch_op.create_foreign_key(
                "fk_bank_statement_lines_batch_id",
                "bank_statement_batches",
                ["batch_id"],
                ["id"],
                ondelete="RESTRICT",
            )

    # 7. Create coop.bank_statement_splits
    lines_fk = "coop.bank_statement_lines.id" if is_postgres else "bank_statement_lines.id"
    op.create_table(
        "bank_statement_splits",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("statement_line_id", sa.Uuid(), nullable=False),
        sa.Column("split_index", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("target_type", sa.String(length=50), nullable=False),
        sa.Column("target_entity_id", sa.Uuid(), nullable=True),
        sa.Column("period_label", sa.String(length=50), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["statement_line_id"], [lines_fk], ondelete="RESTRICT", name="fk_bank_splits_line"),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_bank_splits_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("statement_line_id", "split_index", name="uq_bank_splits_line_idx"),
        sa.CheckConstraint("amount > 0 AND amount = round(amount, 2)", name="ck_bank_splits_amount"),
        sa.CheckConstraint("target_type IN ('MEMBER_CONTRIBUTION', 'COMMERCIAL_RENT', 'OPERATING_INCOME', 'SUSPENSE_REMAINDER')", name="ck_bank_splits_type"),
        schema=schema,
    )

    # 8. Update coop.leases
    if is_postgres:
        op.add_column("leases", sa.Column("lease_number", sa.String(length=50), server_default=sa.text("'LSE-0000'"), nullable=False), schema="coop")
        op.add_column("leases", sa.Column("annual_escalation_pct", sa.Numeric(precision=5, scale=2), server_default=sa.text("0.00"), nullable=False), schema="coop")
        op.add_column("leases", sa.Column("next_escalation_date", sa.Date(), nullable=True), schema="coop")
        op.add_column("leases", sa.Column("security_deposit_status", sa.String(length=30), server_default=sa.text("'NOT_PAID'"), nullable=False), schema="coop")
        op.add_column("leases", sa.Column("security_deposit_journal_id", sa.Uuid(), nullable=True), schema="coop")
        op.create_foreign_key(
            "fk_leases_deposit_journal_id",
            "leases",
            "journal_entries",
            ["security_deposit_journal_id"],
            ["id"],
            source_schema="coop",
            referent_schema="coop",
            ondelete="RESTRICT",
        )
    else:
        with op.batch_alter_table("leases", schema=schema) as batch_op:
            batch_op.add_column(sa.Column("lease_number", sa.String(length=50), server_default="LSE-0000", nullable=False))
            batch_op.add_column(sa.Column("annual_escalation_pct", sa.Numeric(precision=5, scale=2), server_default="0.00", nullable=False))
            batch_op.add_column(sa.Column("next_escalation_date", sa.Date(), nullable=True))
            batch_op.add_column(sa.Column("security_deposit_status", sa.String(length=30), server_default="NOT_PAID", nullable=False))
            batch_op.add_column(sa.Column("security_deposit_journal_id", sa.Uuid(), nullable=True))
            batch_op.create_foreign_key(
                "fk_leases_deposit_journal_id",
                "journal_entries",
                ["security_deposit_journal_id"],
                ["id"],
                ondelete="RESTRICT",
            )

    # 9. Create coop.rent_invoices
    op.create_table(
        "rent_invoices",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("invoice_number", sa.String(length=50), nullable=False),
        sa.Column("lease_id", sa.Uuid(), nullable=False),
        sa.Column("rental_unit_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("period_label", sa.String(length=50), nullable=False),
        sa.Column("rent_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'ISSUED'"), nullable=False),
        sa.Column("paid_amount", sa.Numeric(precision=15, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["lease_id"], [leases_fk], ondelete="RESTRICT", name="fk_rent_invoices_lease"),
        sa.ForeignKeyConstraint(["rental_unit_id"], [rental_units_fk], ondelete="RESTRICT", name="fk_rent_invoices_unit"),
        sa.ForeignKeyConstraint(["property_id"], [properties_fk], ondelete="RESTRICT", name="fk_rent_invoices_prop"),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_rent_invoices_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invoice_number", name="uq_rent_invoices_number"),
        sa.CheckConstraint("rent_amount > 0 AND rent_amount = round(rent_amount, 2)", name="ck_rent_invoices_amount"),
        sa.CheckConstraint("paid_amount >= 0 AND paid_amount <= rent_amount", name="ck_rent_invoices_paid_bounds"),
        sa.CheckConstraint("status IN ('ISSUED', 'PARTIALLY_PAID', 'PAID', 'OVERDUE', 'CANCELLED')", name="ck_rent_invoices_status"),
        schema=schema,
    )
    op.create_index("ix_rent_invoices_lease", "rent_invoices", ["lease_id"], schema=schema)
    op.create_index("ix_rent_invoices_status", "rent_invoices", ["status"], schema=schema)

    # 10. Create coop.maintenance_work_orders
    op.create_table(
        "maintenance_work_orders",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("work_order_number", sa.String(length=50), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("rental_unit_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("priority", sa.String(length=20), server_default=sa.text("'MEDIUM'"), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'REPORTED'"), nullable=False),
        sa.Column("estimated_cost", sa.Numeric(precision=15, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("actual_cost", sa.Numeric(precision=15, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("contractor_name", sa.String(length=150), nullable=True),
        sa.Column("contractor_phone", sa.String(length=50), nullable=True),
        sa.Column("expense_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["property_id"], [properties_fk], ondelete="RESTRICT", name="fk_work_orders_property"),
        sa.ForeignKeyConstraint(["rental_unit_id"], [rental_units_fk], ondelete="RESTRICT", name="fk_work_orders_unit"),
        sa.ForeignKeyConstraint(["expense_id"], [expenses_fk], ondelete="RESTRICT", name="fk_work_orders_expense"),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_work_orders_creator"),
        sa.ForeignKeyConstraint(["approved_by"], [users_fk], ondelete="RESTRICT", name="fk_work_orders_approver"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("work_order_number", name="uq_work_orders_number"),
        sa.CheckConstraint("category IN ('PLUMBING', 'ELECTRICAL', 'STRUCTURAL', 'HVAC', 'PAINTING', 'CLEANING', 'OTHER')", name="ck_work_orders_category"),
        sa.CheckConstraint("priority IN ('LOW', 'MEDIUM', 'HIGH', 'EMERGENCY')", name="ck_work_orders_priority"),
        sa.CheckConstraint("status IN ('REPORTED', 'APPROVED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')", name="ck_work_orders_status"),
        sa.CheckConstraint("estimated_cost >= 0", name="ck_work_orders_est_cost"),
        sa.CheckConstraint("actual_cost >= 0", name="ck_work_orders_act_cost"),
        schema=schema,
    )
    op.create_index("ix_work_orders_property", "maintenance_work_orders", ["property_id"], schema=schema)
    op.create_index("ix_work_orders_status", "maintenance_work_orders", ["status"], schema=schema)

    # 11. Create coop.project_phases
    op.create_table(
        "project_phases",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("phase_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("budget", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("spent", sa.Numeric(precision=15, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("target_completion_date", sa.Date(), nullable=True),
        sa.Column("actual_completion_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'NOT_STARTED'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], [projects_fk], ondelete="RESTRICT", name="fk_project_phases_project"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "phase_number", name="uq_project_phases_order"),
        sa.CheckConstraint("budget >= 0 AND budget = round(budget, 2)", name="ck_project_phases_budget"),
        sa.CheckConstraint("spent >= 0 AND spent = round(spent, 2)", name="ck_project_phases_spent"),
        sa.CheckConstraint("status IN ('NOT_STARTED', 'IN_PROGRESS', 'COMPLETED', 'SUSPENDED')", name="ck_project_phases_status"),
        schema=schema,
    )

    # 12. Create coop.contractor_contracts
    phases_fk = "coop.project_phases.id" if is_postgres else "project_phases.id"
    op.create_table(
        "contractor_contracts",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("phase_id", sa.Uuid(), nullable=True),
        sa.Column("contract_number", sa.String(length=50), nullable=False),
        sa.Column("contractor_name", sa.String(length=150), nullable=False),
        sa.Column("contractor_tin", sa.String(length=50), nullable=False),
        sa.Column("contractor_phone", sa.String(length=50), nullable=False),
        sa.Column("scope_of_work", sa.Text(), nullable=False),
        sa.Column("total_contract_value", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("retention_pct", sa.Numeric(precision=5, scale=2), server_default=sa.text("5.00"), nullable=False),
        sa.Column("signed_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'ACTIVE'"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], [projects_fk], ondelete="RESTRICT", name="fk_contractor_contracts_project"),
        sa.ForeignKeyConstraint(["phase_id"], [phases_fk], ondelete="RESTRICT", name="fk_contractor_contracts_phase"),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_contractor_contracts_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("contract_number", name="uq_contractor_contracts_number"),
        sa.CheckConstraint("total_contract_value > 0", name="ck_contractor_contracts_value"),
        sa.CheckConstraint("retention_pct >= 0 AND retention_pct <= 20", name="ck_contractor_contracts_retention"),
        sa.CheckConstraint("status IN ('ACTIVE', 'COMPLETED', 'TERMINATED')", name="ck_contractor_contracts_status"),
        schema=schema,
    )

    # 13. Create coop.project_milestones
    contracts_fk = "coop.contractor_contracts.id" if is_postgres else "contractor_contracts.id"
    op.create_table(
        "project_milestones",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("contract_id", sa.Uuid(), nullable=False),
        sa.Column("milestone_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("deliverable_description", sa.Text(), nullable=False),
        sa.Column("gross_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("retention_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("net_payable_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("engineer_certificate_ref", sa.String(length=100), nullable=True),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("certified_by", sa.String(length=150), nullable=True),
        sa.Column("certified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("expense_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["contract_id"], [contracts_fk], ondelete="RESTRICT", name="fk_project_milestones_contract"),
        sa.ForeignKeyConstraint(["approved_by"], [users_fk], ondelete="RESTRICT", name="fk_project_milestones_approver"),
        sa.ForeignKeyConstraint(["expense_id"], [expenses_fk], ondelete="RESTRICT", name="fk_project_milestones_expense"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("contract_id", "milestone_number", name="uq_contract_milestones_order"),
        sa.CheckConstraint("gross_amount > 0", name="ck_milestones_gross_pos"),
        sa.CheckConstraint("retention_amount >= 0", name="ck_milestones_retention_pos"),
        sa.CheckConstraint("net_payable_amount > 0", name="ck_milestones_net_pos"),
        sa.CheckConstraint("net_payable_amount = gross_amount - retention_amount", name="ck_milestones_math"),
        sa.CheckConstraint("status IN ('PENDING', 'CERTIFIED', 'APPROVED', 'DISBURSED')", name="ck_milestones_status"),
        schema=schema,
    )

    # 14. Create coop.contractor_retentions
    milestones_fk = "coop.project_milestones.id" if is_postgres else "project_milestones.id"
    op.create_table(
        "contractor_retentions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("contract_id", sa.Uuid(), nullable=False),
        sa.Column("milestone_id", sa.Uuid(), nullable=False),
        sa.Column("retention_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("defect_liability_period_months", sa.Integer(), server_default=sa.text("12"), nullable=False),
        sa.Column("release_due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'HELD'"), nullable=False),
        sa.Column("release_expense_id", sa.Uuid(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["contract_id"], [contracts_fk], ondelete="RESTRICT", name="fk_contractor_retentions_contract"),
        sa.ForeignKeyConstraint(["milestone_id"], [milestones_fk], ondelete="RESTRICT", name="fk_contractor_retentions_milestone"),
        sa.ForeignKeyConstraint(["release_expense_id"], [expenses_fk], ondelete="RESTRICT", name="fk_contractor_retentions_expense"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("retention_amount > 0", name="ck_retentions_amount_pos"),
        sa.CheckConstraint("status IN ('HELD', 'RELEASED', 'FORFEITED')", name="ck_retentions_status"),
        schema=schema,
    )

    # 15. Create coop.approval_policies
    policies_table = op.create_table(
        "approval_policies",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("transaction_category", sa.String(length=50), nullable=False),
        sa.Column("min_amount", sa.Numeric(precision=15, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("max_amount", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("required_role_level_1", sa.String(length=20), nullable=False),
        sa.Column("required_role_level_2", sa.String(length=20), nullable=True),
        sa.Column("requires_dual_approval", sa.Boolean(), server_default=sa.text("false") if is_postgres else sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true") if is_postgres else sa.text("1"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_approval_policies_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("transaction_category IN ('EXPENSE', 'SETTLEMENT', 'FUND_TRANSFER', 'CONTRACT_MILESTONE')", name="ck_approval_policies_category"),
        schema=schema,
    )

    # 16. Create coop.approval_requests
    policies_fk = "coop.approval_policies.id" if is_postgres else "approval_policies.id"
    op.create_table(
        "approval_requests",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("policy_id", sa.Uuid(), nullable=False),
        sa.Column("current_status", sa.String(length=30), server_default=sa.text("'PENDING_L1'"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("l1_approver_id", sa.Uuid(), nullable=True),
        sa.Column("l1_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("l1_notes", sa.Text(), nullable=True),
        sa.Column("l2_approver_id", sa.Uuid(), nullable=True),
        sa.Column("l2_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("l2_notes", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["policy_id"], [policies_fk], ondelete="RESTRICT", name="fk_approval_requests_policy"),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_approval_requests_creator"),
        sa.ForeignKeyConstraint(["l1_approver_id"], [users_fk], ondelete="RESTRICT", name="fk_approval_requests_l1"),
        sa.ForeignKeyConstraint(["l2_approver_id"], [users_fk], ondelete="RESTRICT", name="fk_approval_requests_l2"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("current_status IN ('PENDING_L1', 'PENDING_L2', 'APPROVED', 'REJECTED', 'CANCELLED')", name="ck_approval_requests_status"),
        sa.CheckConstraint("l1_approver_id IS NULL OR l1_approver_id <> created_by", name="ck_approval_no_self_l1"),
        sa.CheckConstraint("l2_approver_id IS NULL OR l2_approver_id <> created_by", name="ck_approval_no_self_l2"),
        sa.CheckConstraint("l2_approver_id IS NULL OR l2_approver_id <> l1_approver_id", name="ck_approval_distinct_approvers"),
        schema=schema,
    )
    op.create_index("ix_approval_requests_entity", "approval_requests", ["entity_type", "entity_id"], schema=schema)
    op.create_index("ix_approval_requests_status", "approval_requests", ["current_status"], schema=schema)

    # 17. Create coop.board_meetings
    op.create_table(
        "board_meetings",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("meeting_number", sa.String(length=50), nullable=False),
        sa.Column("meeting_date", sa.Date(), nullable=False),
        sa.Column("meeting_type", sa.String(length=50), nullable=False),
        sa.Column("location", sa.String(length=200), server_default=sa.text("'Cooperative Headquarters, Addis Ababa'"), nullable=False),
        sa.Column("total_eligible_members", sa.Integer(), nullable=False),
        sa.Column("members_present_count", sa.Integer(), nullable=False),
        sa.Column("quorum_percentage", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("is_quorum_met", sa.Boolean(), nullable=False),
        sa.Column("agenda", sa.Text(), nullable=False),
        sa.Column("meeting_minutes", sa.Text(), nullable=False),
        sa.Column("presided_by", sa.String(length=150), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_board_meetings_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("meeting_number", name="uq_board_meetings_number"),
        sa.CheckConstraint("meeting_type IN ('REGULAR_BOARD', 'EXTRAORDINARY_BOARD', 'ANNUAL_GENERAL_ASSEMBLY')", name="ck_board_meetings_type"),
        sa.CheckConstraint("status IN ('DRAFT', 'APPROVED', 'PUBLISHED')", name="ck_board_meetings_status"),
        schema=schema,
    )

    # 18. Create coop.board_resolutions
    meetings_fk = "coop.board_meetings.id" if is_postgres else "board_meetings.id"
    op.create_table(
        "board_resolutions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("meeting_id", sa.Uuid(), nullable=False),
        sa.Column("resolution_number", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("resolution_text", sa.Text(), nullable=False),
        sa.Column("votes_in_favor", sa.Integer(), nullable=False),
        sa.Column("votes_against", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("votes_abstained", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'ADOPTED'"), nullable=False),
        sa.Column("signatories", json_col, nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["meeting_id"], [meetings_fk], ondelete="RESTRICT", name="fk_board_resolutions_meeting"),
        sa.ForeignKeyConstraint(["created_by"], [users_fk], ondelete="RESTRICT", name="fk_board_resolutions_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("resolution_number", name="uq_board_resolutions_number"),
        sa.CheckConstraint("category IN ('POLICY_AMENDMENT', 'BUDGET_APPROVAL', 'SETTLEMENT_AUTHORIZATION', 'CAPITAL_PROJECT', 'UBR_RESOLUTION', 'OFFICER_APPOINTMENT')", name="ck_board_resolutions_category"),
        sa.CheckConstraint("status IN ('PROPOSED', 'ADOPTED', 'REJECTED', 'RESCINDED')", name="ck_board_resolutions_status"),
        sa.CheckConstraint("votes_in_favor >= 0 AND votes_against >= 0 AND votes_abstained >= 0", name="ck_board_resolutions_votes"),
        schema=schema,
    )
    op.create_index("ix_resolutions_category", "board_resolutions", ["category"], schema=schema)
    op.create_index("ix_resolutions_effective", "board_resolutions", ["effective_date"], schema=schema)

    # 19. Create coop.document_vault
    op.create_table(
        "document_vault",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("entity_type", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("encryption_algorithm", sa.String(length=30), server_default=sa.text("'AES-256-GCM'"), nullable=False),
        sa.Column("storage_path", sa.String(length=500), nullable=False),
        sa.Column("is_confidential", sa.Boolean(), server_default=sa.text("true") if is_postgres else sa.text("1"), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["uploaded_by"], [users_fk], ondelete="RESTRICT", name="fk_document_vault_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_document_vault_size"),
        sa.CheckConstraint("entity_type IN ('BOARD_RESOLUTION', 'MEETING_MINUTES', 'LEASE_AGREEMENT', 'CONTRACTOR_CONTRACT', 'MEMBER_KYC', 'AUDIT_REPORT')", name="ck_document_vault_type"),
        schema=schema,
    )
    op.create_index("ix_document_vault_entity", "document_vault", ["entity_type", "entity_id"], schema=schema)


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    schema = "coop" if is_postgres else None

    # Drop tables in reverse topological order
    op.drop_table("document_vault", schema=schema)
    op.drop_table("board_resolutions", schema=schema)
    op.drop_table("board_meetings", schema=schema)
    op.drop_table("approval_requests", schema=schema)
    op.drop_table("approval_policies", schema=schema)
    op.drop_table("contractor_retentions", schema=schema)
    op.drop_table("project_milestones", schema=schema)
    op.drop_table("contractor_contracts", schema=schema)
    op.drop_table("project_phases", schema=schema)
    op.drop_table("maintenance_work_orders", schema=schema)
    op.drop_table("rent_invoices", schema=schema)

    # Revert leases alterations
    if is_postgres:
        op.drop_constraint("fk_leases_deposit_journal_id", "leases", schema="coop", type_="foreignkey")
        op.drop_column("leases", "security_deposit_journal_id", schema="coop")
        op.drop_column("leases", "security_deposit_status", schema="coop")
        op.drop_column("leases", "next_escalation_date", schema="coop")
        op.drop_column("leases", "annual_escalation_pct", schema="coop")
        op.drop_column("leases", "lease_number", schema="coop")
    else:
        with op.batch_alter_table("leases", schema=schema) as batch_op:
            batch_op.drop_constraint("fk_leases_deposit_journal_id", type_="foreignkey")
            batch_op.drop_column("security_deposit_journal_id")
            batch_op.drop_column("security_deposit_status")
            batch_op.drop_column("next_escalation_date")
            batch_op.drop_column("annual_escalation_pct")
            batch_op.drop_column("lease_number")

    op.drop_table("bank_statement_splits", schema=schema)

    # Revert bank_statement_lines alterations
    if is_postgres:
        op.drop_constraint("fk_bank_statement_lines_batch_id", "bank_statement_lines", schema="coop", type_="foreignkey")
        op.drop_column("bank_statement_lines", "suggested_entity_id", schema="coop")
        op.drop_column("bank_statement_lines", "suggested_entity_type", schema="coop")
        op.drop_column("bank_statement_lines", "match_rule_applied", schema="coop")
        op.drop_column("bank_statement_lines", "match_confidence", schema="coop")
        op.drop_column("bank_statement_lines", "batch_id", schema="coop")
    else:
        with op.batch_alter_table("bank_statement_lines", schema=schema) as batch_op:
            batch_op.drop_constraint("fk_bank_statement_lines_batch_id", type_="foreignkey")
            batch_op.drop_column("suggested_entity_id")
            batch_op.drop_column("suggested_entity_type")
            batch_op.drop_column("match_rule_applied")
            batch_op.drop_column("match_confidence")
            batch_op.drop_column("batch_id")

    op.drop_table("bank_statement_batches", schema=schema)

    # Revert contributions alterations
    if is_postgres:
        op.drop_index("uq_contributions_receipt_number", table_name="contributions", schema="coop")
        op.drop_constraint("fk_contributions_schedule_id", "contributions", schema="coop", type_="foreignkey")
        op.drop_column("contributions", "qr_payload", schema="coop")
        op.drop_column("contributions", "receipt_payload", schema="coop")
        op.drop_column("contributions", "receipt_hash", schema="coop")
        op.drop_column("contributions", "schedule_id", schema="coop")
    else:
        with op.batch_alter_table("contributions", schema=schema) as batch_op:
            batch_op.drop_index("uq_contributions_receipt_number")
            batch_op.drop_constraint("fk_contributions_schedule_id", type_="foreignkey")
            batch_op.drop_column("qr_payload")
            batch_op.drop_column("receipt_payload")
            batch_op.drop_column("receipt_hash")
            batch_op.drop_column("schedule_id")

    op.drop_table("contribution_schedules", schema=schema)
    op.drop_table("member_kyc", schema=schema)

    # Revert users alterations
    if is_postgres:
        op.drop_index("uq_users_member_id", table_name="users", schema="coop")
        op.drop_constraint("fk_users_member_id_members", "users", schema="coop", type_="foreignkey")
        op.drop_column("users", "member_id", schema="coop")
    else:
        with op.batch_alter_table("users", schema=schema) as batch_op:
            batch_op.drop_index("uq_users_member_id")
            batch_op.drop_constraint("fk_users_member_id_members", type_="foreignkey")
            batch_op.drop_column("member_id")
