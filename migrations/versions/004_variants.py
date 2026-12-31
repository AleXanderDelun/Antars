"""Optional size, height and colour combinations. Existing stock stays intact."""
import sqlalchemy as sa
from alembic import op

revision = "004_variants"
down_revision = "003_catalog"


def upgrade():
    op.add_column("products", sa.Column("attributes", sa.JSON, nullable=False, server_default="[]"))
    op.create_table(
        "product_variants",
        sa.Column("key", sa.String(32), primary_key=True),
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("size", sa.String(32), nullable=False),
        sa.Column("height", sa.String(32), nullable=False),
        sa.Column("color", sa.String(64), nullable=False),
        sa.Column("stock", sa.Integer, nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.CheckConstraint("stock >= 0", name="ck_variant_stock"),
        sa.UniqueConstraint("product_id", "size", "height", "color", name="uq_product_option"),
    )


def downgrade():
    op.drop_table("product_variants")
    op.drop_column("products", "attributes")
