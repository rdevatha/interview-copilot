import pytest

from app.db import keys


@pytest.fixture
def setup_user_and_plan(repo):
    """Create test user, org, and plan in DynamoDB."""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()
    repo.put("SESSION-PREP", {
        "PK": keys.pk_org("test-org-id"),
        "SK": keys.sk_org_meta(),
        "id": "test-org-id",
        "name": "Test Org",
        "plan": "free",
        "created_at": now,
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
        "created_at": now,
    }, condition=None)
    repo.put("SESSION-PREP", {
        "PK": keys.pk_org("test-org-id"),
        "SK": keys.sk_plan("test-plan-id"),
        "GSI1PK": keys.gsi1pk_user("test-user-id"),
        "id": "test-plan-id",
        "org_id": "test-org-id",
        "creator_id": "test-user-id",
        "title": "Test Plan",
        "role_title": "Backend Engineer",
        "job_description": "Build APIs",
        "framework_id": "",
        "status": "active",
        "total_time_minutes": 60,
        "created_at": now,
        "updated_at": now,
    }, condition=None)


def test_create_session(authed_client, setup_user_and_plan):
    response = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Jane Doe",
        "candidate_email": "jane@example.com",
    })
    assert response.status_code == 201
    data = response.json()
    assert data["candidate_name"] == "Jane Doe"
    assert data["status"] == "created"
    assert data["plan_id"] == "test-plan-id"
    assert data["org_id"] == "test-org-id"


def test_list_sessions(authed_client, setup_user_and_plan):
    authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Candidate 1",
    })
    authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Candidate 2",
    })
    response = authed_client.get("/api/sessions")
    assert response.status_code == 200
    assert len(response.json()["items"]) == 2


def test_get_session(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Get Me",
    })
    session_id = create_resp.json()["id"]

    response = authed_client.get(f"/api/sessions/{session_id}")
    assert response.status_code == 200
    assert response.json()["candidate_name"] == "Get Me"


def test_start_session(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Start Me",
    })
    session_id = create_resp.json()["id"]

    response = authed_client.post(f"/api/sessions/{session_id}/start")
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == session_id
    assert len(data["upload_urls"]) == 10

    # Verify session is now live
    get_resp = authed_client.get(f"/api/sessions/{session_id}")
    assert get_resp.json()["status"] == "live"


def test_end_session(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "End Me",
    })
    session_id = create_resp.json()["id"]

    # Start first
    authed_client.post(f"/api/sessions/{session_id}/start")

    # Then end
    response = authed_client.post(f"/api/sessions/{session_id}/end")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"
    assert data["ended_at"] is not None


def test_cannot_start_already_live_session(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Double Start",
    })
    session_id = create_resp.json()["id"]

    authed_client.post(f"/api/sessions/{session_id}/start")
    response = authed_client.post(f"/api/sessions/{session_id}/start")
    assert response.status_code == 422  # ValidationError


def test_cannot_end_created_session(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Skip Start",
    })
    session_id = create_resp.json()["id"]

    response = authed_client.post(f"/api/sessions/{session_id}/end")
    assert response.status_code == 422


def test_upload_chunk(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Chunk Test",
    })
    session_id = create_resp.json()["id"]
    authed_client.post(f"/api/sessions/{session_id}/start")

    response = authed_client.post(
        f"/api/sessions/{session_id}/upload-chunk",
        params={"chunk_index": 5},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["chunk_index"] == 5
    assert "upload_url" in data


def test_get_transcript_empty(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Transcript Test",
    })
    session_id = create_resp.json()["id"]

    response = authed_client.get(f"/api/sessions/{session_id}/transcript")
    assert response.status_code == 200
    data = response.json()
    assert data["total_segments"] == 0
    assert data["segments"] == []


def test_get_transcript_with_segments(authed_client, setup_user_and_plan, repo, settings):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Transcript Test",
    })
    session_id = create_resp.json()["id"]

    # Add transcript segments directly via service
    from app.sessions.service import SessionService
    service = SessionService(repo, settings)
    service.add_transcript_segment(
        session_id=session_id,
        speaker="interviewer",
        text="Tell me about yourself.",
        start_time="00:00:10",
        end_time="00:00:15",
    )
    service.add_transcript_segment(
        session_id=session_id,
        speaker="candidate",
        text="I have 5 years of experience in backend development.",
        start_time="00:00:16",
        end_time="00:00:25",
    )

    response = authed_client.get(f"/api/sessions/{session_id}/transcript")
    assert response.status_code == 200
    data = response.json()
    assert data["total_segments"] == 2
    assert data["segments"][0]["speaker"] == "interviewer"
    assert data["segments"][1]["speaker"] == "candidate"


def test_get_transcript_tolerates_malformed_segment_values(
    authed_client,
    setup_user_and_plan,
    repo,
):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Transcript Malformed",
    })
    session_id = create_resp.json()["id"]

    repo.put("SESSION-HISTORY", {
        "PK": keys.pk_transcript(session_id),
        "SK": keys.sk_transcript("2026-02-13T00:00:00Z"),
        "speaker": "interviewer",
        "text": "Tell me about your architecture choices.",
        "start_time": 12,
        "end_time": 30,
        "confidence": "",
        "is_final": "true",
    }, condition=None)

    response = authed_client.get(f"/api/sessions/{session_id}/transcript")
    assert response.status_code == 200
    data = response.json()
    assert data["total_segments"] == 1
    assert data["segments"][0]["confidence"] == 1.0
    assert data["segments"][0]["is_final"] is True


def test_get_recording(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Recording Test",
    })
    session_id = create_resp.json()["id"]
    authed_client.post(f"/api/sessions/{session_id}/start")

    response = authed_client.get(f"/api/sessions/{session_id}/recording")
    assert response.status_code == 200
    assert "recording_url" in response.json()


def test_get_playback(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Playback Test",
    })
    session_id = create_resp.json()["id"]

    response = authed_client.get(f"/api/sessions/{session_id}/playback")
    assert response.status_code == 200
    data = response.json()
    assert "transcript" in data


def test_get_nonexistent_session(authed_client, setup_user_and_plan):
    response = authed_client.get("/api/sessions/nonexistent")
    assert response.status_code == 404


def test_ws_url_uses_configured_agentcore_endpoint(
    authed_client, setup_user_and_plan, monkeypatch
):
    from app import config as app_config
    from app.config import Settings

    previous_settings = app_config._settings
    app_config._settings = Settings(
        env="local",
        aws_region="us-east-1",
        session_prep_table="SESSION-PREP",
        session_history_table="SESSION-HISTORY",
        local_auth_secret="test-secret",
        agentcore_runtime_arn=(
            "arn:aws:bedrock-agentcore:us-east-1:123456789012:"
            "runtime/interviewpilot_copilot_dev"
        ),
        agentcore_endpoint="copilot_dev",
    )

    captured: dict[str, str | int | None] = {}

    def _mock_presigned_url(
        _self,
        runtime_arn: str,
        session_id: str | None = None,
        endpoint_name: str | None = None,
        custom_headers=None,
        expires: int = 300,
    ) -> str:
        captured["runtime_arn"] = runtime_arn
        captured["session_id"] = session_id
        captured["endpoint_name"] = endpoint_name
        captured["expires"] = expires
        return "wss://example.com/ws"

    monkeypatch.setattr(
        "bedrock_agentcore.runtime.AgentCoreRuntimeClient.generate_presigned_url",
        _mock_presigned_url,
    )

    try:
        create_resp = authed_client.post("/api/sessions", json={
            "plan_id": "test-plan-id",
            "candidate_name": "WS URL Test",
        })
        session_id = create_resp.json()["id"]

        response = authed_client.post(f"/api/sessions/{session_id}/ws-url")
        assert response.status_code == 200
        data = response.json()
        assert data["ws_url"] == "wss://example.com/ws"
        assert captured["runtime_arn"] == app_config._settings.agentcore_runtime_arn
        assert captured["endpoint_name"] == "copilot_dev"
        assert captured["expires"] == 300
        assert isinstance(captured["session_id"], str)
        assert captured["session_id"].endswith(f"__{session_id}")
    finally:
        app_config._settings = previous_settings
