import asyncio
import json
import logging
import time
import uuid
from contextvars import ContextVar

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders

from app.config import settings
from app.services import jobs

_request_id = ContextVar("request_id", default=None)
logger = logging.getLogger("audit.http")
_SAFE_FIELDS = {
    "event", "user_id", "record_id", "job_id", "attempt", "status_code", "elapsed_ms",
    "method", "route", "kind", "backend", "count", "token_id", "patient_user_id",
    "target_user", "admin_id", "engine", "type", "total",
}


class AuditFormatter(logging.Formatter):
    def format(self, record):
        msg = record.msg
        if isinstance(msg, str) and msg.startswith("{"):
            try:
                msg = json.loads(msg)
            except ValueError:
                msg = {}
        if not isinstance(msg, dict):
            msg = {}
        entry = {k: v for k, v in msg.items() if k in _SAFE_FIELDS and isinstance(v, (int, float, str))}
        entry.update(ts=round(record.created, 3), level=record.levelname,
                     logger=record.name, request_id=_request_id.get())
        return json.dumps(entry, ensure_ascii=False)


def setup_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(AuditFormatter())
    audit = logging.getLogger("audit")
    audit.setLevel(logging.INFO)
    audit.handlers = [handler]
    audit.propagate = False
    # o registro http abaixo usa apenas o modelo da rota, sem url nem parâmetros
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


async def validation_error(request: Request, exc):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(e["loc"]), "type": e["type"], "msg": e["msg"]}
        for e in exc.errors()
    ]})


class RequestPolicy:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        request_id = uuid.uuid4().hex
        token = _request_id.set(request_id)
        start = time.perf_counter()
        received = 0
        status = 500

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > settings.MAX_REQUEST_BYTES:
                raise HTTPException(413, "requisição muito grande")
            return message

        async def secured_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                scope["response_started"] = True
                status = message["status"]
                response = MutableHeaders(scope=message)
                response["x-request-id"] = request_id
                response["x-response-time-ms"] = str(round((time.perf_counter() - start) * 1000, 1))
                response["Cache-Control"] = "no-store"
                response["Referrer-Policy"] = "no-referrer"
                response["X-Content-Type-Options"] = "nosniff"
                if settings.APP_ENV == "production":
                    response["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        try:
            if scope["method"] not in {"GET", "HEAD", "OPTIONS"}:
                origin = headers.get("origin")
                if ((origin and origin not in settings.ALLOWED_ORIGINS)
                    or (not origin and (headers.get("sec-fetch-site") == "cross-site"
                        or (settings.APP_ENV == "production" and headers.get("cookie"))))):
                    return await JSONResponse({"detail": "origem inválida"}, 403)(scope, receive, secured_send)
            length = headers.get("content-length", "0")
            if not length.isdigit() or len(length) > 16 or int(length) > settings.MAX_REQUEST_BYTES:
                return await JSONResponse({"detail": "requisição muito grande"}, 413)(scope, receive, secured_send)
            await self.app(scope, limited_receive, secured_send)
        except Exception as exc:
            logger.error({"event": "request_error", "type": type(exc).__name__})
            if "response_started" in scope:
                raise
            await JSONResponse({"detail": "erro interno no servidor"}, 500)(scope, receive, secured_send)
        finally:
            logger.info({"event": "request", "method": scope["method"], "status_code": status,
                         "route": getattr(scope.get("route"), "path", "unmatched"),
                         "elapsed_ms": round((time.perf_counter() - start) * 1000, 1)})
            _request_id.reset(token)


async def run_worker():
    next_cleanup = 0.0
    while True:
        if time.monotonic() >= next_cleanup:
            try:
                await asyncio.to_thread(jobs.cleanup)
            except Exception:
                logger.error({"event": "job_cleanup_error"})
            next_cleanup = time.monotonic() + 3600
        await asyncio.to_thread(jobs.dispatch_pending)
        await asyncio.sleep(5)
