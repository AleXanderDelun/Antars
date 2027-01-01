"""Catalog generation and transactional notification outbox."""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "012_infrastructure"
down_revision = "011_customers"


def upgrade():
    table = op.create_table("catalog_revision",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("value", sa.String(32), nullable=False))
    op.bulk_insert(table, [{"id": 1, "value": uuid4().hex}])
    op.create_table("notification_outbox",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("topic", sa.String(48), nullable=False),
        sa.Column("customer_id", sa.Integer, nullable=False),
        sa.Column("order_id", sa.Integer),
        sa.Column("created", sa.BigInteger, nullable=False),
        sa.Column("available", sa.BigInteger, nullable=False, index=True),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("lease", sa.String(32)))


def downgrade():
    op.drop_table("notification_outbox")
    op.drop_table("catalog_revision")
