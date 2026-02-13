import json
import logging
import time
from datetime import datetime, timezone

from app.ai.agent_core import AgentCoreClient
from app.ai.bedrock import BedrockClient
from app.ai.prompts import COPILOT_SYSTEM, COPILOT_USER
from app.config import Settings
from app.copilot.schemas import CopilotLogEntry, SuggestionEvent
from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_history_table_name

logger = logging.getLogger(__name__)

MAX_WINDOW_CHARS = 4000
BATCH_INTERVAL_SECONDS = 18  # 15-20 s batching window per spec


class SuggestionEngine:
    """Processes transcript segments and generates real-time copilot suggestions.

    Uses Bedrock AgentCore Runtime with org-scoped memory for:
    - Interviewer preference recall across sessions
    - Tool-orchestrated suggestion generation
    - Knowledge base context retrieval

    Falls back to direct Bedrock model invocation when AgentCore
    is not configured.
    """

    def __init__(
        self,
        repo: Repository,
        settings: Settings,
        session_id: str,
        org_id: str,
        user_id: str,
        plan: dict,
        questions: list[dict],
    ):
        self.repo = repo
        self.settings = settings
        self.session_id = session_id
        self.org_id = org_id
        self.user_id = user_id
        self.plan = plan
        self.questions = questions
        self.table = get_history_table_name()

        self.transcript_buffer: list[dict] = []
        self.questions_asked: list[str] = []
        self.asked_question_ids: set[str] = set()
        self.asked_question_texts: set[str] = set()
        self.competencies_covered: list[str] = []

        # Prefer AgentCore when configured; fall back to direct Bedrock
        self.agent_core = AgentCoreClient(settings)
        self.bedrock = BedrockClient(settings)
        self._use_agent_core = bool(settings.bedrock_agent_id)

    def add_segment(self, speaker: str, text: str, start_time: str, end_time: str) -> None:
        self.transcript_buffer.append({
            "speaker": speaker,
            "text": text,
            "start_time": start_time,
            "end_time": end_time,
        })

    def get_sliding_window(self) -> str:
        """Return the most recent transcript text within the ~4000-char budget."""
        lines: list[str] = []
        total = 0
        for seg in reversed(self.transcript_buffer):
            line = f"{seg['speaker']}: {seg['text']}"
            if total + len(line) > MAX_WINDOW_CHARS:
                break
            lines.insert(0, line)
            total += len(line)
        return "\n".join(lines)

    def generate_suggestion(self) -> SuggestionEvent | None:
        """Generate a copilot suggestion via AgentCore or direct Bedrock."""
        remaining_questions = [
            q for q in self.questions
            if not self._is_question_marked_asked(q)
        ]
        window = self.get_sliding_window()

        # Bootstrap the interview flow even before transcript arrives.
        if not window.strip():
            if not remaining_questions:
                return None
            first_question = remaining_questions[0]
            suggestion = SuggestionEvent(
                suggestion_type="next_question",
                content=first_question.get("question", ""),
                question_ref=first_question.get("id", ""),
                rationale="Starting suggestion from your interview plan.",
                metadata={"source": "plan_bootstrap"},
            )
            self._log_suggestion(suggestion, latency_ms=0)
            return suggestion

        start_ms = int(time.time() * 1000)

        context = {
            "role_title": self.plan.get("role_title", ""),
            "remaining_questions": remaining_questions[:5],
            "questions_asked": self.questions_asked[-5:],
            "competencies_covered": self.competencies_covered,
            "total_questions": len(self.questions),
        }

        try:
            if self._use_agent_core:
                data = self.agent_core.invoke_copilot(
                    transcript_window=window,
                    session_id=self.session_id,
                    org_id=self.org_id,
                    user_id=self.user_id,
                    context=context,
                )
                # Some agent responses can be empty on transient model/tool failures.
                # Fall back to direct model invocation so UI keeps moving.
                if not str(data.get("content", "")).strip():
                    data = self._invoke_bedrock_fallback(window, context)
            else:
                data = self._invoke_bedrock_fallback(window, context)

            latency_ms = int(time.time() * 1000) - start_ms
            suggestion_type = data.get("suggestion_type", "next_question")
            content = str(data.get("content", "")).strip()
            metadata = data.get("metadata", {}) if isinstance(data.get("metadata", {}), dict) else {}

            if not content and suggestion_type == "next_question" and remaining_questions:
                content = remaining_questions[0].get("question", "")

            if not content:
                content = "Can you share a specific example with measurable impact?"

            question_ref = metadata.get("question_ref", "")
            if not question_ref and suggestion_type == "next_question" and remaining_questions:
                question_ref = remaining_questions[0].get("id", "")

            suggestion = SuggestionEvent(
                suggestion_type=suggestion_type,
                content=content,
                question_ref=question_ref,
                rationale=metadata.get("reasoning", ""),
                metadata=metadata,
            )
            self._log_suggestion(suggestion, latency_ms)
            return suggestion
        except Exception as exc:
            logger.exception("Failed to generate copilot suggestion")
            fallback = self._fallback_suggestion(remaining_questions, str(exc))
            if fallback:
                latency_ms = int(time.time() * 1000) - start_ms
                self._log_suggestion(fallback, latency_ms=latency_ms)
            return fallback

    def mark_question_asked(self, question_ref_or_text: str, competency: str = "") -> None:
        value = (question_ref_or_text or "").strip()
        if value:
            matched = next(
                (
                    q for q in self.questions
                    if str(q.get("id", "")).strip() == value
                    or str(q.get("question", "")).strip() == value
                ),
                None,
            )

            if matched:
                qid = str(matched.get("id", "")).strip()
                qtext = str(matched.get("question", "")).strip()
                if qid:
                    self.asked_question_ids.add(qid)
                if qtext:
                    self.asked_question_texts.add(qtext)
                    if qtext not in self.questions_asked:
                        self.questions_asked.append(qtext)
            else:
                # Preserve behavior for unknown custom prompts while avoiding duplicates.
                self.asked_question_texts.add(value)
                if value not in self.questions_asked:
                    self.questions_asked.append(value)

        if competency and competency not in self.competencies_covered:
            self.competencies_covered.append(competency)

    def dismiss_suggestion(self, suggestion_type: str, reason: str = "") -> None:
        """Record that a suggestion was dismissed by the interviewer."""
        timestamp = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_transcript(self.session_id),
            "SK": keys.sk_copilot_log(timestamp),
            "session_id": self.session_id,
            "event_type": "dismiss",
            "suggestion_type": suggestion_type,
            "dismissed_reason": reason,
            "timestamp": timestamp,
        }
        try:
            self.repo.put(self.table, item, condition=None)
        except Exception:
            logger.exception("Failed to persist dismiss log")

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _invoke_bedrock_fallback(self, window: str, context: dict) -> dict:
        """Direct Bedrock model call when AgentCore is not configured."""
        user_prompt = COPILOT_USER.format(
            role_title=context.get("role_title", ""),
            transcript_window=window,
            remaining_questions=json.dumps(
                context.get("remaining_questions", [])[:5],
                indent=2,
                default=str,
            ),
            questions_asked=json.dumps(
                context.get("questions_asked", [])[-5:],
                indent=2,
                default=str,
            ),
            competencies_covered=json.dumps(
                context.get("competencies_covered", []),
                indent=2,
                default=str,
            ),
        )
        raw = self.bedrock.invoke_model(
            messages=[{"role": "user", "content": user_prompt}],
            system_prompt=COPILOT_SYSTEM,
            max_tokens=1024,
        )
        parsed = self._parse_json_payload(raw)
        if parsed:
            return parsed

        # Fall back to plain-text suggestion so copilot never goes silent.
        return {
            "suggestion_type": "follow_up_probe",
            "content": raw.strip() or "Can you provide a concrete example?",
            "metadata": {
                "reasoning": "Fallback from non-JSON model response",
            },
        }

    def _fallback_suggestion(
        self,
        remaining_questions: list[dict],
        reason: str,
    ) -> SuggestionEvent | None:
        """Never go silent: provide deterministic plan-based fallback."""
        if remaining_questions:
            next_q = remaining_questions[0]
            return SuggestionEvent(
                suggestion_type="next_question",
                content=str(next_q.get("question", "")).strip()
                or "Can you walk me through your approach?",
                question_ref=str(next_q.get("id", "")).strip(),
                rationale="Using interview-plan fallback while AI suggestion model recovers.",
                metadata={
                    "source": "plan_fallback",
                    "error": reason[:200],
                },
            )

        return SuggestionEvent(
            suggestion_type="follow_up_probe",
            content="Can you share a concrete example with measurable impact?",
            question_ref="",
            rationale="Using generic fallback while AI suggestion model recovers.",
            metadata={
                "source": "generic_fallback",
                "error": reason[:200],
            },
        )

    def _is_question_marked_asked(self, question: dict) -> bool:
        qid = str(question.get("id", "")).strip()
        qtext = str(question.get("question", "")).strip()
        return (
            (qid and qid in self.asked_question_ids)
            or (qtext and qtext in self.asked_question_texts)
        )

    def _parse_json_payload(self, raw: str) -> dict | None:
        """Parse model output as JSON, tolerating markdown fences."""
        text = (raw or "").strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        if "```" in text:
            cleaned = text.replace("```json", "```")
            parts = cleaned.split("```")
            for part in parts:
                candidate = part.strip()
                if not candidate:
                    continue
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    continue
        return None

    def _log_suggestion(self, suggestion: SuggestionEvent, latency_ms: int = 0) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_transcript(self.session_id),
            "SK": keys.sk_copilot_log(timestamp),
            "session_id": self.session_id,
            "event_type": "suggestion",
            "suggestion_type": suggestion.suggestion_type,
            "content": suggestion.content,
            "question_ref": suggestion.question_ref,
            "rationale": suggestion.rationale,
            "latency_ms": latency_ms,
            "metadata": json.dumps(suggestion.metadata),
            "timestamp": timestamp,
        }
        try:
            self.repo.put(self.table, item, condition=None)
        except Exception:
            logger.exception("Failed to persist copilot log")
