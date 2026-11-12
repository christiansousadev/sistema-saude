from datetime import date, datetime, timedelta, timezone

import pytest

from app.core.security import create_short_access_token, hash_password
from app.db.models import MealEntry, PhysicalEvolution, User
from app.services import metabolic


def _add_weight(db_session, user_id: int, weight_kg: float = 80.0) -> None:
    db_session.add(PhysicalEvolution(
        user_id=user_id,
        recorded_at=datetime.now(timezone.utc),
        weight_kg=weight_kg,
    ))
    db_session.commit()


def _other_user_headers(db_session) -> dict:
    other = User(name="Outra Pessoa", email="outra@exemplo.com", hashed_password=hash_password("SenhaForte123!"))
    db_session.add(other)
    db_session.commit()
    return {"Cookie": f"ss_access_token={create_short_access_token(other.email)}; ss_session_exp=9999999999"}


def test_bmr_and_tdee_follow_mifflin_st_jeor():
    # 10*80 + 6.25*180 - 5*30 + 5 = 1780
    assert metabolic.calculate_bmr(80, 180, 30, "M") == 1780
    # mesma pessoa, constante feminina: 1780 - 166 = 1614
    assert metabolic.calculate_bmr(80, 180, 30, "F") == 1614
    assert metabolic.calculate_tdee(1780, "moderate") == 2759
    assert metabolic.kcal_target_for(2759, "cut") == 2359
    assert metabolic.kcal_target_for(2759, "bulk") == 3059
    # déficit nunca leva a meta abaixo do piso de segurança
    assert metabolic.kcal_target_for(1400, "cut") == metabolic.MIN_KCAL_TARGET

    with pytest.raises(ValueError):
        metabolic.calculate_bmr(80, 180, 30, "X")
    with pytest.raises(ValueError):
        metabolic.calculate_tdee(1780, "inexistente")


def test_age_counts_only_completed_years():
    assert metabolic.age_from_birth_date(date(1990, 6, 15), today=date(2026, 6, 14)) == 35
    assert metabolic.age_from_birth_date(date(1990, 6, 15), today=date(2026, 6, 15)) == 36


@pytest.mark.parametrize("objective", ["cut", "maintain", "bulk"])
@pytest.mark.parametrize("kcal,weight", [(1500, 55), (2359, 80), (3059, 80), (4200, 110)])
def test_macros_close_the_calorie_target(objective, kcal, weight):
    macros = metabolic.calculate_macros(kcal, weight, objective)
    total = metabolic.kcal_from_macros(macros["protein_g"], macros["carbs_g"], macros["fat_g"])

    # os gramas arredondados devem fechar com a meta em até 1%
    assert abs(total - kcal) <= kcal * 0.01
    # gordura respeita o piso de 20% das calorias
    assert macros["fat_g"] * 9 >= kcal * 0.20 - 9


def test_macros_follow_grams_per_kg_defaults():
    macros = metabolic.calculate_macros(2359, 80, "cut")
    assert macros["protein_g"] == 160  # 2.0 g/kg
    assert macros["fat_g"] == 64       # 0.8 g/kg
    assert macros["carbs_g"] == 286    # restante: (2359 - 640 - 576) / 4

    # meta muito baixa: proteína e gordura são reduzidas, carboidrato não fica negativo
    tight = metabolic.calculate_macros(1200, 120, "cut")
    assert tight["carbs_g"] >= 0
    assert metabolic.kcal_from_macros(**tight) <= 1200 * 1.01


def test_profile_requires_missing_data_and_accepts_overrides(client, auth_headers, test_user, db_session):
    # usuário da fixture tem altura, mas não tem peso, idade nem sexo
    res = client.get("/api/v1/nutrition/profile", headers=auth_headers)
    assert res.status_code == 422
    detail = res.json()["detail"]
    assert "peso" in detail and "idade" in detail and "sexo" in detail

    _add_weight(db_session, test_user.id, 80.0)
    res = client.get(
        "/api/v1/nutrition/profile?sex=M&age=30&activity_level=moderate", headers=auth_headers
    )
    assert res.status_code == 200
    data = res.json()
    assert (data["bmr"], data["tdee"]) == (1780, 2759)
    assert [t["objective"] for t in data["targets"]] == ["cut", "maintain", "bulk"]
    assert data["targets"][0]["kcal_target"] == 2359


def test_goal_is_calculated_from_tdee_and_persists_sex(client, auth_headers, test_user, db_session):
    assert client.get("/api/v1/nutrition/goals", headers=auth_headers).json() is None

    _add_weight(db_session, test_user.id, 80.0)
    res = client.put(
        "/api/v1/nutrition/goals",
        json={"objective": "cut", "activity_level": "moderate", "sex": "M", "age": 30},
        headers=auth_headers,
    )
    assert res.status_code == 200
    goal = res.json()
    assert goal["kcal_target"] == 2359
    assert (goal["protein_g"], goal["fat_g"], goal["carbs_g"]) == (160, 64, 286)
    assert goal["is_custom"] is False

    db_session.refresh(test_user)
    assert test_user.sex == "M"

    # salvar de novo substitui a meta em vez de criar outra
    res = client.put(
        "/api/v1/nutrition/goals",
        json={"objective": "maintain", "kcal_target": 2500, "protein_g": 150, "carbs_g": 300, "fat_g": 70},
        headers=auth_headers,
    )
    assert res.status_code == 200
    assert res.json()["id"] == goal["id"]
    assert res.json()["is_custom"] is True
    assert client.get("/api/v1/nutrition/goals", headers=auth_headers).json()["kcal_target"] == 2500

    # macros parciais são rejeitados
    partial = client.put("/api/v1/nutrition/goals", json={"kcal_target": 2000}, headers=auth_headers)
    assert partial.status_code == 422

    assert client.delete("/api/v1/nutrition/goals", headers=auth_headers).status_code == 204
    assert client.get("/api/v1/nutrition/goals", headers=auth_headers).json() is None


def test_meal_diary_totals_and_remaining(client, auth_headers):
    client.put(
        "/api/v1/nutrition/goals",
        json={"kcal_target": 2000, "protein_g": 150, "carbs_g": 200, "fat_g": 60},
        headers=auth_headers,
    )
    day = "2026-05-10"

    first = client.post(
        "/api/v1/nutrition/meals",
        json={"description": "  Frango com arroz ", "meal_type": "almoco", "protein_g": 45, "carbs_g": 60, "fat_g": 10, "local_date": day},
        headers=auth_headers,
    )
    assert first.status_code == 201
    # sem kcal informado: 45*4 + 60*4 + 10*9 = 510
    assert first.json()["kcal"] == 510
    assert first.json()["description"] == "Frango com arroz"

    client.post(
        "/api/v1/nutrition/meals",
        json={"description": "Iogurte", "kcal": 150, "protein_g": 12, "carbs_g": 15, "fat_g": 4, "local_date": day},
        headers=auth_headers,
    )
    # refeição de outro dia não entra no total
    client.post(
        "/api/v1/nutrition/meals",
        json={"description": "Jantar de ontem", "kcal": 900, "local_date": "2026-05-09"},
        headers=auth_headers,
    )

    diary = client.get(f"/api/v1/nutrition/meals?date={day}", headers=auth_headers).json()
    assert len(diary["items"]) == 2
    assert diary["totals"] == {"kcal": 660.0, "protein_g": 57.0, "carbs_g": 75.0, "fat_g": 14.0}
    assert diary["remaining"]["kcal"] == 1340.0
    assert diary["remaining"]["protein_g"] == 93.0

    # editar macro sem kcal recalcula as calorias
    meal_id = first.json()["id"]
    edited = client.patch(f"/api/v1/nutrition/meals/{meal_id}", json={"carbs_g": 80}, headers=auth_headers)
    assert edited.status_code == 200
    assert edited.json()["kcal"] == 590

    assert client.delete(f"/api/v1/nutrition/meals/{meal_id}", headers=auth_headers).status_code == 204
    diary = client.get(f"/api/v1/nutrition/meals?date={day}", headers=auth_headers).json()
    assert [m["description"] for m in diary["items"]] == ["Iogurte"]


def test_meal_validation_rejects_bad_input(client, auth_headers):
    assert client.post("/api/v1/nutrition/meals", json={"description": ""}, headers=auth_headers).status_code == 422
    negative = client.post(
        "/api/v1/nutrition/meals", json={"description": "x", "protein_g": -5}, headers=auth_headers
    )
    assert negative.status_code == 422
    bad_type = client.post(
        "/api/v1/nutrition/meals", json={"description": "x", "meal_type": "ceia"}, headers=auth_headers
    )
    assert bad_type.status_code == 422


def test_favorites_log_in_one_call_and_survive_deletion(client, auth_headers, db_session):
    created = client.post(
        "/api/v1/nutrition/favorites",
        json={"name": "Whey com banana", "meal_type": "lanche", "protein_g": 25, "carbs_g": 30, "fat_g": 2},
        headers=auth_headers,
    )
    assert created.status_code == 201
    favorite = created.json()
    assert favorite["kcal"] == 238

    logged = client.post(
        f"/api/v1/nutrition/favorites/{favorite['id']}/log",
        json={"local_date": "2026-05-10"},
        headers=auth_headers,
    )
    assert logged.status_code == 201
    assert logged.json()["description"] == "Whey com banana"
    assert logged.json()["favorite_id"] == favorite["id"]

    # corpo é opcional: registra hoje com o tipo do favorito
    assert client.post(f"/api/v1/nutrition/favorites/{favorite['id']}/log", headers=auth_headers).status_code == 201

    listed = client.get("/api/v1/nutrition/favorites", headers=auth_headers).json()
    assert listed[0]["use_count"] == 2

    # remover o favorito preserva o histórico do diário
    assert client.delete(f"/api/v1/nutrition/favorites/{favorite['id']}", headers=auth_headers).status_code == 204
    remaining = db_session.query(MealEntry).all()
    assert len(remaining) == 2
    assert all(m.favorite_id is None for m in remaining)


def test_summary_reports_adherence_per_day(client, auth_headers):
    client.put(
        "/api/v1/nutrition/goals",
        json={"kcal_target": 2000, "protein_g": 150, "carbs_g": 200, "fat_g": 60},
        headers=auth_headers,
    )
    end = date(2026, 5, 10)

    # dia aderente: kcal dentro de 10% e proteína acima de 90%
    client.post("/api/v1/nutrition/meals", json={"description": "dia bom", "kcal": 1950, "protein_g": 140, "local_date": str(end)}, headers=auth_headers)
    # kcal na faixa, proteína baixa
    client.post("/api/v1/nutrition/meals", json={"description": "pouca proteína", "kcal": 2050, "protein_g": 80, "local_date": str(end - timedelta(days=1))}, headers=auth_headers)
    # muito acima da meta
    client.post("/api/v1/nutrition/meals", json={"description": "exagero", "kcal": 3200, "protein_g": 160, "local_date": str(end - timedelta(days=2))}, headers=auth_headers)

    res = client.get(f"/api/v1/nutrition/summary?days=7&end_date={end}", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert len(data["days"]) == 7
    assert data["days_logged"] == 3
    assert data["adherent_days"] == 1
    assert data["average_kcal"] == 2400.0

    last = data["days"][-1]
    assert last["date"] == str(end)
    assert last["kcal_on_target"] is True and last["protein_on_target"] is True
    # dia sem registro não é julgado
    assert data["days"][0]["meals"] == 0
    assert data["days"][0]["kcal_on_target"] is None


def test_nutrition_is_isolated_between_users(client, auth_headers, db_session):
    meal = client.post(
        "/api/v1/nutrition/meals", json={"description": "Almoço", "kcal": 600, "local_date": "2026-05-10"}, headers=auth_headers
    ).json()
    favorite = client.post(
        "/api/v1/nutrition/favorites", json={"name": "Meu favorito", "kcal": 300}, headers=auth_headers
    ).json()
    client.put(
        "/api/v1/nutrition/goals",
        json={"kcal_target": 2000, "protein_g": 150, "carbs_g": 200, "fat_g": 60},
        headers=auth_headers,
    )

    other = _other_user_headers(db_session)
    assert client.patch(f"/api/v1/nutrition/meals/{meal['id']}", json={"kcal": 1}, headers=other).status_code == 404
    assert client.delete(f"/api/v1/nutrition/meals/{meal['id']}", headers=other).status_code == 404
    assert client.post(f"/api/v1/nutrition/favorites/{favorite['id']}/log", headers=other).status_code == 404
    assert client.delete(f"/api/v1/nutrition/favorites/{favorite['id']}", headers=other).status_code == 404
    assert client.get("/api/v1/nutrition/meals?date=2026-05-10", headers=other).json()["items"] == []
    assert client.get("/api/v1/nutrition/favorites", headers=other).json() == []
    assert client.get("/api/v1/nutrition/goals", headers=other).json() is None


def test_nutrition_requires_authentication(client):
    assert client.get("/api/v1/nutrition/goals").status_code == 401
    assert client.get("/api/v1/nutrition/meals").status_code == 401
    assert client.post("/api/v1/nutrition/meals", json={"description": "x"}).status_code == 401
    assert client.get("/api/v1/nutrition/favorites").status_code == 401
    assert client.get("/api/v1/nutrition/summary").status_code == 401
