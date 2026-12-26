"""processamento durável, dia local e idempotência"""
from alembic import op
import sqlalchemy as sa

revision = "e1f2a3b4c5d6"
down_revision = "d0e1f2a3b4c5"
branch_labels = None
depends_on = None

TABLES = {"physical_evolutions": "physical", "clinical_tests": "clinical", "meal_entries": "meal"}


def upgrade():
    for table, name in TABLES.items():
        op.add_column(table, sa.Column("request_id", sa.String(36)))
        op.create_unique_constraint(f"uq_{name}_request", table, ["user_id", "request_id"])
    op.add_column("physical_evolutions", sa.Column("local_date", sa.Date()))
    op.create_table(
        "water_events",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("request_id", sa.String(36), primary_key=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
    )
    op.create_table(
        "pending_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("target", sa.String(512), nullable=False),
        sa.Column("provider_scope", sa.String(64)),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_jobs_due", "pending_jobs", ["available_at", "id"])


def downgrade():
    op.drop_table("pending_jobs")
    op.drop_table("water_events")
    op.drop_column("physical_evolutions", "local_date")
    for table, name in TABLES.items():
        op.drop_constraint(f"uq_{name}_request", table, type_="unique")
        op.drop_column(table, "request_id")
