import csv
import io
import zipfile
from datetime import date, datetime, timedelta, timezone

from app.core.security import create_short_access_token, hash_password
from app.db.models import (
    ClinicalTest,
    DailyHabit,
    HealthScoreSnapshot,
    MealEntry,
    NutritionGoal,
    PhysicalEvolution,
    User,
    WorkoutSession,
)
from app.services import vitality_score
from app.services.vitality_score import PILLARS, ScoreData, compute_for_day, sleep_duration_score

DAY = date(2026, 6, 15)


class _Habit:
    def __init__(self, water_ml=0, water_goal_ml=2500, sleep_minutes=None, sleep_quality=None):
        self.water_ml = water_ml
        self.water_goal_ml = water_goal_ml
        self.sleep_minutes = sleep_minutes
        self.sleep_quality = sleep_quality


class _Goal:
    kcal_target = 2000
    protein_g = 150


def _components(result: dict) -> dict:
    return {c["key"]: c for c in result["components"]}


def test_pillar_weights_sum_to_one_hundred():
    assert sum(weight for _, _, weight in PILLARS) == 100
    assert {key: weight for key, _, weight in PILLARS} == {
        "sleep": 25, "exams": 25, "training": 20, "hydration": 15, "nutrition": 15,
    }


def test_sleep_duration_curve():
    assert sleep_duration_score(7 * 60) == 100
    assert sleep_duration_score(8 * 60) == 100
    assert sleep_duration_score(9 * 60) == 100
    # 5h30 está no meio entre o piso de 4h e o ideal de 7h
    assert sleep_duration_score(330) == 50
    assert sleep_duration_score(4 * 60) == 0
    assert sleep_duration_score(2 * 60) == 0
    # excesso pesa menos que falta
    assert sleep_duration_score(10 * 60) == 80
    assert sleep_duration_score(13 * 60) == 60


def test_no_data_returns_null_score_with_low_confidence():
    result = compute_for_day(ScoreData(), DAY)

    assert result["score"] is None
    assert result["level"] is None
    assert result["coverage"] == 0
    assert result["confidence"] == "baixa"
    assert all(c["has_data"] is False and c["contribution"] == 0 for c in result["components"])
    assert all(c["tip"] for c in result["components"])


def test_full_data_scores_one_hundred_and_contributions_match_weights():
    data = ScoreData(
        habits={DAY - timedelta(days=i): _Habit(water_ml=2500, sleep_minutes=480, sleep_quality=5) for i in range(7)},
        session_dates=[DAY, DAY - timedelta(days=2), DAY - timedelta(days=4)],
        exam_dates=[DAY - timedelta(days=30)],
        results=[("TSH", DAY - timedelta(days=30), "normal"), ("LDL", DAY - timedelta(days=30), "normal")],
        goal=_Goal(),
        meal_totals={DAY - timedelta(days=i): (2000.0, 150.0) for i in range(7)},
    )
    result = compute_for_day(data, DAY)

    assert result["score"] == 100
    assert result["level"] == "excelente"
    assert result["coverage"] == 5
    assert result["confidence"] == "alta"
    components = _components(result)
    assert {k: c["contribution"] for k, c in components.items()} == {
        "sleep": 25, "exams": 25, "training": 20, "hydration": 15, "nutrition": 15,
    }


def test_missing_pillars_redistribute_weight_proportionally():
    # só sono (25) e hidratação (15) têm dados: pesos efetivos 62,5 e 37,5
    data = ScoreData(
        habits={
            DAY: _Habit(water_ml=1250, sleep_minutes=480),
            DAY - timedelta(days=1): _Habit(water_ml=1250, sleep_minutes=480),
        },
    )
    result = compute_for_day(data, DAY)
    components = _components(result)

    assert result["coverage"] == 2
    assert result["confidence"] == "baixa"
    assert components["sleep"]["effective_weight"] == 62.5
    assert components["hydration"]["effective_weight"] == 37.5
    assert components["training"]["effective_weight"] == 0.0
    # sono 100 * 62,5% + hidratação 50 * 37,5% = 81,25
    assert components["sleep"]["score"] == 100
    assert components["hydration"]["score"] == 50
    assert result["score"] == 81
    # pilar sem dado não pune nem soma
    assert components["exams"]["score"] is None
    assert components["exams"]["contribution"] == 0


def test_contributions_always_sum_exactly_to_the_score():
    # valores quebrados de propósito para forçar arredondamento em todos os pilares
    for water, sleep, sessions, protein in [(900, 370, 1, 100), (1700, 410, 2, 140), (2300, 600, 0, 60), (333, 301, 3, 149)]:
        data = ScoreData(
            habits={DAY - timedelta(days=i): _Habit(water_ml=water + i * 37, sleep_minutes=sleep + i * 7) for i in range(5)},
            session_dates=[DAY - timedelta(days=i) for i in range(sessions)] + [DAY - timedelta(days=20)],
            exam_dates=[DAY - timedelta(days=300)],
            results=[("A", DAY - timedelta(days=300), "normal"), ("B", DAY - timedelta(days=300), "alto"), ("C", DAY - timedelta(days=300), "baixo")],
            goal=_Goal(),
            meal_totals={DAY - timedelta(days=i): (1850.0 + i * 90, float(protein)) for i in range(4)},
        )
        result = compute_for_day(data, DAY)

        assert sum(c["contribution"] for c in result["components"]) == result["score"]
        assert 0 <= result["score"] <= 100
        for component in result["components"]:
            assert 0 <= component["contribution"] <= component["max_contribution"]


def test_score_is_deterministic():
    data = ScoreData(
        habits={DAY: _Habit(water_ml=1800, sleep_minutes=400, sleep_quality=3)},
        session_dates=[DAY - timedelta(days=1)],
    )
    assert compute_for_day(data, DAY) == compute_for_day(data, DAY)


def test_training_without_sessions_this_week_scores_zero_not_missing():
    # treinou há 20 dias: o pilar existe, mas a semana está zerada
    lapsed = compute_for_day(ScoreData(session_dates=[DAY - timedelta(days=20)]), DAY)
    training = _components(lapsed)["training"]
    assert training["has_data"] is True
    assert training["score"] == 0
    assert lapsed["score"] == 0

    # nunca treinou no período: o pilar fica sem dados
    never = compute_for_day(ScoreData(session_dates=[DAY - timedelta(days=60)]), DAY)
    assert _components(never)["training"]["has_data"] is False


def test_exam_pillar_combines_recency_and_in_range_share():
    fresh = ScoreData(
        exam_dates=[DAY - timedelta(days=90)],
        results=[("A", DAY - timedelta(days=90), "normal"), ("B", DAY - timedelta(days=90), "alto")],
    )
    exams = _components(compute_for_day(fresh, DAY))["exams"]
    # recência 100 e metade dos analitos na faixa: (100 + 50) / 2
    assert exams["score"] == 75
    assert exams["inputs"] == {"days_since_last_exam": 90, "analytes_classified": 2, "analytes_in_range": 1}

    # 360 dias é o meio entre 180 e 540: recência 50
    aging = ScoreData(exam_dates=[DAY - timedelta(days=360)], results=[("A", DAY - timedelta(days=360), "normal")])
    assert _components(compute_for_day(aging, DAY))["exams"]["score"] == 75

    stale = ScoreData(exam_dates=[DAY - timedelta(days=700)], results=[("A", DAY - timedelta(days=700), "normal")])
    stale_exams = _components(compute_for_day(stale, DAY))["exams"]
    assert stale_exams["score"] == 50
    assert "6 meses" in stale_exams["tip"]

    # o resultado mais recente de cada analito é o que conta
    corrected = ScoreData(
        exam_dates=[DAY - timedelta(days=200), DAY - timedelta(days=10)],
        results=[("A", DAY - timedelta(days=200), "alto"), ("A", DAY - timedelta(days=10), "normal")],
    )
    assert _components(compute_for_day(corrected, DAY))["exams"]["score"] == 100


def test_nutrition_pillar_scores_calories_and_protein_separately():
    data = ScoreData(
        goal=_Goal(),
        meal_totals={
            DAY: (2000.0, 150.0),                       # calorias e proteína na meta
            DAY - timedelta(days=1): (2100.0, 90.0),    # só calorias
            DAY - timedelta(days=2): (3000.0, 160.0),   # só proteína
            DAY - timedelta(days=3): (900.0, 40.0),     # nenhuma
        },
    )
    nutrition = _components(compute_for_day(data, DAY))["nutrition"]
    # 2 dias de calorias + 2 de proteína em 4 dias: (2 + 2) / 8
    assert nutrition["score"] == 50

    # sem meta definida o pilar não pontua, mesmo com refeições
    no_goal = ScoreData(meal_totals={DAY: (2000.0, 150.0)})
    assert _components(compute_for_day(no_goal, DAY))["nutrition"]["has_data"] is False


def test_today_endpoint_computes_from_database_and_stores_snapshot(client, auth_headers, test_user, db_session):
    today = date.today()
    for offset in range(3):
        db_session.add(DailyHabit(
            user_id=test_user.id, date=today - timedelta(days=offset),
            water_ml=2500, water_goal_ml=2500, sleep_minutes=450, sleep_quality=4,
        ))
    db_session.add(WorkoutSession(user_id=test_user.id, performed_at=datetime.now(timezone.utc), local_date=today, type="forca"))
    db_session.add(ClinicalTest(
        user_id=test_user.id,
        recorded_at=datetime.now(timezone.utc) - timedelta(days=20),
        extracted_data={"engine": "manual", "status": "completed", "markers": [
            {"name": "TSH", "value": 2.0, "unit": "mUI/L", "reference_range": "0,4 - 4,0", "status": "normal"},
            {"name": "LDL", "value": 170, "unit": "mg/dL", "reference_range": "< 130", "status": "alto"},
        ]},
        is_validated=True,
    ))
    # exame não validado não entra no índice
    db_session.add(ClinicalTest(
        user_id=test_user.id,
        recorded_at=datetime.now(timezone.utc) - timedelta(days=5),
        extracted_data={"engine": "llm", "status": "completed", "markers": [
            {"name": "Glicose", "value": 300, "unit": "mg/dL", "reference_range": "70 – 99", "status": "alto"},
        ]},
        is_validated=False,
    ))
    db_session.commit()

    res = client.get("/api/v1/score/today", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    components = {c["key"]: c for c in data["components"]}

    assert data["coverage"] == 4
    assert data["confidence"] == "alta"
    assert data["algo_version"] == vitality_score.ALGO_VERSION
    assert components["nutrition"]["has_data"] is False
    assert components["hydration"]["score"] == 100
    assert components["training"]["score"] == 33
    assert components["exams"]["inputs"] == {"days_since_last_exam": 20, "analytes_classified": 2, "analytes_in_range": 1}
    assert components["exams"]["score"] == 75
    assert sum(c["contribution"] for c in data["components"]) == data["score"]
    assert "não um diagnóstico" in data["disclaimer"]

    snapshot = db_session.query(HealthScoreSnapshot).filter(HealthScoreSnapshot.user_id == test_user.id).one()
    assert snapshot.score == data["score"]
    assert snapshot.date == today
    assert snapshot.algo_version == vitality_score.ALGO_VERSION

    # chamar de novo atualiza o snapshot do dia em vez de duplicar
    client.get("/api/v1/score/today", headers=auth_headers)
    assert db_session.query(HealthScoreSnapshot).count() == 1


def test_sleep_minutes_and_hours_stay_in_sync(client, auth_headers):
    by_minutes = client.put("/api/v1/habits/daily", json={"sleep_minutes": 450, "sleep_quality": 4}, headers=auth_headers)
    assert by_minutes.status_code == 200
    assert by_minutes.json()["sleep_minutes"] == 450
    assert by_minutes.json()["sleep_hours"] == 7.5

    by_hours = client.put("/api/v1/habits/daily", json={"sleep_hours": 6.25}, headers=auth_headers)
    assert by_hours.json()["sleep_minutes"] == 375

    assert client.put("/api/v1/habits/daily", json={"sleep_minutes": 2000}, headers=auth_headers).status_code == 422

    score = client.get("/api/v1/score/today", headers=auth_headers).json()
    sleep = next(c for c in score["components"] if c["key"] == "sleep")
    assert sleep["has_data"] is True
    assert sleep["inputs"]["average_minutes"] == 375


def test_history_returns_one_point_per_day(client, auth_headers, test_user, db_session):
    end = date(2026, 6, 15)
    db_session.add(DailyHabit(user_id=test_user.id, date=end, water_ml=2500, water_goal_ml=2500))
    db_session.add(DailyHabit(user_id=test_user.id, date=end - timedelta(days=10), water_ml=1250, water_goal_ml=2500))
    db_session.commit()

    res = client.get(f"/api/v1/score/history?days=14&end_date={end}", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()

    assert len(data["points"]) == 14
    assert data["points"][-1] == {"date": str(end), "score": 100, "coverage": 1}
    # o registro de 10 dias atrás vale para os 7 dias seguintes a ele
    by_date = {p["date"]: p for p in data["points"]}
    assert by_date[str(end - timedelta(days=10))]["score"] == 50
    assert by_date[str(end - timedelta(days=4))]["score"] == 50
    assert by_date[str(end - timedelta(days=3))]["score"] is None
    assert data["average"] is not None

    assert client.get("/api/v1/score/history?days=3", headers=auth_headers).status_code == 422


def test_score_is_isolated_between_users_and_requires_auth(client, auth_headers, test_user, db_session):
    db_session.add(DailyHabit(user_id=test_user.id, date=date.today(), water_ml=2500, water_goal_ml=2500))
    other = User(name="Outra Pessoa", email="outra@exemplo.com", hashed_password=hash_password("SenhaForte123!"))
    db_session.add(other)
    db_session.commit()
    other_headers = {"Cookie": f"ss_access_token={create_short_access_token(other.email)}; ss_session_exp=9999999999"}

    assert client.get("/api/v1/score/today", headers=auth_headers).json()["score"] == 100
    assert client.get("/api/v1/score/today", headers=other_headers).json()["score"] is None

    assert client.get("/api/v1/score/today").status_code == 401
    assert client.get("/api/v1/score/history").status_code == 401


def test_lgpd_export_includes_new_modules_with_real_data(client, auth_headers, test_user, db_session):
    today = date.today()
    now = datetime.now(timezone.utc)
    db_session.add(PhysicalEvolution(user_id=test_user.id, recorded_at=now, weight_kg=80.5, waist_cm=88.0, notes="linha 1\nlinha 2"))
    db_session.add(ClinicalTest(
        user_id=test_user.id, recorded_at=now, is_validated=True,
        extracted_data={"engine": "manual", "status": "completed", "exam_type": "Perfil lipídico", "markers": [
            {"name": "HDL", "value": 55, "unit": "mg/dL", "reference_range": "> 40", "status": "normal"},
        ]},
    ))
    db_session.add(DailyHabit(user_id=test_user.id, date=today, water_ml=2000, water_goal_ml=2500, sleep_minutes=420))
    db_session.add(NutritionGoal(user_id=test_user.id, objective="cut", activity_level="light", kcal_target=2000, protein_g=150, carbs_g=200, fat_g=60))
    db_session.add(MealEntry(user_id=test_user.id, eaten_at=now, local_date=today, meal_type="almoco", description="Frango, arroz", kcal=600, protein_g=45, carbs_g=60, fat_g=15))
    db_session.commit()

    client.post("/api/v1/nutrition/favorites", json={"name": "Whey", "kcal": 120, "protein_g": 24}, headers=auth_headers)
    client.post(
        "/api/v1/training/sessions",
        json={"local_date": str(today), "sets": [{"exercise_name": "Agachamento", "sets": 2, "reps": 8, "load_kg": 100}]},
        headers=auth_headers,
    )
    client.post("/api/v1/training/sessions", json={"local_date": str(today), "type": "cardio", "duration_min": 30}, headers=auth_headers)
    client.get("/api/v1/score/today", headers=auth_headers)

    res = client.get("/api/v1/export/patient-data", headers=auth_headers)
    assert res.status_code == 200

    with zipfile.ZipFile(io.BytesIO(res.content)) as archive:
        names = set(archive.namelist())
        assert {
            "perfil_paciente.json", "historico_fisico.csv", "historico_clinico_biomarcadores.csv",
            "habitos_diarios.csv", "medicamentos_suplementos.csv", "nutricao_refeicoes.csv",
            "nutricao_metas_favoritos.csv", "treinos.csv", "vitality_score.csv", "TERMO_PORTABILIDADE_LGPD.txt",
        } <= names

        def read(name: str) -> list[dict]:
            return list(csv.DictReader(io.StringIO(archive.read(name).decode("utf-8"))))

        physical = read("historico_fisico.csv")
        assert physical[0]["weight_kg"] == "80.5"
        # quebra de linha em nota não parte o registro em dois
        assert physical[0]["notes"] == "linha 1 linha 2"

        clinical = read("historico_clinico_biomarcadores.csv")
        assert clinical[0]["test_name"] == "Perfil lipídico"
        assert clinical[0]["marker_name"] == "HDL"

        assert read("habitos_diarios.csv")[0]["sleep_minutes"] == "420"

        meals = read("nutricao_refeicoes.csv")
        assert meals[0]["description"] == "Frango, arroz"
        assert meals[0]["kcal"] == "600.0"

        goals = read("nutricao_metas_favoritos.csv")
        assert [g["record"] for g in goals] == ["meta", "favorito"]
        assert goals[0]["kcal"] == "2000"
        assert goals[1]["objective_or_name"] == "Whey"

        workouts = read("treinos.csv")
        # duas séries de agachamento e uma linha para o cardio sem séries
        assert len(workouts) == 3
        assert workouts[0]["exercise"] == "Agachamento"
        assert workouts[0]["load_kg"] == "100.0"
        assert workouts[2]["type"] == "cardio" and workouts[2]["exercise"] == ""

        scores = read("vitality_score.csv")
        assert len(scores) == 1
        assert scores[0]["date"] == str(today)
        assert scores[0]["algo_version"] == vitality_score.ALGO_VERSION
