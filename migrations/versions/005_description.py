"""Store the product description separately from its specifications."""
from alembic import op
import sqlalchemy as sa

revision = "005_description"
down_revision = "004_variants"


def upgrade():
    op.add_column("products", sa.Column("description", sa.Text, nullable=False, server_default=""))


def downgrade():
    op.drop_column("products", "description")
