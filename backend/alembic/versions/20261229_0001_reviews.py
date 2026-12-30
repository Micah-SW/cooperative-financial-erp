"""Shared operational reviews and account security."""
from alembic import op
import sqlalchemy as sa

revision = "20261229_0001"
down_revision = "20261103_0002"


def upgrade():
    schema = "coop" if op.get_bind().dialect.name == "postgresql" else None
    users = "coop.users.id" if schema else "users.id"
    op.add_column("users", sa.Column("revoked_at", sa.DateTime(timezone=True)), schema=schema)
    if schema:
        op.alter_column("users", "totp_secret", type_=sa.String(256), schema=schema)
    op.create_table(
        "reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("key", sa.String(80), unique=True, nullable=False),
        sa.Column("owner", sa.Uuid(), sa.ForeignKey(users)),
        sa.Column("due", sa.Date()),
        sa.Column("evidence", sa.String(160), nullable=False),
        sa.Column("completed_by", sa.Uuid(), sa.ForeignKey(users)),
        sa.Column("version", sa.Integer(), nullable=False),
        schema=schema,
    )


def downgrade():
    schema = "coop" if op.get_bind().dialect.name == "postgresql" else None
    if schema:
        op.execute("""DO $$ BEGIN
            IF EXISTS (SELECT FROM coop.reviews) OR EXISTS (
                SELECT FROM coop.users WHERE length(totp_secret)>64
            ) THEN RAISE EXCEPTION 'Preserve reviews and migrate authenticator data before rollback';
            END IF;
        END $$""")
    elif op.get_bind().scalar(sa.text("SELECT count(*) FROM reviews")):
        raise RuntimeError("Export and preserve review records before rollback.")
    if schema:
        op.alter_column("users", "totp_secret", type_=sa.String(64), schema=schema)
    op.drop_table("reviews", schema=schema)
    op.drop_column("users", "revoked_at", schema=schema)
