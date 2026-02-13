from fastapi import APIRouter

from app.dependencies import CurrentUser, Repo
from app.frameworks.schemas import (
    FrameworkCreate,
    FrameworkListResponse,
    FrameworkResponse,
    FrameworkUpdate,
)
from app.frameworks.service import FrameworkService

router = APIRouter(prefix="/api/frameworks", tags=["frameworks"])


@router.post("", response_model=FrameworkResponse, status_code=201)
async def create_framework(data: FrameworkCreate, current_user: CurrentUser, repo: Repo):
    service = FrameworkService(repo)
    return service.create(current_user["org_id"], data)


@router.get("", response_model=FrameworkListResponse)
async def list_frameworks(
    current_user: CurrentUser,
    repo: Repo,
    limit: int = 20,
    cursor: str | None = None,
    type: str | None = None,
):
    service = FrameworkService(repo)
    items, next_cursor = service.list(
        current_user["org_id"], limit=limit, cursor=cursor, fw_type=type
    )
    return FrameworkListResponse(items=items, next_cursor=next_cursor)


@router.get("/{framework_id}", response_model=FrameworkResponse)
async def get_framework(framework_id: str, current_user: CurrentUser, repo: Repo):
    service = FrameworkService(repo)
    return service.get(current_user["org_id"], framework_id)


@router.put("/{framework_id}", response_model=FrameworkResponse)
async def update_framework(
    framework_id: str, data: FrameworkUpdate, current_user: CurrentUser, repo: Repo
):
    service = FrameworkService(repo)
    return service.update(current_user["org_id"], framework_id, data)
