from datetime import datetime, timezone

from app.core.security import create_short_access_token, hash_password
from app.db.models import BiomarkerCatalog, BiomarkerResult, ClinicalTest, User
from app.services import biomarker_catalog
from app.services.biomarker_catalog import STATIC_INDEX, parse_reference_range
from app.services.biomarker_trends import calculate_biomarker_trends
from app.services.medication_interactions import analyze_medication_biomarker_interactions


def _exam(user_id: int, when: datetime, markers: list[dict], validated: bool = True) -> ClinicalTest:
    return ClinicalTest(
        user_id=user_id,
        recorded_at=when,
        extracted_data={"engine": "manual", "status": "completed", "markers": markers},
        is_validated=validated,
    )


def test_alias_resolution_prefers_most_specific_analyte():
    # nomes reais de laudo com variação de grafia, acento e pontuação
    assert STATIC_INDEX.resolve("Colesterol HDL") == "HDL"
    assert STATIC_INDEX.resolve("COLESTEROL TOTAL") == "COLESTEROL_TOTAL"
    assert STATIC_INDEX.resolve("Colesterol VLDL") == "VLDL"
    assert STATIC_INDEX.resolve("Colesterol não-HDL") == "NAO_HDL"
    assert STATIC_INDEX.resolve("Hemoglobina Glicada (HbA1c)") == "HBA1C"
    assert STATIC_INDEX.resolve("Hemoglobina") == "HEMOGLOBINA"
    assert STATIC_INDEX.resolve("Glicose") == "GLICEMIA_JEJUM"
    assert STATIC_INDEX.resolve("TGO (AST)") == "AST"
    assert STATIC_INDEX.resolve("Creatina quinase (CPK)") == "CPK"
    assert STATIC_INDEX.resolve("Creatinina") == "CREATININA"
    assert STATIC_INDEX.resolve("Ferro") == "FERRO_SERICO"
    assert STATIC_INDEX.resolve("Ferritina") == "FERRITINA"
    assert STATIC_INDEX.resolve("Vitamina D (25-OH)") == "VITAMINA_D"
    # analito desconhecido não é forçado para dentro do catálogo
    assert STATIC_INDEX.resolve("Homocisteína") is None


def test_reference_range_parsing():
    assert parse_reference_range("70 – 99") == (70.0, 99.0)
    assert parse_reference_range("0,4 - 4,0") == (0.4, 4.0)
    assert parse_reference_range("150.000 – 400.000") == (150000.0, 400000.0)
    assert parse_reference_range("< 200") == (None, 200.0)
    assert parse_reference_range("> 40") == (40.0, None)
    assert parse_reference_range(None) == (None, None)
    assert parse_reference_range("não reagente") == (None, None)


def test_seed_catalog_is_idempotent(db_session):
    first = biomarker_catalog.seed_catalog(db_session)
    second = biomarker_catalog.seed_catalog(db_session)

    assert first["created"] == len(biomarker_catalog.CATALOG_SEED)
    assert second == {"created": 0, "updated": 0}
    assert db_session.query(BiomarkerCatalog).count() == len(biomarker_catalog.CATALOG_SEED)


def test_catalog_endpoint_lists_specialties_and_filters(client, auth_headers):
    res = client.get("/api/v1/clinical/biomarkers/catalog", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()

    keys = [s["key"] for s in data["specialties"]]
    for expected in ("hematologia", "lipidico", "metabolico", "tireoide", "hepatico", "renal", "vitaminas"):
        assert expected in keys

    hdl = next(i for i in data["items"] if i["code"] == "HDL")
    assert hdl["specialty"] == "lipidico"
    assert hdl["polarity"] == "higher_better"
    # usuário sem sexo informado recebe a faixa mais ampla
    assert hdl["ref_min"] == 40.0

    filtered = client.get("/api/v1/clinical/biomarkers/catalog?specialty=tireoide", headers=auth_headers)
    assert filtered.status_code == 200
    assert {i["specialty"] for i in filtered.json()["items"]} == {"tireoide"}

    invalid = client.get("/api/v1/clinical/biomarkers/catalog?specialty=inexistente", headers=auth_headers)
    assert invalid.status_code == 422


def test_catalog_reference_follows_user_sex(client, auth_headers, test_user, db_session):
    test_user.sex = "F"
    db_session.commit()

    res = client.get("/api/v1/clinical/biomarkers/catalog?specialty=lipidico", headers=auth_headers)
    hdl = next(i for i in res.json()["items"] if i["code"] == "HDL")
    assert hdl["ref_min"] == 50.0


def test_timeline_merges_aliases_and_filters_by_specialty(client, auth_headers, test_user, db_session):
    # o mesmo analito chega com nomes diferentes em laboratórios diferentes
    db_session.add(_exam(test_user.id, datetime(2026, 1, 10, tzinfo=timezone.utc), [
        {"name": "Glicose", "value": "92", "unit": "mg/dL", "reference_range": "70 – 99", "status": "normal"},
        {"name": "Colesterol HDL", "value": 38, "unit": "mg/dL", "reference_range": "> 40", "status": "baixo"},
        {"name": "Homocisteína", "value": 9.1, "unit": "µmol/L", "reference_range": None, "status": None},
    ]))
    db_session.add(_exam(test_user.id, datetime(2026, 4, 10, tzinfo=timezone.utc), [
        {"name": "Glicemia de jejum", "value": 104, "unit": "mg/dL", "reference_range": "70 – 99", "status": "alto"},
        {"name": "HDL", "value": 45, "unit": "mg/dL", "reference_range": "> 40", "status": "normal"},
    ]))
    db_session.commit()

    res = client.get("/api/v1/clinical/biomarkers/timeline", headers=auth_headers)
    assert res.status_code == 200
    biomarkers = res.json()["biomarkers"]
    assert len(biomarkers) == 3

    glicemia = next(b for b in biomarkers if b["analyte_code"] == "GLICEMIA_JEJUM")
    assert glicemia["name"] == "Glicemia em Jejum"
    assert glicemia["specialty"] == "metabolico"
    assert [p["value"] for p in glicemia["data_points"]] == [92.0, 104.0]
    assert glicemia["latest_status"] == "alto"
    assert (glicemia["ref_min"], glicemia["ref_max"]) == (70.0, 99.0)

    unmapped = next(b for b in biomarkers if b["analyte_code"] is None)
    assert unmapped["name"] == "Homocisteína"
    assert unmapped["specialty"] == "outros"

    lipid = client.get("/api/v1/clinical/biomarkers/timeline?specialty=lipidico", headers=auth_headers)
    lipid_items = lipid.json()["biomarkers"]
    assert [b["analyte_code"] for b in lipid_items] == ["HDL"]
    assert lipid_items[0]["polarity"] == "higher_better"

    # a leitura normalizou os exames inseridos direto no banco, sem duplicar na segunda chamada
    assert db_session.query(BiomarkerResult).count() == 5
    client.get("/api/v1/clinical/biomarkers/timeline", headers=auth_headers)
    assert db_session.query(BiomarkerResult).count() == 5


def test_panels_summarize_latest_result_per_specialty(client, auth_headers, test_user, db_session):
    db_session.add(_exam(test_user.id, datetime(2026, 1, 10, tzinfo=timezone.utc), [
        {"name": "LDL", "value": 160, "unit": "mg/dL", "reference_range": "< 130", "status": "alto"},
        {"name": "TSH", "value": 2.1, "unit": "mUI/L", "reference_range": "0,4 - 4,0", "status": "normal"},
    ]))
    db_session.add(_exam(test_user.id, datetime(2026, 5, 2, tzinfo=timezone.utc), [
        {"name": "Colesterol LDL", "value": 120, "unit": "mg/dL", "reference_range": "< 130", "status": "normal"},
        {"name": "Triglicerídeos", "value": 190, "unit": "mg/dL", "reference_range": "< 150", "status": "alto"},
    ]))
    db_session.commit()

    res = client.get("/api/v1/clinical/panels", headers=auth_headers)
    assert res.status_code == 200
    panels = {p["specialty"]: p for p in res.json()["panels"]}
    assert set(panels) == {"lipidico", "tireoide"}

    lipid = panels["lipidico"]
    assert (lipid["total"], lipid["in_range"], lipid["out_of_range"]) == (2, 1, 1)
    assert lipid["last_measured_at"] == "2026-05-02"
    # alterados vêm primeiro
    assert lipid["analytes"][0]["analyte_code"] == "TRIGLICERIDEOS"

    ldl = next(a for a in lipid["analytes"] if a["analyte_code"] == "LDL")
    assert ldl["value"] == 120.0
    assert ldl["delta_value"] == -40.0
    assert ldl["delta_pct"] == -25.0
    assert ldl["points"] == 2
    assert ldl["polarity"] == "lower_better"

    only_thyroid = client.get("/api/v1/clinical/panels?specialty=tireoide", headers=auth_headers)
    assert [p["specialty"] for p in only_thyroid.json()["panels"]] == ["tireoide"]


def test_manual_validation_rewrites_normalized_results(client, auth_headers, test_user, db_session):
    exam = _exam(test_user.id, datetime(2026, 2, 1, tzinfo=timezone.utc), [], validated=False)
    db_session.add(exam)
    db_session.commit()

    payload = {
        "extracted_data": {
            "engine": "manual",
            "status": "completed",
            "markers": [
                {"name": "Vitamina D", "value": 22, "unit": "ng/mL", "reference_range": "30 – 100", "status": "baixo"},
                {"name": "TSH", "value": "5,2", "unit": "mUI/L"},
            ],
        }
    }
    res = client.patch(f"/api/v1/clinical/{exam.id}/data", json=payload, headers=auth_headers)
    assert res.status_code == 200

    rows = db_session.query(BiomarkerResult).filter(BiomarkerResult.clinical_test_id == exam.id).all()
    by_code = {r.analyte_code: r for r in rows}
    assert set(by_code) == {"VITAMINA_D", "TSH"}
    # sem faixa nem status no laudo, vale a faixa do catálogo
    assert (by_code["TSH"].ref_min, by_code["TSH"].ref_max) == (0.4, 4.0)
    assert by_code["TSH"].status == "alto"

    # Enviar só o primeiro marcador preserva o segundo até a remoção explícita.
    payload["extracted_data"]["markers"] = payload["extracted_data"]["markers"][:1]
    res = client.patch(f"/api/v1/clinical/{exam.id}/data", json=payload, headers=auth_headers)
    assert res.status_code == 200
    assert len(res.json()["extracted_data"]["markers"]) == 2
    payload["expected_revision"] = res.json()["revision"]
    payload["removed_indices"] = [1]
    payload["extracted_data"]["markers"][0]["source_index"] = 0
    assert client.patch(f"/api/v1/clinical/{exam.id}/data", json=payload, headers=auth_headers).status_code == 200
    assert db_session.query(BiomarkerResult).filter(BiomarkerResult.clinical_test_id == exam.id).count() == 1

    # remover o exame remove os resultados normalizados
    assert client.delete(f"/api/v1/clinical/{exam.id}", headers=auth_headers).status_code == 204
    assert db_session.query(BiomarkerResult).count() == 0


def test_panels_are_isolated_between_users(client, auth_headers, test_user, db_session):
    other = User(name="Outra Pessoa", email="outra@exemplo.com", hashed_password=hash_password("SenhaForte123!"))
    db_session.add(other)
    db_session.commit()
    db_session.add(_exam(other.id, datetime(2026, 3, 1, tzinfo=timezone.utc), [
        {"name": "TSH", "value": 9.9, "unit": "mUI/L", "reference_range": "0,4 - 4,0", "status": "alto"},
    ]))
    db_session.commit()

    assert client.get("/api/v1/clinical/panels", headers=auth_headers).json()["panels"] == []
    assert client.get("/api/v1/clinical/biomarkers/timeline", headers=auth_headers).json()["biomarkers"] == []

    other_headers = {"Cookie": f"ss_access_token={create_short_access_token(other.email)}; ss_session_exp=9999999999"}
    assert len(client.get("/api/v1/clinical/panels", headers=other_headers).json()["panels"]) == 1


def test_catalog_endpoints_require_authentication(client):
    assert client.get("/api/v1/clinical/biomarkers/catalog").status_code == 401
    assert client.get("/api/v1/clinical/panels").status_code == 401


def test_trends_pair_by_analyte_code_and_respect_polarity():
    previous = [
        {"name": "Colesterol HDL", "value": 40, "unit": "mg/dL", "reference_range": "> 40"},
        {"name": "LDL", "value": 100, "unit": "mg/dL", "reference_range": "< 130"},
        {"name": "Glicose", "value": 95, "unit": "mg/dL", "reference_range": "70 – 99"},
        {"name": "TSH", "value": 6.0, "unit": "mUI/L", "reference_range": "0,4 - 4,0"},
    ]
    current = [
        {"name": "HDL", "value": 32, "unit": "mg/dL", "reference_range": "> 40"},
        {"name": "LDL", "value": 140, "unit": "mg/dL", "reference_range": "< 130"},
        {"name": "Glicemia em Jejum", "value": 112, "unit": "mg/dL", "reference_range": "70 – 99"},
        {"name": "TSH", "value": 3.0, "unit": "mUI/L", "reference_range": "0,4 - 4,0"},
    ]
    trends = {t["analyte_code"]: t for t in calculate_biomarker_trends(current, previous)}

    # hdl caindo é piora, mesmo sendo uma queda
    assert trends["HDL"]["trend"] == "piora"
    assert trends["HDL"]["delta_value"] == -8.0
    assert "Queda" in trends["HDL"]["alert"]
    # ldl subindo é piora
    assert trends["LDL"]["trend"] == "piora"
    # nomes diferentes do mesmo analito são pareados; sair da faixa é piora
    assert trends["GLICEMIA_JEJUM"]["delta_value"] == 17.0
    assert trends["GLICEMIA_JEJUM"]["trend"] == "piora"
    # tsh caindo de fora para dentro da faixa é melhora
    assert trends["TSH"]["trend"] == "melhora"


def test_interactions_match_markers_by_analyte_code():
    class Med:
        def __init__(self, name: str):
            self.name = name
            self.is_active = True

    # nomes de laudo que a busca antiga por substring não reconhecia como transaminase
    markers = [
        {"name": "Aspartato aminotransferase", "value": 80, "status": "alto"},
        {"name": "Hormônio tireoestimulante", "value": 7.5, "status": "alto"},
    ]
    alerts = analyze_medication_biomarker_interactions(markers, [Med("Rosuvastatina 10mg"), Med("Puran T4")])

    assert {a["medication"] for a in alerts} == {"Estatina", "Levotiroxina"}
