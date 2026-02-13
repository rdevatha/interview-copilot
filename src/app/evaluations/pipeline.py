import json
import logging
from typing import Any

from app.ai.bedrock import BedrockClient
from app.ai.prompts import EVALUATION_SYSTEM, EVALUATION_USER
from app.config import Settings
from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_history_table_name, get_prep_table_name
from app.evaluations.service import EvaluationService

logger = logging.getLogger(__name__)


def run_evaluation_pipeline(
    repo: Repository,
    settings: Settings,
    org_id: str,
    session_id: str,
    plan_id: str,
) -> None:
    """Async evaluation pipeline triggered after session ends.

    Steps:
    1. Fetch transcript segments
    2. Fetch the interview plan + framework
    3. Call Bedrock for evaluation synthesis
    4. Store evaluation in DynamoDB
    5. Update session status to 'evaluated'
    """
    try:
        history_table = get_history_table_name()
        prep_table = get_prep_table_name()

        # 1. Fetch transcript
        transcript_items, _ = repo.query(
            history_table,
            keys.pk_transcript(session_id),
            sk_prefix="TS#",
            limit=1000,
        )
        transcript_text = _format_transcript(transcript_items)

        # 2. Fetch plan and framework
        plan_item = repo.get(prep_table, keys.pk_org(org_id), f"PLAN#{plan_id}")
        framework_text = "Standard assessment"
        if plan_item and plan_item.get("framework_id"):
            fw_item = repo.get(
                prep_table, keys.pk_org(org_id), f"FW#{plan_item['framework_id']}"
            )
            if fw_item:
                framework_text = _format_framework(fw_item)

        # 2b. Enrich with RAG context from knowledge base
        from app.ai.knowledge_base import KnowledgeBaseClient
        kb = KnowledgeBaseClient(settings)
        role_title = plan_item.get("role_title", "Unknown") if plan_item else "Unknown"
        rag_context = kb.retrieve_and_format(
            f"evaluation criteria for {role_title} interview",
            max_results=3,
        )
        if rag_context:
            framework_text += f"\n\n{rag_context}"

        # 3. Call Bedrock for evaluation
        bedrock = BedrockClient(settings)
        user_prompt = EVALUATION_USER.format(
            role_title=role_title,
            framework=framework_text,
            transcript=transcript_text or "No transcript available.",
        )
        response_text = bedrock.invoke_model(
            messages=[{"role": "user", "content": user_prompt}],
            system_prompt=EVALUATION_SYSTEM,
            max_tokens=4096,
        )
        eval_data = _parse_evaluation_payload(response_text)

        # 4. Store evaluation
        eval_service = EvaluationService(repo, settings)
        eval_service.create_from_pipeline(
            session_id=session_id,
            org_id=org_id,
            overall_score=eval_data.get("overall_score", 3),
            recommendation=eval_data.get("recommendation", "no_hire"),
            competency_scores=eval_data.get("competency_scores", []),
            ai_summary=eval_data.get("summary", ""),
            evidence_citations=eval_data.get("evidence_citations", []),
        )

        # 5. Update session status
        repo.update(
            history_table,
            keys.pk_session_org(org_id),
            keys.sk_session(session_id),
            {"status": "evaluated"},
        )

        logger.info(f"Evaluation pipeline completed for session {session_id}")

    except Exception:
        logger.exception(f"Evaluation pipeline failed for session {session_id}")


def _format_transcript(items: list[dict]) -> str:
    lines = []
    for item in items:
        speaker = item.get("speaker", "Unknown")
        text = item.get("text", "")
        timestamp = item.get("start_time", "")
        lines.append(f"[{timestamp}] {speaker}: {text}")
    return "\n".join(lines)


def _format_framework(fw_item: dict) -> str:
    lines = [f"Framework: {fw_item.get('name', 'Unknown')}"]
    for comp in fw_item.get("competencies", []):
        lines.append(
            f"- {comp['name']} ({comp.get('weight', 0)}%): {comp.get('description', '')}"
        )
    return "\n".join(lines)


def _parse_evaluation_payload(raw: str) -> dict[str, Any]:
    parsed = _extract_json_object(raw)
    if not isinstance(parsed, dict):
        logger.warning("Evaluation model response is not valid JSON; using fallback payload")
        return _fallback_payload_from_text(raw)

    overall = _coerce_score(parsed.get("overall_score"), default=3)
    recommendation = _normalize_recommendation(parsed.get("recommendation"), overall)
    competency_scores = _normalize_competency_scores(parsed.get("competency_scores"))
    summary = str(parsed.get("summary", "") or "").strip()
    if not summary:
        summary = "Evaluation generated with partial model output."
    evidence = parsed.get("evidence_citations", [])
    if not isinstance(evidence, list):
        evidence = []

    return {
        "overall_score": overall,
        "recommendation": recommendation,
        "competency_scores": competency_scores,
        "summary": summary,
        "evidence_citations": evidence,
    }


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        result = json.loads(text)
        return result if isinstance(result, dict) else None
    except json.JSONDecodeError:
        pass

    # Tolerate markdown fenced JSON output from models.
    if "```" in text:
        cleaned = text.replace("```json", "```")
        for part in cleaned.split("```"):
            candidate = part.strip()
            if not candidate:
                continue
            try:
                result = json.loads(candidate)
                if isinstance(result, dict):
                    return result
            except json.JSONDecodeError:
                continue
    return None


def _coerce_score(value: Any, default: int = 3) -> int:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return default

    # Accept either 1-5 or 0-100 scales.
    if n > 5:
        n = n / 20.0
    n = round(n)
    if n < 1:
        return 1
    if n > 5:
        return 5
    return int(n)


def _normalize_recommendation(value: Any, score: int) -> str:
    raw = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    mapping = {
        "strong_hire": "strong_hire",
        "hire": "hire",
        "no_hire": "no_hire",
        "strong_no_hire": "strong_no_hire",
        "yes": "hire",
        "no": "no_hire",
    }
    if raw in mapping:
        return mapping[raw]

    if score >= 5:
        return "strong_hire"
    if score >= 4:
        return "hire"
    if score <= 1:
        return "strong_no_hire"
    return "no_hire"


def _normalize_competency_scores(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []

    normalized: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        normalized.append({
            "name": str(item.get("name", "Competency")),
            "score": _coerce_score(item.get("score"), default=3),
            "strengths": _ensure_str_list(item.get("strengths")),
            "concerns": _ensure_str_list(item.get("concerns")),
            "evidence": _ensure_str_list(item.get("evidence")),
        })
    return normalized


def _ensure_str_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value if v is not None]
    return []


def _fallback_payload_from_text(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    return {
        "overall_score": 3,
        "recommendation": "no_hire",
        "competency_scores": [],
        "summary": text or "Evaluation model response was not parseable.",
        "evidence_citations": [],
    }
