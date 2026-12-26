import logging
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.core.limiter import limiter
from app.db.models import BiomarkerResult, ClinicalTest
from app.db.session import get_db
from app.schemas.clinical import (
    BiomarkerDataPoint,
    BiomarkerTimelineItem,
    BiomarkerTimelineResponse,
    CatalogItem,
    CatalogResponse,
    ClinicalDataUpdate,
    ClinicalListResponse,
    ClinicalResponse,
    PanelAnalyte,
    PanelsResponse,
    PanelSummary,
    SpecialtyItem,
)
from app.services import ai_factory, biomarker_catalog, clinical_review, storage
from app.services.biomarker_catalog import SPECIALTIES, SPECIALTY_LABELS, UNMAPPED_SPECIALTY

logger = logging.getLogger("audit.clinical")

router = APIRouter(prefix="/clinical", tags=["clinical"])


# CRIA EXAME CLINICO COM EXTRACAO AUTOMATICA VIA IA
@router.post("/", response_model=ClinicalResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("15/minute")
def create_clinical(
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    recorded_at: Annotated[datetime, Form()],
    notes: Annotated[str | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
    request_id: Annotated[UUID | None, Form()] = None,
):
    file_path: str | None = None
    extracted_data: dict | None = None
    extraction_engine = None

    key = str(request_id) if request_id else None
    owner_id = current_user.id
    sex = current_user.sex

    def existing_record():
        return db.query(ClinicalTest).filter_by(user_id=owner_id, request_id=key).first()

    queued = False
    try:
        if key and (existing := existing_record()):
            return clinical_review.clinical_response(existing, sex)
        if file and file.filename:
            file_path = storage.save_upload(
                file=file, subfolder=f"clinical/{owner_id}", allowed_ext={".pdf", ".jpg", ".jpeg", ".png"},
            )
            if key:
                queued = True
                extracted_data = {"engine": "manual", "status": "pending", "markers": []}
            else:
                with storage.local_copy(file_path) as absolute:
                    raw, extraction_engine = ai_factory.extract_clinical_document(owner_id, str(absolute), db)
                    extracted_data = clinical_review.prepare_extraction(raw)
        record = ClinicalTest(
            user_id=owner_id, recorded_at=recorded_at, file_path=file_path,
            extracted_data=extracted_data, extraction_engine=extraction_engine, notes=notes,
            request_id=key, is_validated=False,
        )
        db.add(record)
        db.flush()
        if queued:
            from app.services.jobs import enqueue_clinical, dispatch_pending
            enqueue_clinical(db, record.id)
        response = clinical_review.clinical_response(record, sex)
        db.commit()
    except Exception as exc:
        db.rollback()
        if file_path:
            storage.delete_file(file_path)
        if isinstance(exc, HTTPException):
            raise
        if isinstance(exc, IntegrityError) and key and (existing := existing_record()):
            return clinical_review.clinical_response(existing, sex)
        logger.error({"event": "clinical_create_error", "user_id": owner_id, "error": type(exc).__name__})
        raise HTTPException(status_code=500, detail="Erro ao salvar exame clínico.")

    if queued:
        background_tasks.add_task(dispatch_pending)
    logger.info({"event": "clinical_created", "record_id": response.id, "user_id": owner_id})
    return response


def _matches(record: ClinicalResponse, query: str, state: str) -> bool:
    markers = record.extracted_data.markers if record.extracted_data else []
    if query:
        term = biomarker_catalog.normalize_name(query)
        index = biomarker_catalog.STATIC_INDEX
        def matches(name: str) -> bool:
            entry = index.get(index.resolve(name))
            names = [name, entry.display_name, *entry.aliases] if entry else [name]
            return any(term in biomarker_catalog.normalize_name(n) for n in names)
        if not any(matches(m.name) for m in markers):
            return False
    if state == "pendentes":
        return not record.is_validated
    if state == "alertas":
        return record.is_validated and any(m.status in ("alto", "baixo") for m in markers)
    if state == "normais":
        return record.is_validated and bool(markers) and all(m.status == "normal" for m in markers)
    return True


# LISTA EXAMES CLINICOS DO USUARIO
@router.get("/", response_model=ClinicalListResponse)
def list_clinical(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    q: str = Query(default="", max_length=120),
    state: Literal["todos", "alertas", "normais", "pendentes"] = "todos",
    validated_only: bool = False,
):
    try:
        query = db.query(ClinicalTest).filter(ClinicalTest.user_id == current_user.id)
        if validated_only:
            query = query.filter(ClinicalTest.is_validated.is_(True))
        ordered = query.order_by(*clinical_review.clinical_order())
        if not q.strip() and state == "todos":
            rows = ordered.offset(skip).limit(limit).all()
            return ClinicalListResponse(
                total=query.count(), items=[clinical_review.clinical_response(r, current_user.sex) for r in rows],
            )

        # aplica a mesma interpretação de aliases e status inclusive a laudos antigos
        total = 0
        items = []
        for record in ordered.yield_per(50):
            item = clinical_review.clinical_response(record, current_user.sex)
            if _matches(item, q, state):
                if skip <= total < skip + limit:
                    items.append(item)
                total += 1
        return ClinicalListResponse(total=total, items=items)
    except Exception as exc:
        logger.error({"event": "clinical_list_error", "user_id": current_user.id, "error": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao buscar exames",
        )


# categoria legada exibida nas telas antigas; a especialidade vem do catálogo
def _categorize_biomarker(name: str) -> str:
    n = name.lower()
    if any(k in n for k in ["glicem", "hba1c", "insulin"]):
        return "Glicemia"
    if any(k in n for k in ["colesterol", "hdl", "ldl", "vldl", "triglic"]):
        return "Lipídios"
    if any(k in n for k in ["hemoglo", "hematóc", "leucóc", "plaquet", "hemác"]):
        return "Hemograma"
    if any(k in n for k in ["tsh", "t4", "t3"]):
        return "Tireoide"
    if any(k in n for k in ["creatin", "ureia", "ácido úrico", "acido urico"]):
        return "Função Renal"
    if any(k in n for k in ["tgo", "tgp", "gama gt", "bilirrub"]):
        return "Função Hepática"
    if any(k in n for k in ["vitamina", "ferritin", "ferro"]):
        return "Vitaminas e Minerais"
    if any(k in n for k in ["pcr", "vhs"]):
        return "Inflamação"
    return "Outros"


# CARREGA OS RESULTADOS NORMALIZADOS DO USUARIO AGRUPADOS POR ANALITO
def _load_grouped_results(
    db: Session,
    user_id: int,
    sex: str | None,
) -> tuple[biomarker_catalog.CatalogIndex, dict[str, list[BiomarkerResult]]]:
    index = biomarker_catalog.load_index(db)
    # exames antigos ou inseridos fora da api são normalizados na primeira leitura
    biomarker_catalog.ensure_user_results_synced(db, user_id, index, sex)

    rows = (
        db.query(BiomarkerResult)
        .join(ClinicalTest, ClinicalTest.id == BiomarkerResult.clinical_test_id)
        .filter(BiomarkerResult.user_id == user_id, ClinicalTest.user_id == user_id, ClinicalTest.is_validated.is_(True))
        .order_by(BiomarkerResult.measured_at.asc(), ClinicalTest.recorded_at.asc(), ClinicalTest.id.asc(), BiomarkerResult.id.asc())
        .all()
    )

    grouped: dict[str, list[BiomarkerResult]] = {}
    for row in rows:
        # analitos sem código agrupam pelo nome bruto, como antes do catálogo
        key = row.analyte_code or f"raw:{row.raw_name}"
        unit = biomarker_catalog.unit_key(row.unit)
        entry = index.get(row.analyte_code)
        compatible = entry is not None and unit == biomarker_catalog.unit_key(entry.unit)
        series = unit if compatible else f"isolated:{row.id}"
        grouped.setdefault(f"{key}:{series}", []).append(row)
    return index, grouped


def _validate_specialty(specialty: str | None) -> None:
    if specialty is not None and specialty not in SPECIALTY_LABELS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"especialidade inválida; use uma de: {', '.join(SPECIALTY_LABELS)}",
        )


# LISTA O CATALOGO DE ANALITOS COM FAIXAS RESOLVIDAS PARA O USUARIO
@router.get("/biomarkers/catalog", response_model=CatalogResponse)
def get_biomarker_catalog(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    specialty: str | None = Query(default=None),
):
    _validate_specialty(specialty)
    try:
        index = biomarker_catalog.load_index(db)
        items: list[CatalogItem] = []
        for entry in index.entries.values():
            if specialty and entry.specialty != specialty:
                continue
            ref_min, ref_max = entry.reference_for(current_user.sex)
            items.append(CatalogItem(
                code=entry.code,
                display_name=entry.display_name,
                specialty=entry.specialty,
                specialty_label=SPECIALTY_LABELS.get(entry.specialty, entry.specialty),
                unit=entry.unit,
                ref_min=ref_min,
                ref_max=ref_max,
                polarity=entry.polarity,
                aliases=entry.aliases,
            ))

        logger.info({"event": "biomarker_catalog_fetched", "user_id": current_user.id, "total": len(items)})
        return CatalogResponse(
            specialties=[SpecialtyItem(key=key, label=label) for key, label in SPECIALTIES],
            items=items,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "biomarker_catalog_error", "user_id": current_user.id, "error": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar catalogo de biomarcadores",
        )


# RESUME O ULTIMO RESULTADO DE CADA ANALITO AGRUPADO POR ESPECIALIDADE
@router.get("/panels", response_model=PanelsResponse)
def get_clinical_panels(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    specialty: str | None = Query(default=None),
):
    _validate_specialty(specialty)
    try:
        index, grouped = _load_grouped_results(db, current_user.id, current_user.sex)
        by_specialty: dict[str, list[PanelAnalyte]] = {}

        for rows in grouped.values():
            latest = rows[-1]
            previous = rows[-2] if len(rows) > 1 else None
            entry = index.get(latest.analyte_code)
            key = entry.specialty if entry else UNMAPPED_SPECIALTY
            if specialty and key != specialty:
                continue

            delta_value = round(latest.value - previous.value, 2) if previous else None
            delta_pct = (
                round((latest.value - previous.value) / previous.value * 100, 1)
                if previous and previous.value != 0
                else None
            )

            by_specialty.setdefault(key, []).append(PanelAnalyte(
                analyte_code=latest.analyte_code,
                name=entry.display_name if entry else latest.raw_name,
                value=latest.value,
                unit=latest.unit,
                reference_range=latest.reference_range,
                ref_min=latest.ref_min,
                ref_max=latest.ref_max,
                status=latest.status if latest.status in ("normal", "alto", "baixo") else None,
                polarity=entry.polarity if entry else "in_range",
                measured_at=latest.measured_at.strftime("%Y-%m-%d"),
                exam_id=latest.clinical_test_id,
                delta_value=delta_value,
                delta_pct=delta_pct,
                points=len(rows),
            ))

        panels: list[PanelSummary] = []
        for key, label in SPECIALTIES:
            analytes = by_specialty.get(key)
            if not analytes:
                continue
            # alterados primeiro, depois ordem alfabética
            analytes.sort(key=lambda a: (a.status == "normal" or a.status is None, a.name))
            panels.append(PanelSummary(
                specialty=key,
                label=label,
                total=len(analytes),
                in_range=sum(1 for a in analytes if a.status == "normal"),
                out_of_range=sum(1 for a in analytes if a.status in ("alto", "baixo")),
                last_measured_at=max(a.measured_at for a in analytes),
                analytes=analytes,
            ))

        logger.info({"event": "clinical_panels_fetched", "user_id": current_user.id, "panels": len(panels)})
        return PanelsResponse(panels=panels)

    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "clinical_panels_error", "user_id": current_user.id, "error": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar paineis clinicos",
        )


# OBTEM HISTORICO LONGITUDINAL DE BIOMARCADORES, OPCIONALMENTE POR ESPECIALIDADE
@router.get("/biomarkers/timeline", response_model=BiomarkerTimelineResponse)
def get_biomarker_timeline(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    specialty: str | None = Query(default=None),
):
    _validate_specialty(specialty)
    try:
        index, grouped = _load_grouped_results(db, current_user.id, current_user.sex)
        items: list[BiomarkerTimelineItem] = []

        for rows in grouped.values():
            latest = rows[-1]
            entry = index.get(latest.analyte_code)
            specialty_key = entry.specialty if entry else UNMAPPED_SPECIALTY
            if specialty and specialty_key != specialty:
                continue

            name = entry.display_name if entry else latest.raw_name
            reference = latest.reference_range
            unit = latest.unit
            same_reference = all((r.ref_min, r.ref_max) == (latest.ref_min, latest.ref_max) for r in rows)

            items.append(BiomarkerTimelineItem(
                name=name,
                category=_categorize_biomarker(name),
                unit=unit,
                reference_range=reference,
                latest_value=latest.value,
                latest_status=latest.status if latest.status in ("normal", "alto", "baixo") else None,
                data_points=[
                    BiomarkerDataPoint(
                        date=r.measured_at.strftime("%Y-%m-%d"),
                        value=r.value,
                        unit=r.unit,
                        reference_range=r.reference_range,
                        status=r.status if r.status in ("normal", "alto", "baixo") else None,
                        exam_id=r.clinical_test_id,
                    )
                    for r in rows
                ],
                analyte_code=latest.analyte_code,
                specialty=specialty_key,
                specialty_label=SPECIALTY_LABELS[specialty_key],
                ref_min=latest.ref_min if same_reference else None,
                ref_max=latest.ref_max if same_reference else None,
                polarity=entry.polarity if entry else "in_range",
            ))

        items.sort(key=lambda item: (item.category or "", item.name))

        logger.info({
            "event": "biomarker_timeline_fetched",
            "user_id": current_user.id,
            "specialty": specialty,
            "total": len(items),
        })
        return BiomarkerTimelineResponse(biomarkers=items)

    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "biomarker_timeline_error", "user_id": current_user.id, "error": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao carregar historico de biomarcadores",
        )


# RETORNA EXAME CLINICO POR ID
@router.get("/{record_id}", response_model=ClinicalResponse)
def get_clinical(
    record_id: int,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        record = (
            db.query(ClinicalTest)
            .filter(ClinicalTest.id == record_id, ClinicalTest.user_id == current_user.id)
            .first()
        )
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="exame não encontrado")
        return clinical_review.clinical_response(record, current_user.sex)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "clinical_get_error", "record_id": record_id, "error": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao buscar exame",
        )


# HISTÓRICO DA EXTRAÇÃO E REVISÕES DO PRÓPRIO TITULAR
@router.get("/{record_id}/revisions")
def get_clinical_revisions(record_id: int, current_user: CurrentUser, db: Annotated[Session, Depends(get_db)]):
    record = db.query(ClinicalTest).filter_by(id=record_id, user_id=current_user.id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="exame não encontrado")
    return {"record_id": record.id, "revisions": clinical_review.history(record)}


@router.patch("/{record_id}/data", response_model=ClinicalResponse)
def patch_clinical_data(
    record_id: int,
    payload: ClinicalDataUpdate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        index = biomarker_catalog.load_index(db)
        record = (
            db.query(ClinicalTest)
            .filter(ClinicalTest.id == record_id, ClinicalTest.user_id == current_user.id)
            .with_for_update().populate_existing().first()
        )
        if not record:
            raise HTTPException(status_code=404, detail="exame não encontrado")
        clinical_review.apply_review(record, payload, current_user.id)
        biomarker_catalog.sync_results_for_test(db, record, index, current_user.sex)
        db.flush()
        response = clinical_review.clinical_response(record, current_user.sex)
        db.commit()
        logger.info({"event": "clinical_data_updated", "record_id": record_id, "revision": response.revision})
        return response

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "clinical_data_update_error", "record_id": record_id, "error": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao atualizar dados do exame",
        )


# REMOVE EXAME CLINICO E ARQUIVO ASSOCIADO
@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clinical(
    record_id: int,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        record = (
            db.query(ClinicalTest)
            .filter(ClinicalTest.id == record_id, ClinicalTest.user_id == current_user.id)
            .first()
        )
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="exame não encontrado")

        relative = record.file_path
        if relative:
            from app.services.jobs import enqueue_delete, dispatch_pending
            enqueue_delete(db, relative)
        db.delete(record)
        db.commit()
        if relative:
            background_tasks.add_task(dispatch_pending)
        logger.info({"event": "clinical_deleted", "record_id": record_id, "user_id": current_user.id})

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "clinical_delete_error", "record_id": record_id, "error": type(exc).__name__})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao remover exame",
        )
