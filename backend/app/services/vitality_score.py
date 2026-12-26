import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.services.biomarker_catalog import measured_at
from app.db.models import (
    BiomarkerResult,
    ClinicalTest,
    DailyHabit,
    HealthScoreSnapshot,
    MealEntry,
    NutritionGoal,
    WorkoutSession,
)

logger = logging.getLogger("audit.score")

# muda sempre que pesos ou regras mudarem, para o histórico ser auditável
ALGO_VERSION = "2.0"

# pesos base dos pilares, somando 100
PILLARS: list[tuple[str, str, int]] = [
    ("sleep", "Sono", 25),
    ("exams", "Exames", 25),
    ("training", "Treino", 20),
    ("hydration", "Hidratação", 15),
    ("nutrition", "Nutrição", 15),
]

WINDOW_DAYS = 7
# janela em que a ausência de treino ainda conta como zero, e não como falta de dado
TRAINING_LOOKBACK_DAYS = 28
WEEKLY_SESSIONS_GOAL = 3

SLEEP_IDEAL_MIN = 7 * 60
SLEEP_IDEAL_MAX = 9 * 60
SLEEP_FLOOR_MIN = 4 * 60

# exame conta integralmente até 6 meses e zera aos 18
EXAM_FRESH_DAYS = 180
EXAM_STALE_DAYS = 540

KCAL_TOLERANCE = 0.10
PROTEIN_MIN_SHARE = 0.90

DISCLAIMER = (
    "Índice calculado por regras fixas sobre os seus próprios registros. "
    "É um indicador de hábitos e acompanhamento, não um diagnóstico médico."
)


@dataclass
class ScoreData:
    """Registros do usuário já carregados, para calcular vários dias sem novas consultas."""

    habits: dict[date, Any] = field(default_factory=dict)
    session_dates: list[date] = field(default_factory=list)
    # data de cada exame validado
    exam_dates: list[date] = field(default_factory=list)
    # (chave do analito, data, status) dos resultados de exames validados
    results: list[tuple[str, date, str | None]] = field(default_factory=list)
    goal: Any | None = None
    # dia -> (kcal, proteína)
    meal_totals: dict[date, tuple[float, float]] = field(default_factory=dict)


def _as_date(value: datetime | date) -> date:
    return value.date() if isinstance(value, datetime) else value


# CARREGA DE UMA VEZ TUDO QUE O CALCULO PRECISA ATE A DATA FINAL
def load_score_data(db: Session, user_id: int, start: date, end: date) -> ScoreData:
    window_start = start - timedelta(days=max(WINDOW_DAYS, TRAINING_LOOKBACK_DAYS))
    end_dt = datetime.combine(end, datetime.max.time(), tzinfo=timezone.utc)

    habits = (
        db.query(DailyHabit)
        .filter(DailyHabit.user_id == user_id, DailyHabit.date >= window_start, DailyHabit.date <= end)
        .all()
    )
    sessions = (
        db.query(WorkoutSession.local_date)
        .filter(
            WorkoutSession.user_id == user_id,
            WorkoutSession.local_date >= window_start,
            WorkoutSession.local_date <= end,
        )
        .all()
    )
    # só exames confirmados pelo usuário entram no índice
    results = (
        db.query(BiomarkerResult.analyte_code, BiomarkerResult.raw_name, BiomarkerResult.measured_at, BiomarkerResult.status)
        .join(ClinicalTest, ClinicalTest.id == BiomarkerResult.clinical_test_id)
        .filter(
            BiomarkerResult.user_id == user_id,
            ClinicalTest.user_id == user_id,
            ClinicalTest.is_validated.is_(True),
            BiomarkerResult.measured_at <= end_dt,
        )
        .order_by(BiomarkerResult.measured_at, ClinicalTest.recorded_at, ClinicalTest.id, BiomarkerResult.id)
        .all()
    )
    # Laudos exclusivamente textuais não geram linhas numéricas no painel.
    non_numeric = (
        db.query(ClinicalTest)
        .filter(ClinicalTest.user_id == user_id, ClinicalTest.is_validated.is_(True), ~ClinicalTest.results.any())
        .all()
    )
    meals = (
        db.query(MealEntry)
        .filter(MealEntry.user_id == user_id, MealEntry.local_date >= window_start, MealEntry.local_date <= end)
        .all()
    )

    meal_totals: dict[date, tuple[float, float]] = {}
    for meal in meals:
        kcal, protein = meal_totals.get(meal.local_date, (0.0, 0.0))
        meal_totals[meal.local_date] = (kcal + meal.kcal, protein + meal.protein_g)

    return ScoreData(
        habits={h.date: h for h in habits},
        session_dates=[row[0] for row in sessions],
        exam_dates=[_as_date(row[2]) for row in results] + [_as_date(measured_at(test)) for test in non_numeric],
        results=[(code or f"raw:{name}", _as_date(measured), status) for code, name, measured, status in results],
        goal=db.query(NutritionGoal).filter(NutritionGoal.user_id == user_id).first(),
        meal_totals=meal_totals,
    )


def _window(day: date) -> list[date]:
    return [day - timedelta(days=offset) for offset in range(WINDOW_DAYS - 1, -1, -1)]


def _no_data(summary: str, tip: str) -> dict[str, Any]:
    return {"score": None, "has_data": False, "summary": summary, "tip": tip, "inputs": {}}


# NOTA DE UMA NOITE: CHEIA ENTRE 7H E 9H, CAINDO FORA DESSA FAIXA
def sleep_duration_score(minutes: int) -> float:
    if SLEEP_IDEAL_MIN <= minutes <= SLEEP_IDEAL_MAX:
        return 100.0
    if minutes < SLEEP_IDEAL_MIN:
        span = SLEEP_IDEAL_MIN - SLEEP_FLOOR_MIN
        return max(0.0, (minutes - SLEEP_FLOOR_MIN) / span * 100)
    # excesso pesa menos que falta: cai até 60 pontos em 11h ou mais
    over = min(minutes - SLEEP_IDEAL_MAX, 120)
    return 100 - over / 120 * 40


def _sleep(data: ScoreData, day: date) -> dict[str, Any]:
    nights = [
        data.habits[d]
        for d in _window(day)
        if d in data.habits and data.habits[d].sleep_minutes is not None
    ]
    if not nights:
        return _no_data("Nenhuma noite registrada nos últimos 7 dias.", "Registre quantas horas dormiu para ativar este pilar.")

    scores = []
    for night in nights:
        duration = sleep_duration_score(night.sleep_minutes)
        # qualidade percebida, quando informada, responde por 20% da nota da noite
        if night.sleep_quality:
            scores.append(duration * 0.8 + (night.sleep_quality / 5 * 100) * 0.2)
        else:
            scores.append(duration)

    average_minutes = sum(n.sleep_minutes for n in nights) / len(nights)
    hours = average_minutes / 60
    if average_minutes < SLEEP_IDEAL_MIN:
        tip = f"Sua média é de {hours:.1f} h. Dormir entre 7 e 9 horas leva este pilar ao máximo."
    elif average_minutes > SLEEP_IDEAL_MAX:
        tip = f"Sua média é de {hours:.1f} h, acima da faixa de 7 a 9 horas."
    else:
        tip = "Duração dentro da faixa ideal. Manter horários regulares preserva este pilar."

    return {
        "score": sum(scores) / len(scores),
        "has_data": True,
        "summary": f"Média de {hours:.1f} h em {len(nights)} de {WINDOW_DAYS} noites registradas.",
        "tip": tip,
        "inputs": {"average_minutes": round(average_minutes), "nights_logged": len(nights)},
    }


def _hydration(data: ScoreData, day: date) -> dict[str, Any]:
    days = [
        data.habits[d]
        for d in _window(day)
        if d in data.habits and data.habits[d].water_ml > 0
    ]
    if not days:
        return _no_data("Nenhum registro de água nos últimos 7 dias.", "Registre a água do dia para ativar este pilar.")

    ratios = [min(1.0, h.water_ml / h.water_goal_ml) if h.water_goal_ml > 0 else 0.0 for h in days]
    average_ml = sum(h.water_ml for h in days) / len(days)
    reached = sum(1 for r in ratios if r >= 1.0)

    return {
        "score": sum(ratios) / len(ratios) * 100,
        "has_data": True,
        "summary": f"Média de {round(average_ml)} ml; meta atingida em {reached} de {len(days)} dias registrados.",
        "tip": (
            "Meta de água atingida em todos os dias registrados."
            if reached == len(days)
            else "Atingir a meta diária de água em mais dias eleva este pilar."
        ),
        "inputs": {"average_ml": round(average_ml), "days_logged": len(days), "days_goal_reached": reached},
    }


def _training(data: ScoreData, day: date) -> dict[str, Any]:
    lookback_start = day - timedelta(days=TRAINING_LOOKBACK_DAYS - 1)
    recent = [d for d in data.session_dates if lookback_start <= d <= day]
    if not recent:
        return _no_data("Nenhum treino registrado nas últimas 4 semanas.", "Registre uma sessão de treino para ativar este pilar.")

    week_start = day - timedelta(days=WINDOW_DAYS - 1)
    sessions = sum(1 for d in recent if d >= week_start)
    missing = max(0, WEEKLY_SESSIONS_GOAL - sessions)

    return {
        "score": min(1.0, sessions / WEEKLY_SESSIONS_GOAL) * 100,
        "has_data": True,
        "summary": f"{sessions} de {WEEKLY_SESSIONS_GOAL} sessões nos últimos 7 dias.",
        "tip": (
            "Meta semanal de treinos cumprida."
            if missing == 0
            else f"Mais {missing} {'sessão' if missing == 1 else 'sessões'} nesta semana completam a meta."
        ),
        "inputs": {"sessions_7d": sessions, "weekly_goal": WEEKLY_SESSIONS_GOAL},
    }


def _exams(data: ScoreData, day: date) -> dict[str, Any]:
    exam_dates = [d for d in data.exam_dates if d <= day]
    if not exam_dates:
        return _no_data("Nenhum exame validado.", "Envie e valide um laudo para ativar este pilar.")

    # último resultado de cada analito até a data de referência
    latest: dict[str, tuple[date, str | None]] = {}
    for key, measured, status in data.results:
        if measured > day:
            continue
        if key not in latest or measured >= latest[key][0]:
            latest[key] = (measured, status)

    classified = [status for _, status in latest.values() if status in ("normal", "alto", "baixo")]
    in_range = sum(1 for status in classified if status == "normal")

    unknown = len(latest) - len(classified)
    if not classified:
        return _no_data("Sem classificação para os resultados confirmados.",
                        "Confira unidades e referências do laudo com seu profissional de saúde.")
    # A recência considera somente exames que contribuem com uma classificação.
    days_since = (day - max(d for d, status in latest.values() if status in ("normal", "alto", "baixo"))).days
    recency = max(0.0, min(1.0, (EXAM_STALE_DAYS - days_since) / (EXAM_STALE_DAYS - EXAM_FRESH_DAYS)))
    score = (recency + in_range / len(classified)) * 50
    summary = f"Último resultado classificado há {days_since} dias. {in_range} de {len(classified)} na faixa."
    if unknown:
        summary += f" Sem classificação para {unknown} de {len(latest)} analitos."

    out_of_range = len(classified) - in_range
    if days_since > EXAM_FRESH_DAYS:
        tip = "Seu último exame tem mais de 6 meses. Um novo laudo recupera a parte de recência."
    elif out_of_range:
        tip = f"{out_of_range} {'analito está' if out_of_range == 1 else 'analitos estão'} fora da faixa. Vale levar ao seu médico."
    elif unknown:
        tip = "A nota considera apenas os resultados classificados."
    else:
        tip = "Resultados classificados dentro da faixa."

    return {
        "score": score,
        "has_data": True,
        "summary": summary,
        "tip": tip,
        "inputs": {
            "days_since_last_exam": days_since,
            "analytes_classified": len(classified),
            "analytes_in_range": in_range,
            **({"analytes_unclassified": unknown} if unknown else {}),
        },
    }


def _nutrition(data: ScoreData, day: date) -> dict[str, Any]:
    if data.goal is None:
        return _no_data("Meta nutricional não definida.", "Defina sua meta de calorias e macros para ativar este pilar.")

    logged = [(d, data.meal_totals[d]) for d in _window(day) if d in data.meal_totals]
    if not logged:
        return _no_data("Nenhuma refeição registrada nos últimos 7 dias.", "Registre suas refeições para ativar este pilar.")

    kcal_target = data.goal.kcal_target
    protein_target = data.goal.protein_g
    kcal_days = sum(1 for _, (kcal, _p) in logged if abs(kcal - kcal_target) <= kcal_target * KCAL_TOLERANCE)
    protein_days = sum(1 for _, (_k, protein) in logged if protein >= protein_target * PROTEIN_MIN_SHARE)

    # cada dia vale metade pelas calorias e metade pela proteína
    score = (kcal_days + protein_days) / (2 * len(logged)) * 100

    if protein_days < len(logged) and protein_days <= kcal_days:
        tip = "Atingir ao menos 90% da proteína em mais dias é o que mais eleva este pilar."
    elif kcal_days < len(logged):
        tip = "Manter as calorias dentro de ±10% da meta em mais dias eleva este pilar."
    else:
        tip = "Calorias e proteína dentro da meta em todos os dias registrados."

    return {
        "score": score,
        "has_data": True,
        "summary": (
            f"Calorias na meta em {kcal_days} e proteína em {protein_days} de {len(logged)} dias registrados."
        ),
        "tip": tip,
        "inputs": {
            "days_logged": len(logged), "kcal_days_on_target": kcal_days, "protein_days_on_target": protein_days,
            "kcal_target": kcal_target, "protein_target_g": protein_target,
        },
    }


_PILLAR_FUNCTIONS = {
    "sleep": _sleep,
    "exams": _exams,
    "training": _training,
    "hydration": _hydration,
    "nutrition": _nutrition,
}


# DISTRIBUI PONTOS INTEIROS QUE SOMAM EXATAMENTE O TOTAL ARREDONDADO
def _integer_contributions(raw: list[float]) -> list[int]:
    total = round(sum(raw))
    floors = [int(value) for value in raw]
    remainder = total - sum(floors)
    # os maiores restos decimais recebem os pontos que faltam
    order = sorted(range(len(raw)), key=lambda i: raw[i] - floors[i], reverse=True)
    for index in order[:max(0, remainder)]:
        floors[index] += 1
    return floors


def _level(score: int) -> tuple[str, str]:
    if score >= 80:
        return "excelente", "Excelente"
    if score >= 60:
        return "estavel", "Estável"
    return "atencao", "Atenção"


# CALCULA O INDICE DE UM DIA A PARTIR DOS DADOS JA CARREGADOS
def compute_for_day(data: ScoreData, day: date) -> dict[str, Any]:
    evaluated = [(key, label, weight, _PILLAR_FUNCTIONS[key](data, day)) for key, label, weight in PILLARS]
    active_weight = sum(weight for _, _, weight, result in evaluated if result["has_data"])
    coverage = sum(1 for _, _, _, result in evaluated if result["has_data"])

    # pilar sem dado não pune: o peso dele é redistribuído proporcionalmente entre os demais
    raw_contributions = [
        result["score"] * weight / active_weight if result["has_data"] else 0.0
        for _, _, weight, result in evaluated
    ]
    contributions = _integer_contributions(raw_contributions) if active_weight else [0] * len(evaluated)

    components = []
    for (key, label, weight, result), contribution in zip(evaluated, contributions):
        effective = round(weight / active_weight * 100, 1) if result["has_data"] and active_weight else 0.0
        components.append({
            "key": key,
            "label": label,
            "weight": weight,
            "effective_weight": effective,
            "score": round(result["score"]) if result["has_data"] else None,
            "contribution": contribution,
            # quanto este pilar ainda pode somar ao índice
            "max_contribution": round(effective),
            "has_data": result["has_data"],
            "summary": result["summary"],
            "tip": result["tip"],
            "inputs": result["inputs"],
        })

    score = sum(contributions) if coverage else None
    level, label = _level(score) if score is not None else (None, "Sem dados")

    return {
        "date": day,
        "score": score,
        "level": level,
        "label": label,
        "coverage": coverage,
        "total_pillars": len(PILLARS),
        "confidence": "alta" if coverage >= 4 else "media" if coverage == 3 else "baixa",
        "algo_version": ALGO_VERSION,
        "components": components,
        "disclaimer": DISCLAIMER,
    }


# CALCULA O INDICE DO DIA E GRAVA O SNAPSHOT PARA AUDITORIA
def compute_and_store(db: Session, user_id: int, day: date) -> dict[str, Any]:
    data = load_score_data(db, user_id, day, day)
    result = compute_for_day(data, day)
    # Consultar outra data é uma simulação. Não substitui as medições observadas.
    if day != date.today():
        return result

    try:
        snapshot = (
            db.query(HealthScoreSnapshot)
            .filter(HealthScoreSnapshot.user_id == user_id, HealthScoreSnapshot.date == day)
            .first()
        )
        if snapshot is None:
            snapshot = HealthScoreSnapshot(user_id=user_id, date=day)
            db.add(snapshot)

        snapshot.score = result["score"]
        snapshot.coverage = result["coverage"]
        snapshot.algo_version = ALGO_VERSION
        snapshot.components = [
            {k: c[k] for k in ("key", "weight", "effective_weight", "score", "contribution", "has_data", "inputs")}
            for c in result["components"]
        ]
        db.commit()
    except Exception as exc:
        # falha ao gravar o snapshot não impede a resposta ao usuário
        db.rollback()
        logger.error({"event": "score_snapshot_error", "user_id": user_id, "date": str(day), "error": type(exc).__name__})

    return result


# CALCULA A SERIE DIARIA DO INDICE EM UMA UNICA CARGA DE DADOS
def compute_history(db: Session, user_id: int, end: date, days: int) -> list[dict[str, Any]]:
    start = end - timedelta(days=days - 1)
    data = load_score_data(db, user_id, start, end)
    saved = {
        row.date: row
        for row in db.query(HealthScoreSnapshot).filter(
            HealthScoreSnapshot.user_id == user_id, HealthScoreSnapshot.date.between(start, end),
            HealthScoreSnapshot.date < date.today(), HealthScoreSnapshot.algo_version == ALGO_VERSION,
        )
    }
    points = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        if day in saved:
            row = saved[day]
            points.append({"date": day, "score": row.score, "coverage": row.coverage, "observed": True})
        else:
            points.append(compute_for_day(data, day))
    return points
