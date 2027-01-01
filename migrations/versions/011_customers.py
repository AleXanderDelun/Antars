"""Store customers and their private order links."""
from alembic import op
import sqlalchemy as sa

revision = "011_customers"
down_revision = "010_product_details"


def upgrade():
    op.create_table("customers", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("recovery", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("addresses", sa.JSON, nullable=False),
        sa.Column("cart", sa.JSON, nullable=False),
        sa.Column("favorites", sa.JSON, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False))
    op.create_table("customer_sessions",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False, index=True),
        sa.Column("expires", sa.BigInteger, nullable=False))
    op.create_table("customer_orders",
        sa.Column("order_id", sa.Integer, sa.ForeignKey("orders.id"), primary_key=True),
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False, index=True))


def downgrade():
    for table in ("customer_orders", "customer_sessions", "customers"):
        op.drop_table(table)
