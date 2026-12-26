import io
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from botocore.exceptions import ClientError
from PIL import Image

from app.core.security import create_short_access_token, hash_password
from app.db.models import User
from app.services import storage
from app.services.storage import LocalStorage, S3Storage


class FakeS3Client:
    """Dublê em memória do cliente boto3, com a mesma assinatura dos métodos usados."""

    def __init__(self):
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.presign_calls: list[dict] = []

    def put_object(self, Bucket, Key, Body, ContentType, CacheControl):
        assert CacheControl == "no-store"
        self.objects[(Bucket, Key)] = (Body, ContentType)

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)][0])}

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")
        return {}

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        self.presign_calls.append({"operation": operation, **Params, "ExpiresIn": ExpiresIn})
        return f"https://bucket.example/{Params['Key']}?X-Amz-Expires={ExpiresIn}&X-Amz-Signature=fake"


@pytest.fixture(autouse=True)
def _restore_storage():
    yield
    # cada teste escolhe o backend; o próximo volta ao padrão da configuração
    storage.set_storage(None)


@pytest.fixture
def local_backend(tmp_path) -> LocalStorage:
    backend = LocalStorage(tmp_path)
    storage.set_storage(backend)
    return backend


@pytest.fixture
def s3_backend() -> S3Storage:
    backend = S3Storage(bucket="saude-test", key_prefix="prod", presign_expire_seconds=90, client=FakeS3Client())
    storage.set_storage(backend)
    return backend


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), color=(20, 120, 90)).save(buffer, format="PNG")
    return buffer.getvalue()


def _other_user(db_session) -> tuple[User, dict]:
    other = User(name="Outra Pessoa", email="outra@exemplo.com", hashed_password=hash_password("SenhaForte123!"))
    db_session.add(other)
    db_session.commit()
    headers = {"Cookie": f"ss_access_token={create_short_access_token(other.email)}; ss_session_exp=9999999999"}
    return other, headers


def test_local_storage_roundtrip_and_traversal_guard(tmp_path):
    backend = LocalStorage(tmp_path)
    backend.save("clinical/7/laudo.pdf", b"%PDF-conteudo", "application/pdf")

    assert backend.exists("clinical/7/laudo.pdf")
    assert backend.read("clinical/7/laudo.pdf") == b"%PDF-conteudo"
    assert backend.presigned_url("clinical/7/laudo.pdf") is None
    with backend.local_copy("clinical/7/laudo.pdf") as path:
        # backend local entrega o próprio arquivo, sem cópia
        assert path == (tmp_path / "clinical/7/laudo.pdf").resolve()

    backend.delete("clinical/7/laudo.pdf")
    assert not backend.exists("clinical/7/laudo.pdf")
    # remover de novo não é erro
    backend.delete("clinical/7/laudo.pdf")

    with pytest.raises(ValueError):
        backend.path_for("../fora.txt")


def test_s3_storage_uses_prefixed_keys_and_content_type():
    client = FakeS3Client()
    backend = S3Storage(bucket="saude-test", key_prefix="/prod/", client=client)

    backend.save("physical/3/foto.png", b"png-bytes", "image/png")
    assert client.objects == {("saude-test", "prod/physical/3/foto.png"): (b"png-bytes", "image/png")}

    assert backend.exists("physical/3/foto.png") is True
    assert backend.exists("physical/3/outra.png") is False
    assert backend.read("physical/3/foto.png") == b"png-bytes"

    with pytest.raises(ValueError):
        backend.key_for("physical/../../segredo")

    backend.delete("physical/3/foto.png")
    assert client.objects == {}


def test_s3_local_copy_downloads_to_temp_file_and_cleans_up():
    backend = S3Storage(bucket="saude-test", client=FakeS3Client())
    backend.save("clinical/3/laudo.pdf", b"%PDF-1.4 dados", "application/pdf")

    with backend.local_copy("clinical/3/laudo.pdf") as path:
        assert path.suffix == ".pdf"
        assert path.read_bytes() == b"%PDF-1.4 dados"
        kept = Path(path)
    assert not kept.exists()


def test_s3_exists_propagates_errors_other_than_not_found():
    class DeniedClient(FakeS3Client):
        def head_object(self, Bucket, Key):
            raise ClientError({"Error": {"Code": "403", "Message": "Forbidden"}}, "HeadObject")

    backend = S3Storage(bucket="saude-test", client=DeniedClient())
    # erro de permissão não pode ser confundido com arquivo inexistente
    with pytest.raises(ClientError):
        backend.exists("physical/3/foto.png")


def test_real_boto3_presigned_url_is_short_lived_and_signed():
    # assinatura é feita localmente pelo boto3, sem rede
    backend = S3Storage(
        bucket="saude-uploads",
        endpoint_url="https://conta-exemplo.r2.cloudflarestorage.com",
        region="auto",
        access_key_id="AKIAEXEMPLO",
        secret_access_key="segredo-de-teste",
        key_prefix="prod",
        presign_expire_seconds=120,
    )
    url = backend.presigned_url("physical/7/foto.png")
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc.endswith("r2.cloudflarestorage.com")
    assert parsed.path.endswith("/prod/physical/7/foto.png")
    assert query["X-Amz-Expires"] == ["120"]
    assert query["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert "X-Amz-Signature" in query
    # a credencial secreta nunca aparece na url
    assert "segredo-de-teste" not in url


def test_backend_selection_from_settings(monkeypatch, tmp_path):
    from app.config import settings

    monkeypatch.setattr(settings, "STORAGE_BACKEND", "local")
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    storage.set_storage(None)
    assert isinstance(storage.get_storage(), LocalStorage)

    monkeypatch.setattr(settings, "STORAGE_BACKEND", "S3")
    monkeypatch.setattr(settings, "S3_BUCKET", "saude-uploads")
    monkeypatch.setattr(settings, "S3_ACCESS_KEY_ID", "AKIAEXEMPLO")
    monkeypatch.setattr(settings, "S3_SECRET_ACCESS_KEY", "segredo-de-teste")
    storage.set_storage(None)
    assert isinstance(storage.get_storage(), S3Storage)

    # s3 sem bucket falha na criação, não no primeiro upload
    monkeypatch.setattr(settings, "S3_BUCKET", "")
    storage.set_storage(None)
    with pytest.raises(ValueError, match="S3_BUCKET"):
        storage.get_storage()

    monkeypatch.setattr(settings, "STORAGE_BACKEND", "ftp")
    storage.set_storage(None)
    with pytest.raises(ValueError, match="STORAGE_BACKEND"):
        storage.get_storage()


def test_uploads_endpoint_serves_local_file_to_owner_only(client, auth_headers, test_user, db_session, local_backend):
    relative = f"physical/{test_user.id}/foto.png"
    local_backend.save(relative, _png_bytes(), "image/png")

    # caminho real de três segmentos: tipo/usuário/arquivo
    res = client.get(f"/uploads/{relative}", headers=auth_headers)
    assert res.status_code == 200
    assert res.content == _png_bytes()
    assert res.headers["content-type"] == "image/png"

    assert client.get(f"/uploads/{relative}").status_code == 401

    _, other_headers = _other_user(db_session)
    assert client.get(f"/uploads/{relative}", headers=other_headers).status_code == 403

    assert client.get(f"/uploads/physical/{test_user.id}/nao-existe.png", headers=auth_headers).status_code == 404
    # sem o dono no caminho não há como autorizar
    assert client.get("/uploads/physical/foto.png", headers=auth_headers).status_code == 400
    assert client.get(f"/uploads/a/b/{test_user.id}/foto.png", headers=auth_headers).status_code == 400
    assert client.get("/uploads/physical/abc/foto.png", headers=auth_headers).status_code == 400


def test_uploads_endpoint_keeps_private_files_separate_from_administration(client, test_user, db_session, local_backend):
    relative = f"clinical/{test_user.id}/laudo.png"
    local_backend.save(relative, _png_bytes(), "image/png")

    admin = User(name="Admin", email="admin@exemplo.com", hashed_password=hash_password("SenhaForte123!"), is_superadmin=True)
    db_session.add(admin)
    db_session.commit()
    admin_headers = {"Cookie": f"ss_access_token={create_short_access_token(admin.email)}; ss_session_exp=9999999999"}

    assert client.get(f"/uploads/{relative}", headers=admin_headers).status_code == 403


def test_uploads_endpoint_redirects_to_presigned_url_on_s3(client, auth_headers, test_user, db_session, s3_backend):
    relative = f"physical/{test_user.id}/foto.png"
    s3_backend.save(relative, _png_bytes(), "image/png")

    res = client.get(f"/uploads/{relative}", headers=auth_headers, follow_redirects=False)
    assert res.status_code == 307
    assert res.headers["location"] == f"https://bucket.example/prod/{relative}?X-Amz-Expires=90&X-Amz-Signature=fake"
    assert res.headers["cache-control"] == "no-store"
    assert s3_backend.client.presign_calls == [
        {"operation": "get_object", "Bucket": "saude-test", "Key": f"prod/{relative}", "ExpiresIn": 90}
    ]

    # sem autenticação ou sem ser o dono, nenhuma url é assinada
    assert client.get(f"/uploads/{relative}", follow_redirects=False).status_code == 401
    _, other_headers = _other_user(db_session)
    assert client.get(f"/uploads/{relative}", headers=other_headers, follow_redirects=False).status_code == 403
    assert len(s3_backend.client.presign_calls) == 1

    missing = client.get(f"/uploads/physical/{test_user.id}/sumiu.png", headers=auth_headers, follow_redirects=False)
    assert missing.status_code == 404
    assert len(s3_backend.client.presign_calls) == 1


def test_clinical_upload_on_s3_hands_a_local_temp_file_to_extraction(
    client, auth_headers, test_user, s3_backend, monkeypatch
):
    seen: dict = {}

    def fake_extract(user_id, absolute_path, db):
        path = Path(absolute_path)
        seen.update(path=path, existed=path.is_file(), content=path.read_bytes())
        return {"engine": "local_cv", "status": "completed", "markers": [
            {"name": "TSH", "value": 2.5, "unit": "mUI/L", "reference_range": "0,4 - 4,0", "status": "normal"},
        ]}, None

    monkeypatch.setattr("app.api.endpoints.clinical.ai_factory.extract_clinical_document", fake_extract)

    png = _png_bytes()
    res = client.post(
        "/api/v1/clinical/",
        data={"recorded_at": datetime.now(timezone.utc).isoformat()},
        files={"file": ("laudo.png", io.BytesIO(png), "image/png")},
        headers=auth_headers,
    )
    assert res.status_code == 201
    file_path = res.json()["file_path"]
    assert file_path.startswith(f"clinical/{test_user.id}/") and file_path.endswith(".png")

    # o objeto foi para o bucket com prefixo e tipo corretos
    assert s3_backend.client.objects[("saude-test", f"prod/{file_path}")] == (png, "image/png")
    # a extração recebeu um arquivo real em disco, removido depois do uso
    assert seen["existed"] is True and seen["content"] == png
    assert not seen["path"].exists()

    # remover o exame apaga o objeto do bucket
    assert client.delete(f"/api/v1/clinical/{res.json()['id']}", headers=auth_headers).status_code == 204
    assert s3_backend.client.objects == {}


def test_physical_upload_on_s3_runs_background_analysis_from_temp_copy(
    client, auth_headers, test_user, s3_backend, monkeypatch
):
    seen: dict = {}

    def fake_analyze(user_id, absolute_path, db):
        seen.update(existed=Path(absolute_path).is_file(), path=Path(absolute_path))
        return None

    monkeypatch.setattr("app.services.jobs.ai_factory.analyze_physical_photo", fake_analyze)

    res = client.post(
        "/api/v1/physical/",
        data={"recorded_at": datetime.now(timezone.utc).isoformat(), "weight_kg": 80.0},
        files={"photo": ("frente.png", io.BytesIO(_png_bytes()), "image/png")},
        headers=auth_headers,
    )
    assert res.status_code == 201
    photo_path = res.json()["photo_path"]
    assert ("saude-test", f"prod/{photo_path}") in s3_backend.client.objects

    # a tarefa de background rodou depois da resposta e leu a foto de um temporário
    assert seen["existed"] is True
    assert not seen["path"].exists()
