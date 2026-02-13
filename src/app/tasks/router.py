from fastapi import APIRouter

from app.dependencies import CurrentUser, Repo
from app.tasks.manager import TaskManager

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("/{task_id}")
async def get_task(task_id: str, current_user: CurrentUser, repo: Repo):
    mgr = TaskManager(repo)
    task = mgr.get(current_user["org_id"], task_id)
    return {
        "id": task["id"],
        "task_type": task["task_type"],
        "status": task["status"],
        "result": task.get("result"),
        "error": task.get("error"),
        "created_at": task["created_at"],
        "updated_at": task["updated_at"],
    }
