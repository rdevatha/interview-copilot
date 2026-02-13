import pytest

from app.db import keys


@pytest.fixture
def setup_user_and_plan(repo):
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


@pytest.fixture
def session_with_eval(authed_client, setup_user_and_plan, repo, settings):
    """Create a session and manually generate an evaluation."""
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Eval Candidate",
    })
    session_id = create_resp.json()["id"]

    # Add transcript segments
    from app.sessions.service import SessionService
    service = SessionService(repo, settings)
    service.add_transcript_segment(
        session_id=session_id,
        speaker="interviewer",
        text="Tell me about your experience.",
        start_time="00:00:10",
        end_time="00:00:15",
    )
    service.add_transcript_segment(
        session_id=session_id,
        speaker="candidate",
        text="I have worked on distributed systems for 5 years.",
        start_time="00:00:16",
        end_time="00:00:30",
    )

    # Create evaluation via service
    from app.evaluations.service import EvaluationService
    eval_service = EvaluationService(repo, settings)
    eval_service.create_from_pipeline(
        session_id=session_id,
        org_id="test-org-id",
        overall_score=4,
        recommendation="hire",
        competency_scores=[
            {"name": "Technical Depth", "score": 4, "strengths": ["Good examples"], "concerns": []},
        ],
        ai_summary="Strong candidate with solid technical background.",
        evidence_citations=[
            {"text": "distributed systems for 5 years", "competency": "Technical Depth", "signal": "positive"},
        ],
    )
    return session_id


def test_get_evaluation(authed_client, session_with_eval):
    session_id = session_with_eval
    response = authed_client.get(f"/api/sessions/{session_id}/evaluation")
    assert response.status_code == 200
    data = response.json()
    assert data["overall_score"] == 4
    assert data["recommendation"] == "hire"
    assert data["status"] == "draft"
    assert len(data["competency_scores"]) == 1


def test_get_evaluation_returns_latest_record(
    authed_client,
    setup_user_and_plan,
    repo,
):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Latest Eval",
    })
    session_id = create_resp.json()["id"]

    # Old evaluation
    repo.put("SESSION-HISTORY", {
        "PK": keys.pk_transcript(session_id),
        "SK": "EVAL#0001",
        "id": "0001",
        "session_id": session_id,
        "org_id": "test-org-id",
        "overall_score": 2,
        "recommendation": "no_hire",
        "competency_scores": [],
        "interviewer_notes": "",
        "ai_summary": "old",
        "evidence_citations": [],
        "status": "draft",
        "generated_at": "2026-01-01T00:00:00+00:00",
    }, condition=None)

    # New evaluation
    repo.put("SESSION-HISTORY", {
        "PK": keys.pk_transcript(session_id),
        "SK": "EVAL#9999",
        "id": "9999",
        "session_id": session_id,
        "org_id": "test-org-id",
        "overall_score": 5,
        "recommendation": "strong_hire",
        "competency_scores": [],
        "interviewer_notes": "",
        "ai_summary": "new",
        "evidence_citations": [],
        "status": "draft",
        "generated_at": "2026-01-01T00:05:00+00:00",
    }, condition=None)

    response = authed_client.get(f"/api/sessions/{session_id}/evaluation")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "9999"
    assert data["overall_score"] == 5


def test_update_evaluation(authed_client, session_with_eval):
    session_id = session_with_eval
    response = authed_client.put(
        f"/api/sessions/{session_id}/evaluation",
        json={
            "overall_score": 5,
            "recommendation": "strong_hire",
            "interviewer_notes": "Excellent candidate, exceeded expectations.",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["overall_score"] == 5
    assert data["recommendation"] == "strong_hire"
    assert data["interviewer_notes"] == "Excellent candidate, exceeded expectations."


def test_finalize_evaluation(authed_client, session_with_eval):
    session_id = session_with_eval
    response = authed_client.post(f"/api/sessions/{session_id}/evaluation/finalize")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "finalized"


def test_cannot_edit_finalized_evaluation(authed_client, session_with_eval):
    session_id = session_with_eval
    # Finalize first
    authed_client.post(f"/api/sessions/{session_id}/evaluation/finalize")

    # Try to edit
    response = authed_client.put(
        f"/api/sessions/{session_id}/evaluation",
        json={"overall_score": 1},
    )
    assert response.status_code == 422


def test_get_evaluation_not_found(authed_client, setup_user_and_plan):
    # Create session without evaluation
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "No Eval",
    })
    session_id = create_resp.json()["id"]
    response = authed_client.get(f"/api/sessions/{session_id}/evaluation")
    assert response.status_code == 404


def test_trigger_evaluation_generation(authed_client, setup_user_and_plan):
    create_resp = authed_client.post("/api/sessions", json={
        "plan_id": "test-plan-id",
        "candidate_name": "Generate Eval",
    })
    session_id = create_resp.json()["id"]

    response = authed_client.post(f"/api/sessions/{session_id}/evaluation/generate")
    assert response.status_code == 200
    assert response.json()["status"] == "evaluation_started"
