import logging

import boto3

from app.config import Settings

logger = logging.getLogger(__name__)


class KnowledgeBaseClient:
    """Client for Bedrock Knowledge Base retrieval (RAG).

    Retrieves relevant context from a Bedrock Knowledge Base to enrich
    question generation and evaluation with company-specific data.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        if not settings.is_local:
            self._client = boto3.client(
                "bedrock-agent-runtime", region_name=settings.aws_region
            )
        else:
            self._client = None

    def retrieve(
        self,
        query: str,
        max_results: int = 5,
        min_score: float = 0.5,
    ) -> list[dict]:
        """Retrieve relevant passages from the knowledge base.

        Returns a list of dicts with 'text', 'score', and 'source' keys.
        """
        if self.settings.is_local:
            return self._mock_retrieve(query)

        if not self.settings.bedrock_kb_id:
            logger.debug("No knowledge base ID configured, skipping retrieval")
            return []

        try:
            response = self._client.retrieve(
                knowledgeBaseId=self.settings.bedrock_kb_id,
                retrievalQuery={"text": query},
                retrievalConfiguration={
                    "vectorSearchConfiguration": {
                        "numberOfResults": max_results,
                    }
                },
            )
            results = []
            for item in response.get("retrievalResults", []):
                score = item.get("score", 0.0)
                if score < min_score:
                    continue
                results.append({
                    "text": item.get("content", {}).get("text", ""),
                    "score": score,
                    "source": item.get("location", {}).get("s3Location", {}).get("uri", ""),
                })
            return results
        except Exception:
            logger.exception("Knowledge base retrieval failed")
            return []

    def retrieve_and_format(self, query: str, max_results: int = 5) -> str:
        """Retrieve and format results as a context block for prompts."""
        results = self.retrieve(query, max_results)
        if not results:
            return ""
        lines = ["Relevant context from knowledge base:"]
        for i, r in enumerate(results, 1):
            lines.append(f"\n[{i}] (score: {r['score']:.2f})")
            lines.append(r["text"])
        return "\n".join(lines)

    def _mock_retrieve(self, query: str) -> list[dict]:
        """Return mock retrieval results for local development."""
        return [
            {
                "text": "Our engineering team values candidates who demonstrate "
                        "strong system design skills and can articulate trade-offs "
                        "between consistency and availability in distributed systems.",
                "score": 0.92,
                "source": "s3://knowledge-base/engineering-rubrics/system-design.pdf",
            },
            {
                "text": "For senior roles, we expect candidates to have hands-on "
                        "experience with production systems handling at least 1000 "
                        "requests per second and familiarity with observability tools.",
                "score": 0.85,
                "source": "s3://knowledge-base/hiring-guides/senior-engineer.pdf",
            },
        ]
