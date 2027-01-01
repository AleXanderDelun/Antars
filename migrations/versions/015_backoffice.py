"""Administrative roles, audit trail and customer blocking."""
from alembic import op
import sqlalchemy as sa

revision = "015_backoffice"
down_revision = "014_business"


def upgrade():
    op.add_column("administrators", sa.Column("username", sa.String(40), nullable=False, server_default="admin"))
    op.add_column("administrators", sa.Column("role", sa.String(20), nullable=False, server_default="catalog"))
    op.add_column("administrators", sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.true()))
    op.execute("UPDATE administrators SET username='admin', role='owner' WHERE id=1")
    op.execute("UPDATE administrators SET username='staff-' || CAST(id AS VARCHAR), role='catalog' WHERE id<>1")
    op.create_index("ix_administrators_username", "administrators", ["username"], unique=True)
    op.add_column("customers", sa.Column("blocked", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_table("admin_audit",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("admin_id", sa.Integer, nullable=False),
        sa.Column("username", sa.String(40), nullable=False),
        sa.Column("created", sa.BigInteger, nullable=False, index=True),
        sa.Column("action", sa.String(12), nullable=False),
        sa.Column("path", sa.String(300), nullable=False),
        sa.Column("details", sa.JSON, nullable=False))


def downgrade():
    op.drop_table("admin_audit")
    op.drop_column("customers", "blocked")
    # Legacy authentication only supports the original local owner.
    op.execute("DELETE FROM admin_sessions WHERE admin_id<>1")
    op.drop_index("ix_administrators_username", table_name="administrators")
    for name in ("enabled", "role", "username"):
        op.drop_column("administrators", name)
