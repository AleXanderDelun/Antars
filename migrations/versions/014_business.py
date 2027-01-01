"""Organizations, seller information and corporate quotations."""
import sqlalchemy as sa
from alembic import op

revision = "014_business"
down_revision = "013_checkout"


def upgrade():
    op.create_table("organizations",
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), primary_key=True),
        sa.Column("details", sa.JSON, nullable=False),
        sa.Column("verified", sa.Boolean, nullable=False),
        sa.Column("version", sa.Integer, nullable=False))
    op.create_table("seller_details",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("details", sa.JSON, nullable=False))
    op.create_table("business_requests",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False, index=True),
        sa.Column("created", sa.BigInteger, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("organization", sa.JSON, nullable=False),
        sa.Column("organization_version", sa.Integer, nullable=False),
        sa.Column("lines", sa.JSON, nullable=False),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("address", sa.String(500), nullable=False),
        sa.Column("comment", sa.String(1000), nullable=False),
        sa.Column("offer", sa.JSON, nullable=True),
        sa.Column("order_id", sa.Integer, sa.ForeignKey("orders.id"), unique=True),
        sa.Column("version", sa.Integer, nullable=False))


def downgrade():
    for table in ("business_requests", "seller_details", "organizations"):
        op.drop_table(table)
