"""Product-specific sizing and colour covers."""
from alembic import op
import sqlalchemy as sa

revision = "010_product_details"
down_revision = "009_sections"


def upgrade():
    for name, default in (("size_guide", "[]"), ("color_photos", "{}")):
        op.add_column("products", sa.Column(name, sa.JSON, nullable=False, server_default=default))


def downgrade():
    op.drop_column("products", "color_photos")
    op.drop_column("products", "size_guide")
