from datetime import datetime, timezone

import ulid

from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_prep_table_name
from app.questions.schemas import QuestionCreate, QuestionResponse, QuestionUpdate


class QuestionService:
    def __init__(self, repo: Repository):
        self.repo = repo
        self.table = get_prep_table_name()

    def create(self, org_id: str, data: QuestionCreate) -> QuestionResponse:
        question_id = str(ulid.new())
        now = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_org(org_id),
            "SK": keys.sk_question(question_id),
            "GSI1PK": keys.gsi1pk_category(data.category),
            "id": question_id,
            "org_id": org_id,
            "plan_id": data.plan_id or "",
            "question": data.question,
            "category": data.category,
            "difficulty": data.difficulty,
            "expected_answer": data.expected_answer,
            "eval_criteria": data.eval_criteria,
            "scoring_rubric": data.scoring_rubric,
            "time_estimate_min": data.time_estimate_min,
            "follow_up_probes": data.follow_up_probes,
            "usage_count": 0,
            "tags": data.tags,
            "created_at": now,
            "updated_at": now,
        }
        self.repo.put(self.table, item)
        return self._to_response(item)

    def get(self, org_id: str, question_id: str) -> QuestionResponse:
        item = self.repo.get_or_raise(
            self.table,
            keys.pk_org(org_id),
            keys.sk_question(question_id),
            resource="Question",
        )
        return self._to_response(item)

    def list(
        self,
        org_id: str,
        limit: int = 50,
        cursor: str | None = None,
        category: str | None = None,
        plan_id: str | None = None,
    ) -> tuple[list[QuestionResponse], str | None]:
        if category:
            items, next_cursor = self.repo.query_gsi(
                self.table,
                "GSI1",
                keys.gsi1pk_category(category),
                limit=limit,
                cursor=cursor,
            )
            if plan_id:
                items = [i for i in items if i.get("plan_id", "") == plan_id]
        else:
            items, next_cursor = self.repo.query(
                self.table,
                keys.pk_org(org_id),
                sk_prefix="Q#",
                limit=limit,
                cursor=cursor,
            )
            if plan_id:
                items = [i for i in items if i.get("plan_id", "") == plan_id]
        return [self._to_response(i) for i in items], next_cursor

    def update(self, org_id: str, question_id: str, data: QuestionUpdate) -> QuestionResponse:
        updates = data.model_dump(exclude_none=True)
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        # If category changed, update GSI1PK
        if "category" in updates:
            updates["GSI1PK"] = keys.gsi1pk_category(updates["category"])
        item = self.repo.update(
            self.table,
            keys.pk_org(org_id),
            keys.sk_question(question_id),
            updates,
        )
        return self._to_response(item)

    def delete(self, org_id: str, question_id: str) -> None:
        self.repo.delete(
            self.table,
            keys.pk_org(org_id),
            keys.sk_question(question_id),
        )

    def _to_response(self, item: dict) -> QuestionResponse:
        return QuestionResponse(
            id=item["id"],
            org_id=item["org_id"],
            plan_id=item.get("plan_id") or None,
            question=item["question"],
            category=item["category"],
            difficulty=item.get("difficulty", "medium"),
            expected_answer=item.get("expected_answer", ""),
            eval_criteria=item.get("eval_criteria", []),
            scoring_rubric=item.get("scoring_rubric", {}),
            time_estimate_min=item.get("time_estimate_min", 5),
            follow_up_probes=item.get("follow_up_probes", []),
            usage_count=item.get("usage_count", 0),
            tags=item.get("tags", []),
            created_at=item["created_at"],
            updated_at=item["updated_at"],
        )
