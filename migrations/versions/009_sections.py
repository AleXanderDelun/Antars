"""Editable category tree and covers."""
import sqlalchemy as sa
from alembic import op

revision = "009_sections"
down_revision = "008_banner"


def upgrade():
    op.add_column("categories", sa.Column("visible", sa.Boolean, nullable=False, server_default=sa.true()))
    op.add_column("categories", sa.Column("photo", sa.String(32)))
    table = sa.table("categories", sa.column("key", sa.String), sa.column("name", sa.String),
                     sa.column("parent", sa.String), sa.column("position", sa.Integer))
    op.execute(table.insert().values(key="clothing", name="Спецодежда", position=1))
    op.execute(table.update().where(table.c.key.in_(["men", "women", "kids"])).values(parent="clothing"))
    for parent in ("women", "kids"):
        for i, (slug, name) in enumerate([
            ("jackets", "Куртки и жилеты"), ("pants", "Брюки и джинсы"),
            ("shirts", "Футболки и рубашки"), ("sweatshirts", "Толстовки"),
            ("overalls", "Комбинезоны")
        ]):
            op.execute(sa.text(
                "INSERT INTO categories (key, name, parent, position) SELECT :key, :name, :parent, :pos "
                "WHERE NOT EXISTS (SELECT 1 FROM categories WHERE parent=:parent AND name=:name)"
            ).bindparams(key=f"{parent}-{slug}", name=name, parent=parent, pos=i))


def downgrade():
    op.execute("UPDATE categories SET parent=NULL WHERE parent='clothing'")
    op.execute("DELETE FROM categories WHERE key='clothing'")
    op.drop_column("categories", "photo")
    op.drop_column("categories", "visible")
