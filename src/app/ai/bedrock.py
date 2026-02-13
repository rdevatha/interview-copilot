import json
import logging

import boto3
from botocore.exceptions import ClientError

from app.config import Settings

logger = logging.getLogger(__name__)


class BedrockClient:
    """Client for Amazon Bedrock foundation model invocation.

    Uses Amazon Nova Sonic v2 as the default model for speech-to-speech
    and text generation. Falls back to mock responses in local mode.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        if not settings.is_local:
            self._client = boto3.client(
                "bedrock-runtime", region_name=settings.aws_region
            )
        else:
            self._client = None

    def invoke_model(
        self,
        messages: list[dict],
        system_prompt: str = "",
        max_tokens: int = 4096,
        model_id: str | None = None,
    ) -> str:
        if self.settings.is_local:
            return self._mock_response(messages, system_prompt)

        selected_model_id = self._resolve_text_model_id(model_id)

        if self._uses_converse(selected_model_id):
            try:
                return self._invoke_converse(
                    model_id=selected_model_id,
                    messages=messages,
                    system_prompt=system_prompt,
                    max_tokens=max_tokens,
                )
            except ClientError as e:
                # Bedrock sometimes rejects request shape/model pairing with ValidationException.
                if e.response.get("Error", {}).get("Code") == "ValidationException":
                    fallback_model_id = self._fallback_text_model_id()
                    if fallback_model_id != selected_model_id:
                        logger.warning(
                            "Converse validation failed for model %s, retrying with %s",
                            selected_model_id,
                            fallback_model_id,
                        )
                        return self._invoke_converse(
                            model_id=fallback_model_id,
                            messages=messages,
                            system_prompt=system_prompt,
                            max_tokens=max_tokens,
                        )
                raise

        # Fallback for Claude models (anthropic_version format)
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if system_prompt:
            body["system"] = system_prompt

        response = self._client.invoke_model(
            modelId=selected_model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(body),
        )
        result = json.loads(response["body"].read())
        return result["content"][0]["text"]

    def _invoke_converse(
        self,
        model_id: str,
        messages: list[dict],
        system_prompt: str,
        max_tokens: int,
    ) -> str:
        """Invoke via the Bedrock Converse API (used by Nova Sonic v2)."""
        converse_messages = self._normalize_converse_messages(messages)

        params = {
            "modelId": model_id,
            "messages": converse_messages,
            "inferenceConfig": {"maxTokens": max_tokens},
        }
        if system_prompt:
            params["system"] = [{"text": system_prompt}]

        response = self._client.converse(**params)
        output = response.get("output", {})
        message = output.get("message", {})
        content_blocks = message.get("content", [])
        texts = [b["text"] for b in content_blocks if "text" in b]
        return "".join(texts)

    def invoke_streaming(
        self,
        messages: list[dict],
        system_prompt: str = "",
        max_tokens: int = 4096,
        model_id: str | None = None,
    ):
        """Invoke with streaming response for real-time copilot use.

        Yields text chunks as they arrive from the model.
        """
        if self.settings.is_local:
            yield self._mock_response(messages, system_prompt)
            return

        selected_model_id = self._resolve_text_model_id(model_id)
        if not self._uses_converse(selected_model_id):
            # Non-converse streaming path is not implemented; degrade gracefully.
            yield self.invoke_model(
                messages=messages,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
                model_id=selected_model_id,
            )
            return

        converse_messages = self._normalize_converse_messages(messages)

        params = {
            "modelId": selected_model_id,
            "messages": converse_messages,
            "inferenceConfig": {"maxTokens": max_tokens},
        }
        if system_prompt:
            params["system"] = [{"text": system_prompt}]

        response = self._client.converse_stream(**params)
        stream = response.get("stream", [])
        for event in stream:
            if "contentBlockDelta" in event:
                delta = event["contentBlockDelta"].get("delta", {})
                if "text" in delta:
                    yield delta["text"]

    def _normalize_converse_messages(self, messages: list[dict]) -> list[dict]:
        converse_messages: list[dict] = []
        for msg in messages:
            role = str(msg.get("role", "user")).strip().lower()
            if role not in {"user", "assistant"}:
                role = "user"

            content = msg.get("content", "")
            if isinstance(content, str):
                converse_messages.append({
                    "role": role,
                    "content": [{"text": content}],
                })
                continue

            if isinstance(content, list):
                blocks = []
                for block in content:
                    if isinstance(block, str):
                        blocks.append({"text": block})
                    elif isinstance(block, dict):
                        if "text" in block:
                            blocks.append({"text": str(block["text"])})
                if blocks:
                    converse_messages.append({"role": role, "content": blocks})
                    continue

            converse_messages.append({"role": role, "content": [{"text": str(content)}]})
        return converse_messages

    def _uses_converse(self, model_id: str) -> bool:
        # Amazon Nova models use Bedrock Converse APIs.
        return model_id.startswith("amazon.nova")

    def _fallback_text_model_id(self) -> str:
        configured = (self.settings.bedrock_text_model_id or "").strip()
        if configured and not configured.startswith("amazon.nova-sonic"):
            return configured
        return "amazon.nova-pro-v1:0"

    def _resolve_text_model_id(self, explicit: str | None = None) -> str:
        candidate = (
            (explicit or "").strip()
            or (self.settings.bedrock_text_model_id or "").strip()
            or (self.settings.bedrock_model_id or "").strip()
        )
        # Never run text generation on Sonic; switch to a text-capable model.
        if candidate.startswith("amazon.nova-sonic"):
            return self._fallback_text_model_id()
        return candidate

    def _mock_response(self, messages: list[dict], system_prompt: str) -> str:
        """Return a mock structured response for local development."""
        lower = system_prompt.lower()
        if "interview evaluator" in lower:
            return self._mock_evaluation_response()
        if "interview copilot" in lower:
            return self._mock_copilot_response()
        return self._mock_question_response()

    def _mock_question_response(self) -> str:
        return json.dumps({
            "questions": [
                {
                    "question": "Describe your experience with distributed systems and how you handle data consistency.",
                    "category": "technical",
                    "difficulty": "hard",
                    "expected_answer": "Should discuss CAP theorem, eventual consistency, distributed transactions",
                    "eval_criteria": ["depth", "real-world examples", "tradeoff awareness"],
                    "scoring_rubric": {
                        "1": "No understanding of distributed systems",
                        "3": "Basic understanding, textbook answers",
                        "5": "Deep expertise with production experience",
                    },
                    "time_estimate_min": 8,
                    "follow_up_probes": [
                        "How did you handle network partitions?",
                        "What monitoring did you put in place?",
                    ],
                    "tags": ["distributed-systems", "architecture"],
                    "competency": "Technical Depth",
                },
            ]
        })

    def _mock_copilot_response(self) -> str:
        return json.dumps({
            "suggestion_type": "follow_up_probe",
            "content": "Can you walk me through how you handled failure scenarios in that system?",
            "metadata": {
                "competency": "Technical Depth",
                "signal": "positive",
                "reasoning": "Candidate showed strong design skills, probe deeper on resilience.",
            },
        })

    def _mock_evaluation_response(self) -> str:
        return json.dumps({
            "overall_score": 4,
            "recommendation": "hire",
            "competency_scores": [
                {
                    "name": "Technical Depth",
                    "score": 4,
                    "strengths": ["Strong understanding of system design", "Good real-world examples"],
                    "concerns": ["Could go deeper on edge cases"],
                    "evidence": ["Candidate described scaling a service to 10k RPS"],
                },
                {
                    "name": "Communication",
                    "score": 4,
                    "strengths": ["Clear and structured answers"],
                    "concerns": [],
                    "evidence": ["Explained complex concepts in simple terms"],
                },
            ],
            "summary": "The candidate demonstrated strong technical skills with good communication. They showed practical experience with distributed systems and provided concrete examples. Recommended for hire with minor areas for growth in edge case analysis.",
            "evidence_citations": [
                {
                    "text": "I designed a service handling 10k requests per second",
                    "competency": "Technical Depth",
                    "signal": "positive",
                    "timestamp": "00:05:30",
                },
            ],
        })
