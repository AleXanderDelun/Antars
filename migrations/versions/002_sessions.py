"""Revocable admin sessions and versioned product archive."""
from alembic import op
import sqlalchemy as sa

revision = "002_sessions"
down_revision = "001_catalog"


def upgrade():
    op.add_column("products", sa.Column("archived", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("products", sa.Column("version", sa.Integer, nullable=False, server_default="1"))
    op.create_table(
        "admin_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("admin_id", sa.Integer, sa.ForeignKey("administrators.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.BigInteger, nullable=False),
    )
    op.create_index("ix_admin_sessions_expires_at", "admin_sessions", ["expires_at"])


def downgrade():
    op.drop_table("admin_sessions")
    op.drop_column("products", "version")
    op.drop_column("products", "archived")
