"""Regressões com laudos fictícios e banco isolado."""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.db.models import BiomarkerResult, ClinicalTest, HealthScoreSnapshot
from app.services import biomarker_catalog, vitality_score
from app.services.clinical_review import process_extraction
from app.services.medical_summary import build_medical_summary

API = "/api/v1/clinical"
TODAY = date.today()


def exam(db, user, markers, *, days=0, validated=True, extra=None):
    record = ClinicalTest(
        user_id=user.id, is_validated=validated, recorded_at=datetime.now(timezone.utc),
        notes="anotação preservada",
        extracted_data={
            "engine": "llm", "status": "completed", "markers": markers,
            "exam_date": str(TODAY - timedelta(days=days)), "exam_type": "Painel misto", "lab_name": "Laboratório fictício",
            **(extra or {}),
        },
    )
    db.add(record)
    db.commit()
    return record


def review(client, headers, record, markers, **changes):
    return client.patch(f"{API}/{record.id}/data", headers=headers, json={
        "extracted_data": {"engine": "manual", "status": "completed", "markers": markers}, **changes,
    })


def get(client, headers, url):
    response = client.get(url, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_partial_review_retains_original_and_requires_fresh_revision(client, auth_headers, test_user, db_session):
    markers = [
        {"name": "Colesterol HDL", "unit": "mg/dL", "value": 35, "reference_range": "40 - 70", "status": "baixo"},
        {"name": "Hemoglobina Glicada", "unit": "%", "value": "5,1", "reference_range": "4 - 6"},
        {"name": "Cálcio", "unit": "mmol/L", "value": 2.1, "reference_range": "2 - 3"},
        {"name": "Marcador livre", "value": "ausente", "unit": None, "observacao": "qualitativo"},
    ]
    record = exam(db_session, test_user, markers, validated=False, extra={"source_page": 3})
    changes = [{"name": "Colesterol HDL", "source_index": 0, "value": 50}]
    response = review(client, auth_headers, record, changes, expected_revision=0)
    assert response.status_code == 200
    result = response.json()
    assert result["revision"] == 1 and result["notes"] == record.notes
    data = result["extracted_data"]
    assert data["source_page"] == 3 and data["engine"] == "llm"
    assert [m["name"] for m in data["markers"]] == [m["name"] for m in markers]
    assert data["markers"][0]["status"] == "normal"
    assert data["markers"][0]["classification_source"] == "range"
    assert data["markers"][-1]["observacao"] == "qualitativo"
    assert data["markers"][2]["unit"] == "mmol/L"
    assert "_revisions" not in data
    assert review(client, auth_headers, record, changes, expected_revision=0).status_code == 409
    assert review(client, auth_headers, record, changes, removed_indices=[2]).status_code == 409
    versions = get(client, auth_headers, f"{API}/{record.id}/revisions")["revisions"]
    assert versions[0]["previous"]["markers"] == markers
    assert versions[0]["user_id"] == test_user.id
    report = build_medical_summary(test_user, db_session).clinical
    assert report.latest_exam_type == "Painel misto"
    assert report.latest_lab_name == "Laboratório fictício"
    assert len(report.latest_markers) == 4
    assert len(get(client, auth_headers, f"{API}/?q=HDL")["items"]) == 1


@pytest.mark.parametrize("markers", [
    [], [{"name": " ", "value": 1}], [{"name": "Teste", "value": " "}],
    [{"name": "Teste", "value": "NaN"}], [{"name": "Teste", "value": None}],
])
def test_blank_and_nonfinite_results_cannot_be_confirmed(client, auth_headers, test_user, db_session, markers):
    record = exam(db_session, test_user, [], validated=False)
    assert review(client, auth_headers, record, markers).status_code == 422
    db_session.refresh(record)
    assert record.is_validated is False


def test_unknown_markers_are_not_scored_as_healthy(client, auth_headers, test_user, db_session):
    exam(db_session, test_user, [{"name": "X", "value": 42, "unit": "u"}])
    score = get(client, auth_headers, "/api/v1/score/today")
    component = next(c for c in score["components"] if c["key"] == "exams")
    assert not component["has_data"] and "Sem classificação" in component["summary"]
    assert score["score"] is None and score["coverage"] == 0
    assert get(client, auth_headers, f"{API}/?state=normais")["total"] == 0
    insights = get(client, auth_headers, "/api/v1/assistant/executive-summary")
    assert "sem classificação" in insights["clinical_insights"]
    assert insights["overall_status"] != "otimo"


def test_draft_cannot_replace_confirmed_results_and_units_do_not_mix(client, auth_headers, test_user, db_session):
    def glucose(value, unit):
        return {"name": "Glicemia em Jejum", "value": value, "unit": unit}

    exam(db_session, test_user, [glucose(6, "mmol/L")], days=3)
    latest = exam(db_session, test_user, [glucose(180, "mg/dL"), {"name": "Desconhecido", "value": 7}], days=3)
    exam(db_session, test_user, [glucose(90, "mg/dL")], days=5)
    exam(db_session, test_user, [glucose(999, "mg/dL")], validated=False)
    listing = get(client, auth_headers, f"{API}/?validated_only=true&limit=1")
    assert listing["total"] == 3 and listing["items"][0]["id"] == latest.id
    timeline = get(client, auth_headers, f"{API}/biomarkers/timeline")["biomarkers"]
    by_unit = {entry["unit"]: entry for entry in timeline}
    assert by_unit["mmol/L"]["latest_status"] is None
    assert [p["value"] for p in by_unit["mg/dL"]["data_points"]] == [90, 180]
    confirmed = build_medical_summary(test_user, db_session).clinical
    assert confirmed.latest_exam_date.date() == TODAY - timedelta(days=3)
    marker = confirmed.latest_markers[0]
    assert marker["value"] == 180 and marker["status"] == "alto"
    assert marker["delta_value"] is None and marker["alert"] is None
    insights = get(client, auth_headers, "/api/v1/assistant/executive-summary")
    assert insights["overall_status"] == "atencao"
    assert "sem classificação" in insights["clinical_insights"]
    score = get(client, auth_headers, "/api/v1/score/today")
    inputs = next(c for c in score["components"] if c["key"] == "exams")["inputs"]
    assert inputs["days_since_last_exam"] == 3 and inputs["analytes_unclassified"] == 1


def test_failure_to_normalize_rolls_back_both_representations(client, auth_headers, test_user, db_session, monkeypatch):
    record = exam(db_session, test_user, [{"name": "TSH", "unit": "mUI/L", "value": 1}])
    get(client, auth_headers, f"{API}/panels")

    def fail(db, row, *args):
        row.results.clear()
        db.flush()
        raise RuntimeError("Falha simulada")

    monkeypatch.setattr(biomarker_catalog, "sync_results_for_test", fail)
    response = review(client, auth_headers, record, [{"name": "TSH", "value": 9}])
    assert response.status_code == 500
    db_session.expire_all()
    assert record.extracted_data["markers"][0]["value"] == 1
    assert db_session.query(BiomarkerResult).one().value == 1


def test_profile_change_recomputes_only_derived_reference(test_user, db_session):
    exam(db_session, test_user, [{"name": "HDL", "unit": "mg/dL", "value": 45}])
    sync = biomarker_catalog.ensure_user_results_synced
    index = biomarker_catalog.load_index(db_session)
    assert sync(db_session, test_user.id, index, "M") == 1
    assert db_session.query(BiomarkerResult).one().status == "normal"
    assert sync(db_session, test_user.id, index, "F") == 1
    assert sync(db_session, test_user.id, index, "F") == 0
    assert db_session.query(BiomarkerResult).one().status == "baixo"


def test_request_id_and_completed_extraction_are_idempotent(client, auth_headers, db_session):
    body = {"request_id": str(uuid4()), "recorded_at": datetime.now(timezone.utc).isoformat()}
    first = client.post(f"{API}/", headers=auth_headers, data=body)
    again = client.post(f"{API}/", headers=auth_headers, data=body)
    assert first.status_code == again.status_code == 201
    assert first.json()["id"] == again.json()["id"]
    record = db_session.query(ClinicalTest).one()
    assert review(client, auth_headers, record, [{"name": "Livre", "value": 0}]).status_code == 200
    process_extraction(db_session, record.id)
    db_session.refresh(record)
    assert record.is_validated and record.extracted_data["markers"][0]["value"] == 0


def test_history_preserves_saved_results_and_marks_recalculations(client, auth_headers, db_session, test_user):
    prior = TODAY - timedelta(days=2)
    db_session.add(HealthScoreSnapshot(
        user_id=test_user.id, date=prior, score=37, coverage=1,
        algo_version=vitality_score.ALGO_VERSION,
        components=[{"key": "nutrition", "inputs": {"kcal_target": 2000, "protein_target_g": 100}}],
    ))
    db_session.commit()
    get(client, auth_headers, f"/api/v1/score/today?date={prior}")
    result = get(client, auth_headers, "/api/v1/score/history?days=7")
    assert result["recorded_dates"] == [str(prior)]
    assert result["points"][-3] == {"date": str(prior), "score": 37, "coverage": 1}
    assert result["points"][-1]["score"] is None


def test_file_job_runs_once_and_waits_for_review(client, auth_headers, test_user, db_session, monkeypatch):
    from contextlib import nullcontext
    from app.services import ai_factory, storage

    calls = []

    def extract(user_id, path, db):
        calls.append(user_id)
        return {"engine": "local_cv", "status": "completed", "markers": [
            {"name": "TSH", "unit": "mUI/L", "value": "2,0"},
        ]}, None

    monkeypatch.setattr(ai_factory, "extract_clinical_document", extract)
    monkeypatch.setattr(storage, "save_upload", lambda **kwargs: "clinical/ficticio.png")
    monkeypatch.setattr(storage, "local_copy", nullcontext)
    body = {"request_id": str(uuid4()), "recorded_at": datetime.now(timezone.utc).isoformat()}
    files = {"file": ("ficticio.png", b"test-file", "image/png")}
    response = client.post(f"{API}/", headers=auth_headers, data=body, files=files)
    assert response.status_code == 201
    assert response.json()["extracted_data"]["status"] == "pending"
    db_session.expire_all()
    duplicate = client.post(f"{API}/", headers=auth_headers, data=body, files=files)
    assert duplicate.json()["id"] == response.json()["id"]
    assert duplicate.json()["extracted_data"]["status"] == "completed"
    assert not duplicate.json()["is_validated"]
    process_extraction(db_session, response.json()["id"])
    assert calls == [test_user.id]
    assert get(client, auth_headers, f"{API}/panels")["panels"] == []


def test_unreadable_legacy_result_does_not_break_listing(client, auth_headers, test_user, db_session):
    record = exam(db_session, test_user, [{"name": "TSH", "unit": None, "value": None}], validated=False)
    result = get(client, auth_headers, f"{API}/")
    assert result["total"] == 1
    data = result["items"][0]["extracted_data"]
    assert data["status"] == "manual_review_required"
    assert isinstance(data.get("fallback_reason"), str)
    assert review(client, auth_headers, record, [{"name": "TSH", "unit": "mUI/L", "value": 2}]).status_code == 200
    versions = get(client, auth_headers, f"{API}/{record.id}/revisions")
    assert versions["revisions"][0]["previous"]["markers"][0]["value"] is None


def test_pagination_and_search_include_older_exams_after_changes(client, auth_headers, test_user, db_session):
    glucose = [{"name": "Glicose", "value": "85", "unit": "mg/dL"}]
    target = exam(db_session, test_user, glucose, days=45)
    recent = [{"name": "Cálcio", "value": "2.1", "unit": "mmol/L"}]
    for offset in range(23):
        exam(db_session, test_user, recent, days=offset, validated=False)
    result = client.get(f"{API}/", params={"q": "Glicose", "limit": 5}, headers=auth_headers).json()
    assert result["total"] == 1 and result["items"][0]["id"] == target.id
    first = client.get(f"{API}/?limit=10", headers=auth_headers).json()
    assert first["total"] == 24 and target.id not in [r["id"] for r in first["items"]]
    newest = exam(db_session, test_user, recent)
    db_session.delete(db_session.get(ClinicalTest, first["items"][2]["id"]))
    db_session.commit()
    pages = [client.get(f"{API}/?limit=10&skip={i}", headers=auth_headers).json()
             for i in (0, 10, 20)]
    ids = [r["id"] for page in pages for r in page["items"]]
    assert newest.id in ids and ids[-1] == target.id
    assert len(set(ids)) == len(ids) == 24
