"""Reconciliação somente leitura e cópia de anexos do disco para S3 ou R2.

Execute em janela sem gravações. Primeiro confira --local-only, depois --dry-run.
A cópia usa criação condicional. Após a cópia, execute --verify-only antes de
mudar o storage. Guarde o volume original para retorno e restauração.
"""

import argparse
import hashlib
import json
import mimetypes
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import ClinicalTest, PhysicalEvolution
from app.db.session import SessionLocal
from app.services.storage import S3Storage


def _references(db: Session) -> tuple[set[str], int]:
    paths = set()
    invalid = 0
    for group, model, fields in (
        ("clinical", ClinicalTest, (ClinicalTest.file_path,)),
        ("physical", PhysicalEvolution,
         (PhysicalEvolution.photo_path, PhysicalEvolution.photo_back_path, PhysicalEvolution.photo_side_path)),
    ):
        for owner, *files in db.execute(select(model.user_id, *fields)).yield_per(500):
            for relative in files:
                if relative is None:
                    continue
                if (not re.fullmatch(rf"{group}/{owner}/[A-Za-z0-9_.-]+", relative)
                        or ".." in relative or relative.endswith("/.")):
                    invalid += 1
                    continue
                paths.add(relative)
    return paths, invalid


def _source(base: Path, relative: str) -> bytes:
    path = base / relative
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("origem inválida")
    if not 0 < path.stat().st_size <= 10 * 1024 * 1024:
        raise ValueError("tamanho de origem inesperado")
    return path.read_bytes()


def _remote_inventory(target: S3Storage) -> set[str]:
    items = set()
    prefix = f"{target.key_prefix}/" if target.key_prefix else ""
    paginator = target.client.get_paginator("list_objects_v2")
    for group in ("clinical/", "physical/"):
        for page in paginator.paginate(Bucket=target.bucket, Prefix=prefix + group):
            for obj in page.get("Contents", []):
                if not obj["Key"].endswith("/"):
                    items.add(obj["Key"].removeprefix(prefix))
    return items


def _remote_digest(target: S3Storage, relative: str) -> bytes:
    response = target.client.get_object(Bucket=target.bucket, Key=target.key_for(relative))
    digest = hashlib.sha256()
    size = 0
    body = response["Body"]
    try:
        while chunk := body.read(1024 * 1024):
            size += len(chunk)
            if size > 10 * 1024 * 1024:
                raise ValueError("objeto maior que o limite de anexos")
            digest.update(chunk)
    finally:
        body.close()
    return digest.digest()


def _target() -> S3Storage:
    return S3Storage(
        bucket=settings.S3_BUCKET, endpoint_url=settings.S3_ENDPOINT_URL,
        region=settings.S3_REGION, access_key_id=settings.S3_ACCESS_KEY_ID,
        secret_access_key=settings.S3_SECRET_ACCESS_KEY, key_prefix=settings.S3_KEY_PREFIX,
    )


def migrate(
    dry_run: bool = False, *, local_only: bool = False, verify_only: bool = False,
    show_paths: bool = False,
) -> dict[str, int]:
    with SessionLocal() as db:
        refs, invalid = _references(db)

    stats = {"references": len(refs), "invalid": invalid, "missing_local": 0, "orphan_local": 0,
             "extra_remote": 0, "conflicts": 0, "would_copy": 0, "copied": 0, "skipped": 0,
             "verified": 0, "failed": invalid}

    def report(event: str, relative: str) -> None:
        if show_paths:
            print(json.dumps({"event": event, "path": relative}))

    base = Path(settings.UPLOAD_DIR).resolve()
    if not base.is_dir():
        stats["missing_local"] = len(refs)
        stats["failed"] += 1
        return stats
    local = {
        p.relative_to(base).as_posix() for p in base.rglob("*")
        if (p.is_file() or p.is_symlink()) and p.name != ".gitkeep"
    }
    for key, paths in (("missing_local", refs - local), ("orphan_local", local - refs)):
        stats[key] = len(paths)
        stats["failed"] += len(paths)
        for path in sorted(paths):
            report(key, path)

    digests = {}
    for relative in sorted(refs & local):
        try:
            digests[relative] = hashlib.sha256(_source(base, relative)).digest()
        except (OSError, ValueError):
            stats["failed"] += 1
            report("invalid_source", relative)
    if not refs or not local:
        stats["failed"] += 1
    if local_only or stats["failed"]:
        return stats

    target = _target()
    remote = _remote_inventory(target)
    stats["extra_remote"] = len(remote - refs)
    stats["failed"] += stats["extra_remote"]
    for relative in sorted(remote - refs):
        report("extra_remote", relative)
    for relative in sorted(refs & remote):
        if _remote_digest(target, relative) != digests[relative]:
            stats["conflicts"] += 1
            stats["failed"] += 1
            report("conflict", relative)
        else:
            stats["verified"] += 1
            stats["skipped"] += 1

    pending = sorted(refs - remote)
    stats["would_copy"] = len(pending)
    if verify_only:
        stats["failed"] += len(pending)
    if dry_run or verify_only or stats["failed"]:
        for relative in pending:
            report("missing_remote", relative)
        return stats

    for relative in pending:
        try:
            content = _source(base, relative)
            if hashlib.sha256(content).digest() != digests[relative]:
                raise ValueError("origem mudou durante a cópia")
            target.client.put_object(
                Bucket=target.bucket, Key=target.key_for(relative), Body=content,
                ContentType=mimetypes.guess_type(relative)[0] or "application/octet-stream",
                CacheControl="no-store", IfNoneMatch="*",
            )
            if _remote_digest(target, relative) != digests[relative]:
                raise ValueError("conteúdo divergente após a cópia")
            stats["copied"] += 1
            stats["verified"] += 1
        except Exception:
            stats["failed"] += 1
            report("copy_error", relative)
            return stats

    with SessionLocal() as db:
        if _references(db) != (refs, 0) or _remote_inventory(target) != refs:
            stats["failed"] += 1
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="confere e migra anexos locais para S3 ou R2 sem sobrescrever objetos")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--local-only", action="store_true", help="confere o disco com o banco sem acessar S3")
    mode.add_argument("--dry-run", action="store_true", help="compara banco, disco e bucket sem gravar")
    mode.add_argument("--verify-only", action="store_true", help="exige cópia completa sem gravar")
    parser.add_argument("--show-paths", action="store_true", help="mostra caminhos divergentes em terminal privado")
    args = parser.parse_args()
    try:
        result = migrate(**vars(args))
    except Exception as exc:
        print(json.dumps({"event": "migration_failed", "type": type(exc).__name__}))
        return 1
    print(json.dumps({"event": "migration_finished", **result}))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
