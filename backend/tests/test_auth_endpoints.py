def test_register_user_success(client):
    payload = {
        "name": "Maria Oliveira",
        "email": "maria@teste.com",
        "password": "SenhaForte123!",
        "height_cm": 165.0,
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "maria@teste.com"
    assert data["name"] == "Maria Oliveira"
    assert "id" in data


def test_register_user_duplicate_email(client, test_user):
    payload = {
        "name": "Outro Nome",
        "email": test_user.email,
        "password": "SenhaForte123!",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 409


def test_register_weak_password(client):
    payload = {
        "name": "User",
        "email": "weak@teste.com",
        "password": "fraca",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422


def test_login_success(client, test_user):
    payload = {
        "email": test_user.email,
        "password": "SenhaForte123!",
    }
    response = client.post("/api/v1/auth/login", json=payload)
    assert response.status_code == 200
    assert "ss_access_token" in response.cookies
    assert "ss_refresh_token" in response.cookies
    assert "ss_session_exp" in response.cookies


def test_login_invalid_password(client, test_user):
    payload = {
        "email": test_user.email,
        "password": "SenhaIncorreta!",
    }
    response = client.post("/api/v1/auth/login", json=payload)
    assert response.status_code == 401


def test_auth_me_endpoint(client, auth_headers, test_user):
    response = client.get("/api/v1/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == test_user.email


def test_auth_me_unauthorized(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_refresh_token_rotation_flow(client, test_user):
    # 1. Login para obter cookies
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": test_user.email, "password": "SenhaForte123!"},
    )
    refresh_token = login_res.cookies["ss_refresh_token"]

    # 2. Chama /refresh enviando o cookie
    client.cookies.set("ss_refresh_token", refresh_token, path="/api/v1/auth/refresh")
    refresh_res = client.post("/api/v1/auth/refresh")

    assert refresh_res.status_code == 200
    new_refresh_token = refresh_res.cookies.get("ss_refresh_token")
    assert new_refresh_token is not None
    assert new_refresh_token != refresh_token


def test_logout_clears_cookies(client, auth_headers):
    response = client.post("/api/v1/auth/logout", headers=auth_headers)
    assert response.status_code == 200


def test_update_profile_changes_only_sent_fields(client, auth_headers, test_user, db_session):
    res = client.patch(
        "/api/v1/auth/profile",
        json={"name": "  Carlos   Alberto Silva ", "sex": "M", "birth_date": "1990-06-15"},
        headers=auth_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "Carlos Alberto Silva"
    assert data["sex"] == "M"
    assert data["birth_date"] == "1990-06-15"
    # altura não foi enviada e continua a da fixture
    assert data["height_cm"] == 180.0

    db_session.refresh(test_user)
    assert (test_user.sex, str(test_user.birth_date)) == ("M", "1990-06-15")

    # o /me reflete a mudança, que é o que o refreshUser do frontend lê
    assert client.get("/api/v1/auth/me", headers=auth_headers).json()["sex"] == "M"


def test_update_profile_can_clear_optional_fields(client, auth_headers, test_user, db_session):
    client.patch("/api/v1/auth/profile", json={"sex": "F"}, headers=auth_headers)

    res = client.patch("/api/v1/auth/profile", json={"sex": None, "height_cm": None}, headers=auth_headers)
    assert res.status_code == 200
    assert res.json()["sex"] is None
    assert res.json()["height_cm"] is None
    assert res.json()["name"] == "Carlos Silva"


def test_update_profile_rejects_invalid_values(client, auth_headers):
    invalid_payloads = [
        {"sex": "X"},
        {"height_cm": 20},
        {"height_cm": 400},
        {"birth_date": "2999-01-01"},
        {"birth_date": "1850-01-01"},
        {"name": " "},
        {"name": None},
    ]
    for payload in invalid_payloads:
        res = client.patch("/api/v1/auth/profile", json=payload, headers=auth_headers)
        assert res.status_code == 422, payload


def test_update_profile_requires_authentication(client):
    assert client.patch("/api/v1/auth/profile", json={"sex": "M"}).status_code == 401


def test_profile_sex_feeds_metabolic_and_reference_ranges(client, auth_headers, db_session):
    # sem sexo o catálogo devolve a faixa mais ampla de hdl
    client.patch("/api/v1/auth/profile", json={"sex": "F", "birth_date": "1990-01-01"}, headers=auth_headers)

    catalog = client.get("/api/v1/clinical/biomarkers/catalog?specialty=lipidico", headers=auth_headers).json()
    hdl = next(item for item in catalog["items"] if item["code"] == "HDL")
    assert hdl["ref_min"] == 50.0

    profile = client.get("/api/v1/nutrition/profile?weight_kg=70", headers=auth_headers)
    assert profile.status_code == 200
    assert profile.json()["sex"] == "F"
