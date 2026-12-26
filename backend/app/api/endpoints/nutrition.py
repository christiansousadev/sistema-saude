import logging
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.db.models import MealEntry, MealFavorite, NutritionGoal, PhysicalEvolution, User
from app.db.session import get_db
from app.schemas.nutrition import (
    ActivityLevel,
    DailyMealsResponse,
    DaySummary,
    FavoriteCreate,
    FavoriteLogRequest,
    FavoriteResponse,
    MacroTotals,
    MealCreate,
    MealResponse,
    MealUpdate,
    MetabolicInput,
    MetabolicProfileResponse,
    NutritionGoalResponse,
    NutritionGoalUpsert,
    NutritionSummaryResponse,
    Sex,
)
from app.services import metabolic

logger = logging.getLogger("audit.nutrition")

router = APIRouter(prefix="/nutrition", tags=["nutrition"])

# tolerâncias de adesão usadas no resumo e no vitality score
KCAL_TOLERANCE = 0.10
PROTEIN_MIN_SHARE = 0.90


# BUSCA O PESO MAIS RECENTE REGISTRADO NA EVOLUCAO FISICA
def _latest_weight(db: Session, user_id: int) -> float | None:
    row = (
        db.query(PhysicalEvolution.weight_kg)
        .filter(PhysicalEvolution.user_id == user_id, PhysicalEvolution.weight_kg.isnot(None))
        .order_by(PhysicalEvolution.recorded_at.desc())
        .first()
    )
    return row[0] if row else None


# REUNE PESO, ALTURA, IDADE E SEXO; FALHA COM 422 LISTANDO O QUE FALTA
def _resolve_profile(db: Session, user: User, payload: MetabolicInput) -> dict:
    weight = payload.weight_kg or _latest_weight(db, user.id)
    sex = payload.sex or user.sex
    age = payload.age
    if age is None and user.birth_date:
        age = metabolic.age_from_birth_date(user.birth_date)

    missing = [
        label
        for label, value in (
            ("peso (registre uma medição ou informe weight_kg)", weight),
            ("altura no perfil", user.height_cm),
            ("idade (data de nascimento no perfil ou age)", age),
            ("sexo (sex)", sex),
        )
        if value is None
    ]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="dados insuficientes para o cálculo: " + "; ".join(missing),
        )

    return metabolic.build_profile(
        weight_kg=float(weight),
        height_cm=float(user.height_cm),
        age=int(age),
        sex=sex,
        activity_level=payload.activity_level,
    )


def _sum_totals(meals: list[MealEntry]) -> MacroTotals:
    return MacroTotals(
        kcal=round(sum(m.kcal for m in meals), 1),
        protein_g=round(sum(m.protein_g for m in meals), 1),
        carbs_g=round(sum(m.carbs_g for m in meals), 1),
        fat_g=round(sum(m.fat_g for m in meals), 1),
    )


def _goal_of(db: Session, user_id: int) -> NutritionGoal | None:
    return db.query(NutritionGoal).filter(NutritionGoal.user_id == user_id).first()


def _resolve_kcal(kcal: float | None, protein_g: float, carbs_g: float, fat_g: float) -> float:
    if kcal is not None:
        return kcal
    return round(metabolic.kcal_from_macros(protein_g, carbs_g, fat_g), 1)


def _get_meal_or_404(db: Session, meal_id: int, user_id: int) -> MealEntry:
    meal = db.query(MealEntry).filter(MealEntry.id == meal_id, MealEntry.user_id == user_id).first()
    if not meal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="refeição não encontrada")
    return meal


def _get_favorite_or_404(db: Session, favorite_id: int, user_id: int) -> MealFavorite:
    favorite = (
        db.query(MealFavorite)
        .filter(MealFavorite.id == favorite_id, MealFavorite.user_id == user_id)
        .first()
    )
    if not favorite:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="favorito não encontrado")
    return favorite


# CALCULA TMB, TDEE E AS METAS DE MACROS DOS TRES OBJETIVOS
@router.get("/profile", response_model=MetabolicProfileResponse)
def get_metabolic_profile(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    activity_level: ActivityLevel = Query(default="light"),
    sex: Sex | None = Query(default=None),
    age: int | None = Query(default=None, ge=10, le=110),
    weight_kg: float | None = Query(default=None, gt=20, le=400),
):
    try:
        payload = MetabolicInput(activity_level=activity_level, sex=sex, age=age, weight_kg=weight_kg)
        return MetabolicProfileResponse(**_resolve_profile(db, current_user, payload))
    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "metabolic_profile_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao calcular perfil metabólico",
        )


# RETORNA A META NUTRICIONAL VIGENTE, OU NULL QUANDO AINDA NAO DEFINIDA
@router.get("/goals", response_model=NutritionGoalResponse | None)
def get_goal(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        goal = _goal_of(db, current_user.id)
        return NutritionGoalResponse.model_validate(goal) if goal else None
    except Exception as exc:
        logger.error({"event": "nutrition_goal_get_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar meta nutricional",
        )


# CRIA OU SUBSTITUI A META: MACROS DIGITADOS OU CALCULADOS A PARTIR DO TDEE
@router.put("/goals", response_model=NutritionGoalResponse)
def upsert_goal(
    payload: NutritionGoalUpsert,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        if payload.is_custom:
            values = {
                "kcal_target": payload.kcal_target,
                "protein_g": payload.protein_g,
                "carbs_g": payload.carbs_g,
                "fat_g": payload.fat_g,
            }
        else:
            profile = _resolve_profile(db, current_user, payload)
            target = next(t for t in profile["targets"] if t["objective"] == payload.objective)
            values = {key: target[key] for key in ("kcal_target", "protein_g", "carbs_g", "fat_g")}

        goal = _goal_of(db, current_user.id)
        if goal is None:
            goal = NutritionGoal(user_id=current_user.id)
            db.add(goal)

        goal.objective = payload.objective
        goal.activity_level = payload.activity_level
        goal.is_custom = payload.is_custom
        for key, value in values.items():
            setattr(goal, key, value)

        # guarda o sexo informado para os próximos cálculos e para as faixas de exames
        if payload.sex and current_user.sex != payload.sex:
            current_user.sex = payload.sex

        db.commit()
        db.refresh(goal)
        logger.info({
            "event": "nutrition_goal_saved",
            "user_id": current_user.id,
            "objective": goal.objective,
            "kcal_target": goal.kcal_target,
            "is_custom": goal.is_custom,
        })
        return NutritionGoalResponse.model_validate(goal)

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "nutrition_goal_save_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao salvar meta nutricional",
        )


# REMOVE A META NUTRICIONAL VIGENTE
@router.delete("/goals", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        goal = _goal_of(db, current_user.id)
        if goal:
            db.delete(goal)
            db.commit()
            logger.info({"event": "nutrition_goal_deleted", "user_id": current_user.id})
    except Exception as exc:
        db.rollback()
        logger.error({"event": "nutrition_goal_delete_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao remover meta nutricional",
        )


# LISTA AS REFEICOES DE UM DIA COM TOTAIS E SALDO CONTRA A META
@router.get("/meals", response_model=DailyMealsResponse)
def list_meals(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    target_date: date | None = Query(default=None, alias="date"),
):
    try:
        day = target_date or date.today()
        meals = (
            db.query(MealEntry)
            .filter(MealEntry.user_id == current_user.id, MealEntry.local_date == day)
            .order_by(MealEntry.eaten_at.asc(), MealEntry.id.asc())
            .all()
        )
        totals = _sum_totals(meals)
        goal = _goal_of(db, current_user.id)

        remaining = None
        if goal:
            remaining = MacroTotals(
                kcal=round(goal.kcal_target - totals.kcal, 1),
                protein_g=round(goal.protein_g - totals.protein_g, 1),
                carbs_g=round(goal.carbs_g - totals.carbs_g, 1),
                fat_g=round(goal.fat_g - totals.fat_g, 1),
            )

        return DailyMealsResponse(
            date=day,
            items=[MealResponse.model_validate(m) for m in meals],
            totals=totals,
            goal=NutritionGoalResponse.model_validate(goal) if goal else None,
            remaining=remaining,
        )
    except Exception as exc:
        logger.error({"event": "meals_list_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar refeições",
        )


# REGISTRA UMA REFEICAO NO DIARIO
@router.post("/meals", response_model=MealResponse, status_code=status.HTTP_201_CREATED)
def create_meal(
    payload: MealCreate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        request_id = str(payload.request_id) if payload.request_id else None
        if request_id:
            db.query(User.id).filter_by(id=current_user.id).with_for_update().one()
            previous = db.query(MealEntry).filter_by(user_id=current_user.id, request_id=request_id).first()
            if previous:
                return MealResponse.model_validate(previous)
        eaten_at = payload.eaten_at or datetime.now(timezone.utc)
        meal = MealEntry(
            request_id=request_id,
            user_id=current_user.id,
            eaten_at=eaten_at,
            local_date=payload.local_date or date.today(),
            meal_type=payload.meal_type,
            description=payload.description.strip(),
            kcal=_resolve_kcal(payload.kcal, payload.protein_g, payload.carbs_g, payload.fat_g),
            protein_g=payload.protein_g,
            carbs_g=payload.carbs_g,
            fat_g=payload.fat_g,
        )
        if payload.favorite_name:
            favorite = MealFavorite(
                user_id=current_user.id, name=payload.favorite_name.strip(), meal_type=meal.meal_type,
                kcal=meal.kcal, protein_g=meal.protein_g, carbs_g=meal.carbs_g, fat_g=meal.fat_g,
            )
            db.add(favorite)
            db.flush()
            meal.favorite_id = favorite.id
        db.add(meal)
        db.commit()
        db.refresh(meal)
        logger.info({
            "event": "meal_created",
            "user_id": current_user.id,
            "meal_id": meal.id,
            "local_date": str(meal.local_date),
            "kcal": meal.kcal,
        })
        return MealResponse.model_validate(meal)
    except Exception as exc:
        db.rollback()
        logger.error({"event": "meal_create_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao registrar refeição",
        )


# ATUALIZA CAMPOS DE UMA REFEICAO DO USUARIO
@router.patch("/meals/{meal_id}", response_model=MealResponse)
def update_meal(
    meal_id: int,
    payload: MealUpdate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        meal = _get_meal_or_404(db, meal_id, current_user.id)
        changes = payload.model_dump(exclude_unset=True)
        for key, value in changes.items():
            if value is not None:
                setattr(meal, key, value.strip() if key == "description" else value)

        # mudou macro sem informar kcal: recalcula para o total não ficar defasado
        if "kcal" not in changes and any(k in changes for k in ("protein_g", "carbs_g", "fat_g")):
            meal.kcal = round(metabolic.kcal_from_macros(meal.protein_g, meal.carbs_g, meal.fat_g), 1)

        db.commit()
        db.refresh(meal)
        logger.info({"event": "meal_updated", "user_id": current_user.id, "meal_id": meal.id})
        return MealResponse.model_validate(meal)
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "meal_update_error", "user_id": current_user.id, "meal_id": meal_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao atualizar refeição",
        )


# REMOVE UMA REFEICAO DO DIARIO
@router.delete("/meals/{meal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meal(
    meal_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        meal = _get_meal_or_404(db, meal_id, current_user.id)
        db.delete(meal)
        db.commit()
        logger.info({"event": "meal_deleted", "user_id": current_user.id, "meal_id": meal_id})
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "meal_delete_error", "user_id": current_user.id, "meal_id": meal_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao remover refeição",
        )


# RESUME OS ULTIMOS DIAS: TOTAIS, MEDIAS E ADESAO A META
@router.get("/summary", response_model=NutritionSummaryResponse)
def get_summary(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    days: int = Query(default=7, ge=1, le=90),
    end_date: date | None = Query(default=None),
):
    try:
        end = end_date or date.today()
        start = end - timedelta(days=days - 1)
        meals = (
            db.query(MealEntry)
            .filter(
                MealEntry.user_id == current_user.id,
                MealEntry.local_date >= start,
                MealEntry.local_date <= end,
            )
            .all()
        )
        goal = _goal_of(db, current_user.id)

        by_day: dict[date, list[MealEntry]] = {}
        for meal in meals:
            by_day.setdefault(meal.local_date, []).append(meal)

        summaries: list[DaySummary] = []
        for offset in range(days):
            day = start + timedelta(days=offset)
            day_meals = by_day.get(day, [])
            totals = _sum_totals(day_meals)
            kcal_ok = protein_ok = None
            if goal and day_meals:
                kcal_ok = abs(totals.kcal - goal.kcal_target) <= goal.kcal_target * KCAL_TOLERANCE
                protein_ok = totals.protein_g >= goal.protein_g * PROTEIN_MIN_SHARE
            summaries.append(DaySummary(
                date=day,
                totals=totals,
                meals=len(day_meals),
                kcal_on_target=kcal_ok,
                protein_on_target=protein_ok,
            ))

        logged = [s for s in summaries if s.meals > 0]
        return NutritionSummaryResponse(
            days=summaries,
            days_logged=len(logged),
            average_kcal=round(sum(s.totals.kcal for s in logged) / len(logged), 1) if logged else 0,
            average_protein_g=round(sum(s.totals.protein_g for s in logged) / len(logged), 1) if logged else 0,
            adherent_days=sum(1 for s in logged if s.kcal_on_target and s.protein_on_target),
            goal=NutritionGoalResponse.model_validate(goal) if goal else None,
        )
    except Exception as exc:
        logger.error({"event": "nutrition_summary_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar resumo nutricional",
        )


# LISTA AS REFEICOES FAVORITAS, AS MAIS USADAS PRIMEIRO
@router.get("/favorites", response_model=list[FavoriteResponse])
def list_favorites(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        favorites = (
            db.query(MealFavorite)
            .filter(MealFavorite.user_id == current_user.id)
            .order_by(MealFavorite.use_count.desc(), MealFavorite.name.asc())
            .all()
        )
        return [FavoriteResponse.model_validate(f) for f in favorites]
    except Exception as exc:
        logger.error({"event": "favorites_list_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar favoritos",
        )


# SALVA UMA REFEICAO COMO FAVORITA PARA REGISTRO EM UM TOQUE
@router.post("/favorites", response_model=FavoriteResponse, status_code=status.HTTP_201_CREATED)
def create_favorite(
    payload: FavoriteCreate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        favorite = MealFavorite(
            user_id=current_user.id,
            name=payload.name.strip(),
            meal_type=payload.meal_type,
            kcal=_resolve_kcal(payload.kcal, payload.protein_g, payload.carbs_g, payload.fat_g),
            protein_g=payload.protein_g,
            carbs_g=payload.carbs_g,
            fat_g=payload.fat_g,
        )
        db.add(favorite)
        db.commit()
        db.refresh(favorite)
        logger.info({"event": "favorite_created", "user_id": current_user.id, "favorite_id": favorite.id})
        return FavoriteResponse.model_validate(favorite)
    except Exception as exc:
        db.rollback()
        logger.error({"event": "favorite_create_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao salvar favorito",
        )


# REGISTRA NO DIARIO UMA REFEICAO A PARTIR DE UM FAVORITO
@router.post("/favorites/{favorite_id}/log", response_model=MealResponse, status_code=status.HTTP_201_CREATED)
def log_favorite(
    favorite_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    payload: FavoriteLogRequest | None = None,
):
    try:
        favorite = _get_favorite_or_404(db, favorite_id, current_user.id)
        options = payload or FavoriteLogRequest()
        meal = MealEntry(
            user_id=current_user.id,
            eaten_at=datetime.now(timezone.utc),
            local_date=options.local_date or date.today(),
            meal_type=options.meal_type or favorite.meal_type,
            description=favorite.name,
            kcal=favorite.kcal,
            protein_g=favorite.protein_g,
            carbs_g=favorite.carbs_g,
            fat_g=favorite.fat_g,
            favorite_id=favorite.id,
        )
        favorite.use_count += 1
        db.add(meal)
        db.commit()
        db.refresh(meal)
        logger.info({
            "event": "favorite_logged",
            "user_id": current_user.id,
            "favorite_id": favorite.id,
            "meal_id": meal.id,
        })
        return MealResponse.model_validate(meal)
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "favorite_log_error", "user_id": current_user.id, "favorite_id": favorite_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao registrar favorito",
        )


# REMOVE UM FAVORITO; AS REFEICOES JA REGISTRADAS PERMANECEM
@router.delete("/favorites/{favorite_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_favorite(
    favorite_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        favorite = _get_favorite_or_404(db, favorite_id, current_user.id)
        # desfaz o vínculo antes de remover: o sqlite dos testes não aplica o set null da fk
        db.query(MealEntry).filter(
            MealEntry.user_id == current_user.id, MealEntry.favorite_id == favorite.id
        ).update({MealEntry.favorite_id: None}, synchronize_session=False)
        db.delete(favorite)
        db.commit()
        logger.info({"event": "favorite_deleted", "user_id": current_user.id, "favorite_id": favorite_id})
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "favorite_delete_error", "user_id": current_user.id, "favorite_id": favorite_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao remover favorito",
        )
