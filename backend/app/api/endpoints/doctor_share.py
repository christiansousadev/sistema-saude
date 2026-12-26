import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, DBSession
from app.core.limiter import limiter
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.db.models import DoctorShareToken, User
from app.schemas.doctor_share import (
    DoctorShareCheck,
    DoctorShareCheckResponse,
    DoctorShareCreate,
    DoctorShareCreated,
    DoctorShareGrant,
    DoctorShareListResponse,
    DoctorShareResponse,
    DoctorShareSession,
    DoctorShareUnlock,
)
from app.schemas.reports import MedicalSummaryResponse
from app.services.medical_summary import build_medical_summary

logger = logging.getLogger("audit.doctor_share")
router = APIRouter(tags=["doctor_share"])
_REPORT_SCOPE = "doctor_report"


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _to_share_response(share: DoctorShareToken) -> DoctorShareResponse:
    return DoctorShareResponse(
        id=share.id,
        recipient_name=share.recipient_name,
        expires_at=_utc(share.expires_at),
        created_at=_utc(share.created_at),
        access_count=share.access_count,
        is_active=share.is_active and _utc(share.expires_at) > datetime.now(timezone.utc),
        has_pin=bool(share.pin_hash),
    )


def _active_share(db: Session, digest: str, *, lock: bool = False) -> DoctorShareToken:
    query = db.query(DoctorShareToken).join(User).filter(
        DoctorShareToken.token == digest,
        DoctorShareToken.is_active.is_(True),
        User.is_active.is_(True),
    )
    if lock:
        query = query.with_for_update(of=DoctorShareToken)
    share = query.one_or_none()
    if not share:
        raise HTTPException(404, "link indisponível ou revogado")
    if _utc(share.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(410, "link expirado")
    return share


@router.post("/doctor-share/generate", response_model=DoctorShareCreated, status_code=201)
@limiter.limit("10/minute")
def generate_doctor_share_token(request: Request, payload: DoctorShareCreate, current_user: CurrentUser, db: DBSession):
    token = secrets.token_urlsafe(32)
    share = DoctorShareToken(
        user_id=current_user.id,
        token=_digest(token),
        recipient_name=payload.recipient_name,
        pin_hash=hash_password(payload.pin) if payload.pin else None,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours),
    )
    db.add(share)
    db.commit()
    logger.info({"event": "doctor_share_created", "user_id": current_user.id, "token_id": share.id})
    return DoctorShareCreated(
        **_to_share_response(share).model_dump(),
        token=token,
        share_url=f"/share/r#{token}",
    )


@router.get("/doctor-share/tokens", response_model=DoctorShareListResponse)
def list_doctor_share_tokens(current_user: CurrentUser, db: DBSession):
    tokens = db.query(DoctorShareToken).filter_by(user_id=current_user.id).order_by(
        DoctorShareToken.created_at.desc(), DoctorShareToken.id.desc()
    ).all()
    return DoctorShareListResponse(items=[_to_share_response(t) for t in tokens], total=len(tokens))


@router.post("/doctor-share/tokens/{token_id}/revoke", response_model=DoctorShareResponse)
def revoke_doctor_share_token(token_id: int, current_user: CurrentUser, db: DBSession):
    share = db.query(DoctorShareToken).filter_by(id=token_id, user_id=current_user.id).with_for_update().one_or_none()
    if not share:
        raise HTTPException(404, "link de compartilhamento não encontrado")
    share.is_active = False
    db.commit()
    logger.info({"event": "doctor_share_revoked", "user_id": current_user.id, "token_id": token_id})
    return _to_share_response(share)


@router.post("/public/reports/share/check", response_model=DoctorShareCheckResponse)
@limiter.limit("60/minute")
def check_shared_token_status(request: Request, payload: DoctorShareCheck, db: DBSession):
    share = _active_share(db, _digest(payload.token))
    return DoctorShareCheckResponse(requires_pin=bool(share.pin_hash))


@router.post("/public/reports/share/unlock", response_model=DoctorShareSession)
@limiter.limit("15/minute")
def unlock_shared_report(request: Request, payload: DoctorShareUnlock, db: DBSession):
    share = _active_share(db, _digest(payload.token), lock=True)
    now = datetime.now(timezone.utc)
    if share.pin_hash:
        if share.blocked_until and _utc(share.blocked_until) > now:
            raise HTTPException(429, "aguarde para tentar novamente")
        if not payload.pin:
            raise HTTPException(401, "pin_required")
        if not verify_password(payload.pin, share.pin_hash):
            share.pin_failures += 1
            blocked = share.pin_failures >= 5
            if blocked:
                share.pin_failures = 0
                share.blocked_until = now + timedelta(minutes=15)
            db.commit()
            logger.warning({"event": "doctor_share_invalid_pin", "token_id": share.id, "blocked": blocked})
            if blocked:
                raise HTTPException(429, "aguarde para tentar novamente")
            raise HTTPException(401, "pin_invalid")
        share.pin_failures = 0
        share.blocked_until = None

    expires = min(_utc(share.expires_at), now + timedelta(minutes=5))
    session = create_access_token({"scope": _REPORT_SCOPE, "link": share.token}, expires_delta=expires - now)
    db.commit()
    return DoctorShareSession(session=session, expires_at=expires)


@router.post("/public/reports/share/view", response_model=MedicalSummaryResponse)
@limiter.limit("30/minute")
def get_shared_medical_report(request: Request, payload: DoctorShareGrant, db: DBSession):
    grant = decode_access_token(payload.session)
    if not grant or grant.get("scope") != _REPORT_SCOPE or not isinstance(grant.get("link"), str):
        raise HTTPException(401, "sessão de leitura inválida ou expirada")

    share = _active_share(db, grant["link"], lock=True)
    patient = db.query(User).filter_by(id=share.user_id, is_active=True).one_or_none()
    if not patient:
        raise HTTPException(404, "link indisponível ou revogado")
    report = MedicalSummaryResponse.model_validate(build_medical_summary(patient, db))
    share.access_count = DoctorShareToken.access_count + 1
    db.commit()
    logger.info({"event": "doctor_share_accessed", "token_id": share.id, "patient_user_id": patient.id})
    return report
