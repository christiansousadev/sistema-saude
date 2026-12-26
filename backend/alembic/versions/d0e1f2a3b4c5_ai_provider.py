"""Identifica o provedor autorizado e restringe a configuração ativa por conta."""

import sqlalchemy as sa
from alembic import op

revision = "d0e1f2a3b4c5"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("api_configurations", sa.Column("provider_id", sa.String(32)))
    # a url antiga era ambígua, por isso não se presume autorização de envio
    op.execute("""
        WITH prioridades AS (
            SELECT id, row_number() OVER (
                PARTITION BY user_id ORDER BY updated_at DESC, id DESC
            ) AS posicao
            FROM api_configurations WHERE is_active IS TRUE
        )
        UPDATE api_configurations SET is_active = false
        WHERE id IN (SELECT id FROM prioridades WHERE posicao > 1)
    """)
    op.create_index(
        "uq_api_configurations_active_user", "api_configurations", ["user_id"],
        unique=True, postgresql_where=sa.text("is_active IS TRUE"),
        sqlite_where=sa.text("is_active IS TRUE"),
    )


def downgrade() -> None:
    op.drop_index("uq_api_configurations_active_user", table_name="api_configurations")
    op.drop_column("api_configurations", "provider_id")
