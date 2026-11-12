"""
Copia os uploads do disco local para o bucket S3/R2 configurado no ambiente.

Uso (a partir de backend/, com as variáveis S3_* definidas):
    python -m scripts.migrate_uploads_to_s3            # copia e confere
    python -m scripts.migrate_uploads_to_s3 --dry-run  # só lista o que seria copiado

É idempotente: arquivo já presente no bucket com o mesmo conteúdo é pulado.
Os arquivos locais não são removidos; apague o volume só depois de validar a aplicação com STORAGE_BACKEND=s3.
"""
import argparse
import hashlib
import json
import mimetypes
import sys
from pathlib import Path

from app.config import settings
from app.services.storage import S3Storage


def _md5(content: bytes) -> str:
    return hashlib.md5(content).hexdigest()


# COPIA CADA ARQUIVO DO DIRETORIO LOCAL E CONFERE O CONTEUDO GRAVADO NO BUCKET
def migrate(dry_run: bool) -> dict[str, int]:
    base = Path(settings.UPLOAD_DIR).resolve()
    target = S3Storage(
        bucket=settings.S3_BUCKET,
        endpoint_url=settings.S3_ENDPOINT_URL,
        region=settings.S3_REGION,
        access_key_id=settings.S3_ACCESS_KEY_ID,
        secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        key_prefix=settings.S3_KEY_PREFIX,
    )
    stats = {"copied": 0, "skipped": 0, "failed": 0}

    for path in sorted(p for p in base.rglob("*") if p.is_file() and p.name != ".gitkeep"):
        relative = path.relative_to(base).as_posix()
        try:
            content = path.read_bytes()
            checksum = _md5(content)

            # já migrado com o mesmo conteúdo: nada a fazer
            if target.exists(relative) and _md5(target.read(relative)) == checksum:
                stats["skipped"] += 1
                continue

            if dry_run:
                print(json.dumps({"event": "would_copy", "path": relative, "bytes": len(content)}))
                stats["copied"] += 1
                continue

            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            target.save(relative, content, content_type)

            # relê do bucket para garantir que o que foi gravado é idêntico ao original
            if _md5(target.read(relative)) != checksum:
                raise RuntimeError("checksum divergente após o upload")

            stats["copied"] += 1
            print(json.dumps({"event": "copied", "path": relative, "bytes": len(content), "md5": checksum}))
        except Exception as exc:
            stats["failed"] += 1
            print(json.dumps({"event": "copy_error", "path": relative, "error": str(exc)}), file=sys.stderr)

    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="migra uploads locais para s3/r2")
    parser.add_argument("--dry-run", action="store_true", help="lista os arquivos sem copiar")
    args = parser.parse_args()

    result = migrate(args.dry_run)
    print(json.dumps({"event": "migration_finished", "dry_run": args.dry_run, **result}))
    sys.exit(1 if result["failed"] else 0)
