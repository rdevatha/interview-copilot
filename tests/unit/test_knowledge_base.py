from app.ai.knowledge_base import KnowledgeBaseClient
from app.config import Settings


def _local_settings() -> Settings:
    return Settings(env="local")


def test_mock_retrieve_returns_results():
    kb = KnowledgeBaseClient(_local_settings())
    results = kb.retrieve("system design interview questions")
    assert len(results) == 2
    assert results[0]["score"] > 0
    assert "text" in results[0]
    assert "source" in results[0]


def test_retrieve_and_format_returns_block():
    kb = KnowledgeBaseClient(_local_settings())
    formatted = kb.retrieve_and_format("backend engineer evaluation")
    assert "Relevant context from knowledge base:" in formatted
    assert "[1]" in formatted
    assert "[2]" in formatted


def test_retrieve_and_format_empty_when_no_kb():
    settings = Settings(env="prod", bedrock_kb_id="")
    kb = KnowledgeBaseClient(settings)
    # In prod mode without KB ID, should return empty
    formatted = kb.retrieve_and_format("anything")
    assert formatted == ""
