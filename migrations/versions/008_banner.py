"""Editable storefront banner links."""
import sqlalchemy as sa
from alembic import op

revision = "008_banner"
down_revision = "007_orders"


def upgrade():
    op.add_column("categories", sa.Column("banner_label", sa.String(24)))
    op.execute("UPDATE categories SET banner_label = name WHERE key IN ('work', 'military')")


def downgrade():
    op.drop_column("categories", "banner_label")
