"""v3.5 - catalogo clinico e resultados normalizados de biomarcadores

Revision ID: e5a1c3b7d9f0
Revises: d4f8e1a7b9c2
Create Date: 2026-11-12 10:00:00.000000

Novas estruturas:
- biomarker_catalog: analitos canonicos com especialidade, faixas por sexo e polaridade
- biomarker_results: um registro por analito de cada exame, derivado do extracted_data
- users.sex: sexo biologico para resolver faixas de referencia e tmb

O catalogo e semeado pela aplicacao no startup (seed idempotente) e o backfill dos
exames antigos roda sob demanda ou via `python -m app.services.biomarker_catalog`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'e5a1c3b7d9f0'
down_revision: Union[str, None] = 'd4f8e1a7b9c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users: sexo biologico
    op.add_column('users', sa.Column('sex', sa.String(length=1), nullable=True))

    # 2. biomarker_catalog
    op.create_table(
        'biomarker_catalog',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=40), nullable=False),
        sa.Column('display_name', sa.String(length=120), nullable=False),
        sa.Column('specialty', sa.String(length=40), nullable=False),
        sa.Column('unit', sa.String(length=40), server_default='', nullable=False),
        sa.Column('aliases', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('ref_min_male', sa.Float(), nullable=True),
        sa.Column('ref_max_male', sa.Float(), nullable=True),
        sa.Column('ref_min_female', sa.Float(), nullable=True),
        sa.Column('ref_max_female', sa.Float(), nullable=True),
        sa.Column('polarity', sa.String(length=20), server_default='in_range', nullable=False),
        sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            "polarity IN ('higher_better', 'lower_better', 'in_range')",
            name='ck_biomarker_catalog_polarity',
        ),
    )
    op.create_index('ix_biomarker_catalog_id', 'biomarker_catalog', ['id'])
    op.create_index('ix_biomarker_catalog_code', 'biomarker_catalog', ['code'], unique=True)
    op.create_index('ix_biomarker_catalog_specialty', 'biomarker_catalog', ['specialty'])

    # 3. biomarker_results
    op.create_table(
        'biomarker_results',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column(
            'clinical_test_id',
            sa.Integer(),
            sa.ForeignKey('clinical_tests.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column('analyte_code', sa.String(length=40), sa.ForeignKey('biomarker_catalog.code'), nullable=True),
        sa.Column('raw_name', sa.String(length=150), nullable=False),
        sa.Column('value', sa.Float(), nullable=False),
        sa.Column('unit', sa.String(length=40), server_default='', nullable=False),
        sa.Column('reference_range', sa.String(length=120), nullable=True),
        sa.Column('ref_min', sa.Float(), nullable=True),
        sa.Column('ref_max', sa.Float(), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=True),
        sa.Column('measured_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_biomarker_results_id', 'biomarker_results', ['id'])
    op.create_index('ix_biomarker_results_user_id', 'biomarker_results', ['user_id'])
    op.create_index('ix_biomarker_results_clinical_test_id', 'biomarker_results', ['clinical_test_id'])
    op.create_index(
        'ix_biomarker_results_user_analyte_date',
        'biomarker_results',
        ['user_id', 'analyte_code', 'measured_at'],
    )


def downgrade() -> None:
    op.drop_table('biomarker_results')
    op.drop_table('biomarker_catalog')
    op.drop_column('users', 'sex')
