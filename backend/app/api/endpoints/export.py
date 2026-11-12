import csv
import io
import json
import logging
import zipfile
from datetime import date, datetime, timezone
from typing import Annotated, Any, Iterable

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session, selectinload

from app.core.deps import CurrentUser
from app.db.models import (
    ClinicalTest,
    DailyHabit,
    HealthScoreSnapshot,
    MealEntry,
    MealFavorite,
    Medication,
    NutritionGoal,
    PhysicalEvolution,
    WorkoutSession,
    WorkoutSet,
)
from app.db.session import get_db

logger = logging.getLogger("audit.export")

router = APIRouter(prefix="/export", tags=["export"])


# valores nulos viram célula vazia e datas viram iso
def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        return value.replace("\n", " ").replace("\r", " ")
    return value


# SERIALIZA CABECALHO E LINHAS EM TEXTO CSV
def _csv(header: list[str], rows: Iterable[list[Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow([_cell(value) for value in row])
    return buffer.getvalue()


def _physical_csv(db: Session, user_id: int) -> str:
    records = (
        db.query(PhysicalEvolution)
        .filter(PhysicalEvolution.user_id == user_id)
        .order_by(PhysicalEvolution.recorded_at.asc())
        .all()
    )
    return _csv(
        [
            "id", "recorded_at", "weight_kg", "body_fat_pct", "muscle_mass_kg",
            "waist_cm", "hip_cm", "chest_cm", "arm_cm", "thigh_cm", "neck_cm", "notes",
        ],
        (
            [
                p.id, p.recorded_at, p.weight_kg, p.body_fat_pct, p.muscle_mass_kg,
                p.waist_cm, p.hip_cm, p.chest_cm, p.arm_cm, p.thigh_cm, p.neck_cm, p.notes,
            ]
            for p in records
        ),
    )


def _clinical_csv(db: Session, user_id: int) -> str:
    tests = (
        db.query(ClinicalTest)
        .filter(ClinicalTest.user_id == user_id)
        .order_by(ClinicalTest.recorded_at.asc())
        .all()
    )

    def rows():
        for test in tests:
            data = test.extracted_data if isinstance(test.extracted_data, dict) else {}
            # o nome do exame vem do tipo extraído do laudo, quando houver
            name = data.get("exam_type") or "Exame Laboratorial"
            markers = [m for m in (data.get("markers") or []) if isinstance(m, dict)]
            if not markers:
                yield [test.id, test.recorded_at, name, test.is_validated, "", "", "", "", ""]
                continue
            for marker in markers:
                yield [
                    test.id, test.recorded_at, name, test.is_validated,
                    marker.get("name"), marker.get("value"), marker.get("unit"),
                    marker.get("reference_range"), marker.get("status"),
                ]

    return _csv(
        [
            "test_id", "recorded_at", "test_name", "is_validated",
            "marker_name", "marker_value", "marker_unit", "reference_range", "status",
        ],
        rows(),
    )


def _habits_csv(db: Session, user_id: int) -> str:
    habits = (
        db.query(DailyHabit)
        .filter(DailyHabit.user_id == user_id)
        .order_by(DailyHabit.date.asc())
        .all()
    )
    return _csv(
        [
            "date", "water_ml", "water_goal_ml", "sleep_hours", "sleep_quality",
            "energy_level", "workout_done", "notes", "sleep_minutes",
        ],
        (
            [
                h.date, h.water_ml, h.water_goal_ml, h.sleep_hours, h.sleep_quality,
                h.energy_level, h.workout_done, h.notes, h.sleep_minutes,
            ]
            for h in habits
        ),
    )


def _medications_csv(db: Session, user_id: int) -> str:
    meds = (
        db.query(Medication)
        .filter(Medication.user_id == user_id)
        .order_by(Medication.created_at.asc())
        .all()
    )
    return _csv(
        ["id", "name", "dosage", "frequency", "category", "is_active", "start_date", "end_date", "instructions"],
        (
            [m.id, m.name, m.dosage, m.frequency, m.category, m.is_active, m.start_date, m.end_date, m.instructions]
            for m in meds
        ),
    )


def _meals_csv(db: Session, user_id: int) -> str:
    meals = (
        db.query(MealEntry)
        .filter(MealEntry.user_id == user_id)
        .order_by(MealEntry.local_date.asc(), MealEntry.eaten_at.asc())
        .all()
    )
    return _csv(
        ["id", "local_date", "eaten_at", "meal_type", "description", "kcal", "protein_g", "carbs_g", "fat_g"],
        (
            [m.id, m.local_date, m.eaten_at, m.meal_type, m.description, m.kcal, m.protein_g, m.carbs_g, m.fat_g]
            for m in meals
        ),
    )


# META VIGENTE E FAVORITOS NO MESMO ARQUIVO, DIFERENCIADOS PELA COLUNA RECORD
def _nutrition_goals_csv(db: Session, user_id: int) -> str:
    goal = db.query(NutritionGoal).filter(NutritionGoal.user_id == user_id).first()
    favorites = (
        db.query(MealFavorite)
        .filter(MealFavorite.user_id == user_id)
        .order_by(MealFavorite.name.asc())
        .all()
    )

    def rows():
        if goal:
            yield [
                "meta", goal.objective, goal.activity_level, goal.kcal_target,
                goal.protein_g, goal.carbs_g, goal.fat_g, goal.is_custom, goal.updated_at,
            ]
        for favorite in favorites:
            yield [
                "favorito", favorite.name, favorite.meal_type, favorite.kcal,
                favorite.protein_g, favorite.carbs_g, favorite.fat_g, "", favorite.created_at,
            ]

    return _csv(
        ["record", "objective_or_name", "activity_or_meal_type", "kcal", "protein_g", "carbs_g", "fat_g", "is_custom", "updated_at"],
        rows(),
    )


def _workouts_csv(db: Session, user_id: int) -> str:
    sessions = (
        db.query(WorkoutSession)
        .options(selectinload(WorkoutSession.sets).selectinload(WorkoutSet.exercise))
        .filter(WorkoutSession.user_id == user_id)
        .order_by(WorkoutSession.local_date.asc(), WorkoutSession.id.asc())
        .all()
    )

    def rows():
        for session in sessions:
            base = [session.id, session.local_date, session.type, session.duration_min, session.rpe, session.notes]
            # sessão sem séries (ex: cardio) ainda gera uma linha
            if not session.sets:
                yield base + ["", "", "", "", "", "", ""]
                continue
            for workout_set in session.sets:
                yield base + [
                    workout_set.exercise.name, workout_set.exercise.muscle_group, workout_set.set_index + 1,
                    workout_set.reps, workout_set.load_kg, workout_set.distance_m, workout_set.duration_s,
                ]

    return _csv(
        [
            "session_id", "local_date", "type", "duration_min", "rpe", "notes",
            "exercise", "muscle_group", "set_number", "reps", "load_kg", "distance_m", "duration_s",
        ],
        rows(),
    )


def _score_csv(db: Session, user_id: int) -> str:
    snapshots = (
        db.query(HealthScoreSnapshot)
        .filter(HealthScoreSnapshot.user_id == user_id)
        .order_by(HealthScoreSnapshot.date.asc())
        .all()
    )

    def rows():
        for snapshot in snapshots:
            by_key = {c.get("key"): c for c in (snapshot.components or []) if isinstance(c, dict)}
            yield [
                snapshot.date, snapshot.score, snapshot.coverage, snapshot.algo_version,
                *[by_key.get(key, {}).get("contribution", "") for key in ("sleep", "exams", "training", "hydration", "nutrition")],
            ]

    return _csv(
        [
            "date", "score", "pillars_with_data", "algo_version",
            "sleep_points", "exams_points", "training_points", "hydration_points", "nutrition_points",
        ],
        rows(),
    )


# EXPORTA TODOS OS DADOS DO PACIENTE EM FORMATO ZIP COMPATIVEL COM LGPD
@router.get("/patient-data")
def export_patient_data_lgpd(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        zip_buffer = io.BytesIO()
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        user_id = current_user.id

        profile_data = {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "height_cm": current_user.height_cm,
            "birth_date": current_user.birth_date.isoformat() if current_user.birth_date else None,
            "sex": current_user.sex,
            "is_superadmin": current_user.is_superadmin,
            "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
            "exported_at": now_str,
            "lgpd_compliance": "Lei Geral de Protecao de Dados Pessoais (Lei 13.709/2018, Art. 18, V)",
        }

        termo = (
            f"SISTEMA SAUDE - PORTABILIDADE DE DADOS PESSOAIS (LGPD)\n"
            f"Gerado em: {now_str}\n"
            f"Titular dos dados: {current_user.name} ({current_user.email})\n\n"
            f"Este pacote contem a totalidade dos dados cadastrais, historicos fisicos,\n"
            f"exames laboratoriais, biomarcadores extraidos, habitos diarios, medicamentos,\n"
            f"metas e diario de nutricao, treinos e o historico do indice de vitalidade\n"
            f"registrados na plataforma pelo usuario.\n\n"
            f"Conforme estabelecido pela Lei Geral de Protecao de Dados Pessoais do Brasil\n"
            f"(Lei Federal nº 13.709/2018), Art. 18, inciso V, o titular tem direito a\n"
            f"portabilidade dos dados a outro fornecedor de servico mediante requisicao expressa.\n"
        )

        # toda tabela com dados do titular precisa ter um arquivo aqui
        files = {
            "perfil_paciente.json": json.dumps(profile_data, indent=2, ensure_ascii=False),
            "historico_fisico.csv": _physical_csv(db, user_id),
            "historico_clinico_biomarcadores.csv": _clinical_csv(db, user_id),
            "habitos_diarios.csv": _habits_csv(db, user_id),
            "medicamentos_suplementos.csv": _medications_csv(db, user_id),
            "nutricao_refeicoes.csv": _meals_csv(db, user_id),
            "nutricao_metas_favoritos.csv": _nutrition_goals_csv(db, user_id),
            "treinos.csv": _workouts_csv(db, user_id),
            "vitality_score.csv": _score_csv(db, user_id),
            "TERMO_PORTABILIDADE_LGPD.txt": termo,
        }

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for name, content in files.items():
                zip_file.writestr(name, content)

        zip_bytes = zip_buffer.getvalue()
        filename = f"dados_saude_lgpd_{date.today().isoformat()}.zip"

        logger.info({
            "event": "patient_data_exported_lgpd",
            "user_id": user_id,
            "files": len(files),
            "archive_size_bytes": len(zip_bytes),
        })

        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Type": "application/zip",
            },
        )
    except Exception as exc:
        logger.error({
            "event": "patient_data_export_error",
            "user_id": current_user.id,
            "error": str(exc),
            "type": type(exc).__name__,
        })
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao exportar dados do paciente",
        )
