import io
import logging
import tempfile
import uuid
from abc import ABC, abstractmethod
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from fastapi import HTTPException, UploadFile, status

from app.config import settings

logger = logging.getLogger("audit.storage")

_ALLOWED_IMAGE = {".jpg", ".jpeg", ".png", ".webp"}
_ALLOWED_DOC = {".pdf", ".jpg", ".jpeg", ".png"}
_MAX_BYTES = 10 * 1024 * 1024  # 10 MB
_CHUNK_BYTES = 1024 * 1024  # 1 MB por bloco de leitura

# mapeamento extensão → MIME types aceitos para validação de conteúdo real (M-7)
_EXT_TO_MIMES: dict[str, set[str]] = {
    ".jpg":  {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".png":  {"image/png"},
    ".webp": {"image/webp"},
    ".pdf":  {"application/pdf"},
}

_EXT_TO_CONTENT_TYPE: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}


class StorageBackend(ABC):
    """Contrato de armazenamento de uploads; o caminho relativo é sempre tipo/user_id/arquivo."""

    name: str

    @abstractmethod
    def save(self, relative: str, content: bytes, content_type: str) -> None: ...

    @abstractmethod
    def read(self, relative: str) -> bytes: ...

    @abstractmethod
    def delete(self, relative: str) -> None: ...

    @abstractmethod
    def exists(self, relative: str) -> bool: ...

    # url temporária de leitura direta; None quando o backend serve pelo próprio processo
    def presigned_url(self, relative: str, expires_in: int | None = None) -> str | None:
        return None

    # CAMINHO LOCAL DO ARQUIVO PARA OCR E VISAO; BACKENDS REMOTOS BAIXAM PARA TEMPORARIO
    @contextmanager
    def local_copy(self, relative: str) -> Iterator[Path]:
        suffix = Path(relative).suffix
        handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        try:
            handle.write(self.read(relative))
            handle.close()
            yield Path(handle.name)
        finally:
            handle.close()
            Path(handle.name).unlink(missing_ok=True)


class LocalStorage(StorageBackend):
    name = "local"

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()

    # RESOLVE O CAMINHO E GARANTE QUE ELE NAO ESCAPA DO DIRETORIO BASE
    def path_for(self, relative: str) -> Path:
        target = (self.base_dir / relative).resolve()
        try:
            target.relative_to(self.base_dir)
        except ValueError as exc:
            raise ValueError("caminho fora do diretório de uploads") from exc
        return target

    def save(self, relative: str, content: bytes, content_type: str) -> None:
        target = self.path_for(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def read(self, relative: str) -> bytes:
        return self.path_for(relative).read_bytes()

    def delete(self, relative: str) -> None:
        self.path_for(relative).unlink(missing_ok=True)

    def exists(self, relative: str) -> bool:
        return self.path_for(relative).is_file()

    # arquivo já está em disco: entrega o próprio caminho, sem cópia
    @contextmanager
    def local_copy(self, relative: str) -> Iterator[Path]:
        yield self.path_for(relative)


class S3Storage(StorageBackend):
    """Armazenamento compatível com S3: AWS S3, Cloudflare R2, MinIO."""

    name = "s3"

    def __init__(
        self,
        bucket: str,
        endpoint_url: str | None = None,
        region: str = "auto",
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        key_prefix: str = "",
        presign_expire_seconds: int = 120,
        client: Any | None = None,
    ) -> None:
        if not bucket:
            raise ValueError("S3_BUCKET é obrigatório quando STORAGE_BACKEND=s3")

        self.bucket = bucket
        self.key_prefix = key_prefix.strip("/")
        self.presign_expire_seconds = presign_expire_seconds

        if client is not None:
            self.client = client
            return

        # import tardio: quem usa storage local não precisa do boto3 carregado
        import boto3
        from botocore.config import Config

        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url or None,
            region_name=region or "auto",
            aws_access_key_id=access_key_id or None,
            aws_secret_access_key=secret_access_key or None,
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=30,
            ),
        )

    def key_for(self, relative: str) -> str:
        clean = relative.lstrip("/")
        if ".." in clean.split("/"):
            raise ValueError("caminho inválido para o storage")
        return f"{self.key_prefix}/{clean}" if self.key_prefix else clean

    def save(self, relative: str, content: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=self.key_for(relative),
            Body=content,
            ContentType=content_type,
            CacheControl="no-store",
        )

    def read(self, relative: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=self.key_for(relative))
        return response["Body"].read()

    def delete(self, relative: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self.key_for(relative))

    def exists(self, relative: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=self.key_for(relative))
            return True
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    # GERA URL ASSINADA DE CURTA DURACAO PARA LEITURA DIRETA DO OBJETO
    def presigned_url(self, relative: str, expires_in: int | None = None) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": self.key_for(relative)},
            ExpiresIn=expires_in or self.presign_expire_seconds,
        )


_backend: StorageBackend | None = None


# CONSTROI O BACKEND CONFIGURADO EM STORAGE_BACKEND
def _build_backend() -> StorageBackend:
    kind = settings.STORAGE_BACKEND.strip().lower()
    if kind == "local":
        return LocalStorage(settings.UPLOAD_DIR)
    if kind == "s3":
        return S3Storage(
            bucket=settings.S3_BUCKET,
            endpoint_url=settings.S3_ENDPOINT_URL,
            region=settings.S3_REGION,
            access_key_id=settings.S3_ACCESS_KEY_ID,
            secret_access_key=settings.S3_SECRET_ACCESS_KEY,
            key_prefix=settings.S3_KEY_PREFIX,
            presign_expire_seconds=settings.S3_PRESIGN_EXPIRE_SECONDS,
        )
    raise ValueError(f"STORAGE_BACKEND inválido: {settings.STORAGE_BACKEND!r} (use local ou s3)")


# RETORNA O BACKEND ATIVO, CRIADO UMA UNICA VEZ POR PROCESSO
def get_storage() -> StorageBackend:
    global _backend
    if _backend is None:
        _backend = _build_backend()
        logger.info({"event": "storage_backend_ready", "backend": _backend.name})
    return _backend


# TROCA O BACKEND ATIVO; USADO NOS TESTES E EM SCRIPTS DE MIGRACAO
def set_storage(backend: StorageBackend | None) -> None:
    global _backend
    _backend = backend


# caminho absoluto em disco; só faz sentido com o backend local
def abs_path(relative: str) -> Path:
    return Path(settings.UPLOAD_DIR).resolve() / relative


# ENTREGA UM CAMINHO LOCAL TEMPORARIO DO ARQUIVO, QUALQUER QUE SEJA O BACKEND
@contextmanager
def local_copy(relative: str) -> Iterator[Path]:
    with get_storage().local_copy(relative) as path:
        yield path


def _validate_mime(content: bytes, suffix: str) -> None:
    """Valida o conteúdo real do arquivo contra os MIME types permitidos para a extensão."""
    try:
        import magic
    except ImportError as exc:
        # sem python-magic não há como validar o conteúdo real — recusa o upload em vez de degradar
        logger.error({"event": "storage_mime_check_unavailable", "reason": "python-magic não instalado"})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="validação de conteúdo de arquivo indisponível no servidor",
        ) from exc

    detected = magic.from_buffer(content, mime=True)
    allowed = _EXT_TO_MIMES.get(suffix, set())
    if detected not in allowed:
        logger.warning({
            "event": "storage_mime_rejected",
            "detected_mime": detected,
            "expected_suffix": suffix,
        })
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"conteúdo do arquivo não corresponde à extensão {suffix} (detectado: {detected})",
        )


# LE O ARQUIVO EM BLOCOS E ABORTA CEDO SE ULTRAPASSAR O LIMITE
def _read_with_limit(file: UploadFile, max_bytes: int) -> bytes:
    """evita carregar um upload gigante inteiro na memória antes de rejeitar."""
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = file.file.read(_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"arquivo excede {max_bytes // (1024 * 1024)} MB",
                )
            chunks.append(chunk)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "storage_read_error", "error": str(exc)})
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="falha ao ler arquivo")

    return b"".join(chunks)


# VALIDA E SALVA O ARQUIVO ENVIADO PELO USUARIO NO BACKEND ATIVO
def save_upload(
    file: UploadFile,
    subfolder: str,
    allowed_ext: set[str] | None = None,
    max_bytes: int = _MAX_BYTES,
) -> str:
    if allowed_ext is None:
        allowed_ext = _ALLOWED_IMAGE | _ALLOWED_DOC

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed_ext:
        logger.warning({"event": "storage_rejected", "filename": file.filename, "suffix": suffix})
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"extensão não permitida: {suffix}. Aceitas: {sorted(allowed_ext)}",
        )

    # leitura em blocos com corte antecipado — não esgota memória com upload malicioso grande
    content = _read_with_limit(file, max_bytes)

    # valida o conteúdo real do arquivo (M-7)
    _validate_mime(content, suffix)
    try:
        if suffix == ".pdf":
            import pypdfium2 as pdfium
            with pdfium.PdfDocument(content) as pdf:
                if len(pdf) > settings.MAX_PDF_PAGES:
                    raise HTTPException(413, "limite de páginas do PDF excedido")
                if not len(pdf):
                    raise HTTPException(422, "PDF sem páginas")
        else:
            from PIL import Image
            with Image.open(io.BytesIO(content)) as img:
                if img.width * img.height > settings.MAX_IMAGE_PIXELS or getattr(img, "n_frames", 1) > 1:
                    raise HTTPException(413, "imagem excede os limites de resolução ou quadros")
                img.verify()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(415, "documento inválido ou protegido") from exc

    # nome aleatório: o nome original nunca vira chave de storage
    relative = f"{subfolder}/{uuid.uuid4().hex}{suffix}"
    backend = get_storage()

    try:
        backend.save(relative, content, _EXT_TO_CONTENT_TYPE.get(suffix, "application/octet-stream"))
        logger.info({"event": "storage_saved", "backend": backend.name, "path": relative, "bytes": len(content)})
        return relative
    except Exception as exc:
        delete_file(relative)
        logger.error({"event": "storage_write_error", "backend": backend.name, "path": relative, "error": str(exc)})
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="falha ao gravar arquivo")


# COMPENSA UMA GRAVAÇÃO PARCIAL E DELEGA FALHAS À FILA
def delete_file(relative: str) -> None:
    try:
        get_storage().delete(relative)
        logger.info({"event": "storage_deleted"})
    except Exception:
        from app.db import session
        from app.services.jobs import enqueue_delete

        try:
            with session.SessionLocal() as db:
                enqueue_delete(db, relative)
                db.commit()
            logger.warning({"event": "storage_delete_deferred"})
        except Exception:
            # a reconciliação inventaria objetos sem referência após perda simultânea
            logger.error({"event": "storage_reconciliation_required"})
