from datetime import datetime, timezone

import ulid

from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_prep_table_name
from app.plans.schemas import PlanCreate, PlanResponse, PlanUpdate


class PlanService:
    def __init__(self, repo: Repository):
        self.repo = repo
        self.table = get_prep_table_name()

    def create(self, org_id: str, user_id: str, data: PlanCreate) -> PlanResponse:
        plan_id = str(ulid.new())
        now = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_org(org_id),
            "SK": keys.sk_plan(plan_id),
            "GSI1PK": keys.gsi1pk_user(user_id),
            "id": plan_id,
            "org_id": org_id,
            "creator_id": user_id,
            "title": data.title,
            "role_title": data.role_title,
            "job_description": data.job_description,
            "framework_id": data.framework_id or "",
            "status": "draft",
            "total_time_minutes": data.total_time_minutes,
            "created_at": now,
            "updated_at": now,
        }
        self.repo.put(self.table, item)
        return self._to_response(item)

    def get(self, org_id: str, plan_id: str) -> PlanResponse:
        item = self.repo.get_or_raise(
            self.table,
            keys.pk_org(org_id),
            keys.sk_plan(plan_id),
            resource="Plan",
        )
        return self._to_response(item)

    def list(
        self, org_id: str, limit: int = 20, cursor: str | None = None
    ) -> tuple[list[PlanResponse], str | None]:
        items, next_cursor = self.repo.query(
            self.table, keys.pk_org(org_id), sk_prefix="PLAN#", limit=limit, cursor=cursor
        )
        return [self._to_response(i) for i in items], next_cursor

    def update(self, org_id: str, plan_id: str, data: PlanUpdate) -> PlanResponse:
        updates = data.model_dump(exclude_none=True)
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        item = self.repo.update(
            self.table, keys.pk_org(org_id), keys.sk_plan(plan_id), updates
        )
        return self._to_response(item)

    def delete(self, org_id: str, plan_id: str) -> None:
        self.repo.update(
            self.table,
            keys.pk_org(org_id),
            keys.sk_plan(plan_id),
            {"status": "archived", "updated_at": datetime.now(timezone.utc).isoformat()},
        )

    def _to_response(self, item: dict) -> PlanResponse:
        return PlanResponse(
            id=item["id"],
            org_id=item["org_id"],
            creator_id=item["creator_id"],
            title=item["title"],
            role_title=item["role_title"],
            job_description=item.get("job_description", ""),
            framework_id=item.get("framework_id") or None,
            status=item["status"],
            total_time_minutes=item.get("total_time_minutes", 60),
            created_at=item["created_at"],
            updated_at=item["updated_at"],
        )
