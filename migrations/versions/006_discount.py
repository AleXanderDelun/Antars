"""Discounts apply to the base price without overwriting it."""
from alembic import op
import sqlalchemy as sa

revision = "006_discount"
down_revision = "005_description"


def upgrade():
    op.add_column("products", sa.Column("discount_percent", sa.Integer, nullable=False, server_default="0"))


def downgrade():
    op.drop_column("products", "discount_percent")
