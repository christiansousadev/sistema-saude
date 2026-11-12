from datetime import date, datetime, timedelta, timezone

from app.db.models import DailyHabit


def test_today_habit_uses_client_local_date(client, auth_headers, test_user, db_session):
    # 22h em brasília já é o dia seguinte em utc: o cliente manda o dia dele
    local_day = datetime.now(timezone.utc).date() - timedelta(days=1)

    res = client.get(f"/api/v1/habits/daily/today?target_date={local_day}", headers=auth_headers)
    assert res.status_code == 200
    assert res.json()["date"] == str(local_day)

    # sem data, mantém o comportamento anterior
    assert client.get("/api/v1/habits/daily/today", headers=auth_headers).json()["date"] == str(date.today())


def test_water_increment_lands_on_the_local_day(client, auth_headers, test_user, db_session):
    local_day = datetime.now(timezone.utc).date() - timedelta(days=1)

    for _ in range(2):
        res = client.post(
            "/api/v1/habits/water/increment",
            json={"increment_ml": 250, "date": str(local_day)},
            headers=auth_headers,
        )
        assert res.status_code == 200

    rows = db_session.query(DailyHabit).filter(DailyHabit.user_id == test_user.id).all()
    # tudo no mesmo dia local, nada empurrado para o dia seguinte
    assert [(r.date, r.water_ml) for r in rows] == [(local_day, 500)]

    today = client.get(f"/api/v1/habits/daily/today?target_date={local_day}", headers=auth_headers).json()
    assert today["water_ml"] == 500


def test_set_reset_and_daily_update_respect_local_date(client, auth_headers):
    local_day = datetime.now(timezone.utc).date() - timedelta(days=1)

    set_res = client.post(
        "/api/v1/habits/water/set", json={"amount_ml": 1800, "date": str(local_day)}, headers=auth_headers
    )
    assert set_res.status_code == 200 and set_res.json()["date"] == str(local_day)

    put_res = client.put(
        "/api/v1/habits/daily", json={"date": str(local_day), "sleep_minutes": 420}, headers=auth_headers
    )
    assert put_res.json()["date"] == str(local_day)
    assert put_res.json()["water_ml"] == 1800

    reset_res = client.post(f"/api/v1/habits/water/reset?target_date={local_day}", headers=auth_headers)
    assert reset_res.json()["date"] == str(local_day)
    assert reset_res.json()["water_ml"] == 0


def test_far_future_dates_are_rejected(client, auth_headers, db_session):
    # nenhum fuso fica dois dias à frente de utc
    future = datetime.now(timezone.utc).date() + timedelta(days=2)
    tomorrow_utc = datetime.now(timezone.utc).date() + timedelta(days=1)

    assert client.get(f"/api/v1/habits/daily/today?target_date={future}", headers=auth_headers).status_code == 422
    assert client.post(
        "/api/v1/habits/water/increment", json={"increment_ml": 250, "date": str(future)}, headers=auth_headers
    ).status_code == 422
    assert client.post(
        "/api/v1/habits/water/set", json={"amount_ml": 500, "date": str(future)}, headers=auth_headers
    ).status_code == 422
    assert client.post(f"/api/v1/habits/water/reset?target_date={future}", headers=auth_headers).status_code == 422
    assert client.put("/api/v1/habits/daily", json={"date": str(future), "sleep_minutes": 400}, headers=auth_headers).status_code == 422
    assert client.get(f"/api/v1/habits/water/history?end_date={future}", headers=auth_headers).status_code == 422
    assert db_session.query(DailyHabit).count() == 0

    # um dia à frente de utc é legítimo para quem está em fusos como o do japão
    assert client.get(f"/api/v1/habits/daily/today?target_date={tomorrow_utc}", headers=auth_headers).status_code == 200


def test_water_history_window_ends_on_the_local_day(client, auth_headers, test_user, db_session):
    end = date(2026, 6, 15)
    db_session.add(DailyHabit(user_id=test_user.id, date=end, water_ml=2500, water_goal_ml=2500))
    db_session.add(DailyHabit(user_id=test_user.id, date=end - timedelta(days=6), water_ml=1000, water_goal_ml=2500))
    # fora da janela, um dia depois do fim
    db_session.add(DailyHabit(user_id=test_user.id, date=end + timedelta(days=1), water_ml=900, water_goal_ml=2500))
    db_session.commit()

    res = client.get(f"/api/v1/habits/water/history?days=7&end_date={end}", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()

    assert [item["date"] for item in data["items"]] == [str(end - timedelta(days=6 - i)) for i in range(7)]
    assert data["days_logged"] == 2
    assert data["goal_reached_days"] == 1
    assert data["average_ml"] == 1750.0
