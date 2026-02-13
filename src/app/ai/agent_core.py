import json
import logging
from typing import Any

import boto3

from app.config import Settings

logger = logging.getLogger(__name__)


class AgentCoreClient:
    """Client for Bedrock AgentCore Runtime with org-scoped memory.

    Provides:
    - Agent invocation with memory_id for per-interviewer preference recall
    - Real-time copilot invocation with tool orchestration
    - Memory management (get / delete) for interviewer preferences
    - Org-scoped memory namespaces ({org_id}/{user_id}) to prevent cross-org bleed

    Tools registered on the agent:
    - get_interview_plan: Fetches the current interview plan
    - log_copilot_suggestion: Persists a suggestion to DynamoDB
    - query_knowledge_base: RAG lookup against the Bedrock KB
    - update_progress_state: Updates interview progress counters
    - get_question_context: Retrieves context for a specific question
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        if not settings.is_local:
            self._client = boto3.client(
                "bedrock-agent-runtime", region_name=settings.aws_region
            )
        else:
            self._client = None

    # ------------------------------------------------------------------
    # Memory namespace helpers
    # ------------------------------------------------------------------

    @staticmethod
    def memory_id(org_id: str, user_id: str) -> str:
        """Build an org-scoped memory namespace.

        Format: ``{org_id}/{user_id}`` — prevents cross-org data bleed.
        """
        return f"{org_id}/{user_id}"

    # ------------------------------------------------------------------
    # Agent invocation
    # ------------------------------------------------------------------

    def invoke_agent(
        self,
        input_text: str,
        session_id: str,
        memory_id: str | None = None,
        agent_alias_id: str | None = None,
        enable_trace: bool = False,
    ) -> dict:
        """Invoke a Bedrock Agent with optional memory recall.

        Parameters
        ----------
        input_text : str
            The user/system message to send.
        session_id : str
            Session ID for multi-turn context within a single interview.
        memory_id : str | None
            Org-scoped memory namespace for long-term interviewer preferences.
            Use ``AgentCoreClient.memory_id(org_id, user_id)`` to construct.
        enable_trace : bool
            If True, returns trace data for observability.

        Returns
        -------
        dict with ``output`` (str) and ``trace`` (list | None).
        """
        if self.settings.is_local:
            return self._mock_invoke(input_text)

        if not self.settings.bedrock_agent_id:
            logger.warning("No Bedrock agent ID configured")
            return {"output": "", "trace": None}

        try:
            params: dict[str, Any] = {
                "agentId": self.settings.bedrock_agent_id,
                "agentAliasId": agent_alias_id or self.settings.bedrock_agent_alias_id,
                "sessionId": session_id,
                "inputText": input_text,
                "enableTrace": enable_trace,
            }

            # Attach org-scoped memory when enabled
            if memory_id and self.settings.agentcore_memory_enabled:
                params["memoryId"] = memory_id

            response = self._client.invoke_agent(**params)

            output_parts: list[str] = []
            trace_data: list[dict] = []
            event_stream = response.get("completion", [])
            for event in event_stream:
                if "chunk" in event:
                    output_parts.append(
                        event["chunk"].get("bytes", b"").decode("utf-8")
                    )
                if "trace" in event and enable_trace:
                    trace_data.append(event["trace"])

            return {
                "output": "".join(output_parts),
                "trace": trace_data if trace_data else None,
            }
        except Exception:
            logger.exception("Agent invocation failed")
            return {"output": "", "trace": None}

    # ------------------------------------------------------------------
    # Real-time copilot invocation
    # ------------------------------------------------------------------

    def invoke_copilot(
        self,
        transcript_window: str,
        session_id: str,
        org_id: str,
        user_id: str,
        context: dict[str, Any] | None = None,
        enable_trace: bool = False,
    ) -> dict:
        """Invoke AgentCore for real-time copilot suggestions.

        Batches transcript segments (15-20 s worth) and sends them
        to the agent, which will use its registered tools to produce
        a structured copilot suggestion.

        Parameters
        ----------
        transcript_window : str
            Sliding window of recent transcript (~4000 tokens).
        session_id : str
            Current interview session ID.
        org_id, user_id : str
            Used to build the org-scoped memory namespace.
        context : dict | None
            Extra context (remaining questions, competencies covered, etc.).

        Returns
        -------
        dict with ``suggestion_type``, ``content``, ``metadata``.
        """
        mem_id = self.memory_id(org_id, user_id)

        # Build the input prompt incorporating context
        input_parts = [f"[TRANSCRIPT]\n{transcript_window}"]
        if context:
            input_parts.append(f"\n[CONTEXT]\n{json.dumps(context, indent=2, default=str)}")

        result = self.invoke_agent(
            input_text="\n".join(input_parts),
            session_id=session_id,
            memory_id=mem_id,
            enable_trace=enable_trace,
        )

        # Parse the agent output as JSON; fall back to raw text
        output = result.get("output", "")
        try:
            parsed = json.loads(output)
            return {
                "suggestion_type": parsed.get("suggestion_type", "next_question"),
                "content": parsed.get("content", ""),
                "metadata": parsed.get("metadata", {}),
                "trace": result.get("trace"),
            }
        except (json.JSONDecodeError, TypeError):
            return {
                "suggestion_type": "next_question",
                "content": output,
                "metadata": {},
                "trace": result.get("trace"),
            }

    # ------------------------------------------------------------------
    # Memory management
    # ------------------------------------------------------------------

    def get_memory(self, org_id: str, user_id: str) -> list[dict]:
        """Retrieve stored memory entries for an interviewer.

        Returns a list of memory summary dicts.
        """
        if self.settings.is_local:
            return self._mock_memory()

        if not self.settings.bedrock_agent_id:
            return []

        mem_id = self.memory_id(org_id, user_id)
        try:
            response = self._client.get_agent_memory(
                agentId=self.settings.bedrock_agent_id,
                agentAliasId=self.settings.bedrock_agent_alias_id,
                memoryId=mem_id,
                memoryType="SESSION_SUMMARY",
            )
            return response.get("memoryContents", [])
        except Exception:
            logger.exception("Failed to get agent memory for %s", mem_id)
            return []

    def delete_memory(
        self,
        org_id: str,
        user_id: str | None = None,
    ) -> bool:
        """Delete memory for a specific interviewer or entire org.

        If ``user_id`` is None, deletes all memory for the org (admin reset).
        """
        if self.settings.is_local:
            return True

        if not self.settings.bedrock_agent_id:
            return False

        mem_id = self.memory_id(org_id, user_id or "*")
        try:
            self._client.delete_agent_memory(
                agentId=self.settings.bedrock_agent_id,
                agentAliasId=self.settings.bedrock_agent_alias_id,
                memoryId=mem_id,
            )
            logger.info("Deleted agent memory: %s", mem_id)
            return True
        except Exception:
            logger.exception("Failed to delete agent memory: %s", mem_id)
            return False

    # ------------------------------------------------------------------
    # Knowledge Base retrieval
    # ------------------------------------------------------------------

    def retrieve_from_kb(
        self,
        query: str,
        top_k: int = 5,
    ) -> list[dict]:
        """Retrieve relevant passages from the Bedrock Knowledge Base.

        Used by the copilot to get role-specific context.
        """
        if self.settings.is_local:
            return self._mock_kb_results()

        if not self.settings.bedrock_kb_id:
            return []

        try:
            response = self._client.retrieve(
                knowledgeBaseId=self.settings.bedrock_kb_id,
                retrievalQuery={"text": query},
                retrievalConfiguration={
                    "vectorSearchConfiguration": {"numberOfResults": top_k}
                },
            )
            return [
                {
                    "text": r.get("content", {}).get("text", ""),
                    "score": r.get("score", 0),
                    "source": r.get("location", {}).get("s3Location", {}).get("uri", ""),
                }
                for r in response.get("retrievalResults", [])
            ]
        except Exception:
            logger.exception("KB retrieval failed")
            return []

    # ------------------------------------------------------------------
    # Mock responses for local dev
    # ------------------------------------------------------------------

    def _mock_invoke(self, input_text: str) -> dict:
        """Return mock agent response for local development."""
        lower = input_text.lower()
        if "transcript" in lower:
            return {
                "output": json.dumps({
                    "suggestion_type": "follow_up_probe",
                    "content": "Can you walk me through how you handled failure scenarios in that system?",
                    "metadata": {
                        "competency": "Technical Depth",
                        "signal": "positive",
                        "reasoning": "Candidate showed strong design skills, probe deeper on resilience.",
                        "question_ref": "Q-001",
                    },
                }),
                "trace": None,
            }
        if "evaluat" in lower:
            return {
                "output": json.dumps({
                    "analysis": "The candidate demonstrated strong technical skills "
                                "with particular depth in system design and API development.",
                    "confidence": 0.88,
                    "sources_used": ["engineering-rubrics", "hiring-guides"],
                }),
                "trace": None,
            }
        return {
            "output": json.dumps({
                "analysis": "Based on the role requirements and internal standards, "
                            "I recommend focusing on distributed systems design and "
                            "production operations experience.",
                "confidence": 0.90,
                "sources_used": ["job-descriptions", "competency-frameworks"],
            }),
            "trace": None,
        }

    def _mock_memory(self) -> list[dict]:
        return [
            {
                "sessionSummary": {
                    "summaryText": "Interviewer prefers behavioral questions first, "
                                   "followed by technical deep-dives. Favors STAR format responses.",
                    "sessionId": "mock-session-1",
                }
            }
        ]

    def _mock_kb_results(self) -> list[dict]:
        return [
            {
                "text": "Senior engineers should demonstrate mastery of distributed "
                        "systems, event-driven architectures, and production operations.",
                "score": 0.92,
                "source": "s3://interview-pilot-vectors/rubrics/senior-engineer.pdf",
            }
        ]
