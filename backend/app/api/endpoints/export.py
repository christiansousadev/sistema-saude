import csv
import tempfile
from pathlib import PurePosixPath

from fastapi import Request
from app.core.limiter import limiter
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from app.services.storage import get_storage
import io
import json
import logging
import zipfile
from datetime import date, datetime, timezone
from typing import Annotated, Any, Iterable

from fastapi import APIRouter, Depends, HTTPException, status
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
        clean = value.replace("\n", " ").replace("\r", " ")
        if clean.lstrip().startswith(("=", "+", "-", "@")) or clean.startswith("\t"):
            return "'" + clean
        return clean
    return value


# ESCREVE EM BLOCOS SEM CARREGAR O HISTÓRICO DE CADA MÓDULO NA MEMÓRIA
def _csv(header: list[str], rows: Iterable[list[Any]]) -> Iterable[bytes]:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow([_cell(value) for value in row])
        if buffer.tell() >= 64 * 1024:
            yield buffer.getvalue().encode()
            buffer.seek(0)
            buffer.truncate()
    if buffer.tell():
        yield buffer.getvalue().encode()


def _physical_csv(db: Session, user_id: int) -> Iterable[bytes]:
    records = (
        db.query(PhysicalEvolution)
        .filter(PhysicalEvolution.user_id == user_id)
        .order_by(PhysicalEvolution.recorded_at.asc())
        .yield_per(100)
    )
    return _csv(
        [
            "id", "recorded_at", "weight_kg", "body_fat_pct", "muscle_mass_kg",
            "waist_cm", "hip_cm", "chest_cm", "arm_cm", "thigh_cm", "neck_cm", "notes", "local_date",
        ],
        (
            [
                p.id, p.recorded_at, p.weight_kg, p.body_fat_pct, p.muscle_mass_kg,
                p.waist_cm, p.hip_cm, p.chest_cm, p.arm_cm, p.thigh_cm, p.neck_cm, p.notes, p.local_date,
            ]
            for p in records
        ),
    )


def _clinical_csv(db: Session, user_id: int) -> Iterable[bytes]:
    from app.db.models import User
    from app.services.clinical_review import history, read_data

    sex = db.get(User, user_id).sex
    tests = (
        db.query(ClinicalTest)
        .filter(ClinicalTest.user_id == user_id)
        .order_by(ClinicalTest.recorded_at.asc())
        .yield_per(100)
    )

    def rows():
        for test in tests:
            data = read_data(test, sex) or {}
            common = [data.get("exam_date"), data.get("lab_name"), test.notes, data.get("engine"), len(history(test))]
            # o nome do exame vem do tipo extraído do laudo, quando houver
            name = data.get("exam_type") or "Exame Laboratorial"
            markers = [m for m in (data.get("markers") or []) if isinstance(m, dict)]
            if not markers:
                yield [test.id, test.recorded_at, name, test.is_validated, "", "", "", "", "", "", *common]
                continue
            for marker in markers:
                yield [
                    test.id, test.recorded_at, name, test.is_validated,
                    marker.get("name"), marker.get("value"), marker.get("unit"),
                    marker.get("reference_range"), marker.get("status"), marker.get("classification_source"), *common,
                ]

    return _csv(
        [
            "test_id", "recorded_at", "test_name", "is_validated",
            "marker_name", "marker_value", "marker_unit", "reference_range", "status",
            "classification_source", "exam_date", "lab_name", "notes", "engine", "revision",
        ],
        rows(),
    )


def _habits_csv(db: Session, user_id: int) -> Iterable[bytes]:
    habits = (
        db.query(DailyHabit)
        .filter(DailyHabit.user_id == user_id)
        .order_by(DailyHabit.date.asc())
        .yield_per(100)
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


def _medications_csv(db: Session, user_id: int) -> Iterable[bytes]:
    meds = (
        db.query(Medication)
        .filter(Medication.user_id == user_id)
        .order_by(Medication.created_at.asc())
        .yield_per(100)
    )
    return _csv(
        ["id", "name", "dosage", "frequency", "category", "is_active", "start_date", "end_date", "instructions"],
        (
            [m.id, m.name, m.dosage, m.frequency, m.category, m.is_active, m.start_date, m.end_date, m.instructions]
            for m in meds
        ),
    )


def _meals_csv(db: Session, user_id: int) -> Iterable[bytes]:
    meals = (
        db.query(MealEntry)
        .filter(MealEntry.user_id == user_id)
        .order_by(MealEntry.local_date.asc(), MealEntry.eaten_at.asc())
        .yield_per(100)
    )
    return _csv(
        ["id", "local_date", "eaten_at", "meal_type", "description", "kcal", "protein_g", "carbs_g", "fat_g"],
        (
            [m.id, m.local_date, m.eaten_at, m.meal_type, m.description, m.kcal, m.protein_g, m.carbs_g, m.fat_g]
            for m in meals
        ),
    )


# META VIGENTE E FAVORITOS NO MESMO ARQUIVO, DIFERENCIADOS PELA COLUNA RECORD
def _nutrition_goals_csv(db: Session, user_id: int) -> Iterable[bytes]:
    goal = db.query(NutritionGoal).filter(NutritionGoal.user_id == user_id).first()
    favorites = (
        db.query(MealFavorite)
        .filter(MealFavorite.user_id == user_id)
        .order_by(MealFavorite.name.asc())
        .yield_per(100)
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


def _workouts_csv(db: Session, user_id: int) -> Iterable[bytes]:
    sessions = (
        db.query(WorkoutSession)
        .options(selectinload(WorkoutSession.sets).selectinload(WorkoutSet.exercise))
        .filter(WorkoutSession.user_id == user_id)
        .order_by(WorkoutSession.local_date.asc(), WorkoutSession.id.asc())
        .yield_per(100)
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


def _score_csv(db: Session, user_id: int) -> Iterable[bytes]:
    snapshots = (
        db.query(HealthScoreSnapshot)
        .filter(HealthScoreSnapshot.user_id == user_id)
        .order_by(HealthScoreSnapshot.date.asc())
        .yield_per(100)
    )

    def rows():
        for snapshot in snapshots:
            by_key = {c.get("key"): c for c in (snapshot.components or []) if isinstance(c, dict)}
            yield [
                snapshot.date, snapshot.score, snapshot.coverage, snapshot.algo_version,
                *[by_key.get(key, {}).get("contribution", "") for key in ("sleep", "exams", "training", "hydration", "nutrition")],
                "snapshot", *[(by_key.get("nutrition", {}).get("inputs") or {}).get(key) for key in ("kcal_target", "protein_target_g")],
            ]

    return _csv(
        [
            "date", "score", "pillars_with_data", "algo_version",
            "sleep_points", "exams_points", "training_points", "hydration_points", "nutrition_points", "source", "kcal_target", "protein_target_g",
        ],
        rows(),
    )


# EXPORTA TODOS OS DADOS DO PACIENTE EM FORMATO ZIP COMPATIVEL COM LGPD
@router.get("/patient-data")
@limiter.limit("5/minute")
def export_patient_data_lgpd(
    request: Request,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    include_files: bool = False,
):
    try:
        zip_buffer = tempfile.SpooledTemporaryFile(max_size=4 * 1024 * 1024, mode="w+b")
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
            f"Consulte inventario.json para o escopo do pacote. Inclui perfil e historicos fisicos,\n"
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
                if isinstance(content, str):
                    zip_file.writestr(name, content)
                else:
                    with zip_file.open(name, "w", force_zip64=True) as stream:
                        stream.writelines(content)

            manifest = {
                "arquivos": list(files) + ["detalhes.jsonl"],
                "originais_solicitados": include_files,
                "anexos": [], "ausentes": 0,
                "exclusoes": ["segredos", "sessões", "convites de acesso", "logs de operação"],
            }
            with zip_file.open("detalhes.jsonl", "w") as details:
                for model, group, fields in [
                    (ClinicalTest, "clinical", ("file_path",)),
                    (PhysicalEvolution, "physical", ("photo_path", "photo_back_path", "photo_side_path")),
                ]:
                    for row in db.query(model).filter_by(user_id=user_id).order_by(model.id).yield_per(100):
                        item = {"tipo": group, "id": row.id, "notas": row.notes, "data": row.recorded_at,
                                "dados": row.extracted_data if group == "clinical" else row.ai_analysis}
                        details.write((json.dumps(item, default=str, ensure_ascii=False) + "\n").encode())
                        for field in fields:
                            path = getattr(row, field)
                            if path:
                                manifest["anexos"].append({"tipo": group, "id": row.id, "campo": field, "caminho": path})
            for obj in manifest["anexos"]:
                path = obj["caminho"]
                key = PurePosixPath(path)
                if len(key.parts) != 3 or key.parts[:2] != (obj["tipo"], str(user_id)) or ".." in path or "\\" in path:
                    raise ValueError("referência de arquivo inválida")
                if include_files:
                    backend = get_storage()
                    if backend.exists(path):
                        zip_file.writestr("anexos/" + path, backend.read(path))
                    else:
                        manifest["ausentes"] += 1
                        obj["indisponivel"] = True
            zip_file.writestr("inventario.json", json.dumps(manifest, ensure_ascii=False, indent=2))

        size = zip_buffer.tell()
        zip_buffer.seek(0)
        filename = f"dados_saude_lgpd_{date.today().isoformat()}.zip"

        logger.info({
            "event": "patient_data_exported_lgpd",
            "user_id": user_id,
            "files": len(files),
            "archive_size_bytes": size,
        })

        return StreamingResponse(
            iter(lambda: zip_buffer.read(65536), b""),
            background=BackgroundTask(zip_buffer.close),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Type": "application/zip",
            },
        )
    except Exception as exc:
        if "zip_buffer" in locals():
            zip_buffer.close()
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
