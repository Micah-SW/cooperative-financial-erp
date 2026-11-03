"""Create double-entry ledger schema, tables, constraints, and immutability triggers.

Revision ID: 20261026_0001
Revises: 20261025_0001
Create Date: 2026-10-26 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261026_0001"
down_revision: str | None = "20261025_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Table: coop.accounts
    op.create_table(
        "accounts",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("account_type", sa.String(length=20), nullable=False),
        sa.Column("normal_balance", sa.String(length=10), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_accounts"),
        sa.UniqueConstraint("code", name="uq_accounts_code"),
        sa.CheckConstraint(
            "account_type IN ('ASSET', 'LIABILITY', 'EQUITY', 'REVENUE', 'EXPENSE')",
            name="ck_accounts_type",
        ),
        sa.CheckConstraint(
            "normal_balance IN ('DEBIT', 'CREDIT')",
            name="ck_accounts_normal_balance",
        ),
        schema="coop",
    )
    op.create_index("ix_accounts_code", "accounts", ["code"], unique=False, schema="coop")
    op.create_index("ix_accounts_account_type", "accounts", ["account_type"], unique=False, schema="coop")
    op.create_index("ix_accounts_is_active", "accounts", ["is_active"], unique=False, schema="coop")

    # 2. Table: coop.journal_entries
    op.create_table(
        "journal_entries",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column(
            "posted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("entry_type", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("reversal_of_entry_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_journal_entries"),
        sa.UniqueConstraint("idempotency_key", name="uq_journal_entries_idempotency_key"),
        sa.CheckConstraint(
            "reversal_of_entry_id IS NULL OR reversal_of_entry_id <> id",
            name="ck_journal_entries_no_self_reversal",
        ),
        sa.ForeignKeyConstraint(
            ["reversal_of_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_journal_entries_reversal_of_journal_entries",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_journal_entries_created_by_users",
        ),
        schema="coop",
    )
    op.create_index(
        "ix_journal_entries_entry_date",
        "journal_entries",
        [sa.text("entry_date DESC")],
        unique=False,
        schema="coop",
    )
    op.create_index(
        "ix_journal_entries_posted_at",
        "journal_entries",
        [sa.text("posted_at DESC")],
        unique=False,
        schema="coop",
    )
    op.create_index("ix_journal_entries_source", "journal_entries", ["source_type", "source_id"], unique=False, schema="coop")
    op.create_index("ix_journal_entries_entry_type", "journal_entries", ["entry_type"], unique=False, schema="coop")
    op.create_index("ix_journal_entries_created_by", "journal_entries", ["created_by"], unique=False, schema="coop")

    # Partial unique index for reversals
    op.create_index(
        "uq_journal_entries_reversal_of",
        "journal_entries",
        ["reversal_of_entry_id"],
        unique=True,
        postgresql_where=sa.text("reversal_of_entry_id IS NOT NULL"),
        sqlite_where=sa.text("reversal_of_entry_id IS NOT NULL"),
        schema="coop",
    )

    # 3. Table: coop.journal_entry_lines
    op.create_table(
        "journal_entry_lines",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("fund_id", sa.Uuid(), nullable=True),
        sa.Column("member_id", sa.Uuid(), nullable=True),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("bank_account_id", sa.Uuid(), nullable=True),
        sa.Column(
            "debit_amount",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column(
            "credit_amount",
            sa.Numeric(precision=15, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_journal_entry_lines"),
        sa.UniqueConstraint(
            "journal_entry_id", "line_no",
            name="uq_journal_entry_lines_entry_line_no",
        ),
        sa.CheckConstraint("line_no > 0", name="ck_journal_entry_lines_line_no_positive"),
        sa.CheckConstraint("debit_amount >= 0", name="ck_journal_entry_lines_debit_non_negative"),
        sa.CheckConstraint("credit_amount >= 0", name="ck_journal_entry_lines_credit_non_negative"),
        sa.CheckConstraint(
            "(debit_amount > 0 AND credit_amount = 0) OR (credit_amount > 0 AND debit_amount = 0)",
            name="ck_journal_entry_lines_one_sided_positive",
        ),
        sa.CheckConstraint(
            "debit_amount = round(debit_amount, 2) AND credit_amount = round(credit_amount, 2)",
            name="ck_journal_entry_lines_scale_2",
        ),
        sa.ForeignKeyConstraint(
            ["journal_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_journal_entry_lines_entry_id_entries",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["coop.accounts.id"],
            ondelete="RESTRICT",
            name="fk_journal_entry_lines_account_id_accounts",
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["coop.members.id"],
            ondelete="RESTRICT",
            name="fk_journal_entry_lines_member_id_members",
        ),
        schema="coop",
    )
    op.create_index("ix_journal_entry_lines_entry_id", "journal_entry_lines", ["journal_entry_id"], unique=False, schema="coop")
    op.create_index("ix_journal_entry_lines_account_id", "journal_entry_lines", ["account_id"], unique=False, schema="coop")
    op.create_index("ix_journal_entry_lines_member_id", "journal_entry_lines", ["member_id"], unique=False, schema="coop")
    op.create_index("ix_journal_entry_lines_fund_id", "journal_entry_lines", ["fund_id"], unique=False, schema="coop")
    op.create_index("ix_journal_entry_lines_project_id", "journal_entry_lines", ["project_id"], unique=False, schema="coop")
    op.create_index("ix_journal_entry_lines_bank_account_id", "journal_entry_lines", ["bank_account_id"], unique=False, schema="coop")
    op.create_index("ix_journal_entry_lines_account_entry", "journal_entry_lines", ["account_id", "journal_entry_id"], unique=False, schema="coop")

    # 4. Table: coop.member_settlements
    op.create_table(
        "member_settlements",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
            nullable=False,
        ),
        sa.Column("member_id", sa.Uuid(), nullable=False),
        sa.Column("settlement_type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("total_approved_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(precision=15, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("waiting_period_end_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disbursed_by", sa.Uuid(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("journal_entry_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_member_settlements"),
        sa.UniqueConstraint("journal_entry_id", name="uq_member_settlements_journal_entry_id"),
        sa.CheckConstraint(
            "status IN ('OPEN', 'PENDING_APPROVAL', 'APPROVED', 'PARTIALLY_PAID', 'PAID', 'CANCELLED')",
            name="ck_member_settlements_status",
        ),
        sa.CheckConstraint(
            "settlement_type IN ('EXIT_SETTLEMENT', 'PARTIAL_WITHDRAWAL')",
            name="ck_member_settlements_type",
        ),
        sa.CheckConstraint("total_approved_amount >= 0", name="ck_member_settlements_approved_amount_positive"),
        sa.CheckConstraint("paid_amount >= 0 AND paid_amount <= total_approved_amount", name="ck_member_settlements_paid_amount_bounds"),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["coop.members.id"],
            ondelete="RESTRICT",
            name="fk_member_settlements_member_id_members",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_member_settlements_created_by_users",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_member_settlements_approved_by_users",
        ),
        sa.ForeignKeyConstraint(
            ["disbursed_by"],
            ["coop.users.id"],
            ondelete="RESTRICT",
            name="fk_member_settlements_disbursed_by_users",
        ),
        sa.ForeignKeyConstraint(
            ["journal_entry_id"],
            ["coop.journal_entries.id"],
            ondelete="RESTRICT",
            name="fk_member_settlements_journal_entry_id_entries",
        ),
        schema="coop",
    )
    op.create_index("ix_member_settlements_member_id", "member_settlements", ["member_id"], unique=False, schema="coop")
    op.create_index("ix_member_settlements_status", "member_settlements", ["status"], unique=False, schema="coop")
    op.create_index("ix_member_settlements_created_at", "member_settlements", ["created_at"], unique=False, schema="coop")

    # 5. PostgreSQL Specific Triggers
    if is_postgres:
        # Immutability triggers (reusing coop.prevent_ledger_mutation())
        op.execute("""
            CREATE TRIGGER trg_immutable_journal_entries
                BEFORE UPDATE OR DELETE ON coop.journal_entries
                FOR EACH ROW EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)
        op.execute("""
            CREATE TRIGGER trg_truncate_journal_entries
                BEFORE TRUNCATE ON coop.journal_entries
                FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)
        op.execute("""
            CREATE TRIGGER trg_immutable_journal_entry_lines
                BEFORE UPDATE OR DELETE ON coop.journal_entry_lines
                FOR EACH ROW EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)
        op.execute("""
            CREATE TRIGGER trg_truncate_journal_entry_lines
                BEFORE TRUNCATE ON coop.journal_entry_lines
                FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)

        # Balance check trigger function
        op.execute("""
            CREATE OR REPLACE FUNCTION coop.check_journal_entry_balanced()
            RETURNS TRIGGER AS $$
            DECLARE
                v_entry_id UUID;
                v_total_debits NUMERIC(15, 2);
                v_total_credits NUMERIC(15, 2);
                v_line_count INTEGER;
            BEGIN
                IF TG_TABLE_NAME = 'journal_entries' THEN
                    v_entry_id := NEW.id;
                ELSE
                    IF TG_OP = 'DELETE' THEN
                        v_entry_id := OLD.journal_entry_id;
                    ELSE
                        v_entry_id := NEW.journal_entry_id;
                    END IF;
                END IF;

                SELECT 
                    COALESCE(SUM(debit_amount), 0.00),
                    COALESCE(SUM(credit_amount), 0.00),
                    COUNT(*)
                INTO 
                    v_total_debits,
                    v_total_credits,
                    v_line_count
                FROM coop.journal_entry_lines
                WHERE journal_entry_id = v_entry_id;

                IF v_line_count < 2 THEN
                    RAISE EXCEPTION 'Journal entry % must have at least 2 lines, found %',
                        v_entry_id, v_line_count
                        USING ERRCODE = 'check_violation';
                END IF;

                IF v_total_debits <> v_total_credits THEN
                    RAISE EXCEPTION 'Journal entry % is unbalanced: total debits % != total credits % (difference %)',
                        v_entry_id, v_total_debits, v_total_credits, (v_total_debits - v_total_credits)
                        USING ERRCODE = 'check_violation';
                END IF;

                RETURN NULL;
            END;
            $$ LANGUAGE plpgsql;
        """)

        # Attach deferred constraint trigger on lines
        op.execute("""
            CREATE CONSTRAINT TRIGGER trg_check_journal_entry_lines_balanced
                AFTER INSERT OR UPDATE OR DELETE ON coop.journal_entry_lines
                DEFERRABLE INITIALLY DEFERRED
                FOR EACH ROW EXECUTE FUNCTION coop.check_journal_entry_balanced();
        """)

        # Attach deferred constraint trigger on entries
        op.execute("""
            CREATE CONSTRAINT TRIGGER trg_check_journal_entry_has_lines
                AFTER INSERT ON coop.journal_entries
                DEFERRABLE INITIALLY DEFERRED
                FOR EACH ROW EXECUTE FUNCTION coop.check_journal_entry_balanced();
        """)


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    if is_postgres:
        op.execute("DROP TRIGGER IF EXISTS trg_check_journal_entry_has_lines ON coop.journal_entries")
        op.execute("DROP TRIGGER IF EXISTS trg_check_journal_entry_lines_balanced ON coop.journal_entry_lines")
        op.execute("DROP FUNCTION IF EXISTS coop.check_journal_entry_balanced()")
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_journal_entry_lines ON coop.journal_entry_lines")
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_journal_entry_lines ON coop.journal_entry_lines")
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_journal_entries ON coop.journal_entries")
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_journal_entries ON coop.journal_entries")

    op.drop_table("member_settlements", schema="coop")
    op.drop_table("journal_entry_lines", schema="coop")
    op.drop_table("journal_entries", schema="coop")
    op.drop_table("accounts", schema="coop")
