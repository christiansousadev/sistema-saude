import logging
from datetime import date, datetime, timedelta
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.core.limiter import limiter
from app.db.models import PhysicalEvolution
from app.db.session import get_db
from app.schemas.physical import PhysicalCreate, PhysicalListResponse, PhysicalResponse
from app.services import jobs, storage

logger = logging.getLogger("audit.physical")

router = APIRouter(prefix="/physical", tags=["physical"])


def _build_physical_response(record: PhysicalEvolution, height_cm: float | None) -> PhysicalResponse:
    waist_to_hip: float | None = None
    waist_to_height: float | None = None
    risk: str | None = None

    if record.waist_cm and record.hip_cm and record.hip_cm > 0:
        waist_to_hip = round(record.waist_cm / record.hip_cm, 2)

    if record.waist_cm and height_cm and height_cm > 0:
        waist_to_height = round(record.waist_cm / height_cm, 2)
        if waist_to_height < 0.50:
            risk = "baixo"
        elif waist_to_height < 0.60:
            risk = "moderado"
        else:
            risk = "elevado"
    elif waist_to_hip is not None:
        if waist_to_hip <= 0.85:
            risk = "baixo"
        elif waist_to_hip <= 0.95:
            risk = "moderado"
        else:
            risk = "elevado"

    resp = PhysicalResponse.model_validate(record)
    resp.waist_to_hip_ratio = waist_to_hip
    resp.waist_to_height_ratio = waist_to_height
    resp.cardiovascular_risk = risk
    return resp


# CRIA REGISTRO DE EVOLUCAO FISICA COM FOTO — ANALISE IA EXECUTADA EM BACKGROUND (M-9)
@router.post("/", response_model=PhysicalResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("15/minute")
def create_physical(
    request: Request,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    background_tasks: BackgroundTasks,
    recorded_at: Annotated[datetime, Form()],
    request_id: Annotated[UUID | None, Form()] = None,
    local_date: Annotated[date | None, Form()] = None,
    weight_kg: Annotated[float | None, Form()] = None,
    body_fat_pct: Annotated[float | None, Form()] = None,
    muscle_mass_kg: Annotated[float | None, Form()] = None,
    waist_cm: Annotated[float | None, Form()] = None,
    hip_cm: Annotated[float | None, Form()] = None,
    chest_cm: Annotated[float | None, Form()] = None,
    arm_cm: Annotated[float | None, Form()] = None,
    thigh_cm: Annotated[float | None, Form()] = None,
    neck_cm: Annotated[float | None, Form()] = None,
    notes: Annotated[str | None, Form()] = None,
    photo: Annotated[UploadFile | None, File()] = None,
    photo_back: Annotated[UploadFile | None, File()] = None,
    photo_side: Annotated[UploadFile | None, File()] = None,
):
    user_id = current_user.id
    operation = str(request_id) if request_id else None
    if operation:
        previous = db.query(PhysicalEvolution).filter_by(user_id=user_id, request_id=operation).first()
        if previous:
            return _build_physical_response(previous, current_user.height_cm)
    if local_date and abs(local_date - recorded_at.date()) > timedelta(days=1):
        raise HTTPException(422, "dia local incompatível com a medição")
    values = locals()
    try:
        payload = PhysicalCreate.model_validate({k: values[k] for k in PhysicalCreate.model_fields})
    except ValidationError as exc:
        raise HTTPException(422, [{"loc": ["body", *e["loc"]], "msg": e["msg"]} for e in exc.errors()])
    paths = {}
    try:
        for field, upload in (("photo_path", photo), ("photo_back_path", photo_back), ("photo_side_path", photo_side)):
            if upload and upload.filename:
                paths[field] = storage.save_upload(
                    file=upload, subfolder=f"physical/{user_id}", allowed_ext={".jpg", ".jpeg", ".png", ".webp"},
                )
        record = PhysicalEvolution(
            user_id=user_id, local_date=local_date or recorded_at.date(), request_id=operation,
            ai_analysis={"status": "pending"} if "photo_path" in paths else None,
            **payload.model_dump(), **paths,
        )
        db.add(record)
        db.flush()
        if record.photo_path:
            jobs.enqueue_photo(db, record.id)
        response = _build_physical_response(record, current_user.height_cm)
        db.commit()
    except Exception as exc:
        db.rollback()
        for path in paths.values():
            storage.delete_file(path)
        if isinstance(exc, HTTPException):
            raise
        if isinstance(exc, IntegrityError) and operation:
            previous = db.query(PhysicalEvolution).filter_by(user_id=user_id, request_id=operation).first()
            if previous:
                return _build_physical_response(previous, current_user.height_cm)
        logger.error({"event": "physical_create_error", "user_id": user_id})
        raise HTTPException(500, "erro ao salvar registro físico") from exc
    if response.photo_path:
        background_tasks.add_task(jobs.dispatch_pending)
    return response


# LISTA REGISTROS DE EVOLUCAO FISICA DO USUARIO
@router.get("/", response_model=PhysicalListResponse)
def list_physical(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        base_q = db.query(PhysicalEvolution).filter(PhysicalEvolution.user_id == current_user.id)
        total = base_q.count()
        items = (
            base_q.order_by(PhysicalEvolution.recorded_at.desc(), PhysicalEvolution.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return PhysicalListResponse(
            total=total,
            items=[_build_physical_response(i, current_user.height_cm) for i in items],
        )
    except Exception as exc:
        logger.error({"event": "physical_list_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao buscar registros",
        )


# RETORNA REGISTRO DE EVOLUCAO FISICA POR ID
@router.get("/{record_id}", response_model=PhysicalResponse)
def get_physical(
    record_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        record = (
            db.query(PhysicalEvolution)
            .filter(PhysicalEvolution.id == record_id, PhysicalEvolution.user_id == current_user.id)
            .first()
        )
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="registro não encontrado")
        return _build_physical_response(record, current_user.height_cm)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "physical_get_error", "record_id": record_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao buscar registro",
        )


# REMOVE REGISTRO DE EVOLUCAO FISICA E FOTO ASSOCIADA
@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_physical(
    background_tasks: BackgroundTasks,
    record_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        record = (
            db.query(PhysicalEvolution)
            .filter(PhysicalEvolution.id == record_id, PhysicalEvolution.user_id == current_user.id)
            .first()
        )
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="registro não encontrado")

        for path in (record.photo_path, record.photo_back_path, record.photo_side_path):
            jobs.enqueue_delete(db, path)
        db.delete(record)
        db.commit()
        background_tasks.add_task(jobs.dispatch_pending)
        logger.info({"event": "physical_deleted", "record_id": record_id, "user_id": current_user.id})

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "physical_delete_error", "record_id": record_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao remover registro",
        )
