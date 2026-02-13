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


def test_list_frameworks_includes_templates(authed_client, setup_user):
    response = authed_client.get("/api/frameworks")
    assert response.status_code == 200
    items = response.json()["items"]
    # Should include the 2 built-in templates
    template_names = [i["name"] for i in items if i["is_template"]]
    assert "Technical Interview" in template_names
    assert "Behavioral Interview" in template_names


def test_create_custom_framework(authed_client, setup_user):
    response = authed_client.post("/api/frameworks", json={
        "name": "Custom Framework",
        "type": "custom",
        "competencies": [
            {"name": "Problem Solving", "weight": 50, "description": "Analytical skills", "behavioral_anchors": {"1": "Poor", "5": "Excellent"}},
            {"name": "Communication", "weight": 50, "description": "Clear communication", "behavioral_anchors": {"1": "Unclear", "5": "Crystal clear"}},
        ],
    })
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Custom Framework"
    assert len(data["competencies"]) == 2
    assert data["is_template"] is False


def test_get_builtin_template(authed_client, setup_user):
    response = authed_client.get("/api/frameworks/tpl-technical")
    assert response.status_code == 200
    assert response.json()["name"] == "Technical Interview"


def test_update_custom_framework(authed_client, setup_user):
    create_resp = authed_client.post("/api/frameworks", json={
        "name": "Original",
        "type": "custom",
        "competencies": [{"name": "A", "weight": 100, "description": "Test"}],
    })
    fw_id = create_resp.json()["id"]

    response = authed_client.put(f"/api/frameworks/{fw_id}", json={"name": "Updated"})
    assert response.status_code == 200
    assert response.json()["name"] == "Updated"
