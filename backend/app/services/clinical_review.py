from datetime import datetime, timezone
import json
import logging

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import String, cast, func
from sqlalchemy.orm import Session

from app.db.models import ClinicalTest
from app.schemas.clinical import ClinicalDataUpdate, ClinicalResponse, ExtractedDataSchema, MarkerItem
from app.services import ai_factory, storage
from app.services.biomarker_catalog import STATIC_INDEX, interpret_marker, measured_at, normalize_name
from app.services.biomarker_trends import calculate_biomarker_trends

logger = logging.getLogger("audit.clinical")


def history(record: ClinicalTest) -> list:
    data = record.extracted_data
    versions = data.get("_revisions") if isinstance(data, dict) else None
    return versions if isinstance(versions, list) else []


def public_data(data: dict | None) -> dict:
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if not k.startswith("_")}


def validated_extraction(data: dict | None) -> dict:
    try:
        result = ExtractedDataSchema.model_validate(public_data(data)).model_dump(mode="json")
        json.dumps(result, allow_nan=False)
        return result
    except (ValidationError, ValueError, TypeError):
        logger.warning({"event": "clinical_review_required"})
        # Uma linha ilegível não deve ocultar todos os demais resultados.
        original = public_data(data)
        raw_markers = original.get("markers")
        markers = []
        if isinstance(raw_markers, list):
            for item in raw_markers[:500]:
                try:
                    marker = MarkerItem.model_validate(item).model_dump(mode="json")
                    json.dumps(marker, allow_nan=False)
                    markers.append(marker)
                except (ValidationError, ValueError, TypeError):
                    continue
        engine = original.get("engine")
        result = {
            "engine": engine if engine in ("manual", "local_cv", "llm") else "manual",
            "status": "manual_review_required", "markers": markers,
            "fallback_reason": "Há campos incompletos na extração. Compare todos os resultados com o arquivo original.",
        }
        for field in ("exam_date", "lab_name", "exam_type"):
            try:
                result[field] = ExtractedDataSchema.model_validate({
                    "engine": result["engine"], "status": result["status"], field: original.get(field),
                }).model_dump(mode="json")[field]
            except ValidationError:
                continue
        return result


def prepare_extraction(data: dict | None) -> dict:
    result = validated_extraction(data)
    if result.get("status") == "manual_review_required" and isinstance(data, dict):
        try:
            json.dumps(data, allow_nan=False)
            result["_original"] = public_data(data)
        except (TypeError, ValueError):
            pass
    return result


def read_data(record: ClinicalTest, sex: str | None) -> dict | None:
    if not record.extracted_data:
        return None
    original = public_data(record.extracted_data)
    # versões iniciais não gravavam a origem ou o estado do processamento
    original.setdefault("engine", "manual")
    original.setdefault("status", "manual")
    result = validated_extraction(original)
    for pos, raw in enumerate(result["markers"]):
        item = interpret_marker(raw, STATIC_INDEX, sex) if record.is_validated else raw
        item["source_index"] = pos
        result["markers"][pos] = item
    return result


def clinical_response(record: ClinicalTest, sex: str | None) -> ClinicalResponse:
    fields = ("id", "user_id", "recorded_at", "file_path", "extraction_engine", "notes", "is_validated", "created_at")
    return ClinicalResponse(
        **{field: getattr(record, field) for field in fields},
        extracted_data=read_data(record, sex),
        revision=len(history(record)),
    )


def clinical_order():
    collected = ClinicalTest.extracted_data["exam_date"].as_string()
    fallback = func.substr(cast(ClinicalTest.recorded_at, String), 1, 10)
    return func.coalesce(func.nullif(collected, ""), fallback).desc(), ClinicalTest.recorded_at.desc(), ClinicalTest.id.desc()


def latest_confirmed(db: Session, user_id: int, sex: str | None):
    records = (
        db.query(ClinicalTest)
        .filter(ClinicalTest.user_id == user_id, ClinicalTest.is_validated.is_(True))
        .order_by(*clinical_order()).limit(2).all()
    )
    if not records:
        return None, [], {}
    items = [(read_data(record, sex) or {}).get("markers", []) for record in records]
    trends = calculate_biomarker_trends(items[0], items[1] if len(items) > 1 else [], sex=sex)
    latest = public_data(records[0].extracted_data)
    return measured_at(records[0]), trends, {
        "latest_lab_name": latest.get("lab_name") if isinstance(latest.get("lab_name"), str) else None,
        "latest_exam_type": latest.get("exam_type") if isinstance(latest.get("exam_type"), str) else None,
    }


def _merge_markers(previous: list[dict], payload: ClinicalDataUpdate) -> list[dict]:
    dropped = set(payload.removed_indices)
    if dropped and payload.expected_revision is None:
        raise HTTPException(409, "Reabra o exame antes de remover marcadores.")
    if not dropped.issubset(range(len(previous))):
        raise HTTPException(409, "O marcador a remover não existe nesta versão.")

    updated = {}
    additional = []
    for marker in payload.extracted_data.markers:
        values = marker.model_dump(mode="json", exclude_unset=True)
        pos = values.pop("source_index", None)
        source = values.pop("classification_source", None)
        for key in ("ref_min", "ref_max", "analyte_code"):
            values.pop(key, None)
        if pos is None and "source_index" not in marker.model_fields_set:
            # compatibilidade com clientes antigos sem identificadores de linha
            matches = [i for i, old in enumerate(previous)
                       if i not in updated and normalize_name(old["name"]) == normalize_name(marker.name)]
            if not matches and (code := STATIC_INDEX.resolve(marker.name)):
                matches = [i for i, old in enumerate(previous)
                           if i not in updated and STATIC_INDEX.resolve(old["name"]) == code]
            if len(matches) == 1:
                pos = matches[0]
        if pos is None:
            additional.append(values)
            continue
        if pos in updated or pos in dropped or pos not in range(len(previous)):
            raise HTTPException(409, "A lista de marcadores mudou. Reabra o exame.")
        old = previous[pos]
        changed = any(key in values and values[key] != old.get(key) for key in ("name", "value", "unit", "reference_range"))
        if source in ("catalog", "range", "unknown") or (changed and values.get("status") == old.get("status")):
            values["status"] = None
        elif changed and "status" not in values:
            values["status"] = None
        elif not changed and values.get("status") is None and old.get("status"):
            values.pop("status", None)
        updated[pos] = {**old, **values}

    return [updated.get(pos, row) for pos, row in enumerate(previous) if pos not in dropped] + additional


def apply_review(record: ClinicalTest, payload: ClinicalDataUpdate, user_id: int) -> None:
    previous = public_data(record.extracted_data)
    revisions = history(record)
    if payload.expected_revision is not None and payload.expected_revision != len(revisions):
        raise HTTPException(409, "Este exame foi atualizado. Reabra-o antes de confirmar.")
    if previous.get("status") in {"pending", "processing"}:
        raise HTTPException(409, "A extração ainda está em andamento.")
    old = validated_extraction({"engine": "manual", "status": "manual", **previous})
    changed = public_data(payload.extracted_data.model_dump(mode="json", exclude_unset=True))
    changed["engine"] = old["engine"] if previous else payload.extracted_data.engine
    changed["status"] = "reviewed"
    changed["markers"] = _merge_markers(old.get("markers", []), payload)
    try:
        merged = ExtractedDataSchema.model_validate({**old, **changed}).model_dump(mode="json")
        json.dumps(merged, allow_nan=False)
    except (ValidationError, ValueError, TypeError):
        raise HTTPException(422, "Não foi possível validar o laudo. Revise os marcadores.")

    revision = {
        "version": len(revisions) + 1, "user_id": user_id, "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "previous": previous, "notes": record.notes, "removed_indices": payload.removed_indices,
        **({"original": record.extracted_data["_original"]} if isinstance(record.extracted_data, dict)
           and "_original" in record.extracted_data else {}),
    }
    record.extracted_data = {**merged, "_revisions": [*revisions, revision]}
    if "notes" in payload.model_fields_set:
        record.notes = payload.notes
    record.is_validated = True


def process_extraction(db: Session, record_id: int) -> None:
    record = db.get(ClinicalTest, record_id)
    if not record or record.is_validated or not record.file_path or public_data(record.extracted_data).get("status") != "pending":
        return
    with storage.local_copy(record.file_path) as path:
        result, engine = ai_factory.extract_clinical_document(record.user_id, str(path), db)
    data = prepare_extraction(result)
    current = db.query(ClinicalTest).filter_by(id=record_id).populate_existing().with_for_update().first()
    if not current or current.is_validated or public_data(current.extracted_data).get("status") != "pending":
        db.rollback()
        return
    current.extracted_data = data
    current.extraction_engine = engine
    db.commit()
