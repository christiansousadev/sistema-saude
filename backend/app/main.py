import json
import logging
import mimetypes
import re
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from slowapi import _rate_limit_exceeded_handler
from sqlalchemy.orm import Session
from slowapi.errors import RateLimitExceeded

from app.api.router import api_router
from app.config import settings
from app.core.deps import _extract_token, resolve_user_from_token
from app.core.limiter import limiter
from app.db.models import RefreshToken
from app.db.session import SessionLocal, get_db
from app.services import storage


# ─── CONFIGURA LOGGING ESTRUTURADO ────────────────────────────────────────────

class _JsonFormatter(logging.Formatter):
    """serializa registros de auditoria (dict) para json de uma linha."""

    def format(self, record: logging.LogRecord) -> str:  # type: ignore[override]
        if isinstance(record.msg, dict):
            entry = {
                "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
                "level": record.levelname,
                "logger": record.name,
                **record.msg,
            }
            return json.dumps(entry, ensure_ascii=False, default=str)
        return super().format(record)


def _setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_JsonFormatter())

    # aplica o formatter estruturado em TODOS os loggers de auditoria
    audit_loggers = (
        "audit.auth",
        "audit.clinical",
        "audit.physical",
        "audit.config",
        "audit.deps",
        "audit.ai_factory",
        "audit.storage",
        "audit.llm_service",
        "audit.cv_service",
        "audit.security",
        "audit.api.admin",
        "audit.startup",
        "audit.error",
        "audit.db",
        "audit.habits",
        "audit.nutrition",
        "audit.training",
        "audit.score",
        "audit.export",
    )
    for name in audit_loggers:
        log = logging.getLogger(name)
        log.setLevel(logging.DEBUG)
        log.handlers = [handler]
        log.propagate = False

    # uvicorn e sqlalchemy continuam no formato padrão
    logging.getLogger("uvicorn.access").setLevel(logging.INFO)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


# ─── CICLO DE VIDA DA APLICACAO ───────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()

    # garante que o diretório de uploads exista na inicialização
    upload_path = Path(settings.UPLOAD_DIR).resolve()
    upload_path.mkdir(parents=True, exist_ok=True)

    # configuração de storage inválida derruba o startup em vez de falhar no primeiro upload
    storage_backend = storage.get_storage()

    startup_log = logging.getLogger("audit.startup")
    startup_log.setLevel(logging.INFO)
    startup_log.info({
        "event": "app_started",
        "env": settings.APP_ENV,
        "upload_dir": str(upload_path),
        "storage_backend": storage_backend.name,
        "allowed_origins": settings.ALLOWED_ORIGINS,
    })

    # M-5a: limpa refresh tokens expirados no startup para manter a tabela enxuta
    try:
        from datetime import datetime, timezone
        db = SessionLocal()
        deleted = (
            db.query(RefreshToken)
            .filter(RefreshToken.expires_at < datetime.now(timezone.utc))
            .delete()
        )
        db.commit()
        db.close()
        if deleted:
            startup_log.info({"event": "expired_refresh_tokens_cleaned", "count": deleted})
    except Exception as exc:
        startup_log.warning({"event": "refresh_token_cleanup_error", "error": str(exc)})

    # semeia o catálogo clínico e normaliza exames antigos; idempotente a cada startup
    try:
        from app.services import biomarker_catalog
        db = SessionLocal()
        try:
            seeded = biomarker_catalog.seed_catalog(db)
            backfilled = biomarker_catalog.backfill_all(db)
        finally:
            db.close()
        startup_log.info({"event": "biomarker_catalog_ready", **seeded, **backfilled})
    except Exception as exc:
        startup_log.warning({"event": "biomarker_catalog_startup_error", "error": str(exc)})

    yield

    startup_log.info({"event": "app_shutdown"})


# ─── INSTANCIA FASTAPI ────────────────────────────────────────────────────────

app = FastAPI(
    title="Sistema Saúde API",
    version="4.0.0",
    docs_url="/docs" if settings.APP_ENV != "production" else None,
    redoc_url="/redoc" if settings.APP_ENV != "production" else None,
    lifespan=lifespan,
)

# ─── RATE LIMITER ─────────────────────────────────────────────────────────────

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ─── MIDDLEWARES ──────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    # métodos e headers explícitos ao invés de wildcard
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)


@app.middleware("http")
async def _request_id_middleware(request: Request, call_next):
    """injeta x-request-id em cada resposta para rastreabilidade."""
    request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["x-request-id"] = request_id
    response.headers["x-response-time-ms"] = str(elapsed_ms)
    return response


# ─── HANDLER DE ERROS NAO TRATADOS ───────────────────────────────────────────

@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception):
    logger = logging.getLogger("audit.error")
    logger.error({
        "event": "unhandled_exception",
        "path": request.url.path,
        "method": request.method,
        "error": str(exc),
        "type": type(exc).__name__,
    })
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "erro interno no servidor"},
    )


# ─── ROUTERS ─────────────────────────────────────────────────────────────────

app.include_router(api_router)


# ─── ARQUIVOS DE UPLOAD — ENDPOINT AUTENTICADO ───────────────────────────────
# SEGURANÇA: NÃO usar StaticFiles para uploads — requer autenticação e IDOR check

@app.get("/uploads/{subfolder:path}/{filename}", tags=["uploads"])
def serve_upload(
    subfolder: str,
    filename: str,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """
    Serve arquivos de upload com verificação de propriedade.
    O path é no formato /uploads/<tipo>/<user_id>/<filename>
    ex: /uploads/physical/7/abc123.jpg

    Com STORAGE_BACKEND=s3 a resposta é um redirect 307 para uma url assinada de curta
    duração, emitida só depois das mesmas checagens de autenticação e propriedade.
    """
    # valida que subfolder e filename não contenham path traversal
    if ".." in subfolder or ".." in filename:
        raise HTTPException(status_code=400, detail="caminho inválido")
    if not re.match(r"^[a-zA-Z0-9_/\-]+$", subfolder):
        raise HTTPException(status_code=400, detail="caminho inválido")
    if not re.match(r"^[a-zA-Z0-9_\-\.]+$", filename):
        raise HTTPException(status_code=400, detail="nome de arquivo inválido")

    # o caminho precisa ter exatamente <tipo>/<user_id>: sem o dono no caminho não há como autorizar
    parts = subfolder.split("/")
    if len(parts) != 2 or not parts[1].isdigit():
        raise HTTPException(status_code=400, detail="caminho de usuário inválido")
    file_owner_id = int(parts[1])

    # S-1: reaproveita a mesma extração/validação de token usada nas rotas protegidas (core/deps)
    # <img> e <Image> enviam o cookie automaticamente para same-site requests
    jwt_token = _extract_token(request)
    if not jwt_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="autenticação necessária para acessar arquivos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = resolve_user_from_token(jwt_token, db)
    # verifica que o arquivo pertence ao usuário autenticado
    if file_owner_id != user.id and not user.is_superadmin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="acesso negado")
    user_id = user.id

    relative = f"{subfolder}/{filename}"
    backend = storage.get_storage()
    audit = logging.getLogger("audit.storage")

    try:
        if not backend.exists(relative):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="arquivo não encontrado")

        signed_url = backend.presigned_url(relative)
        if signed_url:
            audit.info({"event": "upload_presigned", "backend": backend.name, "path": relative, "user_id": user_id})
            # no-store: a url assinada expira e não pode ficar em cache do navegador ou do service worker
            return RedirectResponse(
                url=signed_url,
                status_code=status.HTTP_307_TEMPORARY_REDIRECT,
                headers={"Cache-Control": "no-store"},
            )

        cache_headers = {"Cache-Control": "private, max-age=300"}
        if isinstance(backend, storage.LocalStorage):
            return FileResponse(backend.path_for(relative), headers=cache_headers)

        # backend remoto sem url assinada: devolve o conteúdo pelo próprio processo
        media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return Response(content=backend.read(relative), media_type=media_type, headers=cache_headers)

    except HTTPException:
        raise
    except ValueError:
        # caminho resolvido fora do diretório de uploads
        raise HTTPException(status_code=400, detail="caminho inválido")
    except Exception as exc:
        audit.error({"event": "upload_serve_error", "backend": backend.name, "path": relative, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao acessar arquivo",
        )

# ─── HEALTHCHECK ─────────────────────────────────────────────────────────────

@app.get("/health", tags=["infra"])
def health():
    # não expõe informação de ambiente ao exterior
    return {"status": "ok"}
