from datetime import datetime, timedelta, timezone

import pyotp
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import decrypt_totp_secret
from app.db.models import DoctorShareToken, RefreshToken

AUTH = "/api/v1/auth"
SHARE = "/api/v1/doctor-share"
PUBLIC = "/api/v1/public/reports/share"
PASSWORD = "SenhaForte123!"


def _login(client, user, password=PASSWORD, totp_code=None):
    result = client.post(f"{AUTH}/login", json={"email": user.email, "password": password, "totp_code": totp_code})
    assert result.status_code == 200
    return result.cookies


def _activate(client, user):
    _login(client, user)
    setup = client.post(f"{AUTH}/2fa/setup", json={"password": PASSWORD})
    assert setup.status_code == 200
    otp = pyotp.TOTP(setup.json()["secret"])
    enabled = client.post(f"{AUTH}/2fa/verify", json={"code": otp.now()})
    assert enabled.status_code == 200
    return otp, enabled.json()["recovery_code"]


def test_normal_logout_ends_session_and_other_family_survives(client, db_session, test_user):
    first = _login(client, test_user)
    second = _login(client, test_user)
    rows = db_session.query(RefreshToken).all()
    assert len(rows) == 2
    assert all(r.token not in (first["ss_refresh_token"], second["ss_refresh_token"]) for r in rows)
    assert client.post(f"{AUTH}/logout").status_code == 200
    assert not list(client.cookies.keys())
    assert db_session.query(RefreshToken).filter_by(revoked=False).count() == 1
    old = {"Cookie": f"ss_access_token={second['ss_access_token']}"}
    assert client.get(f"{AUTH}/me", headers=old).status_code == 401
    active = {"Cookie": f"ss_refresh_token={first['ss_refresh_token']}"}
    assert client.post(f"{AUTH}/refresh", headers=active).status_code == 200


def test_failed_logout_does_not_report_success(client, db_session, test_user, monkeypatch):
    _login(client, test_user)

    def fail():
        raise SQLAlchemyError("simulated")

    monkeypatch.setattr(db_session, "commit", fail)
    assert client.post(f"{AUTH}/logout").status_code == 503
    assert client.cookies.get("ss_refresh_token")


def test_rotated_family_is_isolated_and_access_is_revoked(client, db_session, test_user):
    first = _login(client, test_user)
    second = _login(client, test_user)
    assert client.post(f"{AUTH}/refresh").status_code == 200
    assert db_session.query(RefreshToken).filter_by(revoked=True).count() == 1
    used = {"Cookie": f"ss_refresh_token={second['ss_refresh_token']}"}
    assert client.post(f"{AUTH}/refresh", headers=used).status_code == 401
    assert db_session.query(RefreshToken).filter_by(revoked=False).count() == 1
    assert client.get(f"{AUTH}/me", headers={"Cookie": f"ss_access_token={first['ss_access_token']}"}).status_code == 200
    assert client.get(f"{AUTH}/me", headers={"Cookie": f"ss_access_token={second['ss_access_token']}"}).status_code == 401


def test_setup_expiration_and_cancel_preserve_active_factor(client, test_user, db_session):
    otp, _ = _activate(client, test_user)
    db_session.refresh(test_user)
    assert test_user.totp_secret != otp.secret
    assert decrypt_totp_secret(test_user.totp_secret) == otp.secret
    assert client.post(f"{AUTH}/2fa/setup", json={"password": PASSWORD}).status_code == 403
    proof = {"password": PASSWORD, "totp_code": otp.now()}
    pending = client.post(f"{AUTH}/2fa/setup", json=proof).json()
    assert test_user.pending_totp_secret != pending["secret"]
    assert client.post(f"{AUTH}/2fa/cancel").status_code == 204
    assert not test_user.pending_totp_secret
    pending = client.post(f"{AUTH}/2fa/setup", json=proof).json()
    test_user.pending_totp_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    verify = client.post(f"{AUTH}/2fa/verify", json={"code": pyotp.TOTP(pending["secret"]).now()})
    assert verify.status_code == 400
    assert decrypt_totp_secret(test_user.totp_secret) == otp.secret
    assert not test_user.pending_totp_secret
    _login(client, test_user, totp_code=otp.now())


def test_recovery_is_single_use_and_closes_old_sessions_and_invites(client, test_user, db_session):
    otp, original = _activate(client, test_user)
    previous = _login(client, test_user, totp_code=otp.now())
    share = client.post(f"{SHARE}/generate", json={"pin": "5234"})
    assert share.status_code == 201
    proof = {"password": PASSWORD, "totp_code": otp.now()}
    renewed = client.post(f"{AUTH}/recovery/code", json=proof).json()["recovery_code"]
    assert renewed != original
    assert test_user.recovery_code_hash != renewed
    data = {"email": test_user.email, "new_password": "SenhaNova2026!", "recovery_code": original}
    assert client.post(f"{AUTH}/recovery/reset", json=data).status_code == 400
    data["recovery_code"] = renewed
    assert client.post(f"{AUTH}/recovery/reset", json=data).status_code == 200
    assert client.post(f"{AUTH}/recovery/reset", json=data).status_code == 400
    assert db_session.query(RefreshToken).filter_by(revoked=False).count() == 0
    assert db_session.query(DoctorShareToken).filter_by(is_active=True).count() == 0
    assert client.get(f"{AUTH}/me", headers={"Cookie": f"ss_access_token={previous['ss_access_token']}"}).status_code == 401
    assert not test_user.is_totp_enabled
    assert test_user.recovery_code_hash is None
    _login(client, test_user, password=data["new_password"])


def test_share_metadata_session_and_disabled_patient(client, db_session, test_user):
    _login(client, test_user)
    assert client.post(f"{SHARE}/generate", json={}).status_code == 422
    invitation = client.post(f"{SHARE}/generate", json={"pin": "2345", "recipient_name": "Dra. Teste"}).json()
    token = invitation["token"]
    assert invitation["share_url"] == f"/share/r#{token}"
    assert db_session.query(DoctorShareToken).one().token != token
    metadata = client.get(f"{SHARE}/tokens").json()["items"][0]
    assert "token" not in metadata and "share_url" not in metadata
    assert client.post(f"{PUBLIC}/check", json={"token": token}).json() == {"requires_pin": True}
    access = client.post(f"{PUBLIC}/unlock", json={"token": token, "pin": "2345"}).json()
    assert "patient" not in access
    grant = {"session": access["session"]}
    assert client.get(f"{AUTH}/me", headers={"Cookie": f"ss_access_token={access['session']}"}).status_code == 401
    assert db_session.query(DoctorShareToken).one().access_count == 0
    assert client.post(f"{PUBLIC}/view", json=grant).status_code == 200
    assert db_session.query(DoctorShareToken).one().access_count == 1
    test_user.is_active = False
    db_session.commit()
    assert client.post(f"{PUBLIC}/view", json=grant).status_code == 404
    assert client.post(f"{PUBLIC}/check", json={"token": token}).status_code == 404


def test_share_lock_is_temporary_and_per_invitation(client, auth_headers, db_session):
    def create():
        return client.post(f"{SHARE}/generate", json={"pin": "2345"}, headers=auth_headers).json()["token"]

    one, another = create(), create()
    wrong = {"token": one, "pin": "1111"}
    for _ in range(4):
        assert client.post(f"{PUBLIC}/unlock", json=wrong).status_code == 401
    assert client.post(f"{PUBLIC}/unlock", json=wrong).status_code == 429
    assert client.post(f"{PUBLIC}/unlock", json={"token": one, "pin": "2345"}).status_code == 429
    assert client.post(f"{PUBLIC}/unlock", json={"token": another, "pin": "2345"}).status_code == 200
    locked = db_session.query(DoctorShareToken).filter(DoctorShareToken.blocked_until.is_not(None)).one()
    locked.blocked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    assert client.post(f"{PUBLIC}/unlock", json={"token": one, "pin": "2345"}).status_code == 200
    locked.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    assert client.post(f"{PUBLIC}/check", json={"token": one}).status_code == 410
