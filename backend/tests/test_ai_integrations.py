"""Integrações de IA com destinos e documentos sintéticos, sempre sem acesso à rede."""

import json
from contextlib import nullcontext
from unittest.mock import Mock

import httpx
import pytest
from PIL import Image

from app.config import settings
from app.core.security import create_short_access_token, decrypt_api_key, encrypt_api_key
from app.db.models import ApiConfiguration, EngineMode, User
from app.services import ai_factory, cv_service, llm_service
from app.services.ai_providers import available_providers, resolve_provider

CONFIG = "/api/v1/config/"
CLOUD = {
    "engine_mode": "llm", "model_name": "gpt-test", "provider_id": "openai", "api_key": "fixture-secret",
}


def _config(provider, model=None):
    return ApiConfiguration(
        engine_mode=EngineMode.LLM,
        provider_id=provider.provider_id,
        base_url=provider.base_url,
        model_name=model or provider.model_prefix + "test",
        api_key=encrypt_api_key("fixture-secret"),
    )


def _transport(monkeypatch, result):
    sent = []

    def fake_send(client, request, **kwargs):
        sent.append(request)
        return httpx.Response(200, json={
            "id": "test", "model": "test", "created": 1, "object": "chat.completion",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(result)}}],
        }, request=request)

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    return sent


def test_config_preserves_secret_and_prompts_without_disclosure(client, db_session, auth_headers, test_user):
    assert client.get(CONFIG + "active", headers=auth_headers).json() is None
    providers = client.get(CONFIG + "providers", headers=auth_headers).json()
    assert {"openai", "claude", "gemini"} <= {p["provider_id"] for p in providers}
    created = client.post(CONFIG, headers=auth_headers, json={
        **CLOUD, "clinical_system_prompt": "Usar {text}", "physical_system_prompt": "Foto",
    })
    assert created.status_code == 201
    assert created.json()["has_api_key"] is True
    assert "api_key" not in created.json()
    saved = db_session.query(ApiConfiguration).filter_by(user_id=test_user.id).one()
    assert saved.api_key not in created.text
    assert decrypt_api_key(saved.api_key) == "fixture-secret"
    edited = client.post(CONFIG, headers=auth_headers, json={**CLOUD, "api_key": None, "model_name": "gpt-new"})
    assert edited.status_code == 201
    data = client.get(CONFIG + "active", headers=auth_headers).json()
    assert data["model_name"] == "gpt-new" and data["has_api_key"]
    assert data["clinical_system_prompt"] == "Usar {text}"
    assert data["physical_system_prompt"] == "Foto"
    assert "api_key" not in data
    assert db_session.query(ApiConfiguration).filter_by(is_active=True, user_id=test_user.id).count() == 1
    assert decrypt_api_key(saved.api_key) == "fixture-secret"
    missing = {"engine_mode": "llm", "provider_id": "gemini", "model_name": "gemini-test"}
    assert client.post(CONFIG, headers=auth_headers, json=missing).status_code == 422
    assert client.get(CONFIG + "active", headers=auth_headers).json()["provider_id"] == "openai"
    switched = client.post(CONFIG, headers=auth_headers, json={**missing, "api_key": "another-fixture"})
    assert switched.json()["provider_id"] == "gemini" and decrypt_api_key(saved.api_key) == "another-fixture"
    local = client.post(CONFIG, headers=auth_headers, json={"engine_mode": "local"})
    assert not local.json()["has_api_key"] and saved.api_key is None
    assert client.delete(CONFIG + str(local.json()["id"]), headers=auth_headers).status_code == 204
    assert client.get(CONFIG + "active", headers=auth_headers).json() is None


def test_config_superadmin_and_account_isolation(client, db_session, test_user, auth_headers):
    admin = User(name="Admin", email="ai-admin@example.org", hashed_password="dummy", is_superadmin=True)
    db_session.add(admin)
    db_session.commit()
    target = f"/api/v1/admin/users/{test_user.id}/config"
    headers = {"Cookie": f"ss_access_token={create_short_access_token(admin.email)}"}
    assert client.get(target, headers=auth_headers).status_code == 403
    assert client.get(target, headers=headers).json() is None
    saved = client.post(target, headers=headers, json=CLOUD)
    assert saved.status_code == 200 and "api_key" not in saved.json()
    updated = client.post(target, headers=headers, json={**CLOUD, "api_key": "", "clinical_system_prompt": "Revisar"})
    assert updated.json()["has_api_key"]
    assert client.get(target, headers=headers).json()["clinical_system_prompt"] == "Revisar"
    assert client.get(CONFIG + "active", headers=headers).json() is None
    assert client.delete(CONFIG + str(saved.json()["id"]), headers=headers).status_code == 404


@pytest.mark.parametrize("changes", [
    {"provider_id": None}, {"model_name": "claude-test"}, {"base_url": "https://unapproved.example/v1"},
    {"provider_id": "custom", "base_url": "https://unknown.example/v1"}, {"clinical_system_prompt": "{text}{text}"},
])
def test_config_rejects_invalid_destination_and_prompt(client, auth_headers, changes):
    result = client.post(CONFIG, headers=auth_headers, json={**CLOUD, **changes})
    assert result.status_code == 422
    assert client.get(CONFIG + "active", headers=auth_headers).json() is None


@pytest.mark.parametrize("provider,expected", [
    ("openai", "https://api.openai.com/v1"), ("claude", "https://api.anthropic.com/v1"),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
    ("grok", "https://api.x.ai/v1"), ("deepseek", "https://api.deepseek.com"),
])
def test_provider_routes_to_selected_host_only(monkeypatch, provider, expected):
    config = _config(next(item for item in available_providers() if item.provider_id == provider))
    sent = _transport(monkeypatch, {"answer": "ok"})
    assert llm_service.complete_json(config, [{"role": "user", "content": "Teste"}]) == {"answer": "ok"}
    assert [str(req.url) for req in sent] == [expected + "/chat/completions"]
    assert sent[0].headers["authorization"] == "Bearer fixture-secret"
    config.base_url = "https://wrong.example/v1"
    with pytest.raises(ValueError):
        llm_service.complete_json(config, [])
    config.base_url = expected
    config.provider_id = None
    with pytest.raises(ValueError):
        llm_service.complete_json(config, [])
    assert len(sent) == 1


def test_operator_restricts_providers_and_enables_own_model(monkeypatch):
    config = _config(available_providers()[0])
    monkeypatch.setattr(settings, "AI_ALLOWED_ORIGINS", ["https://approved.example/v1"])
    monkeypatch.setattr(settings, "AI_LOCAL_ORIGINS", ["http://model.example:11434/v1"])
    with pytest.raises(ValueError):
        llm_service._build_client(config)
    local = resolve_provider("local_llm", "http://model.example:11434/v1", "model:1")
    config = _config(local, "model:1")
    config.api_key = None
    sent = _transport(monkeypatch, {"test": 42})
    llm_service.complete(config, [{"role": "user", "content": "Teste"}])
    assert len(sent) == 1 and sent[0].url.host == "model.example"
    config.api_key = "invalid-ciphertext"
    with pytest.raises(ValueError):
        llm_service._build_client(config)
    assert len(sent) == 1


@pytest.mark.parametrize("extension", ["pdf", "png"])
@pytest.mark.parametrize("template", [None, 'JSON {"markers": []} {text}', 'JSON {"markers": []}'])
def test_llm_pdf_image_and_literal_json(monkeypatch, tmp_path, template, extension):
    config = _config(available_providers()[0])
    config.clinical_system_prompt = template
    path = tmp_path / f"report.{extension}"
    if extension == "pdf":
        monkeypatch.setattr(llm_service, "document_text", lambda _: "Laudo de teste")
    else:
        Image.new("RGB", (20, 20), "white").save(path)
    sent = _transport(monkeypatch, {"markers": [{"name": "A", "value": 1, "unit": None}]})
    result = llm_service.extract_clinical_document(str(path), config)
    assert result["engine"] == "llm" and result["markers"][0]["unit"] == ""
    assert len(sent) == 1
    system, document = json.loads(sent[0].content)["messages"]
    assert system["role"] == "system" and "Laudo de teste" not in system["content"]
    output = document["content"]
    if extension == "pdf":
        assert output.count("Laudo de teste") == 1 and '"markers"' in system["content"] + output
    else:
        assert output[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_scanned_pdf_and_image_use_ocr(monkeypatch, tmp_path):
    fake_ocr = Mock(return_value="Glicemia 90")
    monkeypatch.setattr(cv_service, "_ocr", fake_ocr)
    for extension in ("pdf", "png"):
        path = tmp_path / f"report.{extension}"
        Image.new("RGB", (60, 80), "white").save(path)
        result = cv_service.extract_clinical_document(str(path))
        assert result["status"] == "extracted"
        assert result["markers"][0]["value"] == "90"
    assert fake_ocr.call_count == 2
    monkeypatch.setattr(cv_service, "_ocr", Mock(side_effect=TimeoutError))
    assert cv_service.extract_clinical_document(str(path))["status"] == "manual_review_required"


@pytest.mark.parametrize("bad_result", [{}, {"markers": []}, {"markers": [{"name": "A", "value": None}]}])
def test_llm_bad_response_falls_back_with_visible_reason(monkeypatch, db_session, test_user, bad_result):
    config = _config(available_providers()[0])
    config.user_id = test_user.id
    db_session.add(config)
    db_session.commit()
    monkeypatch.setattr(llm_service, "document_text", lambda _: "Teste")
    monkeypatch.setattr(cv_service, "document_text", lambda _: "Sem marcadores")
    sent = _transport(monkeypatch, bad_result)
    result, engine = ai_factory.extract_clinical_document(test_user.id, "fake.pdf", db_session)
    assert len(sent) == 1 and engine == EngineMode.LOCAL
    assert result["requested_engine"] == "llm" and result["engine"] == "local_cv"
    assert result["status"] == "manual_review_required" and "local" in result["fallback_reason"]


def test_unreadable_key_must_be_renewed(client, auth_headers, db_session, test_user):
    config = _config(available_providers()[0])
    config.user_id = test_user.id
    config.api_key = "bad-fixture"
    db_session.add(config)
    db_session.commit()
    public = client.get(CONFIG + "active", headers=auth_headers).json()
    assert public["requires_review"] and not public["has_api_key"]
    assert client.post(CONFIG, headers=auth_headers, json={**CLOUD, "api_key": None}).status_code == 422
    restored = client.post(CONFIG, headers=auth_headers, json=CLOUD)
    assert restored.status_code == 201 and not restored.json()["requires_review"]


def test_photo_result_cannot_change_measurements_or_status(monkeypatch, tmp_path):
    config = _config(available_providers()[0])
    path = tmp_path / "photo.png"
    Image.new("RGB", (50, 50), "gray").save(path)
    sent = _transport(monkeypatch, {
        "summary": "Imagem frontal.", "weight_kg": 70, "risk_level": "high", "status": "error",
        "unknown_field": "unexpected",
    })
    result = llm_service.analyze_physical_photo(str(path), config)
    assert len(sent) == 1
    assert result == {"summary": "Imagem frontal.", "engine": "llm", "status": "extracted", "model": config.model_name}


def test_mixed_pdf_only_uses_ocr_for_scanned_page(monkeypatch, tmp_path):
    import pdfplumber

    text, scan = Mock(), Mock(width=80, height=60)
    text.extract_text.return_value = "Glicemia 85"
    scan.extract_text.return_value = ""
    scan.to_image.return_value.original = Image.new("RGB", (80, 60))
    monkeypatch.setattr(pdfplumber, "open", lambda _: nullcontext(Mock(pages=[text, scan])))
    fake_ocr = Mock(return_value="Triglicerídeos 99")
    monkeypatch.setattr(cv_service, "_ocr", fake_ocr)
    path = str(tmp_path / "mixed.pdf")
    data = cv_service.extract_clinical_document(path)
    assert [m["value"] for m in data["markers"]] == ["85", "99"]
    text.to_image.assert_not_called()
    monkeypatch.setattr(settings, "MAX_PDF_PAGES", 1)
    assert cv_service.extract_clinical_document(path)["status"] == "manual_review_required"
    fake_ocr.assert_called_once()


def test_chat_limits_context_and_reports_provider_timeout(client, auth_headers, test_user, monkeypatch):
    assert client.post(CONFIG, headers=auth_headers, json=CLOUD).status_code == 201
    complete = Mock(return_value="Resposta de teste")
    monkeypatch.setattr(llm_service, "complete", complete)
    url = "/api/v1/assistant/chat"
    payload = {"message": "Meu histórico"}
    response = client.post(url, headers=auth_headers, json=payload).json()
    assert response["engine"] == "llm" and response["reply"] == "Resposta de teste"
    messages = json.dumps(complete.call_args.args[1], ensure_ascii=False)
    assert test_user.name not in messages and test_user.email not in messages
    complete.side_effect = TimeoutError("detalhe privado")
    fallback = client.post(url, headers=auth_headers, json=payload)
    assert fallback.json()["engine"] == "local" and fallback.json()["fallback_reason"]
    assert "detalhe privado" not in fallback.text


def test_waiting_job_never_follows_a_provider_change(db_session, monkeypatch):
    config = ApiConfiguration(id=1, user_id=1, engine_mode=EngineMode.LLM,
                              model_name="gpt-test", provider_id="openai",
                              base_url="https://api.openai.com/v1")
    monkeypatch.setattr(ai_factory, "active_config", lambda *_: config)
    db_session.info["provider_scope"] = ai_factory.provider_scope(config)
    config.base_url = "https://other.invalid/v1"
    remote = Mock()
    local = Mock(return_value={"status": "completed"})
    data, engine = ai_factory._run(1, "fixture", db_session, local, remote)
    assert "alterada" in data["fallback_reason"] and engine == EngineMode.LOCAL
    remote.assert_not_called()
    local.assert_called_once_with("fixture")
