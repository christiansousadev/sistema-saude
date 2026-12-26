"""Persistência compartilhada pelos formulários do titular e da administração."""

import logging

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import decrypt_api_key, encrypt_api_key
from app.db.models import ApiConfiguration, EngineMode, User
from app.schemas.config import ApiConfigCreate, ApiConfigResponse
from app.services.ai_providers import resolve_provider

logger = logging.getLogger("audit.config")


def active_config(db: Session, user_id: int) -> ApiConfiguration | None:
    return (
        db.query(ApiConfiguration)
        .filter(ApiConfiguration.user_id == user_id, ApiConfiguration.is_active.is_(True))
        .first()
    )


def public_config(config: ApiConfiguration | None) -> ApiConfigResponse | None:
    if config is None:
        return None
    response = ApiConfigResponse.model_validate(config)
    if config.engine_mode == EngineMode.LOCAL:
        return response.model_copy(update={"provider_id": None, "base_url": None, "model_name": None})
    try:
        provider = resolve_provider(config.provider_id, config.base_url, config.model_name)
        if not config.base_url or (not provider.local and not config.has_api_key):
            raise ValueError
        if config.has_api_key and not decrypt_api_key(config.api_key):
            raise ValueError
    except ValueError:
        # nunca devolver ao navegador urls arbitrárias de configurações antigas
        return response.model_copy(update={
            "provider_id": None, "base_url": None, "requires_review": True, "has_api_key": False,
        })
    return response


def save_config(db: Session, user_id: int, actor_id: int, payload: ApiConfigCreate) -> ApiConfigResponse:
    try:
        user = db.query(User).filter(User.id == user_id).with_for_update().first()
        if not user:
            raise HTTPException(status_code=404, detail="usuário não encontrado")
        current = active_config(db, user_id)
        target = current or ApiConfiguration(user_id=user_id, is_active=True)

        if payload.engine_mode == EngineMode.LOCAL:
            target.provider_id = target.base_url = target.model_name = target.api_key = None
        else:
            try:
                provider = resolve_provider(payload.provider_id, payload.base_url, payload.model_name)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            same_target = (target.engine_mode == EngineMode.LLM
                           and target.provider_id == provider.provider_id and target.base_url == provider.base_url)
            key = payload.api_key.get_secret_value().strip() if payload.api_key else ""
            if key:
                target.api_key = encrypt_api_key(key)
            elif not same_target or payload.clear_api_key:
                if not provider.local:
                    raise HTTPException(status_code=422, detail="informe uma nova chave ou selecione o motor local")
                target.api_key = None
            elif target.api_key and not decrypt_api_key(target.api_key):
                raise HTTPException(status_code=422, detail="chave salva indisponível, informe uma nova chave")
            if not provider.local and not target.api_key:
                raise HTTPException(status_code=422, detail="chave do provedor obrigatória")
            target.provider_id = provider.provider_id
            target.base_url = provider.base_url
            target.model_name = payload.model_name

        target.engine_mode = payload.engine_mode
        for field in ("clinical_system_prompt", "physical_system_prompt"):
            if field in payload.model_fields_set:
                setattr(target, field, getattr(payload, field) or None)
        db.add(target)
        db.flush()
        result = public_config(target)
        assert result is not None
        db.commit()
        logger.info({"event": "config_saved", "user_id": user_id, "actor_id": actor_id, "engine": result.engine_mode})
        return result
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="configuração alterada em paralelo, recarregue a tela") from exc
    except Exception as exc:
        db.rollback()
        logger.error({"event": "config_save_error", "user_id": user_id, "type": type(exc).__name__})
        raise HTTPException(status_code=500, detail="erro ao salvar a configuração") from exc
