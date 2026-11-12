import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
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
from app.services import ai_factory, biomarker_catalog, storage
from app.services.biomarker_catalog import SPECIALTIES, SPECIALTY_LABELS, UNMAPPED_SPECIALTY

logger = logging.getLogger("audit.clinical")

router = APIRouter(prefix="/clinical", tags=["clinical"])


# NORMALIZA OS MARCADORES DO EXAME SEM DERRUBAR A OPERACAO PRINCIPAL
def _sync_results_safe(
    db: Session,
    record: ClinicalTest,
    index: biomarker_catalog.CatalogIndex | None,
    sex: str | None,
) -> None:
    if index is None:
        return
    try:
        # savepoint isola a normalização: se falhar, o exame em si continua salvo
        with db.begin_nested():
            biomarker_catalog.sync_results_for_test(db, record, index, sex)
    except Exception as exc:
        logger.error({
            "event": "biomarker_results_sync_error",
            "record_id": record.id,
            "user_id": record.user_id,
            "error": str(exc),
        })


# CARREGA O CATALOGO ANTES DE QUALQUER ESCRITA, POIS O SEED INICIAL FAZ COMMIT
def _load_index_safe(db: Session) -> biomarker_catalog.CatalogIndex | None:
    try:
        return biomarker_catalog.load_index(db)
    except Exception as exc:
        db.rollback()
        logger.error({"event": "biomarker_catalog_load_error", "error": str(exc)})
        return None


# CRIA EXAME CLINICO COM EXTRACAO AUTOMATICA VIA IA
@router.post("/", response_model=ClinicalResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("15/minute")
def create_clinical(
    request: Request,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    recorded_at: Annotated[datetime, Form()],
    notes: Annotated[str | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
):
    file_path: str | None = None
    extracted_data: dict | None = None
    extraction_engine = None

    try:
        catalog_index = _load_index_safe(db)

        if file and file.filename:
            file_path = storage.save_upload(
                file=file,
                subfolder=f"clinical/{current_user.id}",
                allowed_ext={".pdf", ".jpg", ".jpeg", ".png"},
            )
            # ocr precisa de arquivo em disco: com s3 o laudo é baixado para um temporário
            with storage.local_copy(file_path) as absolute:
                extracted_data, extraction_engine = ai_factory.extract_clinical_document(
                    current_user.id, str(absolute), db
                )

        # inicia sempre como não validado — o usuário confirma via mapeamento manual
        record = ClinicalTest(
            user_id=current_user.id,
            recorded_at=recorded_at,
            file_path=file_path,
            extracted_data=extracted_data,
            extraction_engine=extraction_engine,
            notes=notes,
            is_validated=False,
        )
        db.add(record)
        db.flush()
        _sync_results_safe(db, record, catalog_index, current_user.sex)
        db.commit()
        db.refresh(record)

        logger.info({
            "event": "clinical_created",
            "record_id": record.id,
            "user_id": current_user.id,
            "engine": str(extraction_engine),
        })
        return ClinicalResponse.model_validate(record)

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        if file_path:
            storage.delete_file(file_path)
        logger.error({"event": "clinical_create_error", "user_id": current_user.id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao salvar exame clínico",
        )


# LISTA EXAMES CLINICOS DO USUARIO
@router.get("/", response_model=ClinicalListResponse)
def list_clinical(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        base_q = db.query(ClinicalTest).filter(ClinicalTest.user_id == current_user.id)
        total = base_q.count()
        items = (
            base_q.order_by(ClinicalTest.recorded_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return ClinicalListResponse(
            total=total,
            items=[ClinicalResponse.model_validate(i) for i in items],
        )
    except Exception as exc:
        logger.error({"event": "clinical_list_error", "user_id": current_user.id, "error": str(exc)})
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
        .filter(BiomarkerResult.user_id == user_id)
        .order_by(BiomarkerResult.measured_at.asc(), BiomarkerResult.id.asc())
        .all()
    )

    grouped: dict[str, list[BiomarkerResult]] = {}
    for row in rows:
        # analitos sem código agrupam pelo nome bruto, como antes do catálogo
        key = row.analyte_code or f"raw:{row.raw_name}"
        grouped.setdefault(key, []).append(row)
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
        logger.error({"event": "biomarker_catalog_error", "user_id": current_user.id, "error": str(exc)})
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
                unit=latest.unit or (entry.unit if entry else ""),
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
        logger.error({"event": "clinical_panels_error", "user_id": current_user.id, "error": str(exc)})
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
            # mantém a última referência e unidade informadas pelo laboratório
            reference = next((r.reference_range for r in reversed(rows) if r.reference_range), None)
            unit = next((r.unit for r in reversed(rows) if r.unit), entry.unit if entry else "")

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
                ref_min=latest.ref_min,
                ref_max=latest.ref_max,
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
        logger.error({"event": "biomarker_timeline_error", "user_id": current_user.id, "error": str(exc)})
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
        return ClinicalResponse.model_validate(record)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error({"event": "clinical_get_error", "record_id": record_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao buscar exame",
        )


# ATUALIZA DADOS EXTRAIDOS DO EXAME VIA INSERCAO MANUAL
@router.patch("/{record_id}/data", response_model=ClinicalResponse)
def patch_clinical_data(
    record_id: int,
    payload: ClinicalDataUpdate,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        catalog_index = _load_index_safe(db)
        record = (
            db.query(ClinicalTest)
            .filter(ClinicalTest.id == record_id, ClinicalTest.user_id == current_user.id)
            .first()
        )
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="exame não encontrado")

        # model_dump(mode="json") serializa date/etc antes de gravar no jsonb
        record.extracted_data = payload.extracted_data.model_dump(mode="json")
        if payload.notes is not None:
            record.notes = payload.notes
        # inserção manual confirma os dados
        record.is_validated = True

        db.flush()
        _sync_results_safe(db, record, catalog_index, current_user.sex)
        db.commit()
        db.refresh(record)
        logger.info({"event": "clinical_data_updated", "record_id": record_id, "user_id": current_user.id, "validated": True})
        return ClinicalResponse.model_validate(record)

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "clinical_data_update_error", "record_id": record_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao atualizar dados do exame",
        )


# REMOVE EXAME CLINICO E ARQUIVO ASSOCIADO
@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clinical(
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

        if record.file_path:
            storage.delete_file(record.file_path)

        db.delete(record)
        db.commit()
        logger.info({"event": "clinical_deleted", "record_id": record_id, "user_id": current_user.id})

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error({"event": "clinical_delete_error", "record_id": record_id, "error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="erro ao remover exame",
        )
