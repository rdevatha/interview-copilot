import json

from app.ai.agent_core import AgentCoreClient
from app.config import Settings


def _local_settings() -> Settings:
    return Settings(env="local")


def test_mock_invoke_evaluation():
    client = AgentCoreClient(_local_settings())
    result = client.invoke_agent("evaluate the candidate", session_id="test-session")
    assert "output" in result
    assert "analysis" in result["output"]
    assert result["trace"] is None


def test_mock_invoke_general():
    client = AgentCoreClient(_local_settings())
    result = client.invoke_agent("help with interview planning", session_id="test-session")
    assert "output" in result
    assert "analysis" in result["output"]


def test_mock_invoke_transcript():
    """Mock invoke returns copilot suggestion for transcript input."""
    client = AgentCoreClient(_local_settings())
    result = client.invoke_agent("[TRANSCRIPT]\nInterviewer: Tell me about...", session_id="test-session")
    assert "output" in result
    data = json.loads(result["output"])
    assert data["suggestion_type"] == "follow_up_probe"
    assert "content" in data


def test_invoke_copilot():
    """invoke_copilot returns structured suggestion dict."""
    client = AgentCoreClient(_local_settings())
    result = client.invoke_copilot(
        transcript_window="Interviewer: Tell me about your experience.",
        session_id="test-session",
        org_id="org-1",
        user_id="user-1",
        context={"role_title": "Senior Engineer"},
    )
    assert result["suggestion_type"] == "follow_up_probe"
    assert "content" in result


def test_memory_id():
    """memory_id builds org-scoped namespace."""
    assert AgentCoreClient.memory_id("org-1", "user-1") == "org-1/user-1"


def test_get_memory_local():
    client = AgentCoreClient(_local_settings())
    memories = client.get_memory("org-1", "user-1")
    assert len(memories) == 1
    assert "sessionSummary" in memories[0]


def test_delete_memory_local():
    client = AgentCoreClient(_local_settings())
    assert client.delete_memory("org-1", "user-1") is True


def test_retrieve_from_kb_local():
    client = AgentCoreClient(_local_settings())
    results = client.retrieve_from_kb("senior engineer rubrics")
    assert len(results) == 1
    assert "text" in results[0]
    assert results[0]["score"] > 0
