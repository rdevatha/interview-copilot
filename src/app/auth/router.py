from fastapi import APIRouter, HTTPException, Request, status

from app.auth.schemas import AuthResponse, CognitoRegisterRequest, LoginRequest, RefreshRequest, RegisterRequest
from app.auth.service import AuthService
from app.common.rate_limiter import limiter
from app.dependencies import AppSettings, Repo

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse)
@limiter.limit("10/minute")
async def register(request: Request, data: RegisterRequest, repo: Repo, settings: AppSettings):
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Self registration is disabled. Contact your administrator.",
    )


@router.post("/register/cognito")
@limiter.limit("10/minute")
async def register_cognito(request: Request, data: CognitoRegisterRequest, repo: Repo, settings: AppSettings):
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Self registration is disabled. Contact your administrator.",
    )


@router.post("/login", response_model=AuthResponse)
@limiter.limit("10/minute")
async def login(request: Request, data: LoginRequest, repo: Repo, settings: AppSettings):
    service = AuthService(repo, settings)
    return service.login(data)


@router.post("/refresh", response_model=AuthResponse)
@limiter.limit("20/minute")
async def refresh(request: Request, data: RefreshRequest, repo: Repo, settings: AppSettings):
    service = AuthService(repo, settings)
    return service.refresh(data.refresh_token)
