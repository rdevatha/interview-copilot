from datetime import datetime, timezone

import ulid

from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_prep_table_name


class TaskManager:
    def __init__(self, repo: Repository):
        self.repo = repo
        self.table = get_prep_table_name()

    def create(self, org_id: str, task_type: str) -> str:
        task_id = str(ulid.new())
        now = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_org(org_id),
            "SK": keys.sk_task(task_id),
            "id": task_id,
            "org_id": org_id,
            "task_type": task_type,
            "status": "pending",
            "result": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
        }
        self.repo.put(self.table, item)
        return task_id

    def get(self, org_id: str, task_id: str) -> dict:
        return self.repo.get_or_raise(
            self.table,
            keys.pk_org(org_id),
            keys.sk_task(task_id),
            resource="Task",
        )

    def update_status(
        self, org_id: str, task_id: str, status: str, result: dict | None = None, error: str | None = None
    ) -> None:
        updates: dict = {
            "status": status,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        if result is not None:
            updates["result"] = result
        if error is not None:
            updates["error"] = error
        self.repo.update(
            self.table,
            keys.pk_org(org_id),
            keys.sk_task(task_id),
            updates,
        )
