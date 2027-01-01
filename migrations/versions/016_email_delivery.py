"""Verified email and durable delivery deduplication."""
from alembic import op
import sqlalchemy as sa

revision = "016_email_delivery"
down_revision = "015_backoffice"


def upgrade():
    op.add_column("customers", sa.Column("email_verified_at", sa.BigInteger))
    op.add_column("customers", sa.Column("email_verification_id", sa.String(32)))
    op.add_column("customers", sa.Column("email_verification_requested", sa.BigInteger))
    op.create_table(
        "email_deliveries",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("topic", sa.String(48), nullable=False),
        sa.Column("state", sa.String(16), nullable=False, index=True),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("available", sa.BigInteger, nullable=False),
        sa.Column("lease", sa.String(32)),
        sa.Column("updated", sa.BigInteger, nullable=False, index=True),
        sa.Column("error", sa.String(64), nullable=False, server_default=""),
    )


def downgrade():
    op.drop_table("email_deliveries")
    for name in ("email_verification_requested", "email_verification_id", "email_verified_at"):
        op.drop_column("customers", name)
