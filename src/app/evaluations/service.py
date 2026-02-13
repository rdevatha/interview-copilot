from datetime import datetime, timezone

import ulid

from app.common.exceptions import NotFoundError, ValidationError
from app.config import Settings
from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_history_table_name
from app.evaluations.schemas import EvaluationResponse, EvaluationUpdate


class EvaluationService:
    def __init__(self, repo: Repository, settings: Settings):
        self.repo = repo
        self.settings = settings
        self.table = get_history_table_name()

    def get(self, org_id: str, session_id: str) -> EvaluationResponse:
        # Evaluations are stored with PK=SESS#{session_id}, SK=EVAL#{eval_id}
        # Query for evaluations under this session
        items, _ = self.repo.query(
            self.table,
            keys.pk_transcript(session_id),  # SESS#{session_id}
            sk_prefix="EVAL#",
            limit=1,
            scan_forward=False,  # Return most recently generated evaluation
        )
        if not items:
            raise NotFoundError("Evaluation", session_id)
        return self._to_response(items[0])

    def create_from_pipeline(
        self,
        session_id: str,
        org_id: str,
        overall_score: int,
        recommendation: str,
        competency_scores: list[dict],
        ai_summary: str,
        evidence_citations: list[dict],
    ) -> EvaluationResponse:
        eval_id = str(ulid.new())
        now = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_transcript(session_id),  # SESS#{session_id}
            "SK": keys.sk_evaluation(eval_id),
            "GSI1PK": keys.gsi1pk_plan(""),  # Can be updated with plan_id
            "id": eval_id,
            "session_id": session_id,
            "org_id": org_id,
            "overall_score": overall_score,
            "recommendation": recommendation,
            "competency_scores": competency_scores,
            "interviewer_notes": "",
            "ai_summary": ai_summary,
            "evidence_citations": evidence_citations,
            "status": "draft",
            "generated_at": now,
        }
        self.repo.put(self.table, item, condition=None)
        return self._to_response(item)

    def update(
        self, org_id: str, session_id: str, data: EvaluationUpdate
    ) -> EvaluationResponse:
        # Find the evaluation
        eval_resp = self.get(org_id, session_id)
        if eval_resp.status == "finalized":
            raise ValidationError("Cannot edit a finalized evaluation")

        updates = data.model_dump(exclude_none=True)
        if not updates:
            return eval_resp

        item = self.repo.update(
            self.table,
            keys.pk_transcript(session_id),
            keys.sk_evaluation(eval_resp.id),
            updates,
        )
        return self._to_response(item)

    def finalize(self, org_id: str, session_id: str) -> EvaluationResponse:
        eval_resp = self.get(org_id, session_id)
        if eval_resp.status == "finalized":
            raise ValidationError("Evaluation is already finalized")

        item = self.repo.update(
            self.table,
            keys.pk_transcript(session_id),
            keys.sk_evaluation(eval_resp.id),
            {"status": "finalized"},
        )
        return self._to_response(item)

    def _to_response(self, item: dict) -> EvaluationResponse:
        return EvaluationResponse(
            id=item["id"],
            session_id=item["session_id"],
            org_id=item.get("org_id", ""),
            overall_score=int(item.get("overall_score", 0)),
            recommendation=item.get("recommendation", ""),
            competency_scores=item.get("competency_scores", []),
            interviewer_notes=item.get("interviewer_notes", ""),
            ai_summary=item.get("ai_summary", ""),
            evidence_citations=item.get("evidence_citations", []),
            status=item.get("status", "draft"),
            generated_at=item.get("generated_at", ""),
        )
