import asyncio
import contextlib
import logging
import mimetypes
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.router import api_router
from app.config import settings
from app.core.deps import _extract_token, resolve_user_from_token
from app.core.limiter import limiter
from app.core.operations import RequestPolicy, run_worker, setup_logging, validation_error
from app.db import session
from app.db.models import BiomarkerCatalog, PendingJob
from app.db.session import get_db
from app.services import biomarker_catalog, storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    if settings.STORAGE_BACKEND == "local":
        Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    storage.get_storage()
    with session.SessionLocal() as db:
        # serializa a primeira carga quando duas réplicas iniciam juntas
        if db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(75180931)"))
        biomarker_catalog.seed_catalog(db)
    worker = asyncio.create_task(run_worker()) if settings.JOB_WORKER else None
    try:
        yield
    finally:
        if worker:
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker


app = FastAPI(
    title="Sistema Saúde API",
    version="4.1.0",
    openapi_url="/openapi.json" if settings.APP_ENV != "production" else None,
    docs_url="/docs" if settings.APP_ENV != "production" else None,
    redoc_url="/redoc" if settings.APP_ENV != "production" else None,
    lifespan=lifespan,
)

# ─── RATE LIMITER ─────────────────────────────────────────────────────────────

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ─── MIDDLEWARES ──────────────────────────────────────────────────────────────

app.add_exception_handler(RequestValidationError, validation_error)
app.add_middleware(RequestPolicy)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    # métodos e headers explícitos ao invés de wildcard
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
)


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
    if file_owner_id != user.id:
        logging.getLogger("audit.storage").warning({"event": "private_upload_denied", "user_id": user.id})
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="acesso negado")
    user_id = user.id

    relative = f"{subfolder}/{filename}"
    if db.query(PendingJob.id).filter_by(kind="delete", target=relative).first():
        raise HTTPException(status_code=404, detail="arquivo removido")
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

        cache_headers = {"Cache-Control": "no-store"}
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

@app.get("/ready", tags=["infra"])
def ready():
    try:
        with session.SessionLocal() as db:
            if db.bind.dialect.name == "postgresql":
                db.execute(text("SET LOCAL statement_timeout = '2s'"))
                if db.scalar(text("SELECT version_num FROM alembic_version")) != "e1f2a3b4c5d6":
                    raise RuntimeError("schema")
            if not db.query(BiomarkerCatalog.id).first():
                raise RuntimeError("catalog")
            db.query(PendingJob.id).limit(1).all()
        if settings.RATE_LIMIT_STORAGE_URI != "memory://" and not limiter._storage.check():
            raise RuntimeError("limiter")
        return {"status": "ready"}
    except Exception:
        logging.getLogger("audit.startup").error({"event": "readiness_failed"})
        return JSONResponse({"status": "unavailable"}, status_code=503)
