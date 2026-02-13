from fastapi import APIRouter

from app.dependencies import CurrentUser, Repo
from app.questions.schemas import (
    QuestionCreate,
    QuestionListResponse,
    QuestionResponse,
    QuestionUpdate,
)
from app.questions.service import QuestionService

router = APIRouter(prefix="/api/questions", tags=["questions"])


@router.post("", response_model=QuestionResponse, status_code=201)
async def create_question(data: QuestionCreate, current_user: CurrentUser, repo: Repo):
    service = QuestionService(repo)
    return service.create(current_user["org_id"], data)


@router.get("", response_model=QuestionListResponse)
async def list_questions(
    current_user: CurrentUser,
    repo: Repo,
    limit: int = 50,
    cursor: str | None = None,
    category: str | None = None,
    plan_id: str | None = None,
):
    service = QuestionService(repo)
    items, next_cursor = service.list(
        current_user["org_id"],
        limit=limit,
        cursor=cursor,
        category=category,
        plan_id=plan_id,
    )
    return QuestionListResponse(items=items, next_cursor=next_cursor)


@router.get("/{question_id}", response_model=QuestionResponse)
async def get_question(question_id: str, current_user: CurrentUser, repo: Repo):
    service = QuestionService(repo)
    return service.get(current_user["org_id"], question_id)


@router.put("/{question_id}", response_model=QuestionResponse)
async def update_question(
    question_id: str, data: QuestionUpdate, current_user: CurrentUser, repo: Repo
):
    service = QuestionService(repo)
    return service.update(current_user["org_id"], question_id, data)


@router.delete("/{question_id}", status_code=204)
async def delete_question(question_id: str, current_user: CurrentUser, repo: Repo):
    service = QuestionService(repo)
    service.delete(current_user["org_id"], question_id)
