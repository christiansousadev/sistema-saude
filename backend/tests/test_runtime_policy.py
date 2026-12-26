import json
import logging

import pytest
from pydantic import ValidationError

from app.config import Settings, settings
from app.core.operations import AuditFormatter
from app.db import session


def test_production_configuration():
    valid = dict(APP_ENV="production", ENCRYPTION_KEY="x" * 48, SECRET_KEY="y" * 48,
                 RATE_LIMIT_STORAGE_URI="redis://redis:6379/0", ALLOWED_ORIGINS=["https://example.org"])
    assert Settings(**valid).APP_ENV == "production"
    for change in [
        {"SECRET_KEY": "x" * 48}, {"ENCRYPTION_KEY": ""}, {"RATE_LIMIT_STORAGE_URI": "memory://"},
        {"ALLOWED_ORIGINS": ["*"]}, {"ALLOWED_ORIGINS": ["https://example.org/path"]},
        {"DATABASE_URL": "postgresql://qa:troque_pela_senha_real@db/saude"},
        {"DB_POOL_SIZE": 0}, {"SECRET_KEY": "troque" * 7}, {"ALGORITHM": "none"},
    ]:
        with pytest.raises(ValidationError):
            Settings(**{**valid, **change})


def test_readiness_while_database_offline(client, monkeypatch):
    assert client.get("/ready").status_code == 200

    def unavailable():
        raise ConnectionError("indisponível")

    with monkeypatch.context() as scoped:
        scoped.setattr(session, "SessionLocal", unavailable)
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 503
    assert client.get("/ready").status_code == 200


def test_sensitive_request_and_limits(client, monkeypatch):
    url = "/api/v1/auth/register"
    bad_form = {"name": "abc", "password": "zzQ9", "email": "invalid"}
    failed = client.post(url, json=bad_form)
    assert failed.status_code == 422
    assert "zzQ9" not in failed.text and "input" not in failed.text
    assert failed.headers["cache-control"] == "no-store"
    assert len(failed.headers["x-request-id"]) == 32
    blocked = client.post(url, json=bad_form, headers={"Origin": "https://not-allowed.invalid"})
    assert blocked.status_code == 403
    monkeypatch.setattr(settings, "MAX_REQUEST_BYTES", 12)
    assert client.post(url, json=bad_form).status_code == 413


def test_formatter_drops_personal_values():
    msg = {"event": "test_event", "email": "private@example.org", "path": "private-file",
           "error": "private-exception", "pin": "private-pin", "token": "private-token"}
    for body in (msg, json.dumps(msg)):
        record = logging.LogRecord("audit.test", logging.ERROR, "", 1, body, (), None)
        out = AuditFormatter().format(record)
        assert "private" not in out
        assert json.loads(out)["event"] == "test_event"


def test_operator_can_recover_failed_job(client, db_session, test_user):
    from datetime import datetime, timezone
    from app.db.models import PendingJob, PhysicalEvolution
    from scripts.operations import inspect_queue, requeue

    photo = PhysicalEvolution(user_id=test_user.id, recorded_at=datetime.now(timezone.utc),
                              ai_analysis={"status": "failed"})
    db_session.add(photo)
    db_session.flush()
    job = PendingJob(kind="photo", target=str(photo.id), attempts=3, available_at=None)
    db_session.add(job)
    db_session.commit()
    assert inspect_queue(db_session)["failed_ids"] == [job.id]
    requeue(db_session, job.id)
    assert photo.ai_analysis["status"] == "pending" and job.attempts == 0
    assert inspect_queue(db_session)["waiting"] == 1
    with pytest.raises(ValueError):
        requeue(db_session, job.id)


def test_sunday_night_in_fortaleza_stays_in_week_of_training():
    from datetime import date, datetime, timezone
    from types import SimpleNamespace

    from app.services.training_analytics import build_weekly_series

    sunday = date(2026, 12, 20)
    workout = SimpleNamespace(local_date=sunday, duration_min=30, sets=[])
    measure = SimpleNamespace(local_date=sunday, weight_kg=75, muscle_mass_kg=None,
                              recorded_at=datetime(2026, 12, 21, 1, 15, tzinfo=timezone.utc))
    week, = build_weekly_series([workout], [measure], 1, today=sunday)
    assert week["week_start"] == date(2026, 12, 14)
    assert week["weight_kg"] == 75 and week["sessions"] == 1
