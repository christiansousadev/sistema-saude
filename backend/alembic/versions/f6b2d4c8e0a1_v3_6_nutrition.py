"""v3.6 - modulo de nutricao: metas de macros, diario de refeicoes e favoritos

Revision ID: f6b2d4c8e0a1
Revises: e5a1c3b7d9f0
Create Date: 2026-11-12 11:00:00.000000

Novas tabelas:
- nutrition_goals: meta vigente de calorias e macros, uma por usuario
- meal_favorites: refeicoes salvas para registro em um toque
- meal_entries: diario de refeicoes com data local do usuario
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f6b2d4c8e0a1'
down_revision: Union[str, None] = 'e5a1c3b7d9f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MEAL_TYPES = "'cafe_da_manha', 'almoco', 'jantar', 'lanche'"


def upgrade() -> None:
    # 1. nutrition_goals
    op.create_table(
        'nutrition_goals',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('objective', sa.String(length=20), server_default='maintain', nullable=False),
        sa.Column('activity_level', sa.String(length=20), server_default='light', nullable=False),
        sa.Column('kcal_target', sa.Integer(), nullable=False),
        sa.Column('protein_g', sa.Integer(), nullable=False),
        sa.Column('carbs_g', sa.Integer(), nullable=False),
        sa.Column('fat_g', sa.Integer(), nullable=False),
        sa.Column('is_custom', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("objective IN ('cut', 'maintain', 'bulk')", name='ck_nutrition_goals_objective'),
    )
    op.create_index('ix_nutrition_goals_id', 'nutrition_goals', ['id'])
    op.create_index('ix_nutrition_goals_user_id', 'nutrition_goals', ['user_id'], unique=True)

    # 2. meal_favorites
    op.create_table(
        'meal_favorites',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('meal_type', sa.String(length=20), server_default='lanche', nullable=False),
        sa.Column('kcal', sa.Float(), server_default='0', nullable=False),
        sa.Column('protein_g', sa.Float(), server_default='0', nullable=False),
        sa.Column('carbs_g', sa.Float(), server_default='0', nullable=False),
        sa.Column('fat_g', sa.Float(), server_default='0', nullable=False),
        sa.Column('use_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(f"meal_type IN ({MEAL_TYPES})", name='ck_meal_favorites_meal_type'),
    )
    op.create_index('ix_meal_favorites_id', 'meal_favorites', ['id'])
    op.create_index('ix_meal_favorites_user_id', 'meal_favorites', ['user_id'])

    # 3. meal_entries
    op.create_table(
        'meal_entries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('eaten_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('local_date', sa.Date(), nullable=False),
        sa.Column('meal_type', sa.String(length=20), server_default='lanche', nullable=False),
        sa.Column('description', sa.String(length=255), nullable=False),
        sa.Column('kcal', sa.Float(), server_default='0', nullable=False),
        sa.Column('protein_g', sa.Float(), server_default='0', nullable=False),
        sa.Column('carbs_g', sa.Float(), server_default='0', nullable=False),
        sa.Column('fat_g', sa.Float(), server_default='0', nullable=False),
        sa.Column(
            'favorite_id',
            sa.Integer(),
            sa.ForeignKey('meal_favorites.id', ondelete='SET NULL'),
            nullable=True,
        ),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(f"meal_type IN ({MEAL_TYPES})", name='ck_meal_entries_meal_type'),
    )
    op.create_index('ix_meal_entries_id', 'meal_entries', ['id'])
    op.create_index('ix_meal_entries_user_id', 'meal_entries', ['user_id'])
    op.create_index('ix_meal_entries_user_local_date', 'meal_entries', ['user_id', 'local_date'])


def downgrade() -> None:
    op.drop_table('meal_entries')
    op.drop_table('meal_favorites')
    op.drop_table('nutrition_goals')
