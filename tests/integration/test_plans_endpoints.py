import pytest

from app.db import keys


@pytest.fixture
def setup_user(repo, settings):
    """Create a test user and org in DynamoDB so auth + /me work."""
    from datetime import datetime, timezone
    repo.put("SESSION-PREP", {
        "PK": keys.pk_org("test-org-id"),
        "SK": keys.sk_org_meta(),
        "id": "test-org-id",
        "name": "Test Org",
        "plan": "free",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }, condition=None)
    repo.put("SESSION-PREP", {
        "PK": keys.pk_user("test-user-id"),
        "SK": keys.sk_user_profile(),
        "GSI1PK": keys.gsi1pk_email("test@example.com"),
        "id": "test-user-id",
        "email": "test@example.com",
        "name": "Test User",
        "role": "admin",
        "org_id": "test-org-id",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }, condition=None)


def test_create_plan(authed_client, setup_user):
    response = authed_client.post("/api/plans", json={
        "title": "Senior Backend Engineer",
        "role_title": "Senior Backend Engineer",
        "job_description": "We need a backend engineer with Python experience",
        "total_time_minutes": 60,
    })
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Senior Backend Engineer"
    assert data["status"] == "draft"
    assert data["org_id"] == "test-org-id"


def test_list_plans(authed_client, setup_user):
    authed_client.post("/api/plans", json={"title": "Plan 1", "role_title": "Role 1"})
    authed_client.post("/api/plans", json={"title": "Plan 2", "role_title": "Role 2"})

    response = authed_client.get("/api/plans")
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 2


def test_get_plan(authed_client, setup_user):
    create_resp = authed_client.post("/api/plans", json={"title": "Get Me", "role_title": "Test"})
    plan_id = create_resp.json()["id"]

    response = authed_client.get(f"/api/plans/{plan_id}")
    assert response.status_code == 200
    assert response.json()["title"] == "Get Me"


def test_update_plan(authed_client, setup_user):
    create_resp = authed_client.post("/api/plans", json={"title": "Original", "role_title": "Test"})
    plan_id = create_resp.json()["id"]

    response = authed_client.put(f"/api/plans/{plan_id}", json={"title": "Updated"})
    assert response.status_code == 200
    assert response.json()["title"] == "Updated"


def test_delete_plan(authed_client, setup_user):
    create_resp = authed_client.post("/api/plans", json={"title": "Delete Me", "role_title": "Test"})
    plan_id = create_resp.json()["id"]

    response = authed_client.delete(f"/api/plans/{plan_id}")
    assert response.status_code == 204

    # Should still exist but archived
    get_resp = authed_client.get(f"/api/plans/{plan_id}")
    assert get_resp.json()["status"] == "archived"


def test_get_nonexistent_plan(authed_client, setup_user):
    response = authed_client.get("/api/plans/nonexistent")
    assert response.status_code == 404


def test_generate_questions_alias_route(authed_client, setup_user):
    create_resp = authed_client.post(
        "/api/plans",
        json={"title": "Gen Plan", "role_title": "Backend Engineer"},
    )
    plan_id = create_resp.json()["id"]

    response = authed_client.post(f"/api/plans/{plan_id}/generate-questions")
    assert response.status_code == 200
    data = response.json()
    assert "task_id" in data

    task_resp = authed_client.get(f"/api/tasks/{data['task_id']}")
    assert task_resp.status_code == 200
    assert task_resp.json()["status"] in {"pending", "running", "completed", "failed"}
