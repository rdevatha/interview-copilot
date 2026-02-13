from datetime import datetime, timezone

from app.db import keys


def _seed_local_user(client, email: str, password: str, name: str = "Seed User"):
    import hashlib

    now = datetime.now(timezone.utc).isoformat()
    org_id = "seed-org-id"
    user_id = "seed-user-id"
    table = client.app.state.dynamodb.Table("SESSION-PREP")

    table.put_item(Item={
        "PK": keys.pk_org(org_id),
        "SK": keys.sk_org_meta(),
        "id": org_id,
        "name": "Seed Org",
        "plan": "free",
        "created_at": now,
    })
    table.put_item(Item={
        "PK": keys.pk_user(user_id),
        "SK": keys.sk_user_profile(),
        "GSI1PK": keys.gsi1pk_email(email),
        "id": user_id,
        "email": email,
        "name": name,
        "role": "admin",
        "org_id": org_id,
        "password_hash": hashlib.sha256(password.encode()).hexdigest(),
        "created_at": now,
        "settings": {},
    })


def test_register_disabled(client):
    response = client.post("/api/auth/register", json={
        "email": "new@example.com",
        "password": "testpassword",
        "name": "New User",
        "org_name": "Test Org",
    })
    assert response.status_code == 403
    assert "disabled" in response.json()["detail"].lower()


def test_register_cognito_disabled(client):
    response = client.post("/api/auth/register/cognito", json={
        "email": "new@example.com",
        "name": "New User",
        "org_name": "Test Org",
    })
    assert response.status_code == 403
    assert "disabled" in response.json()["detail"].lower()


def test_login(client):
    _seed_local_user(client, "login@example.com", "mypassword", "Login User")
    response = client.post("/api/auth/login", json={
        "email": "login@example.com",
        "password": "mypassword",
    })
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_login_wrong_password(client):
    _seed_local_user(client, "wrongpw@example.com", "correct", "User")
    response = client.post("/api/auth/login", json={
        "email": "wrongpw@example.com",
        "password": "wrong",
    })
    assert response.status_code == 403


def test_refresh_token(client):
    _seed_local_user(client, "refresh@example.com", "pass", "User")
    login = client.post("/api/auth/login", json={
        "email": "refresh@example.com",
        "password": "pass",
    })
    refresh_token = login.json()["refresh_token"]
    response = client.post("/api/auth/refresh", json={
        "refresh_token": refresh_token,
    })
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_get_me_unauthenticated(client):
    response = client.get("/api/users/me")
    assert response.status_code == 401


def test_get_me_after_manual_user_seed(client):
    _seed_local_user(client, "me@example.com", "pass", "Me User")
    login = client.post("/api/auth/login", json={
        "email": "me@example.com",
        "password": "pass",
    })
    token = login.json()["access_token"]
    response = client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "me@example.com"
    assert data["name"] == "Me User"
    assert data["role"] == "admin"
