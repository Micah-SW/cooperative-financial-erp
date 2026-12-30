"""Immutable controls and financial close."""

from alembic import op
import sqlalchemy as sa

revision = "20261230_0001"
down_revision = "20261229_0001"


def upgrade():
    pg = op.get_bind().dialect.name == "postgresql"
    schema = "coop" if pg else None
    op.create_table(
        "control_register",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("kind", sa.String(32), index=True, nullable=False),
        sa.Column("key", sa.String(128), unique=True, nullable=False),
        sa.Column("through", sa.Date(), nullable=False),
        sa.Column("author", sa.Uuid(), sa.ForeignKey("coop.users.id" if pg else "users.id")),
        sa.Column("payload", sa.JSON(), nullable=False),
        schema=schema,
    )
    if pg:
        op.execute("""
            CREATE FUNCTION coop.enforce_close() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
              PERFORM pg_advisory_xact_lock_shared(4172, 1);
              IF EXISTS (SELECT FROM coop.control_register WHERE kind='close' AND through >=
                  (CASE WHEN TG_TABLE_NAME='journal_entries' THEN (to_jsonb(NEW)->>'entry_date')::date
                   ELSE (to_jsonb(NEW)->>'transfer_date')::date END))
              THEN RAISE EXCEPTION 'Period closed'; END IF;
              RETURN NEW;
            END; $$""")
        for table in ("journal_entries", "fund_transfers"):
            op.execute(
                f"CREATE TRIGGER enforce_close BEFORE INSERT ON coop.{table} FOR EACH ROW EXECUTE FUNCTION coop.enforce_close()"
            )


def downgrade():
    pg = op.get_bind().dialect.name == "postgresql"
    if pg:
        for table in ("journal_entries", "fund_transfers"):
            op.execute(f"DROP TRIGGER enforce_close ON coop.{table}")
        op.execute("DROP FUNCTION coop.enforce_close()")
    op.drop_table("control_register", schema="coop" if pg else None)
