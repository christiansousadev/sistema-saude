"""Fila transacional. O banco registra o trabalho no mesmo commit do recurso."""
import logging
import threading
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import session
from app.db.models import ClinicalTest, PendingJob, PhysicalEvolution, RefreshToken, User, WaterEvent
from app.schemas.physical import PhysicalAiAnalysis
from app.services import ai_factory, storage
from app.services.ai_configuration import active_config

logger = logging.getLogger("audit.jobs")
_slot = threading.Lock()


def _now():
    return datetime.now(timezone.utc)


def _enqueue(db: Session, kind: str, target: str):
    db.add(PendingJob(kind=kind, target=target, available_at=_now()))


def enqueue_delete(db: Session, relative: str | None):
    if relative:
        _enqueue(db, "delete", relative)


def _enqueue_analysis(db: Session, model, kind: str, record_id: int):
    record = db.get(model, record_id)
    db.execute(select(User.id).where(User.id == record.user_id).with_for_update())
    pending = db.query(PendingJob).filter(
        PendingJob.kind == kind, PendingJob.available_at.is_not(None),
        PendingJob.target.in_(select(model.id.cast(PendingJob.target.type)).where(model.user_id == record.user_id)),
    ).count()
    if pending >= settings.MAX_PENDING_JOBS:
        raise HTTPException(429, "Aguarde a conclusão das análises pendentes.")
    scope = ai_factory.provider_scope(active_config(db, record.user_id))
    db.add(PendingJob(kind=kind, target=str(record_id), provider_scope=scope, available_at=_now()))


def enqueue_clinical(db: Session, record_id: int):
    _enqueue_analysis(db, ClinicalTest, "clinical", record_id)


def enqueue_photo(db: Session, record_id: int):
    _enqueue_analysis(db, PhysicalEvolution, "photo", record_id)


def _perform(db: Session, kind: str, target: str):
    if kind == "delete":
        storage.get_storage().delete(target)
    elif kind == "clinical":
        from app.services.clinical_review import process_extraction
        process_extraction(db, int(target))
    elif kind == "photo":
        photo = db.get(PhysicalEvolution, int(target))
        if not photo or not photo.photo_path or (photo.ai_analysis or {}).get("status") != "pending":
            return
        with storage.local_copy(photo.photo_path) as path:
            result = ai_factory.analyze_physical_photo(photo.user_id, str(path), db)
        if not result or result.get("status") in {"parse_error", "file_not_found"}:
            raise ValueError("análise indisponível")
        result.setdefault("status", "completed")
        PhysicalAiAnalysis.model_validate(result)
        photo.ai_analysis = result
        db.commit()
    else:
        raise ValueError("tarefa desconhecida")


def _mark_failed(db: Session, kind: str, target: str):
    if kind == "photo":
        photo = db.get(PhysicalEvolution, int(target), with_for_update=True)
        if photo and (photo.ai_analysis or {}).get("status") == "pending":
            photo.ai_analysis = {"status": "failed"}
    if kind == "clinical":
        exam = db.get(ClinicalTest, int(target), with_for_update=True)
        if exam and not exam.is_validated and (exam.extracted_data or {}).get("status") in {"pending", "processing"}:
            exam.extracted_data = {"engine": "local_cv", **(exam.extracted_data or {}), "status": "failed"}


def _run_next() -> bool:
    # uma concessão expirada volta à fila depois de uma interrupção do processo
    with session.SessionLocal() as db:
        item = db.scalar(select(PendingJob).where(PendingJob.available_at <= _now())
                         .order_by(PendingJob.available_at, PendingJob.id).limit(1).with_for_update(skip_locked=True))
        if not item:
            return False
        item.attempts += 1
        item.available_at = _now() + timedelta(minutes=10)
        scope = item.provider_scope
        job_id, attempt, kind, target = item.id, item.attempts, item.kind, item.target
        db.commit()

    failed = False
    try:
        with session.SessionLocal() as db:
            db.info["provider_scope"] = scope
            _perform(db, kind, target)
    except Exception:
        failed = True
        logger.exception({"event": "job_failed", "job_id": job_id, "attempt": attempt, "kind": kind})

    with session.SessionLocal() as db:
        item = db.get(PendingJob, job_id, with_for_update=True)
        if item and item.attempts == attempt:
            if not failed:
                db.delete(item)
            elif attempt >= 3 and kind != "delete":
                item.available_at = None
                _mark_failed(db, kind, target)
            else:
                item.available_at = _now() + timedelta(seconds=min(3600, 5 * 2 ** min(attempt, 10)))
            db.commit()
    return True


def dispatch_pending():
    if not _slot.acquire(blocking=False):
        return
    try:
        for _ in range(5):
            if not _run_next():
                break
    except Exception:
        logger.exception({"event": "dispatch_unavailable"})
    finally:
        _slot.release()


def cleanup():
    with session.SessionLocal() as db:
        db.query(RefreshToken).filter(RefreshToken.expires_at < _now()).delete()
        db.query(WaterEvent).filter(WaterEvent.day < _now().date() - timedelta(days=90)).delete()
        db.commit()
