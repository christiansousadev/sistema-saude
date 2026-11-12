"""v3.8 - vitality score e duracao do sono em minutos

Revision ID: b8d4f6a0c2e3
Revises: a7c3e5f9b1d2
Create Date: 2026-11-12 13:00:00.000000

Mudancas:
- daily_habits.sleep_minutes: duracao do sono em minutos, preenchida a partir de sleep_hours
- health_score_snapshots: indice diario com a decomposicao por pilar e a versao do algoritmo
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'b8d4f6a0c2e3'
down_revision: Union[str, None] = 'a7c3e5f9b1d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. daily_habits: sono em minutos, convertendo os registros existentes em horas
    op.add_column('daily_habits', sa.Column('sleep_minutes', sa.Integer(), nullable=True))
    op.execute(
        "UPDATE daily_habits SET sleep_minutes = ROUND(sleep_hours * 60) "
        "WHERE sleep_hours IS NOT NULL AND sleep_minutes IS NULL"
    )

    # 2. health_score_snapshots
    op.create_table(
        'health_score_snapshots',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('score', sa.Integer(), nullable=True),
        sa.Column('coverage', sa.Integer(), server_default='0', nullable=False),
        sa.Column('components', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('algo_version', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'date', name='uq_health_score_user_date'),
        sa.CheckConstraint('score IS NULL OR (score BETWEEN 0 AND 100)', name='ck_health_score_range'),
    )
    op.create_index('ix_health_score_snapshots_id', 'health_score_snapshots', ['id'])
    op.create_index('ix_health_score_snapshots_user_id', 'health_score_snapshots', ['user_id'])
    op.create_index('ix_health_score_snapshots_date', 'health_score_snapshots', ['date'])


def downgrade() -> None:
    op.drop_table('health_score_snapshots')
    op.drop_column('daily_habits', 'sleep_minutes')
