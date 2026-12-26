import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.services.ai_configuration import active_config, public_config, save_config
from app.services.ai_providers import Provider, available_providers
from app.db.models import ApiConfiguration
from app.db.session import get_db
from app.schemas.config import ApiConfigCreate, ApiConfigResponse

logger = logging.getLogger("audit.config")

router = APIRouter(prefix="/config", tags=["config"])


@router.get("/providers", response_model=list[Provider])
def get_providers(current_user: CurrentUser):
    return available_providers()


@router.get("/active", response_model=ApiConfigResponse | None)
def get_active_config(current_user: CurrentUser, db: Annotated[Session, Depends(get_db)]):
    return public_config(active_config(db, current_user.id))


@router.post("/", response_model=ApiConfigResponse, status_code=status.HTTP_201_CREATED)
def upsert_config(
    payload: ApiConfigCreate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    return save_config(db, current_user.id, current_user.id, payload)


# REMOVE CONFIGURACAO DO USUARIO
@router.delete("/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_config(
    config_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        config = (
            db.query(ApiConfiguration)
            .filter(
                ApiConfiguration.id == config_id,
                ApiConfiguration.user_id == current_user.id,
            )
            .first()
        )
        if not config:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="configuração não encontrada")

        db.delete(config)
        db.commit()
        logger.info({"event": "config_deleted", "config_id": config_id, "user_id": current_user.id})

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "config_delete_error", "config_id": config_id, "type": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao remover configuração",
        )
