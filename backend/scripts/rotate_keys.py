"""Reprotege as credenciais e os autenticadores com a chave de cifragem atual."""

import argparse
from dataclasses import dataclass

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import (
    decrypt_api_key,
    decrypt_totp_secret,
    encrypt_api_key,
    encrypt_totp_secret,
)
from app.db.models import ApiConfiguration, User
from app.db.session import SessionLocal


@dataclass
class RotationStats:
    current: int = 0
    previous: int = 0
    invalid: int = 0


def _rotate_table(db: Session, table, columns, decrypt, encrypt, stats: RotationStats, apply: bool):
    # Paginação por chave para limitar a memória sem imprimir IDs nem material sensível.
    last_id = None
    while True:
        query = (
            select(table.c.id, *columns)
            .where(or_(*(column.is_not(None) for column in columns)))
            .order_by(table.c.id)
            .limit(200)
        )
        if last_id is not None:
            query = query.where(table.c.id > last_id)
        if apply:
            query = query.with_for_update()
        rows = db.execute(query).mappings().all()
        if not rows:
            return
        for row in rows:
            last_id = row["id"]
            changes = {}
            for column in columns:
                value = row[column.name]
                if value is None:
                    continue
                if decrypt(value, current_only=True):
                    stats.current += 1
                    continue
                plain = decrypt(value)
                if not plain:
                    stats.invalid += 1
                    continue
                replacement = encrypt(plain)
                if not replacement or decrypt(replacement, current_only=True) != plain:
                    raise ValueError("Falha ao verificar recifragem.")
                stats.previous += 1
                changes[column.name] = replacement
            if apply and changes:
                db.execute(update(table).where(table.c.id == last_id).values(**changes))


def rotate_keys(db: Session, *, apply: bool = False) -> RotationStats:
    """Usa uma sessão exclusiva e encerra a transação, inclusive na simulação."""
    if not settings.ENCRYPTION_KEY or settings.ENCRYPTION_KEY == settings.SECRET_KEY:
        raise ValueError("Configure uma chave de cifragem própria.")
    stats = RotationStats()
    users = User.__table__
    configs = ApiConfiguration.__table__
    try:
        _rotate_table(
            db, users, (users.c.totp_secret, users.c.pending_totp_secret),
            decrypt_totp_secret, encrypt_totp_secret, stats, apply,
        )
        _rotate_table(
            db, configs, (configs.c.api_key,), decrypt_api_key, encrypt_api_key, stats, apply,
        )
        if apply and not stats.invalid:
            db.commit()
        else:
            db.rollback()
    except Exception:
        db.rollback()
        raise
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Simular sem alterar o banco (padrão).")
    mode.add_argument("--apply", action="store_true", help="Gravar somente se todos os campos forem válidos.")
    args = parser.parse_args(argv)
    try:
        with SessionLocal() as db:
            result = rotate_keys(db, apply=args.apply)
    except Exception:
        print("Falha na rotação. Confira a conexão, o esquema e a configuração de chaves.")
        return 1
    print(f"Na chave atual: {result.current}. Em chaves anteriores: {result.previous}. Inválidos: {result.invalid}.")
    if result.invalid:
        print("Rotação cancelada. Nenhuma alteração gravada.")
        return 1
    print("Rotação concluída." if args.apply else "Simulação concluída sem gravação.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
