"""Orders and reserved inventory."""
from alembic import op
import sqlalchemy as sa

revision = "007_orders"
down_revision = "006_discount"


def upgrade():
    for table in ("products", "product_variants"):
        op.add_column(table, sa.Column("reserved", sa.Integer, nullable=False, server_default="0"))
    op.create_table(
        "orders",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("request_key", sa.String(32), unique=True, nullable=False),
        sa.Column("created", sa.BigInteger, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("customer", sa.String(120), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("address", sa.String(500), nullable=False),
        sa.Column("comment", sa.String(500), nullable=False),
        sa.Column("total", sa.BigInteger, nullable=False),
        sa.Column("lines", sa.JSON, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
    )
    op.create_index("ix_orders_status", "orders", ["status"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM orders")):
        raise RuntimeError("Orders exist. Export and resolve them before removing the orders schema.")
    op.drop_table("orders")
    for table in ("products", "product_variants"):
        op.drop_column(table, "reserved")
