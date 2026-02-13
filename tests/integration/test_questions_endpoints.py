import pytest

from app.db import keys


@pytest.fixture
def setup_user(repo):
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


def test_create_question(authed_client, setup_user):
    response = authed_client.post("/api/questions", json={
        "question": "Tell me about a challenging project",
        "category": "behavioral",
        "difficulty": "medium",
        "tags": ["leadership", "impact"],
    })
    assert response.status_code == 201
    data = response.json()
    assert data["question"] == "Tell me about a challenging project"
    assert data["category"] == "behavioral"
    assert data["tags"] == ["leadership", "impact"]


def test_list_questions(authed_client, setup_user):
    authed_client.post("/api/questions", json={"question": "Q1", "category": "technical"})
    authed_client.post("/api/questions", json={"question": "Q2", "category": "behavioral"})

    response = authed_client.get("/api/questions")
    assert response.status_code == 200
    assert len(response.json()["items"]) == 2


def test_update_question(authed_client, setup_user):
    create_resp = authed_client.post("/api/questions", json={"question": "Old", "category": "technical"})
    qid = create_resp.json()["id"]

    response = authed_client.put(f"/api/questions/{qid}", json={"question": "New"})
    assert response.status_code == 200
    assert response.json()["question"] == "New"


def test_delete_question(authed_client, setup_user):
    create_resp = authed_client.post("/api/questions", json={"question": "Delete me", "category": "technical"})
    qid = create_resp.json()["id"]

    response = authed_client.delete(f"/api/questions/{qid}")
    assert response.status_code == 204

    get_resp = authed_client.get(f"/api/questions/{qid}")
    assert get_resp.status_code == 404


def test_list_questions_filter_by_plan_id(authed_client, setup_user):
    authed_client.post(
        "/api/questions",
        json={"question": "Plan A question", "category": "technical", "plan_id": "plan-a"},
    )
    authed_client.post(
        "/api/questions",
        json={"question": "Plan B question", "category": "technical", "plan_id": "plan-b"},
    )

    response = authed_client.get("/api/questions", params={"plan_id": "plan-a"})
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["question"] == "Plan A question"
    assert items[0]["plan_id"] == "plan-a"
