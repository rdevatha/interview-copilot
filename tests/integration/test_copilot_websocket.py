"""WebSocket copilot tests — now run against the AgentCore Runtime app.

The copilot WebSocket moved from the Lambda app (/ws/copilot/{session_id})
to the AgentCore container (/ws?session_id=xxx&token=yyy).
"""

from datetime import datetime, timezone

import pytest

from app.db import keys


def _receive_until_type(ws, expected_type: str, max_messages: int = 4):
    last = None
    for _ in range(max_messages):
        data = ws.receive_json()
        last = data
        if data.get("type") == expected_type:
            return data
    return last


@pytest.fixture
def setup_live_session(repo):
    """Create user, org, plan, and a live session in DynamoDB."""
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
    # Add a question
    repo.put("SESSION-PREP", {
        "PK": keys.pk_org("test-org-id"),
        "SK": keys.sk_question("q1"),
        "id": "q1",
        "org_id": "test-org-id",
        "plan_id": "test-plan-id",
        "question": "Tell me about distributed systems.",
        "category": "technical",
        "difficulty": "hard",
        "competency": "Technical Depth",
        "created_at": now,
    }, condition=None)
    # Create a live session
    repo.put("SESSION-HISTORY", {
        "PK": keys.pk_session_org("test-org-id"),
        "SK": keys.sk_session("live-session-id"),
        "GSI1PK": keys.gsi1pk_plan("test-plan-id"),
        "id": "live-session-id",
        "org_id": "test-org-id",
        "plan_id": "test-plan-id",
        "candidate_name": "Jane Doe",
        "candidate_email": "jane@example.com",
        "status": "live",
        "host_user_id": "test-user-id",
        "scheduled_at": "",
        "started_at": now,
        "ended_at": "",
        "duration_minutes": 0,
        "recording_s3_key": "",
        "transcript_s3_key": "",
        "created_at": now,
    }, condition=None)
    return "live-session-id"


@pytest.fixture
def setup_completed_session(repo, setup_live_session):
    """Create a completed (not live) session."""
    now = datetime.now(timezone.utc).isoformat()
    repo.put("SESSION-HISTORY", {
        "PK": keys.pk_session_org("test-org-id"),
        "SK": keys.sk_session("completed-session-id"),
        "GSI1PK": keys.gsi1pk_plan("test-plan-id"),
        "id": "completed-session-id",
        "org_id": "test-org-id",
        "plan_id": "test-plan-id",
        "candidate_name": "John Doe",
        "candidate_email": "john@example.com",
        "status": "completed",
        "host_user_id": "test-user-id",
        "scheduled_at": "",
        "started_at": now,
        "ended_at": now,
        "duration_minutes": 30,
        "recording_s3_key": "",
        "transcript_s3_key": "",
        "created_at": now,
    }, condition=None)
    return "completed-session-id"


def test_copilot_ws_connect_success(agentcore_client, auth_token, setup_live_session):
    session_id = setup_live_session
    with agentcore_client.websocket_connect(f"/ws?session_id={session_id}&token={auth_token}") as ws:
        # Should receive initial progress message
        data = ws.receive_json()
        assert data["type"] == "progress"
        assert "connected" in data["message"].lower() or "listening" in data["message"].lower()


def test_copilot_ws_auth_failure(agentcore_client, setup_live_session):
    session_id = setup_live_session
    with pytest.raises(Exception):
        with agentcore_client.websocket_connect(f"/ws?session_id={session_id}&token=invalid-token") as ws:
            ws.receive_json()


def test_copilot_ws_session_not_found(agentcore_client, auth_token, setup_live_session):
    with agentcore_client.websocket_connect(f"/ws?session_id=nonexistent&token={auth_token}") as ws:
        data = ws.receive_json()
        assert data["type"] == "error"
        assert data["code"] == "session_not_found"


def test_copilot_ws_session_not_live(agentcore_client, auth_token, setup_completed_session):
    session_id = setup_completed_session
    with agentcore_client.websocket_connect(f"/ws?session_id={session_id}&token={auth_token}") as ws:
        data = ws.receive_json()
        assert data["type"] == "error"
        assert data["code"] == "session_not_live"


def test_copilot_ws_send_transcript(agentcore_client, auth_token, setup_live_session):
    session_id = setup_live_session
    with agentcore_client.websocket_connect(f"/ws?session_id={session_id}&token={auth_token}") as ws:
        # Receive initial progress
        ws.receive_json()

        # Send a transcript segment
        ws.send_json({
            "type": "transcript",
            "speaker": "interviewer",
            "text": "Tell me about your experience with distributed systems.",
            "start_time": "00:01:00",
            "end_time": "00:01:10",
        })

        # Send another
        ws.send_json({
            "type": "transcript",
            "speaker": "candidate",
            "text": "I worked on a microservices architecture handling 10k RPS.",
            "start_time": "00:01:10",
            "end_time": "00:01:30",
        })


def test_copilot_ws_request_suggestion(agentcore_client, auth_token, setup_live_session):
    session_id = setup_live_session
    with agentcore_client.websocket_connect(f"/ws?session_id={session_id}&token={auth_token}") as ws:
        # Receive initial progress
        ws.receive_json()

        # Add transcript context
        ws.send_json({
            "type": "transcript",
            "speaker": "candidate",
            "text": "I designed a service handling high throughput with eventual consistency.",
            "start_time": "00:02:00",
            "end_time": "00:02:30",
        })

        # Request a suggestion explicitly
        ws.send_json({
            "type": "action",
            "action": "request_suggestion",
        })

        # Should receive a suggestion (mock response)
        data = ws.receive_json()
        assert data["type"] == "suggestion"
        assert data["suggestion_type"] in ("next_question", "follow_up_probe", "eval_signal")
        assert "content" in data


def test_copilot_ws_mark_asked(agentcore_client, auth_token, setup_live_session):
    session_id = setup_live_session
    with agentcore_client.websocket_connect(f"/ws?session_id={session_id}&token={auth_token}") as ws:
        # Receive initial progress
        ws.receive_json()

        # Mark a question as asked
        ws.send_json({
            "type": "action",
            "action": "mark_asked",
            "payload": {
                "question": "Tell me about distributed systems.",
                "competency": "Technical Depth",
            },
        })

        # Should receive progress update
        data = _receive_until_type(ws, "progress")
        assert data["type"] == "progress"
        assert data["questions_asked"] == 1
        assert "Technical Depth" in data["competencies_covered"]


def test_copilot_ws_invalid_json(agentcore_client, auth_token, setup_live_session):
    session_id = setup_live_session
    with agentcore_client.websocket_connect(f"/ws?session_id={session_id}&token={auth_token}") as ws:
        # Receive initial progress
        ws.receive_json()

        # Send invalid JSON
        ws.send_text("not json")

        data = _receive_until_type(ws, "error")
        assert data["type"] == "error"
        assert data["code"] == "invalid_json"


def test_copilot_ws_unknown_type(agentcore_client, auth_token, setup_live_session):
    session_id = setup_live_session
    with agentcore_client.websocket_connect(f"/ws?session_id={session_id}&token={auth_token}") as ws:
        # Receive initial progress
        ws.receive_json()

        ws.send_json({"type": "foobar"})

        data = _receive_until_type(ws, "error")
        assert data["type"] == "error"
        assert data["code"] == "unknown_type"
