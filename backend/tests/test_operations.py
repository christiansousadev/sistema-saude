"""Operações com banco em memória, anexos temporários e falhas simuladas."""

import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4
from zipfile import ZipFile

from PIL import Image

from app.db.models import (
    ApiConfiguration, ClinicalTest, DailyHabit, MealEntry, MealFavorite,
    PendingJob, PhysicalEvolution, User, WaterEvent,
)
from app.services import jobs, storage

HABITS = "/api/v1/habits"
PHYSICAL = "/api/v1/physical/"
MEALS = "/api/v1/nutrition/meals"
EXPORT = "/api/v1/export/patient-data"


def _png():
    buffer = BytesIO()
    Image.new("RGB", (80, 60), "white").save(buffer, "PNG")
    return buffer.getvalue()


def test_reading_day_and_history_does_not_create_habits(client, auth_headers, db_session):
    day = datetime.now(timezone.utc).date().isoformat()
    for _ in range(2):
        result = client.get(f"{HABITS}/daily/today", params={"target_date": day}, headers=auth_headers)
        assert result.status_code == 200
        data = result.json()
        assert data["date"] == day and data["water_ml"] == data["id"] == 0
        assert data["water_goal_ml"] > 0
    history = client.get(f"{HABITS}/water/history", params={"end_date": day}, headers=auth_headers)
    assert history.status_code == 200 and history.json()["days_logged"] == 0
    assert db_session.query(DailyHabit).count() == db_session.query(WaterEvent).count() == 0


def test_retry_water_increment_and_conflicting_key(client, auth_headers, db_session):
    url = f"{HABITS}/water/increment"
    day = datetime.now(timezone.utc).date()
    data = {"increment_ml": 250, "date": day.isoformat(), "request_id": str(uuid4())}
    for _ in range(2):
        result = client.post(url, json=data, headers=auth_headers)
        assert result.status_code == 200 and result.json()["water_ml"] == 250
    for patch in ({"increment_ml": 500}, {"date": (day - timedelta(days=1)).isoformat()}):
        assert client.post(url, json={**data, **patch}, headers=auth_headers).status_code == 409
    assert db_session.query(DailyHabit).one().water_ml == 250
    assert db_session.query(WaterEvent).count() == 1
    next_event = client.post(url, json={**data, "request_id": str(uuid4())}, headers=auth_headers)
    assert next_event.json()["water_ml"] == 500
    assert db_session.query(WaterEvent).count() == 2


def test_invalid_measurement_before_upload_or_writes(client, auth_headers, db_session, monkeypatch):
    save = Mock(side_effect=AssertionError("não deve salvar arquivo"))
    monkeypatch.setattr(storage, "save_upload", save)
    now = datetime.now(timezone.utc).isoformat()
    for invalid in ({"weight_kg": "19"}, {"waist_cm": "-5"}, {"body_fat_pct": "NaN"}, {"local_date": "2000-01-02"}):
        response = client.post(
            PHYSICAL, data={"recorded_at": now, **invalid},
            files={"photo": ("test.png", _png(), "image/png")}, headers=auth_headers,
        )
        assert response.status_code == 422
    save.assert_not_called()
    assert db_session.query(PhysicalEvolution).count() == db_session.query(PendingJob).count() == 0


def test_measurement_retry_is_idempotent(client, auth_headers, db_session):
    data = {"recorded_at": "2025-04-02T01:00:00Z", "local_date": "2025-04-01",
            "waist_cm": "85", "weight_kg": "80", "request_id": str(uuid4())}
    first = client.post(PHYSICAL, data=data, headers=auth_headers)
    retry = client.post(PHYSICAL, data=data, headers=auth_headers)
    assert first.status_code == retry.status_code == 201
    assert first.json()["id"] == retry.json()["id"]
    record = db_session.query(PhysicalEvolution).one()
    assert record.weight_kg == 80 and record.local_date.isoformat() == data["local_date"]


def test_atomic_meal_favorite_failure_retry_and_replay(client, auth_headers, db_session, monkeypatch):
    payload = {"request_id": str(uuid4()), "description": "Lanche", "favorite_name": "Lanche rápido",
               "carbs_g": 25, "protein_g": 10, "fat_g": 4}
    with monkeypatch.context() as patch:
        patch.setattr(db_session, "commit", Mock(side_effect=RuntimeError("falha simulada")))
        assert client.post(MEALS, headers=auth_headers, json=payload).status_code == 500
    assert db_session.query(MealEntry).count() == db_session.query(MealFavorite).count() == 0
    first = client.post(MEALS, headers=auth_headers, json=payload)
    retry = client.post(MEALS, headers=auth_headers, json=payload)
    assert first.status_code == retry.status_code == 201
    assert first.json()["id"] == retry.json()["id"]
    meal = db_session.query(MealEntry).one()
    favorite = db_session.query(MealFavorite).one()
    assert meal.favorite_id == favorite.id == retry.json()["favorite_id"]
    assert favorite.kcal == meal.kcal == 176


def test_failed_second_photo_removes_the_first(client, auth_headers, db_session, monkeypatch):
    backend = storage.get_storage()
    save = Mock(wraps=backend.save)
    monkeypatch.setattr(backend, "save", save)
    monkeypatch.setattr(storage, "_validate_mime", lambda content, suffix: None)
    response = client.post(
        PHYSICAL, data={"recorded_at": datetime.now(timezone.utc).isoformat()}, headers=auth_headers,
        files={"photo": ("front.png", _png(), "image/png"), "photo_back": ("back.txt", b"x", "text/plain")},
    )
    assert response.status_code == 415
    save.assert_called_once()
    assert not backend.exists(save.call_args.args[0])
    assert db_session.query(PhysicalEvolution).count() == db_session.query(PendingJob).count() == 0


def test_queue_post_commit_delete_and_retry(client, auth_headers, db_session, test_user, monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(jobs, "_now", lambda: now)
    backend = storage.get_storage()
    path = f"physical/{test_user.id}/photo.png"
    backend.save(path, _png(), "image/png")
    item = PhysicalEvolution(user_id=test_user.id, recorded_at=now, photo_path=path)
    db_session.add(item)
    db_session.commit()
    url = PHYSICAL + str(item.id)
    with monkeypatch.context() as patch:
        failed = Mock(side_effect=OSError("armazenamento indisponível"))
        patch.setattr(backend, "delete", failed)
        assert client.delete(url, headers=auth_headers).status_code == 204
        failed.assert_called_once_with(path)
        assert db_session.query(PhysicalEvolution).count() == 0 and backend.exists(path)
        queued = db_session.query(PendingJob).one()
        assert queued.kind == "delete" and queued.target == path and queued.attempts == 1
        assert not jobs._run_next()
        # exclusões continuam pendentes mesmo após três tentativas sem sucesso
        for attempt in range(2, 4):
            now += timedelta(hours=2)
            assert jobs._run_next()
            db_session.refresh(queued)
            assert queued.attempts == attempt and queued.available_at is not None
    now += timedelta(hours=2)
    assert jobs._run_next()
    assert not backend.exists(path)
    assert db_session.query(PendingJob).count() == 0


def test_archive_scope_and_opt_in_attachments(client, auth_headers, db_session, test_user):
    now = datetime.now(timezone.utc)
    other = User(name="Exemplo", email="other@example.org", hashed_password="different")
    db_session.add(other)
    db_session.flush()
    doc, photo = f"clinical/{test_user.id}/a.pdf", f"physical/{test_user.id}/b.png"
    missing = f"physical/{test_user.id}/missing.png"
    separate = f"physical/{other.id}/private.png"
    contents = {doc: b"synthetic report", photo: _png()}
    backend = storage.get_storage()
    for name, content in contents.items():
        backend.save(name, content, "image/png" if name == photo else "application/pdf")
    backend.save(separate, b"other-private-content", "image/png")
    db_session.add_all([
        ApiConfiguration(user_id=test_user.id, api_key="private-key-test", clinical_system_prompt="private-prompt"),
        ClinicalTest(user_id=test_user.id, recorded_at=now, file_path=doc, notes="documento de teste"),
        PhysicalEvolution(user_id=test_user.id, recorded_at=now, notes="=1+2",
                          photo_path=photo, photo_side_path=missing, ai_analysis={"summary": "teste"}),
        PhysicalEvolution(user_id=other.id, recorded_at=now, notes="other-private-note", photo_path=separate),
    ])
    db_session.commit()
    for include in (False, True):
        response = client.get(EXPORT, params={"include_files": True} if include else {}, headers=auth_headers)
        assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
        with ZipFile(BytesIO(response.content)) as archive:
            inventory = json.loads(archive.read("inventario.json"))
            assert inventory["originais_solicitados"] is include
            assert {o["caminho"] for o in inventory["anexos"]} == {doc, photo, missing}
            assert inventory["ausentes"] == int(include)
            assert all(entry in archive.namelist() for entry in inventory["arquivos"])
            originals = {entry for entry in archive.namelist() if entry.startswith("anexos/")}
            assert originals == ({"anexos/" + name for name in contents} if include else set())
            if include:
                for name, data in contents.items():
                    assert archive.read("anexos/" + name) == data
            details = [json.loads(line) for line in archive.read("detalhes.jsonl").splitlines()]
            assert {item["notas"] for item in details} == {"documento de teste", "=1+2"}
            assert b"'=1+2" in archive.read("historico_fisico.csv")
            all_content = b"\n".join(archive.read(entry) for entry in archive.namelist())
            for private in (test_user.hashed_password, "other-private", "private-key-test", "private-prompt", separate):
                assert private.encode() not in all_content


def test_large_csv_is_written_in_chunks_without_corruption():
    import csv
    import io
    from app.api.endpoints.export import _csv

    blocks = list(_csv(["n", "label"], ([i, "Avaliação, água e sono"] for i in range(6000))))
    assert len(blocks) > 1
    data = list(csv.reader(io.StringIO(b"".join(blocks).decode())))
    assert len(data) == 6001 and data[0] == ["n", "label"]
    assert data[-1] == ["5999", "Avaliação, água e sono"]
