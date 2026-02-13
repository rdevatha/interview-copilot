from fastapi import APIRouter

from app.dependencies import CurrentUser, Repo
from app.users.schemas import UserResponse
from app.users.service import UserService

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: CurrentUser, repo: Repo):
    service = UserService(repo)
    profile = service.get_profile(current_user["sub"])
    return UserResponse(
        id=profile["id"],
        email=profile["email"],
        name=profile["name"],
        org_id=profile["org_id"],
        role=profile["role"],
        created_at=profile["created_at"],
    )
