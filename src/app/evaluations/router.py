from fastapi import APIRouter, BackgroundTasks

from app.dependencies import AppSettings, CurrentUser, Repo
from app.evaluations.pipeline import run_evaluation_pipeline
from app.evaluations.schemas import (
    EvaluationResponse,
    EvaluationUpdate,
)
from app.evaluations.service import EvaluationService
from app.sessions.service import SessionService

router = APIRouter(prefix="/api/sessions/{session_id}/evaluation", tags=["evaluations"])


@router.get("", response_model=EvaluationResponse)
async def get_evaluation(
    session_id: str, current_user: CurrentUser, repo: Repo, settings: AppSettings
):
    # Verify session belongs to this org
    session_service = SessionService(repo, settings)
    session_service.get(current_user["org_id"], session_id)

    service = EvaluationService(repo, settings)
    return service.get(current_user["org_id"], session_id)


@router.put("", response_model=EvaluationResponse)
async def update_evaluation(
    session_id: str,
    data: EvaluationUpdate,
    current_user: CurrentUser,
    repo: Repo,
    settings: AppSettings,
):
    session_service = SessionService(repo, settings)
    session_service.get(current_user["org_id"], session_id)

    service = EvaluationService(repo, settings)
    return service.update(current_user["org_id"], session_id, data)


@router.post("/finalize", response_model=EvaluationResponse)
async def finalize_evaluation(
    session_id: str, current_user: CurrentUser, repo: Repo, settings: AppSettings
):
    session_service = SessionService(repo, settings)
    session_service.get(current_user["org_id"], session_id)

    service = EvaluationService(repo, settings)
    return service.finalize(current_user["org_id"], session_id)


@router.post("/generate")
async def trigger_evaluation(
    session_id: str,
    current_user: CurrentUser,
    repo: Repo,
    settings: AppSettings,
    background_tasks: BackgroundTasks,
):
    """Manually trigger evaluation generation for a completed session."""
    session_service = SessionService(repo, settings)
    session = session_service.get(current_user["org_id"], session_id)

    background_tasks.add_task(
        run_evaluation_pipeline,
        repo=repo,
        settings=settings,
        org_id=current_user["org_id"],
        session_id=session_id,
        plan_id=session.plan_id,
    )
    return {"status": "evaluation_started", "session_id": session_id}
