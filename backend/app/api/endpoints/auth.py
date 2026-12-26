import hashlib
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone

import pyotp
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.deps import CurrentUser, DBSession, _extract_token
from app.core.limiter import limiter
from app.core.security import (
    ACCESS_TOKEN_SHORT_MINUTES,
    REFRESH_TOKEN_EXPIRE_DAYS,
    create_access_token,
    decode_access_token,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_family_id,
    generate_refresh_token,
    hash_password,
    verify_password,
)
from app.db.models import DoctorShareToken, RefreshToken, User
from app.schemas.auth import (
    Reauthentication,
    RecoveryRequest,
    RecoveryResponse,
    User2FASetupResponse,
    User2FAStatusResponse,
    User2FAVerifyRequest,
    UserLogin,
    UserProfileUpdate,
    UserRegister,
    UserResponse,
)

logger = logging.getLogger("audit.auth")
router = APIRouter(prefix="/auth", tags=["auth"])
_AUTH_PATH = "/api/v1/auth"
_LEGACY_PATH = f"{_AUTH_PATH}/refresh"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("ss_access_token", path="/")
    response.delete_cookie("ss_session_exp", path="/")
    response.delete_cookie("ss_refresh_token", path=_LEGACY_PATH)
    response.delete_cookie("ss_refresh_token", path=_AUTH_PATH)


def _invalid_session() -> JSONResponse:
    # httpexception descartaria os cabeçalhos da resposta injetada
    response = JSONResponse({"detail": "sessão inválida ou expirada"}, status_code=401)
    _clear_auth_cookies(response)
    return response


def _issue_session(
    db: Session, user: User, response: Response, family: str | None = None
) -> None:
    family = family or generate_family_id()
    raw = generate_refresh_token()
    refresh_ttl = timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    access_ttl = timedelta(minutes=ACCESS_TOKEN_SHORT_MINUTES)
    access = create_access_token(
        {"sub": user.email, "sid": family, "sv": user.session_version},
        expires_delta=access_ttl,
    )
    db.add(RefreshToken(
        user_id=user.id,
        token=_digest(raw),
        family_id=family,
        expires_at=datetime.now(timezone.utc) + refresh_ttl,
    ))
    db.commit()

    secure = settings.APP_ENV == "production"
    seconds = int(access_ttl.total_seconds())
    response.set_cookie("ss_access_token", access, max_age=seconds, httponly=True, secure=secure, samesite="lax")
    response.set_cookie("ss_session_exp", str(int(time.time()) + seconds), max_age=seconds,
                        secure=secure, samesite="lax")
    response.delete_cookie("ss_refresh_token", path=_LEGACY_PATH)
    response.set_cookie("ss_refresh_token", raw, max_age=int(refresh_ttl.total_seconds()),
                        path=_AUTH_PATH, httponly=True, secure=secure, samesite="lax")


def _locked_user_for_refresh(db: Session, digest: str) -> User | None:
    # serializa rotação, saída e recuperação por conta antes de reler o token
    owner = select(RefreshToken.user_id).where(RefreshToken.token == digest).scalar_subquery()
    return db.query(User).filter(User.id == owner).with_for_update().populate_existing().one_or_none()


def _locked_current(db: Session, current: User) -> User:
    version = current.session_version
    user = db.query(User).filter_by(id=current.id).with_for_update().populate_existing().one_or_none()
    if not user or not user.is_active or user.session_version != version:
        raise HTTPException(401, "sessão expirada")
    return user


def _revoke_family(db: Session, family_id: str) -> None:
    db.query(RefreshToken).filter_by(family_id=family_id, revoked=False).update({"revoked": True})


def _revoke_everywhere(db: Session, user: User) -> None:
    user.session_version += 1
    db.query(RefreshToken).filter_by(user_id=user.id, revoked=False).update({"revoked": True})


def _totp_valid(encrypted: str | None, code: str | None) -> bool:
    if not encrypted or not code:
        return False
    secret = decrypt_totp_secret(encrypted)
    return bool(secret and pyotp.TOTP(secret).verify(code, valid_window=1))


def _reauthenticate(user: User, payload: Reauthentication) -> None:
    if not verify_password(payload.password, user.hashed_password) or (
        user.is_totp_enabled and not _totp_valid(user.totp_secret, payload.totp_code)
    ):
        raise HTTPException(403, "confira a senha e o código do autenticador")


def _replace_recovery_code(user: User) -> str:
    code = secrets.token_urlsafe(32)
    user.recovery_code_hash = _digest(code)
    return code


def _clear_pending(user: User) -> None:
    user.pending_totp_secret = None
    user.pending_totp_expires_at = None


@router.post("/register", response_model=UserResponse, status_code=201)
@limiter.limit("10/minute")
def register(request: Request, payload: UserRegister, db: DBSession):
    user = User(
        name=payload.name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        height_cm=payload.height_cm,
        birth_date=payload.birth_date,
    )
    try:
        db.add(user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "email já cadastrado") from None
    logger.info({"event": "user_registered", "user_id": user.id})
    return user


@router.post("/login")
@limiter.limit("10/minute")
def login(request: Request, response: Response, payload: UserLogin, db: DBSession):
    user = db.query(User).filter_by(email=payload.email).with_for_update().one_or_none()
    if not user or not verify_password(payload.password, user.hashed_password):
        logger.warning({"event": "login_failed"})
        raise HTTPException(401, "email ou senha incorretos")
    if not user.is_active:
        raise HTTPException(403, "usuário inativo")
    if user.is_totp_enabled:
        if not payload.totp_code:
            raise HTTPException(403, "totp_required")
        if not _totp_valid(user.totp_secret, payload.totp_code):
            raise HTTPException(401, "código 2FA incorreto")
    _issue_session(db, user, response)
    logger.info({"event": "login_success", "user_id": user.id})
    return {"message": "autenticado"}


@router.post("/refresh")
@limiter.limit("60/minute")
def refresh_access_token(request: Request, response: Response, db: DBSession):
    raw = request.cookies.get("ss_refresh_token")
    if not raw:
        return _invalid_session()
    digest = _digest(raw)
    user = _locked_user_for_refresh(db, digest)
    if not user:
        return _invalid_session()
    token = db.query(RefreshToken).filter_by(token=digest).populate_existing().one_or_none()
    if not token or _utc(token.expires_at) <= datetime.now(timezone.utc):
        return _invalid_session()
    if token.revoked or not user.is_active:
        _revoke_family(db, token.family_id)
        db.commit()
        logger.warning({"event": "refresh_family_revoked", "user_id": user.id})
        return _invalid_session()

    token.revoked = True
    _issue_session(db, user, response, token.family_id)
    logger.info({"event": "token_refreshed", "user_id": user.id})
    return {"message": "token renovado"}


@router.post("/logout")
def logout(request: Request, response: Response, db: DBSession):
    raw = request.cookies.get("ss_refresh_token")
    access = _extract_token(request)
    payload = (decode_access_token(access) if access else None) or {}
    try:
        if raw:
            digest = _digest(raw)
            if _locked_user_for_refresh(db, digest):
                token = db.query(RefreshToken).filter_by(token=digest).one_or_none()
                if token:
                    _revoke_family(db, token.family_id)
        elif payload.get("sub"):
            user = db.query(User).filter_by(email=payload["sub"]).with_for_update().one_or_none()
            if user and payload.get("sid"):
                _revoke_family(db, payload["sid"])
            elif user and not user.session_version:
                # o cookie legado não chegava à saída e o jwt antigo não identifica a família
                _revoke_everywhere(db, user)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.error({"event": "logout_revocation_failed"})
        raise HTTPException(503, "não foi possível encerrar a sessão, tente novamente") from None

    _clear_auth_cookies(response)
    logger.info({"event": "logout"})
    return {"message": "sessão encerrada"}


@router.get("/me", response_model=UserResponse)
def me(current_user: CurrentUser):
    return current_user


@router.patch("/profile", response_model=UserResponse)
def update_profile(payload: UserProfileUpdate, current_user: CurrentUser, db: DBSession):
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is None:
        raise HTTPException(422, "nome não pode ser vazio")
    changed_fields = []
    for field, value in changes.items():
        if getattr(current_user, field) != value:
            setattr(current_user, field, value)
            changed_fields.append(field)
    if changed_fields:
        db.commit()
        logger.info({"event": "profile_updated", "user_id": current_user.id, "fields": changed_fields})
    return current_user


@router.post("/2fa/setup", response_model=User2FASetupResponse)
@limiter.limit("5/minute")
def setup_2fa(request: Request, payload: Reauthentication, current_user: CurrentUser, db: DBSession):
    user = _locked_current(db, current_user)
    _reauthenticate(user, payload)
    secret = pyotp.random_base32()
    user.pending_totp_secret = encrypt_totp_secret(secret)
    user.pending_totp_expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
    db.commit()
    logger.info({"event": "2fa_setup_initiated", "user_id": user.id})
    return User2FASetupResponse(
        secret=secret,
        otpauth_url=pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="SistemaSaude"),
    )


@router.post("/2fa/cancel", status_code=204)
def cancel_2fa_setup(current_user: CurrentUser, db: DBSession):
    _clear_pending(_locked_current(db, current_user))
    db.commit()


@router.post("/2fa/verify", response_model=User2FAStatusResponse)
@limiter.limit("10/minute")
def verify_and_enable_2fa(
    request: Request, response: Response, payload: User2FAVerifyRequest, current_user: CurrentUser, db: DBSession
):
    user = _locked_current(db, current_user)
    if not user.pending_totp_expires_at or _utc(user.pending_totp_expires_at) <= datetime.now(timezone.utc):
        _clear_pending(user)
        db.commit()
        raise HTTPException(400, "configuração ausente ou expirada, inicie novamente")
    if not _totp_valid(user.pending_totp_secret, payload.code):
        raise HTTPException(400, "código 2FA incorreto")
    user.totp_secret = user.pending_totp_secret
    user.is_totp_enabled = True
    _clear_pending(user)
    code = _replace_recovery_code(user)
    _revoke_everywhere(db, user)
    _issue_session(db, user, response)
    logger.info({"event": "2fa_enabled", "user_id": user.id})
    return User2FAStatusResponse(is_totp_enabled=True, recovery_code=code)


@router.post("/2fa/disable", response_model=User2FAStatusResponse)
@limiter.limit("5/minute")
def disable_2fa(
    request: Request, response: Response, payload: Reauthentication, current_user: CurrentUser, db: DBSession
):
    user = _locked_current(db, current_user)
    _reauthenticate(user, payload)
    _clear_pending(user)
    user.is_totp_enabled = False
    user.totp_secret = None
    user.recovery_code_hash = None
    _revoke_everywhere(db, user)
    _issue_session(db, user, response)
    logger.info({"event": "2fa_disabled", "user_id": user.id})
    return User2FAStatusResponse(is_totp_enabled=False)


@router.post("/recovery/code", response_model=RecoveryResponse)
@limiter.limit("5/minute")
def create_recovery_code(request: Request, payload: Reauthentication, current_user: CurrentUser, db: DBSession):
    user = _locked_current(db, current_user)
    _reauthenticate(user, payload)
    code = _replace_recovery_code(user)
    db.commit()
    logger.info({"event": "recovery_code_replaced", "user_id": user.id})
    return RecoveryResponse(recovery_code=code)


@router.post("/recovery/reset")
@limiter.limit("5/minute")
def reset_password(request: Request, response: Response, payload: RecoveryRequest, db: DBSession):
    user = db.query(User).filter_by(email=payload.email).with_for_update().one_or_none()
    if not user or not user.is_active or not user.recovery_code_hash or not secrets.compare_digest(
        user.recovery_code_hash, _digest(payload.recovery_code)
    ):
        raise HTTPException(400, "e-mail ou código de recuperação inválido")
    user.hashed_password = hash_password(payload.new_password)
    user.recovery_code_hash = None
    user.totp_secret = None
    user.is_totp_enabled = False
    _clear_pending(user)
    _revoke_everywhere(db, user)
    db.query(DoctorShareToken).filter_by(user_id=user.id, is_active=True).update({"is_active": False})
    db.commit()
    _clear_auth_cookies(response)
    logger.info({"event": "account_recovered", "user_id": user.id})
    return {"message": "senha atualizada e sessões encerradas"}
