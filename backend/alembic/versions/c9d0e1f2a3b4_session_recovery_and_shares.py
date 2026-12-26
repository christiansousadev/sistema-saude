"""proteção das sessões, segundo fator e convites médicos"""

from alembic import context, op
import sqlalchemy as sa

revision = "c9d0e1f2a3b4"
down_revision = "b8d4f6a0c2e3"
branch_labels = None
depends_on = None


def _migrate_totp():
    if context.is_offline_mode():
        # a criptografia depende das chaves da aplicação e de uma conexão ativa
        op.execute("""
            DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM users WHERE totp_secret IS NOT NULL) THEN
                RAISE EXCEPTION 'Execute a migração do segundo fator no modo online';
            END IF;
            END $$;
        """)
        return

    from app.core.security import encrypt_totp_secret

    conn = op.get_bind()
    last_id = 0
    while True:
        rows = conn.execute(sa.text(
            "SELECT id, totp_secret FROM users WHERE id > :last AND totp_secret IS NOT NULL "
            "ORDER BY id LIMIT 200 FOR UPDATE"
        ), {"last": last_id}).all()
        if not rows:
            break
        for row in rows:
            protected = encrypt_totp_secret(row.totp_secret)
            if not protected:
                raise RuntimeError("não foi possível proteger o segundo fator")
            conn.execute(sa.text("UPDATE users SET totp_secret=:protected WHERE id=:id"),
                         {"id": row.id, "protected": protected})
        last_id = rows[-1].id


def upgrade():
    op.alter_column("users", "totp_secret", existing_type=sa.String(64), type_=sa.Text())
    op.add_column("users", sa.Column("pending_totp_secret", sa.Text()))
    op.add_column("users", sa.Column("pending_totp_expires_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("recovery_code_hash", sa.String(64)))
    op.add_column("users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("doctor_share_tokens", sa.Column("pin_failures", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("doctor_share_tokens", sa.Column("blocked_until", sa.DateTime(timezone=True)))
    _migrate_totp()
    op.execute("UPDATE refresh_tokens SET token = encode(sha256(convert_to(token, 'UTF8')), 'hex')")
    op.execute("UPDATE doctor_share_tokens SET token = encode(sha256(convert_to(token, 'UTF8')), 'hex')")


def downgrade():
    # não transformar material protegido em credenciais legíveis
    op.execute("""
        DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM users WHERE is_totp_enabled OR recovery_code_hash IS NOT NULL) THEN
            RAISE EXCEPTION 'Segundo fator ou recuperação ativos. Reverta com o backup protegido anterior';
        END IF;
        END $$;
    """)
    op.execute("UPDATE users SET totp_secret = NULL")
    op.execute("UPDATE doctor_share_tokens SET is_active = false")
    op.execute("DELETE FROM refresh_tokens")
    op.drop_column("doctor_share_tokens", "blocked_until")
    op.drop_column("doctor_share_tokens", "pin_failures")
    op.drop_column("users", "session_version")
    op.drop_column("users", "recovery_code_hash")
    op.drop_column("users", "pending_totp_expires_at")
    op.drop_column("users", "pending_totp_secret")
    op.alter_column("users", "totp_secret", existing_type=sa.Text(), type_=sa.String(64))
