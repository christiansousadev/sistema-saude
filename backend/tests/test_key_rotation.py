import pytest
from sqlalchemy import select

from app.config import settings
from app.core.security import (
    decrypt_api_key,
    decrypt_totp_secret,
    encrypt_api_key,
    encrypt_totp_secret,
)
from app.db.models import ApiConfiguration, User
from scripts import rotate_keys as rotation


def _seed(db, monkeypatch):
    previous = settings.ENCRYPTION_KEY
    user = User(
        name="Teste sintético", email="rotacao@example.org", hashed_password="indisponivel",
        is_totp_enabled=True, totp_secret=encrypt_totp_secret("autenticador-ativo"),
        pending_totp_secret=encrypt_totp_secret("autenticador-pendente"),
    )
    db.add(user)
    db.flush()
    db.add(ApiConfiguration(user_id=user.id, api_key=encrypt_api_key("credencial-sintetica")))
    db.commit()
    monkeypatch.setattr(settings, "PREVIOUS_ENCRYPTION_KEYS", [previous])
    monkeypatch.setattr(settings, "ENCRYPTION_KEY", "chave-exclusiva-para-este-teste-de-rotacao")


def _read(db):
    return (
        *db.execute(select(User.totp_secret, User.pending_totp_secret)).one(),
        db.scalar(select(ApiConfiguration.api_key)),
    )


def test_rotation_simulates_applies_and_can_be_repeated(db_session, monkeypatch):
    _seed(db_session, monkeypatch)
    initial = _read(db_session)
    assert rotation.rotate_keys(db_session) == rotation.RotationStats(previous=3)
    assert _read(db_session) == initial
    assert rotation.rotate_keys(db_session, apply=True) == rotation.RotationStats(previous=3)
    monkeypatch.setattr(settings, "PREVIOUS_ENCRYPTION_KEYS", [])
    protected = _read(db_session)
    assert decrypt_totp_secret(protected[0]) == "autenticador-ativo"
    assert decrypt_totp_secret(protected[1]) == "autenticador-pendente"
    assert decrypt_api_key(protected[2], current_only=True) == "credencial-sintetica"
    assert rotation.rotate_keys(db_session, apply=True) == rotation.RotationStats(current=3)
    assert _read(db_session) == protected


def test_invalid_key_rolls_back_other_fields_without_printing_secrets(db_session, monkeypatch, capsys, caplog):
    _seed(db_session, monkeypatch)
    db_session.scalar(select(ApiConfiguration)).api_key = "campo-indecifravel"
    db_session.commit()
    initial = _read(db_session)
    monkeypatch.setattr(rotation, "SessionLocal", lambda: db_session)
    assert rotation.main(["--apply"]) == 1
    assert _read(db_session) == initial
    output = capsys.readouterr().out + caplog.text
    assert "Inválidos: 1" in output
    for secret in (*initial, "autenticador-ativo", "autenticador-pendente", settings.ENCRYPTION_KEY):
        assert secret not in output


def test_legacy_credentials_are_moved_off_the_signing_key(db_session, monkeypatch):
    monkeypatch.setattr(settings, "ENCRYPTION_KEY", settings.SECRET_KEY)
    _seed(db_session, monkeypatch)
    monkeypatch.setattr(settings, "PREVIOUS_ENCRYPTION_KEYS", [])
    assert rotation.rotate_keys(db_session, apply=True) == rotation.RotationStats(previous=1, invalid=2)
    monkeypatch.setattr(settings, "PREVIOUS_ENCRYPTION_KEYS", [settings.SECRET_KEY])
    assert rotation.rotate_keys(db_session, apply=True) == rotation.RotationStats(previous=3)
    assert decrypt_api_key(_read(db_session)[2], current_only=True) == "credencial-sintetica"


@pytest.mark.parametrize("key", [None, settings.SECRET_KEY])
def test_refuses_to_rotate_without_a_distinct_encryption_key(db_session, monkeypatch, key):
    monkeypatch.setattr(settings, "ENCRYPTION_KEY", key)
    with pytest.raises(ValueError):
        rotation.rotate_keys(db_session, apply=True)
