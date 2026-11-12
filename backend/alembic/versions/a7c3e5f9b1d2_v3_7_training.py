"""v3.7 - registro de treinos: exercicios, sessoes e series

Revision ID: a7c3e5f9b1d2
Revises: f6b2d4c8e0a1
Create Date: 2026-11-12 12:00:00.000000

Novas tabelas:
- exercises: catalogo global (user_id nulo) e exercicios criados pelo usuario
- workout_sessions: sessao de treino com data local, tipo, duracao e esforco percebido
- workout_sets: series de cada sessao, com repeticoes, carga, distancia e duracao
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a7c3e5f9b1d2'
down_revision: Union[str, None] = 'f6b2d4c8e0a1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. exercises
    op.create_table(
        'exercises',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=True),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('muscle_group', sa.String(length=30), server_default='outros', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'name', name='uq_exercises_user_name'),
    )
    op.create_index('ix_exercises_id', 'exercises', ['id'])
    op.create_index('ix_exercises_user_id', 'exercises', ['user_id'])

    # 2. workout_sessions
    op.create_table(
        'workout_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('performed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('local_date', sa.Date(), nullable=False),
        sa.Column('type', sa.String(length=20), server_default='forca', nullable=False),
        sa.Column('duration_min', sa.Integer(), nullable=True),
        sa.Column('rpe', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            "type IN ('forca', 'cardio', 'mobilidade', 'esporte')",
            name='ck_workout_sessions_type',
        ),
        sa.CheckConstraint('rpe IS NULL OR (rpe BETWEEN 1 AND 10)', name='ck_workout_sessions_rpe'),
    )
    op.create_index('ix_workout_sessions_id', 'workout_sessions', ['id'])
    op.create_index('ix_workout_sessions_user_id', 'workout_sessions', ['user_id'])
    op.create_index('ix_workout_sessions_user_local_date', 'workout_sessions', ['user_id', 'local_date'])

    # 3. workout_sets
    op.create_table(
        'workout_sets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column(
            'session_id',
            sa.Integer(),
            sa.ForeignKey('workout_sessions.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column('exercise_id', sa.Integer(), sa.ForeignKey('exercises.id'), nullable=False),
        sa.Column('set_index', sa.Integer(), server_default='0', nullable=False),
        sa.Column('reps', sa.Integer(), nullable=True),
        sa.Column('load_kg', sa.Float(), nullable=True),
        sa.Column('distance_m', sa.Float(), nullable=True),
        sa.Column('duration_s', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_workout_sets_id', 'workout_sets', ['id'])
    op.create_index('ix_workout_sets_session_id', 'workout_sets', ['session_id'])
    op.create_index('ix_workout_sets_exercise_id', 'workout_sets', ['exercise_id'])


def downgrade() -> None:
    op.drop_table('workout_sets')
    op.drop_table('workout_sessions')
    op.drop_table('exercises')
