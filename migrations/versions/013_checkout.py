"""Delivery settings, coupons and order price snapshots."""
import sqlalchemy as sa
from alembic import op

revision = "013_checkout"
down_revision = "012_infrastructure"


def upgrade():
    table = op.create_table("delivery_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("pickup_enabled", sa.Boolean, nullable=False),
        sa.Column("delivery_enabled", sa.Boolean, nullable=False),
        sa.Column("delivery_fee", sa.BigInteger),
        sa.Column("free_from", sa.BigInteger),
        sa.Column("pickup_details", sa.String(500), nullable=False),
        sa.Column("delivery_details", sa.String(500), nullable=False))
    op.bulk_insert(table, [dict(id=1, pickup_enabled=True, delivery_enabled=True,
                                pickup_details="", delivery_details="")])
    op.create_table("promo_codes",
        sa.Column("code", sa.String(32), primary_key=True),
        sa.Column("percent", sa.Integer, nullable=False),
        sa.Column("minimum", sa.BigInteger, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("expires", sa.BigInteger))
    for name in ("subtotal", "delivery_fee"):
        op.add_column("orders", sa.Column(name, sa.BigInteger))
    op.add_column("orders", sa.Column("promo_discount", sa.BigInteger, nullable=False, server_default="0"))
    for name, length in (("promo_code", 32), ("carrier", 90), ("tracking_number", 120), ("shipment_status", 20)):
        op.add_column("orders", sa.Column(name, sa.String(length), nullable=False, server_default=""))
    op.execute("UPDATE orders SET subtotal=total")
    op.execute("UPDATE orders SET delivery_fee=0 WHERE method='pickup'")


def downgrade():
    for name in ("shipment_status", "tracking_number", "carrier", "promo_code", "promo_discount", "delivery_fee", "subtotal"):
        op.drop_column("orders", name)
    op.drop_table("promo_codes")
    op.drop_table("delivery_settings")
