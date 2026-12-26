from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.core.deps import CurrentSuperadmin, DBSession
from app.db.models import ApiConfiguration, User
from app.schemas.auth import UserResponse
from app.schemas.config import ApiConfigCreate, ApiConfigResponse
from app.services.ai_configuration import active_config, public_config, save_config


class AdminUserListResponse(UserResponse):
    clinical_count: int
    physical_count: int
    active_engine: str | None = None


router = APIRouter(prefix="/users", tags=["Admin"])


@router.get("/", response_model=list[AdminUserListResponse])
def list_users(
    db: DBSession,
    current_superadmin: CurrentSuperadmin,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    from sqlalchemy import func
    from app.db.models import ClinicalTest, PhysicalEvolution

    # subqueries para contagens
    clinical_sq = (
        db.query(ClinicalTest.user_id, func.count(ClinicalTest.id).label("c_count"))
        .group_by(ClinicalTest.user_id)
        .subquery()
    )

    physical_sq = (
        db.query(PhysicalEvolution.user_id, func.count(PhysicalEvolution.id).label("p_count"))
        .group_by(PhysicalEvolution.user_id)
        .subquery()
    )

    config_sq = (
        db.query(ApiConfiguration.user_id, ApiConfiguration.engine_mode)
        .filter(ApiConfiguration.is_active.is_(True))
        .subquery()
    )

    results = (
        db.query(
            User,
            func.coalesce(clinical_sq.c.c_count, 0).label("clinical_count"),
            func.coalesce(physical_sq.c.p_count, 0).label("physical_count"),
            config_sq.c.engine_mode.label("active_engine"),
        )
        .outerjoin(clinical_sq, User.id == clinical_sq.c.user_id)
        .outerjoin(physical_sq, User.id == physical_sq.c.user_id)
        .outerjoin(config_sq, User.id == config_sq.c.user_id)
        .order_by(User.id)
        .offset(skip)
        .limit(limit)
        .all()
    )

    out = []
    for u, c_count, p_count, engine in results:
        data = UserResponse.model_validate(u).model_dump()
        data["clinical_count"] = c_count
        data["physical_count"] = p_count
        data["active_engine"] = engine.value if engine else None
        out.append(data)

    return out


@router.get("/{user_id}/config", response_model=ApiConfigResponse | None)
def get_user_config(user_id: int, db: DBSession, current_superadmin: CurrentSuperadmin):
    if not db.get(User, user_id):
        raise HTTPException(status_code=404, detail="usuário não encontrado")
    return public_config(active_config(db, user_id))


@router.post("/{user_id}/config", response_model=ApiConfigResponse)
def update_user_config(
    user_id: int,
    config_in: ApiConfigCreate,
    db: DBSession,
    current_superadmin: CurrentSuperadmin,
):
    return save_config(db, user_id, current_superadmin.id, config_in)
