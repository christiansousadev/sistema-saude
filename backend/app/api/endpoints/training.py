import logging
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.core.deps import CurrentUser
from app.db.models import Exercise, PhysicalEvolution, WorkoutSession, WorkoutSet
from app.db.session import get_db
from app.schemas.training import (
    CorrelationMetric,
    ExerciseCreate,
    ExerciseResponse,
    MuscleGroupVolume,
    TrainingCorrelationResponse,
    TrainingSummaryResponse,
    WeeklyTraining,
    WorkoutSessionCreate,
    WorkoutSessionListResponse,
    WorkoutSessionResponse,
    WorkoutSetResponse,
)
from app.services import training_analytics
from app.services.training_analytics import MUSCLE_GROUPS, set_volume, week_start

logger = logging.getLogger("audit.training")

router = APIRouter(prefix="/training", tags=["training"])

CORRELATION_DISCLAIMER = (
    "Associação estatística observada nos seus registros. Não indica causa nem substitui "
    "a avaliação de um profissional de educação física ou médico."
)


def _exercise_response(exercise: Exercise) -> ExerciseResponse:
    return ExerciseResponse(
        id=exercise.id,
        name=exercise.name,
        muscle_group=exercise.muscle_group if exercise.muscle_group in MUSCLE_GROUPS else "outros",
        is_custom=exercise.user_id is not None,
    )


def _session_response(session: WorkoutSession) -> WorkoutSessionResponse:
    sets = [
        WorkoutSetResponse(
            id=s.id,
            exercise_id=s.exercise_id,
            exercise_name=s.exercise.name,
            muscle_group=s.exercise.muscle_group,
            set_index=s.set_index,
            reps=s.reps,
            load_kg=s.load_kg,
            distance_m=s.distance_m,
            duration_s=s.duration_s,
        )
        for s in session.sets
    ]
    return WorkoutSessionResponse(
        id=session.id,
        performed_at=session.performed_at,
        local_date=session.local_date,
        type=session.type,
        duration_min=session.duration_min,
        rpe=session.rpe,
        notes=session.notes,
        total_sets=len(sets),
        volume_kg=round(sum(set_volume(s.reps, s.load_kg) for s in session.sets), 1),
        sets=sets,
    )


# exercícios visíveis ao usuário: os globais e os que ele mesmo criou
def _visible_exercises(db: Session, user_id: int):
    return db.query(Exercise).filter(or_(Exercise.user_id.is_(None), Exercise.user_id == user_id))


def _sessions_query(db: Session, user_id: int):
    return (
        db.query(WorkoutSession)
        .options(selectinload(WorkoutSession.sets).selectinload(WorkoutSet.exercise))
        .filter(WorkoutSession.user_id == user_id)
    )


# RESOLVE O EXERCICIO DE UMA SERIE PELO ID OU PELO NOME, CRIANDO SE FOR NOVO
def _resolve_exercise(db: Session, user_id: int, item, cache: dict[str, Exercise]) -> Exercise:
    if item.exercise_id is not None:
        exercise = _visible_exercises(db, user_id).filter(Exercise.id == item.exercise_id).first()
        if not exercise:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="exercício não encontrado")
        return exercise

    name = item.exercise_name.strip()
    key = name.lower()
    if key in cache:
        return cache[key]

    candidates = _visible_exercises(db, user_id).all()
    exercise = next((e for e in candidates if e.name.lower() == key), None)
    if exercise is None:
        exercise = Exercise(user_id=user_id, name=name, muscle_group=item.muscle_group or "outros")
        db.add(exercise)
        db.flush()
    cache[key] = exercise
    return exercise


def _load_window(db: Session, user_id: int, weeks: int, today: date | None = None):
    start = week_start(today or date.today()) - timedelta(weeks=weeks - 1)
    sessions = _sessions_query(db, user_id).filter(WorkoutSession.local_date >= start).all()
    measurements = (
        db.query(PhysicalEvolution)
        .filter(
            PhysicalEvolution.user_id == user_id,
            PhysicalEvolution.recorded_at >= datetime.combine(start - timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc),
        )
        .all()
    )
    return sessions, measurements


# LISTA OS EXERCICIOS DISPONIVEIS: CATALOGO PADRAO E OS CRIADOS PELO USUARIO
@router.get("/exercises", response_model=list[ExerciseResponse])
def list_exercises(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        training_analytics.ensure_default_exercises(db)
        exercises = _visible_exercises(db, current_user.id).order_by(Exercise.muscle_group, Exercise.name).all()
        return [_exercise_response(e) for e in exercises]
    except Exception as exc:
        logger.error({"event": "exercises_list_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar exercícios",
        )


# CRIA UM EXERCICIO PROPRIO DO USUARIO
@router.post("/exercises", response_model=ExerciseResponse, status_code=status.HTTP_201_CREATED)
def create_exercise(
    payload: ExerciseCreate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        # o catálogo padrão precisa existir para a checagem de duplicidade valer
        training_analytics.ensure_default_exercises(db)
        name = payload.name.strip()
        duplicate = next(
            (e for e in _visible_exercises(db, current_user.id).all() if e.name.lower() == name.lower()),
            None,
        )
        if duplicate:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="exercício já existe")

        exercise = Exercise(user_id=current_user.id, name=name, muscle_group=payload.muscle_group)
        db.add(exercise)
        db.commit()
        db.refresh(exercise)
        logger.info({"event": "exercise_created", "user_id": current_user.id, "exercise_id": exercise.id})
        return _exercise_response(exercise)
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "exercise_create_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao criar exercício",
        )


# REGISTRA UMA SESSAO DE TREINO COM SUAS SERIES
@router.post("/sessions", response_model=WorkoutSessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: WorkoutSessionCreate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        training_analytics.ensure_default_exercises(db)

        session = WorkoutSession(
            user_id=current_user.id,
            performed_at=payload.performed_at or datetime.now(timezone.utc),
            local_date=payload.local_date or date.today(),
            type=payload.type,
            duration_min=payload.duration_min,
            rpe=payload.rpe,
            notes=payload.notes.strip() if payload.notes else None,
        )
        db.add(session)

        cache: dict[str, Exercise] = {}
        set_index = 0
        for item in payload.sets:
            exercise = _resolve_exercise(db, current_user.id, item, cache)
            # uma linha do formulário com "3 séries" vira três registros
            for _ in range(item.sets):
                session.sets.append(WorkoutSet(
                    exercise_id=exercise.id,
                    set_index=set_index,
                    reps=item.reps,
                    load_kg=item.load_kg,
                    distance_m=item.distance_m,
                    duration_s=item.duration_s,
                ))
                set_index += 1

        db.commit()
        created = _sessions_query(db, current_user.id).filter(WorkoutSession.id == session.id).one()
        response = _session_response(created)
        logger.info({
            "event": "workout_session_created",
            "user_id": current_user.id,
            "session_id": created.id,
            "sets": response.total_sets,
            "volume_kg": response.volume_kg,
        })
        return response

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "workout_session_create_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao registrar treino",
        )


# LISTA AS SESSOES DO USUARIO, DA MAIS RECENTE PARA A MAIS ANTIGA
@router.get("/sessions", response_model=WorkoutSessionListResponse)
def list_sessions(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        base = _sessions_query(db, current_user.id)
        total = db.query(WorkoutSession).filter(WorkoutSession.user_id == current_user.id).count()
        items = (
            base.order_by(WorkoutSession.local_date.desc(), WorkoutSession.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return WorkoutSessionListResponse(total=total, items=[_session_response(s) for s in items])
    except Exception as exc:
        logger.error({"event": "workout_sessions_list_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar treinos",
        )


# RESUME O VOLUME SEMANAL E A DISTRIBUICAO POR GRUPO MUSCULAR
@router.get("/summary", response_model=TrainingSummaryResponse)
def get_summary(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    today: date | None = Query(default=None),
    weeks: int = Query(default=8, ge=1, le=52),
):
    try:
        sessions, measurements = _load_window(db, current_user.id, weeks, today)
        series = training_analytics.build_weekly_series(sessions, measurements, weeks, today)

        by_group: dict[str, dict[str, float]] = {}
        for session in sessions:
            for workout_set in session.sets:
                group = workout_set.exercise.muscle_group
                bucket = by_group.setdefault(group, {"volume_kg": 0.0, "sets": 0})
                bucket["volume_kg"] += set_volume(workout_set.reps, workout_set.load_kg)
                bucket["sets"] += 1

        total_sessions = sum(week["sessions"] for week in series)
        return TrainingSummaryResponse(
            weeks=[WeeklyTraining(**week) for week in series],
            total_sessions=total_sessions,
            total_volume_kg=round(sum(week["volume_kg"] for week in series), 1),
            average_sessions_per_week=round(total_sessions / weeks, 1),
            by_muscle_group=sorted(
                (
                    MuscleGroupVolume(
                        muscle_group=group,
                        label=MUSCLE_GROUPS.get(group, group.capitalize()),
                        volume_kg=round(values["volume_kg"], 1),
                        sets=int(values["sets"]),
                    )
                    for group, values in by_group.items()
                ),
                key=lambda item: item.sets,
                reverse=True,
            ),
        )
    except Exception as exc:
        logger.error({"event": "training_summary_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar resumo de treinos",
        )


# CORRELACIONA O VOLUME SEMANAL COM A VARIACAO DE MASSA MUSCULAR E DE PESO
@router.get("/correlation", response_model=TrainingCorrelationResponse)
def get_correlation(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    today: date | None = Query(default=None),
    weeks: int = Query(default=12, ge=4, le=52),
):
    try:
        sessions, measurements = _load_window(db, current_user.id, weeks, today)
        series = training_analytics.build_weekly_series(sessions, measurements, weeks, today)
        correlation = training_analytics.build_correlation(series)

        logger.info({
            "event": "training_correlation_fetched",
            "user_id": current_user.id,
            "weeks": weeks,
            "muscle_points": correlation["muscle_mass_kg"]["paired_points"],
            "weight_points": correlation["weight_kg"]["paired_points"],
        })
        return TrainingCorrelationResponse(
            weeks=[WeeklyTraining(**week) for week in series],
            min_paired_weeks=correlation["min_paired_weeks"],
            muscle_mass_kg=CorrelationMetric(**correlation["muscle_mass_kg"]),
            weight_kg=CorrelationMetric(**correlation["weight_kg"]),
            disclaimer=CORRELATION_DISCLAIMER,
        )
    except Exception as exc:
        logger.error({"event": "training_correlation_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao calcular correlação de treinos",
        )


# RETORNA UMA SESSAO DE TREINO DO USUARIO
@router.get("/sessions/{session_id}", response_model=WorkoutSessionResponse)
def get_session(
    session_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        session = _sessions_query(db, current_user.id).filter(WorkoutSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="treino não encontrado")
        return _session_response(session)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "workout_session_get_error", "session_id": session_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao buscar treino",
        )


# REMOVE UMA SESSAO DE TREINO E SUAS SERIES
@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        session = (
            db.query(WorkoutSession)
            .filter(WorkoutSession.id == session_id, WorkoutSession.user_id == current_user.id)
            .first()
        )
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="treino não encontrado")
        db.delete(session)
        db.commit()
        logger.info({"event": "workout_session_deleted", "user_id": current_user.id, "session_id": session_id})
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "workout_session_delete_error", "session_id": session_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao remover treino",
        )
