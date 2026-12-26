import hashlib
import json
import logging
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.db.models import EngineMode
from app.services import cv_service, llm_service
from app.services.ai_configuration import active_config

logger = logging.getLogger("audit.ai_factory")


def provider_scope(config) -> str:
    # não inclui a chave, permite sua rotação com o mesmo destino
    if config is None or config.engine_mode != EngineMode.LLM:
        return "local"
    params = [config.id, config.provider_id, config.base_url, config.model_name]
    return hashlib.sha256(json.dumps(params).encode()).hexdigest()


def _run(
    user_id: int,
    path: str,
    db: Session,
    local: Callable[[str], dict],
    remote: Callable[..., dict],
) -> tuple[dict[str, Any], EngineMode]:
    config = active_config(db, user_id)
    wants_llm = bool(config and config.engine_mode == EngineMode.LLM)
    info = getattr(db, "info", {})
    changed = "provider_scope" in info and info["provider_scope"] != provider_scope(config)
    if wants_llm and not changed:
        try:
            result = remote(path, config)
            result["requested_engine"] = "llm"
            return result, EngineMode.LLM
        except Exception as exc:
            logger.warning({"event": "factory_llm_fallback", "type": type(exc).__name__, "user_id": user_id})
    try:
        result = local(path)
    except Exception as exc:
        logger.warning({"event": "factory_manual_review", "type": type(exc).__name__, "user_id": user_id})
        result = {"engine": "local_cv", "status": "manual_review_required",
                  "fallback_reason": "Não foi possível ler o arquivo. Revise o original."}
    result["requested_engine"] = "llm" if wants_llm else "local_cv"
    if wants_llm:
        reason = "Modelo indisponível ou resposta inválida. Foi usada a análise local."
        if changed:
            reason = "Configuração de IA alterada durante a espera. Foi usada a análise local."
        result["fallback_reason"] = " ".join([reason, result.get("fallback_reason", "")]).strip()
    return result, EngineMode.LOCAL


def analyze_physical_photo(user_id: int, absolute_path: str, db: Session) -> dict:
    result, _ = _run(user_id, absolute_path, db, cv_service.analyze_physical_photo, llm_service.analyze_physical_photo)
    return result


def extract_clinical_document(user_id: int, absolute_path: str, db: Session) -> tuple[dict, EngineMode]:
    return _run(user_id, absolute_path, db, cv_service.extract_clinical_document, llm_service.extract_clinical_document)
