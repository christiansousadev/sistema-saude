import logging
import math
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Exercise

logger = logging.getLogger("audit.training")

MUSCLE_GROUPS: dict[str, str] = {
    "peito": "Peito",
    "costas": "Costas",
    "pernas": "Pernas",
    "ombros": "Ombros",
    "bracos": "Braços",
    "core": "Core",
    "cardio": "Cardio",
    "outros": "Outros",
}

SESSION_TYPES: dict[str, str] = {
    "forca": "Força",
    "cardio": "Cardio",
    "mobilidade": "Mobilidade",
    "esporte": "Esporte",
}

# exercícios globais oferecidos a todos os usuários
DEFAULT_EXERCISES: list[tuple[str, str]] = [
    ("Supino reto", "peito"),
    ("Supino inclinado", "peito"),
    ("Crucifixo", "peito"),
    ("Flexão de braço", "peito"),
    ("Puxada frontal", "costas"),
    ("Remada curvada", "costas"),
    ("Remada baixa", "costas"),
    ("Barra fixa", "costas"),
    ("Levantamento terra", "costas"),
    ("Agachamento", "pernas"),
    ("Leg press", "pernas"),
    ("Cadeira extensora", "pernas"),
    ("Mesa flexora", "pernas"),
    ("Stiff", "pernas"),
    ("Panturrilha", "pernas"),
    ("Desenvolvimento", "ombros"),
    ("Elevação lateral", "ombros"),
    ("Rosca direta", "bracos"),
    ("Tríceps pulley", "bracos"),
    ("Tríceps testa", "bracos"),
    ("Prancha", "core"),
    ("Abdominal", "core"),
    ("Corrida", "cardio"),
    ("Bicicleta", "cardio"),
    ("Caminhada", "cardio"),
]

# semanas pareadas mínimas para exibir um coeficiente de correlação
MIN_PAIRED_WEEKS = 6


# INSERE OS EXERCICIOS GLOBAIS QUE AINDA NAO EXISTEM
def ensure_default_exercises(db: Session) -> int:
    existing = {
        name for (name,) in db.query(Exercise.name).filter(Exercise.user_id.is_(None)).all()
    }
    missing = [(name, group) for name, group in DEFAULT_EXERCISES if name not in existing]
    if not missing:
        return 0
    try:
        for name, group in missing:
            db.add(Exercise(user_id=None, name=name, muscle_group=group))
        db.commit()
        logger.info({"event": "default_exercises_seeded", "created": len(missing)})
        return len(missing)
    except Exception as exc:
        db.rollback()
        logger.error({"event": "default_exercises_seed_error", "error": str(exc)})
        raise


# SEGUNDA-FEIRA DA SEMANA DE UMA DATA
def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


# VOLUME DE UMA SERIE: REPETICOES VEZES CARGA, ZERO SEM CARGA
def set_volume(reps: int | None, load_kg: float | None) -> float:
    if not reps or not load_kg:
        return 0.0
    return float(reps) * float(load_kg)


# COEFICIENTE DE PEARSON; NONE QUANDO UMA DAS SERIES NAO VARIA
def pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n != len(ys) or n < 2:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)
    if var_x == 0 or var_y == 0:
        return None
    return round(cov / math.sqrt(var_x * var_y), 3)


# DESCREVE A FORCA DA ASSOCIACAO SEM SUGERIR CAUSA
def describe_correlation(coefficient: float | None, metric_label: str) -> str:
    if coefficient is None:
        return f"Ainda não há variação suficiente para associar o volume de treino a {metric_label}."
    strength = abs(coefficient)
    if strength < 0.2:
        return f"Não há associação clara entre o volume semanal e {metric_label} no período."
    level = "fraca" if strength < 0.4 else "moderada" if strength < 0.7 else "forte"
    direction = "aumento" if coefficient > 0 else "redução"
    return (
        f"Associação {level}: semanas de maior volume coincidiram com {direction} de {metric_label}. "
        "É uma associação observada nos seus dados, não uma relação de causa."
    )


# AGREGA SESSOES E MEDICOES EM UMA SERIE SEMANAL CONTINUA
def build_weekly_series(
    sessions: list[Any],
    measurements: list[Any],
    weeks: int,
    today: date | None = None,
) -> list[dict[str, Any]]:
    """
    sessions: objetos com local_date, duration_min e sets (reps, load_kg)
    measurements: objetos com recorded_at, weight_kg e muscle_mass_kg
    """
    end_week = week_start(today or date.today())
    starts = [end_week - timedelta(weeks=offset) for offset in range(weeks - 1, -1, -1)]
    series: dict[date, dict[str, Any]] = {
        start: {
            "week_start": start,
            "sessions": 0,
            "sets": 0,
            "volume_kg": 0.0,
            "duration_min": 0,
            "weight_kg": None,
            "muscle_mass_kg": None,
        }
        for start in starts
    }

    for session in sessions:
        bucket = series.get(week_start(session.local_date))
        if bucket is None:
            continue
        bucket["sessions"] += 1
        bucket["duration_min"] += session.duration_min or 0
        bucket["sets"] += len(session.sets)
        bucket["volume_kg"] += sum(set_volume(s.reps, s.load_kg) for s in session.sets)

    # medições em ordem cronológica: a última de cada semana prevalece
    for measurement in sorted(measurements, key=lambda m: m.recorded_at):
        bucket = series.get(week_start(getattr(measurement, "local_date", None) or measurement.recorded_at.date()))
        if bucket is None:
            continue
        if measurement.weight_kg is not None:
            bucket["weight_kg"] = measurement.weight_kg
        if measurement.muscle_mass_kg is not None:
            bucket["muscle_mass_kg"] = measurement.muscle_mass_kg

    result = [series[start] for start in starts]
    for bucket in result:
        bucket["volume_kg"] = round(bucket["volume_kg"], 1)
    return result


# PAREIA O VOLUME MEDIO DE CADA INTERVALO COM A VARIACAO SEMANAL DA METRICA
def _paired_deltas(series: list[dict[str, Any]], metric: str) -> tuple[list[float], list[float]]:
    volumes: list[float] = []
    deltas: list[float] = []
    previous_index: int | None = None

    for index, week in enumerate(series):
        if week[metric] is None:
            continue
        if previous_index is not None:
            span = index - previous_index
            interval = series[previous_index + 1 : index + 1]
            volumes.append(sum(w["volume_kg"] for w in interval) / span)
            deltas.append((week[metric] - series[previous_index][metric]) / span)
        previous_index = index

    return volumes, deltas


# CORRELACIONA O VOLUME DE TREINO COM A VARIACAO DE MASSA MUSCULAR E DE PESO
def build_correlation(series: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {"min_paired_weeks": MIN_PAIRED_WEEKS}

    for metric, label in (("muscle_mass_kg", "massa muscular"), ("weight_kg", "peso")):
        volumes, deltas = _paired_deltas(series, metric)
        enough = len(volumes) >= MIN_PAIRED_WEEKS
        coefficient = pearson(volumes, deltas) if enough else None
        # variação total no período: última medição menos a primeira
        measured = [week[metric] for week in series if week[metric] is not None]
        result[metric] = {
            "paired_points": len(volumes),
            "coefficient": coefficient,
            "enough_data": enough,
            "total_delta": round(measured[-1] - measured[0], 2) if len(measured) >= 2 else None,
            "interpretation": (
                describe_correlation(coefficient, label)
                if enough
                else (
                    f"São necessários ao menos {MIN_PAIRED_WEEKS} intervalos com medição de {label} "
                    f"para calcular a associação; há {len(volumes)}."
                )
            ),
        }

    # anota em cada semana a variação contra a medição anterior, para o gráfico
    for metric, key in (("muscle_mass_kg", "delta_muscle_mass_kg"), ("weight_kg", "delta_weight_kg")):
        previous: float | None = None
        for week in series:
            week[key] = None
            if week[metric] is None:
                continue
            if previous is not None:
                week[key] = round(week[metric] - previous, 2)
            previous = week[metric]

    return result
