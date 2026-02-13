from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile

from app.dependencies import AppSettings, CurrentUser, Repo
from app.plans.schemas import PlanCreate, PlanListResponse, PlanResponse, PlanUpdate
from app.plans.service import PlanService

router = APIRouter(prefix="/api/plans", tags=["plans"])


@router.post("", response_model=PlanResponse, status_code=201)
async def create_plan(data: PlanCreate, current_user: CurrentUser, repo: Repo):
    service = PlanService(repo)
    return service.create(current_user["org_id"], current_user["sub"], data)


@router.get("", response_model=PlanListResponse)
async def list_plans(
    current_user: CurrentUser,
    repo: Repo,
    limit: int = 20,
    cursor: str | None = None,
):
    service = PlanService(repo)
    items, next_cursor = service.list(current_user["org_id"], limit=limit, cursor=cursor)
    return PlanListResponse(items=items, next_cursor=next_cursor)


@router.get("/{plan_id}", response_model=PlanResponse)
async def get_plan(plan_id: str, current_user: CurrentUser, repo: Repo):
    service = PlanService(repo)
    return service.get(current_user["org_id"], plan_id)


@router.put("/{plan_id}", response_model=PlanResponse)
async def update_plan(plan_id: str, data: PlanUpdate, current_user: CurrentUser, repo: Repo):
    service = PlanService(repo)
    return service.update(current_user["org_id"], plan_id, data)


@router.delete("/{plan_id}", status_code=204)
async def delete_plan(plan_id: str, current_user: CurrentUser, repo: Repo):
    service = PlanService(repo)
    service.delete(current_user["org_id"], plan_id)


@router.post("/{plan_id}/generate")
@router.post("/{plan_id}/generate-questions")
async def generate_questions(
    plan_id: str,
    current_user: CurrentUser,
    repo: Repo,
    settings: AppSettings,
    background_tasks: BackgroundTasks,
    count: int = 10,
):
    from app.plans.ai_generator import generate_questions_task
    from app.tasks.manager import TaskManager

    plan_service = PlanService(repo)
    plan = plan_service.get(current_user["org_id"], plan_id)

    task_mgr = TaskManager(repo)
    task_id = task_mgr.create(current_user["org_id"], "question_generation")

    background_tasks.add_task(
        generate_questions_task,
        repo=repo,
        settings=settings,
        org_id=current_user["org_id"],
        plan=plan,
        task_id=task_id,
        count=count,
    )
    return {"task_id": task_id}


@router.post("/{plan_id}/import")
async def import_questions(
    plan_id: str,
    file: UploadFile,
    current_user: CurrentUser,
    repo: Repo,
):
    from app.common.csv_parser import parse_questions_csv
    from app.questions.service import QuestionService

    plan_service = PlanService(repo)
    plan_service.get(current_user["org_id"], plan_id)  # verify plan exists

    content = await file.read()
    text = content.decode("utf-8")
    questions, errors = parse_questions_csv(text)

    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})

    q_service = QuestionService(repo)
    created = []
    for q in questions:
        result = q_service.create(
            current_user["org_id"],
            q.model_copy(update={"plan_id": plan_id}),
        )
        created.append(result)

    return {"imported": len(created), "questions": created}
