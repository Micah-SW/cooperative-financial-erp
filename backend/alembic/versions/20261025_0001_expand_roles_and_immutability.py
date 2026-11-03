"""Expand UserRole enum check constraint and reinforce immutability triggers.

Revision ID: 20261025_0001
Revises: 20261022_0001
Create Date: 2026-10-25 21:00:00
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261025_0001"
down_revision: str | None = "20261022_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_ROLES = "('ADMIN', 'TREASURER', 'VIEWER')"
NEW_ROLES = "('ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'MEMBER', 'TREASURER', 'VIEWER')"


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Update check constraint on coop.users.role
    if is_postgres:
        op.drop_constraint("ck_users_role", "users", schema="coop", type_="check")
        op.create_check_constraint(
            "ck_users_role",
            "users",
            f"role IN {NEW_ROLES}",
            schema="coop",
        )
    else:
        with op.batch_alter_table("users", schema="coop") as batch_op:
            batch_op.drop_constraint("ck_users_role", type_="check")
            batch_op.create_check_constraint(
                "ck_users_role",
                f"role IN {NEW_ROLES}",
            )

    # 2. In PostgreSQL: reinforce coop.prevent_ledger_mutation() to intercept TRUNCATE
    #    and attach statement-level TRUNCATE trigger to audit_log, and
    #    row-level UPDATE/DELETE & statement-level TRUNCATE triggers to shares.
    if is_postgres:
        op.execute("""
            CREATE OR REPLACE FUNCTION coop.prevent_ledger_mutation()
            RETURNS TRIGGER AS $$
            BEGIN
                IF TG_OP = 'TRUNCATE' THEN
                    RAISE EXCEPTION 'Immutability violation: table %.% cannot be truncated.',
                        TG_TABLE_SCHEMA, TG_TABLE_NAME
                        USING ERRCODE = 'restrict_violation';
                ELSE
                    RAISE EXCEPTION 'Immutability violation: records in %.% cannot be updated or deleted.',
                        TG_TABLE_SCHEMA, TG_TABLE_NAME
                        USING ERRCODE = 'restrict_violation';
                END IF;
            END;
            $$ LANGUAGE plpgsql;
        """)

        # Statement-level TRUNCATE trigger on coop.audit_log
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_audit_log ON coop.audit_log")
        op.execute("""
            CREATE TRIGGER trg_truncate_audit_log
                BEFORE TRUNCATE ON coop.audit_log
                FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)

        # Row-level UPDATE/DELETE trigger on coop.shares
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_shares ON coop.shares")
        op.execute("""
            CREATE TRIGGER trg_immutable_shares
                BEFORE UPDATE OR DELETE ON coop.shares
                FOR EACH ROW EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)

        # Statement-level TRUNCATE trigger on coop.shares
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_shares ON coop.shares")
        op.execute("""
            CREATE TRIGGER trg_truncate_shares
                BEFORE TRUNCATE ON coop.shares
                FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. In PostgreSQL: drop triggers added in this migration
    if is_postgres:
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_shares ON coop.shares")
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_shares ON coop.shares")
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_audit_log ON coop.audit_log")

    # 2. Revert check constraint on coop.users.role back to legacy roles
    if is_postgres:
        op.drop_constraint("ck_users_role", "users", schema="coop", type_="check")
        op.create_check_constraint(
            "ck_users_role",
            "users",
            f"role IN {OLD_ROLES}",
            schema="coop",
        )
    else:
        with op.batch_alter_table("users", schema="coop") as batch_op:
            batch_op.drop_constraint("ck_users_role", type_="check")
            batch_op.create_check_constraint(
                "ck_users_role",
                f"role IN {OLD_ROLES}",
            )
