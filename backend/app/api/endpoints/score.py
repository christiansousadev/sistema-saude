import logging
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.db.session import get_db
from app.schemas.score import ScoreHistoryPoint, ScoreHistoryResponse, VitalityScoreResponse
from app.services import biomarker_catalog, vitality_score

logger = logging.getLogger("audit.score")

router = APIRouter(prefix="/score", tags=["score"])


# GARANTE QUE OS EXAMES DO USUARIO ESTEJAM NORMALIZADOS ANTES DO CALCULO
def _ensure_results(db: Session, user_id: int, sex: str | None) -> None:
    try:
        index = biomarker_catalog.load_index(db)
        biomarker_catalog.ensure_user_results_synced(db, user_id, index, sex)
    except Exception as exc:
        # sem normalização o pilar de exames usa só a recência; o índice continua disponível
        db.rollback()
        logger.error({"event": "score_results_sync_error", "user_id": user_id, "error": str(exc)})


# CALCULA O VITALITY SCORE DO DIA COM A DECOMPOSICAO POR PILAR
@router.get("/today", response_model=VitalityScoreResponse)
def get_today_score(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    # dia no fuso do usuário; sem ele vale a data do servidor
    target_date: date | None = Query(default=None, alias="date"),
):
    try:
        day = target_date or date.today()
        _ensure_results(db, current_user.id, current_user.sex)
        result = vitality_score.compute_and_store(db, current_user.id, day)

        logger.info({
            "event": "vitality_score_computed",
            "user_id": current_user.id,
            "date": str(day),
            "score": result["score"],
            "coverage": result["coverage"],
            "algo_version": result["algo_version"],
        })
        return VitalityScoreResponse(**result)
    except Exception as exc:
        logger.error({"event": "vitality_score_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao calcular índice de vitalidade",
        )


# RETORNA A SERIE DIARIA DO INDICE NOS ULTIMOS DIAS
@router.get("/history", response_model=ScoreHistoryResponse)
def get_score_history(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    days: int = Query(default=30, ge=7, le=180),
    end_date: date | None = Query(default=None),
):
    try:
        end = end_date or date.today()
        _ensure_results(db, current_user.id, current_user.sex)
        history = vitality_score.compute_history(db, current_user.id, end, days)

        scored = [day["score"] for day in history if day["score"] is not None]
        return ScoreHistoryResponse(
            days=days,
            points=[
                ScoreHistoryPoint(date=day["date"], score=day["score"], coverage=day["coverage"])
                for day in history
            ],
            average=round(sum(scored) / len(scored), 1) if scored else None,
            algo_version=vitality_score.ALGO_VERSION,
        )
    except Exception as exc:
        logger.error({"event": "vitality_score_history_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar histórico do índice de vitalidade",
        )
