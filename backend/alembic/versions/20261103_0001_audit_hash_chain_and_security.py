"""Audit hash chain, checkpoints, MFA security, and 2-person break-glass recovery.

Revision ID: 20261103_0001
Revises: 20261027_0001
Create Date: 2026-11-03 10:00:00
"""

from collections.abc import Sequence
import uuid
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "20261103_0001"
down_revision: str | None = "20261027_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_AUDIT_ACTIONS = "('CREATE', 'UPDATE', 'VERIFY', 'REVERSE', 'APPROVE', 'REJECT', 'EXIT', 'DEACTIVATE', 'LOGIN', 'CONFIG_CHANGE')"
NEW_AUDIT_ACTIONS = "('CREATE', 'UPDATE', 'VERIFY', 'REVERSE', 'APPROVE', 'REJECT', 'EXIT', 'DEACTIVATE', 'LOGIN', 'CONFIG_CHANGE', 'CHECKPOINT', 'BREAK_GLASS', 'RECOVERY', 'MFA_CHANGE')"

DEFAULT_TRUSTEES = [
    {
        "id": uuid.UUID("11111111-1111-1111-1111-111111111101"),
        "full_name": "W/ro Abebech Tadesse",
        "role_title": "Board Chairperson",
        "email": "trustee.chair@coop.et",
        "public_key_or_token_hash": "$2b$12$5G0lId4.JiAyrytL1Jgx0eSZf7.4DeJ3cxHk5B2UhOVbZxPYwys76",  # TrusteeChair2026!
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-1111-1111-111111111102"),
        "full_name": "W/ro Almaz Bekele",
        "role_title": "Supervisory Committee Chair",
        "email": "trustee.supervisory@coop.et",
        "public_key_or_token_hash": "$2b$12$klnqf8IVVzw/n4UnwsaXF.fboZnh79nk2M7nBlx6i7/8nTMv3d3vi",  # TrusteeSupervisory2026!
        "is_active": True,
    },
    {
        "id": uuid.UUID("11111111-1111-1111-1111-111111111103"),
        "full_name": "Ato Dawit Yohannes",
        "role_title": "Legal Counsel & External Auditor",
        "email": "trustee.legal@coop.et",
        "public_key_or_token_hash": "$2b$12$Wdh5ec1P.GZYQyGUL8Tjf.vnLzqwR3Tm48fWzCBv8Y/QhKkrkKXJu",  # TrusteeLegal2026!
        "is_active": True,
    },
]


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    schema = "coop" if is_postgres else None
    json_col = JSONB() if is_postgres else sa.JSON()

    # 1. Update coop.audit_log columns and constraints
    if is_postgres:
        op.execute("CREATE SEQUENCE IF NOT EXISTS coop.audit_log_seq START WITH 1 INCREMENT BY 1;")
        op.add_column(
            "audit_log",
            sa.Column(
                "sequence_number",
                sa.BigInteger(),
                server_default=sa.text("nextval('coop.audit_log_seq')"),
                nullable=True,
            ),
            schema="coop",
        )
        op.add_column("audit_log", sa.Column("previous_entry_hash", sa.String(length=64), nullable=True), schema="coop")
        op.add_column("audit_log", sa.Column("entry_hash", sa.String(length=64), server_default=sa.text("''"), nullable=False), schema="coop")
        op.add_column("audit_log", sa.Column("correlation_id", sa.String(length=64), nullable=True), schema="coop")
        op.add_column("audit_log", sa.Column("business_justification", sa.String(length=500), nullable=True), schema="coop")
        op.add_column("audit_log", sa.Column("approval_metadata", json_col, nullable=True), schema="coop")
        op.add_column("audit_log", sa.Column("user_agent", sa.String(length=255), nullable=True), schema="coop")
        op.alter_column("audit_log", "user_id", nullable=True, schema="coop")

        op.create_index("ix_audit_log_sequence_number", "audit_log", ["sequence_number"], unique=True, schema="coop")
        op.create_index("ix_audit_log_correlation_id", "audit_log", ["correlation_id"], schema="coop")

        op.drop_constraint("ck_audit_log_action", "audit_log", schema="coop", type_="check")
        op.create_check_constraint(
            "ck_audit_log_action",
            "audit_log",
            f"action IN {NEW_AUDIT_ACTIONS}",
            schema="coop",
        )
    else:
        with op.batch_alter_table("audit_log", schema=schema) as batch_op:
            batch_op.add_column(sa.Column("sequence_number", sa.BigInteger(), nullable=True))
            batch_op.add_column(sa.Column("previous_entry_hash", sa.String(length=64), nullable=True))
            batch_op.add_column(sa.Column("entry_hash", sa.String(length=64), server_default="", nullable=False))
            batch_op.add_column(sa.Column("correlation_id", sa.String(length=64), nullable=True))
            batch_op.add_column(sa.Column("business_justification", sa.String(length=500), nullable=True))
            batch_op.add_column(sa.Column("approval_metadata", json_col, nullable=True))
            batch_op.add_column(sa.Column("user_agent", sa.String(length=255), nullable=True))
            batch_op.alter_column("user_id", nullable=True)
            batch_op.create_index("ix_audit_log_sequence_number", ["sequence_number"], unique=True)
            batch_op.create_index("ix_audit_log_correlation_id", ["correlation_id"])
            batch_op.drop_constraint("ck_audit_log_action", type_="check")
            batch_op.create_check_constraint(
                "ck_audit_log_action",
                f"action IN {NEW_AUDIT_ACTIONS}",
            )

    # 2. Update coop.users with MFA and Security Lockout columns
    if is_postgres:
        op.add_column("users", sa.Column("totp_secret", sa.String(length=64), nullable=True), schema="coop")
        op.add_column("users", sa.Column("is_mfa_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False), schema="coop")
        op.add_column("users", sa.Column("mfa_enrolled_at", sa.DateTime(timezone=True), nullable=True), schema="coop")
        op.add_column("users", sa.Column("password_changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False), schema="coop")
        op.add_column("users", sa.Column("failed_login_attempts", sa.Integer(), server_default=sa.text("0"), nullable=False), schema="coop")
        op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True), schema="coop")
    else:
        with op.batch_alter_table("users", schema=schema) as batch_op:
            batch_op.add_column(sa.Column("totp_secret", sa.String(length=64), nullable=True))
            batch_op.add_column(sa.Column("is_mfa_enabled", sa.Boolean(), server_default=sa.text("0"), nullable=False))
            batch_op.add_column(sa.Column("mfa_enrolled_at", sa.DateTime(timezone=True), nullable=True))
            batch_op.add_column(sa.Column("password_changed_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False))
            batch_op.add_column(sa.Column("failed_login_attempts", sa.Integer(), server_default=sa.text("0"), nullable=False))
            batch_op.add_column(sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))

    # 3. Create coop.audit_checkpoints table
    op.create_table(
        "audit_checkpoints",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("checkpoint_timestamp", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("start_sequence_number", sa.BigInteger(), nullable=False),
        sa.Column("end_sequence_number", sa.BigInteger(), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("chain_head_hash", sa.String(length=64), nullable=False),
        sa.Column("merkle_root_hash", sa.String(length=64), nullable=False),
        sa.Column("signature", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        schema=schema,
    )

    # 4. Create coop.user_recovery_codes table
    users_fk = "coop.users.id" if is_postgres else "users.id"
    op.create_table(
        "user_recovery_codes",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=255), nullable=False),
        sa.Column("is_used", sa.Boolean(), server_default=sa.text("false") if is_postgres else sa.text("0"), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], [users_fk], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        schema=schema,
    )
    op.create_index("ix_user_recovery_codes_user_id", "user_recovery_codes", ["user_id"], schema=schema)

    # 5. Create coop.trustees table
    trustees_table = op.create_table(
        "trustees",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("full_name", sa.String(length=100), nullable=False),
        sa.Column("role_title", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("public_key_or_token_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true") if is_postgres else sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_trustees_email"),
        schema=schema,
    )

    # 6. Create coop.break_glass_incidents table
    op.create_table(
        "break_glass_incidents",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("incident_number", sa.String(length=50), nullable=False),
        sa.Column("target_user_id", sa.Uuid(), nullable=True),
        sa.Column("initiator_name", sa.String(length=100), nullable=False),
        sa.Column("initiator_email", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("challenge_nonce", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("approvals_required", sa.Integer(), server_default=sa.text("2"), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_ip", sa.String(length=45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["target_user_id"], [users_fk], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("incident_number", name="uq_break_glass_incident_number"),
        sa.CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'EXECUTED', 'EXPIRED', 'REJECTED')",
            name="ck_break_glass_status",
        ),
        schema=schema,
    )
    op.create_index("ix_break_glass_status", "break_glass_incidents", ["status"], schema=schema)

    # 7. Create coop.break_glass_approvals table
    incidents_fk = "coop.break_glass_incidents.id" if is_postgres else "break_glass_incidents.id"
    trustees_fk = "coop.trustees.id" if is_postgres else "trustees.id"
    op.create_table(
        "break_glass_approvals",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()") if is_postgres else None, nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("trustee_id", sa.Uuid(), nullable=False),
        sa.Column("signature", sa.String(length=255), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()") if is_postgres else sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], [incidents_fk], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["trustee_id"], [trustees_fk], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("incident_id", "trustee_id", name="uq_break_glass_incident_trustee"),
        schema=schema,
    )

    # Seed default trustees
    op.bulk_insert(trustees_table, DEFAULT_TRUSTEES)

    # 8. Reinforce immutability triggers on PostgreSQL
    if is_postgres:
        # Checkpoints immutability
        op.execute("""
            CREATE TRIGGER trg_immutable_audit_checkpoints
                BEFORE UPDATE OR DELETE ON coop.audit_checkpoints
                FOR EACH ROW EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)
        op.execute("""
            CREATE TRIGGER trg_truncate_audit_checkpoints
                BEFORE TRUNCATE ON coop.audit_checkpoints
                FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)

        # Break-glass approvals immutability
        op.execute("""
            CREATE TRIGGER trg_immutable_break_glass_approvals
                BEFORE UPDATE OR DELETE ON coop.break_glass_approvals
                FOR EACH ROW EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)
        op.execute("""
            CREATE TRIGGER trg_truncate_break_glass_approvals
                BEFORE TRUNCATE ON coop.break_glass_approvals
                FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)

        # Break-glass incidents truncate and delete prevention
        op.execute("""
            CREATE TRIGGER trg_delete_break_glass_incidents
                BEFORE DELETE ON coop.break_glass_incidents
                FOR EACH ROW EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)
        op.execute("""
            CREATE TRIGGER trg_truncate_break_glass_incidents
                BEFORE TRUNCATE ON coop.break_glass_incidents
                FOR EACH STATEMENT EXECUTE FUNCTION coop.prevent_ledger_mutation();
        """)


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    schema = "coop" if is_postgres else None

    if is_postgres:
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_break_glass_incidents ON coop.break_glass_incidents;")
        op.execute("DROP TRIGGER IF EXISTS trg_delete_break_glass_incidents ON coop.break_glass_incidents;")
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_break_glass_approvals ON coop.break_glass_approvals;")
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_break_glass_approvals ON coop.break_glass_approvals;")
        op.execute("DROP TRIGGER IF EXISTS trg_truncate_audit_checkpoints ON coop.audit_checkpoints;")
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_audit_checkpoints ON coop.audit_checkpoints;")

    op.drop_table("break_glass_approvals", schema=schema)
    op.drop_table("break_glass_incidents", schema=schema)
    op.drop_table("trustees", schema=schema)
    op.drop_table("user_recovery_codes", schema=schema)
    op.drop_table("audit_checkpoints", schema=schema)

    if is_postgres:
        op.drop_column("users", "locked_until", schema="coop")
        op.drop_column("users", "failed_login_attempts", schema="coop")
        op.drop_column("users", "password_changed_at", schema="coop")
        op.drop_column("users", "mfa_enrolled_at", schema="coop")
        op.drop_column("users", "is_mfa_enabled", schema="coop")
        op.drop_column("users", "totp_secret", schema="coop")

        op.drop_constraint("ck_audit_log_action", "audit_log", schema="coop", type_="check")
        op.create_check_constraint(
            "ck_audit_log_action",
            "audit_log",
            f"action IN {OLD_AUDIT_ACTIONS}",
            schema="coop",
        )
        op.drop_index("ix_audit_log_correlation_id", table_name="audit_log", schema="coop")
        op.drop_index("ix_audit_log_sequence_number", table_name="audit_log", schema="coop")
        op.drop_column("audit_log", "user_agent", schema="coop")
        op.drop_column("audit_log", "approval_metadata", schema="coop")
        op.drop_column("audit_log", "business_justification", schema="coop")
        op.drop_column("audit_log", "correlation_id", schema="coop")
        op.drop_column("audit_log", "entry_hash", schema="coop")
        op.drop_column("audit_log", "previous_entry_hash", schema="coop")
        op.drop_column("audit_log", "sequence_number", schema="coop")
        op.execute("DROP SEQUENCE IF EXISTS coop.audit_log_seq;")
    else:
        with op.batch_alter_table("users", schema=schema) as batch_op:
            batch_op.drop_column("locked_until")
            batch_op.drop_column("failed_login_attempts")
            batch_op.drop_column("password_changed_at")
            batch_op.drop_column("mfa_enrolled_at")
            batch_op.drop_column("is_mfa_enabled")
            batch_op.drop_column("totp_secret")

        with op.batch_alter_table("audit_log", schema=schema) as batch_op:
            batch_op.drop_constraint("ck_audit_log_action", type_="check")
            batch_op.create_check_constraint(
                "ck_audit_log_action",
                f"action IN {OLD_AUDIT_ACTIONS}",
            )
            batch_op.drop_index("ix_audit_log_correlation_id")
            batch_op.drop_index("ix_audit_log_sequence_number")
            batch_op.drop_column("user_agent")
            batch_op.drop_column("approval_metadata")
            batch_op.drop_column("business_justification")
            batch_op.drop_column("correlation_id")
            batch_op.drop_column("entry_hash")
            batch_op.drop_column("previous_entry_hash")
            batch_op.drop_column("sequence_number")
