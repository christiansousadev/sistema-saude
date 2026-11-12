from datetime import date, datetime, timedelta, timezone

from app.core.security import create_short_access_token, hash_password
from app.db.models import Exercise, PhysicalEvolution, User, WorkoutSession, WorkoutSet
from app.services import training_analytics
from app.services.training_analytics import MIN_PAIRED_WEEKS, pearson, week_start


def _other_user_headers(db_session) -> dict:
    other = User(name="Outra Pessoa", email="outra@exemplo.com", hashed_password=hash_password("SenhaForte123!"))
    db_session.add(other)
    db_session.commit()
    return {"Cookie": f"ss_access_token={create_short_access_token(other.email)}; ss_session_exp=9999999999"}


def _strength_session(local_date: str, load_kg: float = 60, sets: int = 3, reps: int = 10) -> dict:
    return {
        "local_date": local_date,
        "type": "forca",
        "duration_min": 55,
        "rpe": 7,
        "sets": [{"exercise_name": "Supino reto", "sets": sets, "reps": reps, "load_kg": load_kg}],
    }


def test_pearson_coefficient():
    assert pearson([1, 2, 3, 4], [2, 4, 6, 8]) == 1.0
    assert pearson([1, 2, 3, 4], [8, 6, 4, 2]) == -1.0
    # série sem variação não tem correlação definida
    assert pearson([1, 2, 3], [5, 5, 5]) is None
    assert pearson([1], [1]) is None
    assert pearson([1, 2], [1]) is None


def test_week_start_is_monday():
    # 2026-05-13 é uma quarta-feira
    assert week_start(date(2026, 5, 13)) == date(2026, 5, 11)
    assert week_start(date(2026, 5, 11)) == date(2026, 5, 11)
    assert week_start(date(2026, 5, 17)) == date(2026, 5, 11)


def test_session_expands_rows_and_computes_volume(client, auth_headers):
    payload = {
        "local_date": "2026-05-12",
        "type": "forca",
        "duration_min": 60,
        "rpe": 8,
        "notes": "  treino A ",
        "sets": [
            {"exercise_name": "Supino reto", "sets": 3, "reps": 10, "load_kg": 60},
            {"exercise_name": "Rosca martelo", "muscle_group": "bracos", "sets": 2, "reps": 12, "load_kg": 14},
            {"exercise_name": "Prancha", "sets": 1, "duration_s": 60},
        ],
    }
    res = client.post("/api/v1/training/sessions", json=payload, headers=auth_headers)
    assert res.status_code == 201
    data = res.json()

    assert data["total_sets"] == 6
    # 3*10*60 + 2*12*14 = 2136; série sem carga não soma volume
    assert data["volume_kg"] == 2136.0
    assert data["notes"] == "treino A"
    assert [s["set_index"] for s in data["sets"]] == [0, 1, 2, 3, 4, 5]
    # exercício do catálogo padrão é reaproveitado com o grupo certo
    assert data["sets"][0]["muscle_group"] == "peito"
    # nome desconhecido vira exercício do próprio usuário
    assert data["sets"][3]["exercise_name"] == "Rosca martelo"
    assert data["sets"][3]["muscle_group"] == "bracos"

    exercises = client.get("/api/v1/training/exercises", headers=auth_headers).json()
    custom = [e for e in exercises if e["is_custom"]]
    assert [e["name"] for e in custom] == ["Rosca martelo"]
    assert len(exercises) == len(training_analytics.DEFAULT_EXERCISES) + 1

    fetched = client.get(f"/api/v1/training/sessions/{data['id']}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["volume_kg"] == 2136.0


def test_session_validation(client, auth_headers):
    no_exercise = client.post(
        "/api/v1/training/sessions", json={"sets": [{"reps": 10, "load_kg": 20}]}, headers=auth_headers
    )
    assert no_exercise.status_code == 422

    bad_rpe = client.post("/api/v1/training/sessions", json={"rpe": 11}, headers=auth_headers)
    assert bad_rpe.status_code == 422

    bad_type = client.post("/api/v1/training/sessions", json={"type": "yoga"}, headers=auth_headers)
    assert bad_type.status_code == 422

    unknown_exercise = client.post(
        "/api/v1/training/sessions", json={"sets": [{"exercise_id": 99999, "reps": 5}]}, headers=auth_headers
    )
    assert unknown_exercise.status_code == 404

    # cardio sem séries é um registro válido
    cardio = client.post(
        "/api/v1/training/sessions", json={"type": "cardio", "duration_min": 30}, headers=auth_headers
    )
    assert cardio.status_code == 201
    assert cardio.json()["total_sets"] == 0


def test_duplicate_custom_exercise_is_rejected(client, auth_headers):
    first = client.post(
        "/api/v1/training/exercises", json={"name": "Face pull", "muscle_group": "ombros"}, headers=auth_headers
    )
    assert first.status_code == 201
    assert first.json()["is_custom"] is True

    duplicate = client.post("/api/v1/training/exercises", json={"name": "face PULL"}, headers=auth_headers)
    assert duplicate.status_code == 409
    # nome de exercício global também conflita
    assert client.post("/api/v1/training/exercises", json={"name": "Agachamento"}, headers=auth_headers).status_code == 409


def test_list_and_delete_sessions(client, auth_headers, db_session):
    for day in ("2026-05-10", "2026-05-12", "2026-05-14"):
        assert client.post("/api/v1/training/sessions", json=_strength_session(day), headers=auth_headers).status_code == 201

    listed = client.get("/api/v1/training/sessions?limit=2", headers=auth_headers).json()
    assert listed["total"] == 3
    assert [s["local_date"] for s in listed["items"]] == ["2026-05-14", "2026-05-12"]

    session_id = listed["items"][0]["id"]
    assert client.delete(f"/api/v1/training/sessions/{session_id}", headers=auth_headers).status_code == 204
    assert client.get(f"/api/v1/training/sessions/{session_id}", headers=auth_headers).status_code == 404
    # as séries saem junto com a sessão
    assert db_session.query(WorkoutSet).filter(WorkoutSet.session_id == session_id).count() == 0
    assert db_session.query(WorkoutSession).count() == 2


def test_weekly_summary_groups_by_week_and_muscle(client, auth_headers):
    this_week = week_start(date.today())
    last_week = this_week - timedelta(weeks=1)

    client.post("/api/v1/training/sessions", json=_strength_session(str(this_week), load_kg=50), headers=auth_headers)
    client.post("/api/v1/training/sessions", json=_strength_session(str(last_week), load_kg=40), headers=auth_headers)
    client.post(
        "/api/v1/training/sessions",
        json={
            "local_date": str(last_week + timedelta(days=2)),
            "sets": [{"exercise_name": "Agachamento", "sets": 4, "reps": 8, "load_kg": 80}],
        },
        headers=auth_headers,
    )
    # fora da janela de 4 semanas: não entra
    client.post(
        "/api/v1/training/sessions", json=_strength_session(str(this_week - timedelta(weeks=10))), headers=auth_headers
    )

    res = client.get("/api/v1/training/summary?weeks=4", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()

    assert len(data["weeks"]) == 4
    assert data["weeks"][-1]["week_start"] == str(this_week)
    assert data["weeks"][-1]["sessions"] == 1
    assert data["weeks"][-1]["volume_kg"] == 1500.0
    assert data["weeks"][-2]["sessions"] == 2
    assert data["weeks"][-2]["volume_kg"] == 1200.0 + 2560.0
    assert data["weeks"][0]["sessions"] == 0

    assert data["total_sessions"] == 3
    assert data["average_sessions_per_week"] == 0.8
    groups = {g["muscle_group"]: g for g in data["by_muscle_group"]}
    assert groups["peito"]["sets"] == 6
    assert groups["pernas"]["volume_kg"] == 2560.0


def test_correlation_is_withheld_without_enough_paired_weeks(client, auth_headers, test_user, db_session):
    this_week = week_start(date.today())
    for offset in range(3):
        day = this_week - timedelta(weeks=offset)
        client.post("/api/v1/training/sessions", json=_strength_session(str(day)), headers=auth_headers)
        db_session.add(PhysicalEvolution(
            user_id=test_user.id,
            recorded_at=datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=12),
            weight_kg=80 - offset * 0.3,
            muscle_mass_kg=36 - offset * 0.1,
        ))
    db_session.commit()

    res = client.get("/api/v1/training/correlation?weeks=12", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()

    assert data["min_paired_weeks"] == MIN_PAIRED_WEEKS
    muscle = data["muscle_mass_kg"]
    # três medições geram dois intervalos, abaixo do mínimo
    assert muscle["paired_points"] == 2
    assert muscle["enough_data"] is False
    assert muscle["coefficient"] is None
    assert "necessários" in muscle["interpretation"]
    assert "causa" in data["disclaimer"]


def test_correlation_detects_association_with_enough_data(client, auth_headers, test_user, db_session):
    this_week = week_start(date.today())
    weeks = 10
    # volume e ganho de massa crescem juntos: cargas 30..75 kg, ganho semanal proporcional
    muscle = 34.0
    for index in range(weeks):
        day = this_week - timedelta(weeks=weeks - 1 - index)
        load = 30 + index * 5
        client.post("/api/v1/training/sessions", json=_strength_session(str(day), load_kg=load), headers=auth_headers)
        muscle += load / 1000
        db_session.add(PhysicalEvolution(
            user_id=test_user.id,
            recorded_at=datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=12),
            weight_kg=80.0,
            muscle_mass_kg=round(muscle, 3),
        ))
    db_session.commit()

    data = client.get("/api/v1/training/correlation?weeks=12", headers=auth_headers).json()

    muscle_metric = data["muscle_mass_kg"]
    assert muscle_metric["paired_points"] == weeks - 1
    assert muscle_metric["enough_data"] is True
    assert muscle_metric["coefficient"] > 0.9
    assert "forte" in muscle_metric["interpretation"]
    assert muscle_metric["total_delta"] > 0

    # peso constante não tem variação para correlacionar
    weight_metric = data["weight_kg"]
    assert weight_metric["enough_data"] is True
    assert weight_metric["coefficient"] is None

    measured = [w for w in data["weeks"] if w["muscle_mass_kg"] is not None]
    assert len(measured) == weeks
    assert measured[0]["delta_muscle_mass_kg"] is None
    assert measured[1]["delta_muscle_mass_kg"] > 0


def test_training_is_isolated_between_users(client, auth_headers, db_session):
    session = client.post(
        "/api/v1/training/sessions",
        json={"local_date": str(date.today()), "sets": [{"exercise_name": "Exercício secreto", "reps": 5, "load_kg": 10}]},
        headers=auth_headers,
    ).json()

    other = _other_user_headers(db_session)
    assert client.get(f"/api/v1/training/sessions/{session['id']}", headers=other).status_code == 404
    assert client.delete(f"/api/v1/training/sessions/{session['id']}", headers=other).status_code == 404
    assert client.get("/api/v1/training/sessions", headers=other).json()["total"] == 0
    assert client.get("/api/v1/training/summary", headers=other).json()["total_sessions"] == 0

    # exercício criado por um usuário não aparece nem pode ser usado por outro
    names = [e["name"] for e in client.get("/api/v1/training/exercises", headers=other).json()]
    assert "Exercício secreto" not in names
    private_id = db_session.query(Exercise).filter(Exercise.name == "Exercício secreto").one().id
    stolen = client.post(
        "/api/v1/training/sessions", json={"sets": [{"exercise_id": private_id, "reps": 5}]}, headers=other
    )
    assert stolen.status_code == 404


def test_training_requires_authentication(client):
    assert client.get("/api/v1/training/sessions").status_code == 401
    assert client.post("/api/v1/training/sessions", json={}).status_code == 401
    assert client.get("/api/v1/training/exercises").status_code == 401
    assert client.get("/api/v1/training/summary").status_code == 401
    assert client.get("/api/v1/training/correlation").status_code == 401
