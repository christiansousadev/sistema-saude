"""Integração com o Compose de teste. Cria somente dados sintéticos em loopback."""
import io
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from PIL import Image


def check(response, expected=200):
    if response.status_code != expected:
        raise RuntimeError(f"{response.request.method} {response.request.url.path}: "
                           f"{response.status_code} em vez de {expected}, "
                           f"evento {response.headers.get('x-request-id')}")
    return response


def run():
    base = os.environ["E2E_API_URL"].rstrip("/")
    url = urlsplit(base)
    if (url.hostname not in {"127.0.0.1", "localhost"} or url.path != "/api/v1"
            or os.environ.get("POSTGRES_DB") != "saude_qa"):
        raise SystemExit("Requer a instalação local de QA com banco saude_qa")
    auth = {"email": f"{uuid4()}@example.org", "password": f"Qa7!{uuid4()}"}
    now = datetime.now(timezone.utc)
    day = now.date().isoformat()
    with httpx.Client(base_url=base, timeout=45, trust_env=False) as client:
        check(client.get(f"{url.scheme}://{url.netloc}/ready"))
        check(client.post("auth/register", json={"name": "Paciente sintético", **auth}), 201)
        check(client.post("auth/login", json=auth))
        check(client.post("auth/refresh"))

        # três entregas simultâneas, duas operações distintas
        def water(key):
            result = check(client.post("habits/water/increment", json={
                "increment_ml": 250, "request_id": key, "date": day,
            }))
            return result.json()["water_ml"]

        first, second = str(uuid4()), str(uuid4())
        with ThreadPoolExecutor(3) as pool:
            assert max(pool.map(water, [first, second, first])) == 500
        assert water(second) == 500
        print("Água concorrente e repetição confirmadas")

        png = io.BytesIO()
        Image.new("RGB", (64, 64), "white").save(png, format="PNG")
        picture = ("teste.png", png.getvalue(), "image/png")
        form = {"recorded_at": now.isoformat(), "local_date": day,
                "weight_kg": "70", "request_id": str(uuid4())}
        fields = ("photo", "photo_side", "photo_back")
        result = check(client.post("physical/", data=form, files=dict.fromkeys(fields, picture)), 201).json()
        assert check(client.post("physical/", data=form), 201).json()["id"] == result["id"]
        paths = [result[key + "_path"] for key in fields]
        exam = check(client.post("clinical/", data={"recorded_at": now.isoformat(),
                     "request_id": str(uuid4())}, files={"file": picture}), 201).json()
        paths.append(exam["file_path"])
        for path in paths:
            link = f"{url.scheme}://{url.netloc}/uploads/{path}"
            image = check(client.get(link))
            assert image.content == png.getvalue() and "no-store" in image.headers["cache-control"]
        archive = check(client.get("export/patient-data?include_files=true"))
        with zipfile.ZipFile(io.BytesIO(archive.content)) as data:
            assert data.testzip() is None
            for path in paths:
                assert data.read("anexos/" + path) == png.getvalue()
        assert client.post("auth/logout").is_success
        check(client.get(link), 401)
        check(client.post("auth/refresh"), 401)
        print("Sessão, anexos, repetição e exportação verificados")


if __name__ == "__main__":
    run()
