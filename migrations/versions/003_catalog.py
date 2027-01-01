"""Public catalog, categories, selections and ordered media keys."""
import sqlalchemy as sa
from alembic import op

revision = "003_catalog"
down_revision = "002_sessions"

SECTIONS = [
    ('featured', 'Новинки и популярное', None),
    ('men', 'Мужская одежда', None),
    ('jackets', 'Куртки и жилеты', 'men'),
    ('pants', 'Брюки и джинсы', 'men'),
    ('shirts', 'Футболки и рубашки', 'men'),
    ('sweatshirts', 'Толстовки', 'men'),
    ('overalls', 'Комбинезоны', 'men'),
    ('women', 'Женская одежда', None),
    ('kids', 'Детская одежда', None),
    ('shoes', 'Обувь', None),
    ('accessories', 'Аксессуары', None),
    ('ppe', 'Средства индивидуальной защиты', None),
    ('visibility', 'Сигнальная одежда', 'ppe'),
    ('fire', 'Огнестойкая одежда', 'ppe'),
    ('safety-shoes', 'Защитная обувь', 'ppe'),
    ('jobs', 'Подбор по профессии', None),
    ('construction', 'Строительство', 'jobs'),
    ('agriculture', 'Сельское хозяйство', 'jobs'),
    ('mechanics', 'Автомеханики', 'jobs'),
    ('electricians', 'Электрики', 'jobs'),
    ('medicine', 'Медицина', 'jobs'),
    ('sale', 'Акции', None),
    ('work', 'Рабочая одежда', None),
    ('military', 'Военная одежда', None),
]


def upgrade():
    table = op.create_table(
        "categories",
        sa.Column("key", sa.String(40), primary_key=True),
        sa.Column("name", sa.String(90), nullable=False),
        sa.Column("parent", sa.String(40), sa.ForeignKey("categories.key")),
        sa.Column("position", sa.Integer, nullable=False),
    )
    op.bulk_insert(table, [
        dict(key=key, name=name, parent=parent, position=i)
        for i, (key, name, parent) in enumerate(SECTIONS)
    ])
    op.create_table(
        "product_categories",
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("category_key", sa.String(40), sa.ForeignKey("categories.key"), primary_key=True),
    )
    op.add_column("products", sa.Column("published", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("products", sa.Column("audience", sa.Integer, nullable=False, server_default="0"))
    op.add_column("products", sa.Column("photos", sa.JSON, nullable=False, server_default="[]"))


def downgrade():
    for name in ("photos", "audience", "published"):
        op.drop_column("products", name)
    op.drop_table("product_categories")
    op.drop_table("categories")
