"""Initial Antars catalog and administrator."""
from alembic import op
import sqlalchemy as sa

revision = "001_catalog"
down_revision = None


def upgrade():
    op.create_table(
        "administrators",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("sku", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("price_kopecks", sa.BigInteger, nullable=False),
        sa.Column("stock", sa.Integer, nullable=False),
    )


def downgrade():
    op.drop_table("products")
    op.drop_table("administrators")
