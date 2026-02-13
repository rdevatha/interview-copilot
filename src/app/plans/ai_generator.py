import json
import logging

from app.ai.bedrock import BedrockClient
from app.ai.prompts import QUESTION_GENERATION_SYSTEM, QUESTION_GENERATION_USER
from app.config import Settings
from app.db.repository import Repository
from app.questions.schemas import QuestionCreate
from app.questions.service import QuestionService
from app.tasks.manager import TaskManager

logger = logging.getLogger(__name__)


def _parse_json_payload(raw: str) -> dict | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    if "```" in text:
        cleaned = text.replace("```json", "```")
        for part in cleaned.split("```"):
            candidate = part.strip()
            if not candidate:
                continue
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
    return None


def generate_questions_task(
    repo: Repository,
    settings: Settings,
    org_id: str,
    plan: object,
    task_id: str,
    count: int = 10,
) -> None:
    task_mgr = TaskManager(repo)
    task_mgr.update_status(org_id, task_id, "running")

    try:
        bedrock = BedrockClient(settings)

        # Build competencies text from framework if available
        competencies_text = "General technical and behavioral assessment"
        framework_name = "General"
        if hasattr(plan, "framework_id") and plan.framework_id:
            from app.frameworks.service import FrameworkService
            fw_service = FrameworkService(repo)
            try:
                fw = fw_service.get(org_id, plan.framework_id)
                framework_name = fw.name
                lines = []
                for c in fw.competencies:
                    if isinstance(c, dict):
                        name = c.get("name", "Competency")
                        weight = c.get("weight", 0)
                        description = c.get("description", "")
                    else:
                        name = getattr(c, "name", "Competency")
                        weight = getattr(c, "weight", 0)
                        description = getattr(c, "description", "")
                    lines.append(f"- {name} ({weight}%): {description}")
                competencies_text = "\n".join(lines)
            except Exception:
                pass

        # Enrich with RAG context from knowledge base
        from app.ai.knowledge_base import KnowledgeBaseClient
        kb = KnowledgeBaseClient(settings)
        rag_context = kb.retrieve_and_format(
            f"interview questions for {plan.role_title} role: {competencies_text}",
            max_results=3,
        )
        job_desc = plan.job_description or "Not provided"
        if rag_context:
            job_desc += f"\n\nAdditional context from knowledge base:\n{rag_context}"

        user_prompt = QUESTION_GENERATION_USER.format(
            count=count,
            role_title=plan.role_title,
            job_description=job_desc,
            framework_name=framework_name,
            competencies_text=competencies_text,
        )

        response_text = bedrock.invoke_model(
            messages=[{"role": "user", "content": user_prompt}],
            system_prompt=QUESTION_GENERATION_SYSTEM,
        )

        data = _parse_json_payload(response_text) or {}
        questions = data.get("questions", [])
        if not isinstance(questions, list):
            questions = []

        if not questions:
            questions = [
                {
                    "question": f"Walk me through your most relevant experience for {plan.role_title}.",
                    "category": "general",
                    "difficulty": "medium",
                    "expected_answer": "Structured examples with measurable impact.",
                    "eval_criteria": ["clarity", "relevance", "impact"],
                    "scoring_rubric": {},
                    "time_estimate_min": 5,
                    "follow_up_probes": [],
                    "tags": ["generated-fallback"],
                }
            ]

        q_service = QuestionService(repo)
        created_ids = []
        for q_data in questions:
            q = QuestionCreate(
                question=q_data["question"],
                plan_id=plan.id,
                category=q_data.get("category", "general"),
                difficulty=q_data.get("difficulty", "medium"),
                expected_answer=q_data.get("expected_answer", ""),
                eval_criteria=q_data.get("eval_criteria", []),
                scoring_rubric=q_data.get("scoring_rubric", {}),
                time_estimate_min=q_data.get("time_estimate_min", 5),
                follow_up_probes=q_data.get("follow_up_probes", []),
                tags=q_data.get("tags", []),
            )
            result = q_service.create(org_id, q)
            created_ids.append(result.id)

        task_mgr.update_status(
            org_id,
            task_id,
            "completed",
            result={"question_ids": created_ids, "count": len(created_ids)},
        )

    except Exception as e:
        logger.exception("Question generation failed")
        task_mgr.update_status(org_id, task_id, "failed", error=str(e))
