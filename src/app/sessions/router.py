import logging

import boto3
from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.config import Settings
from app.dependencies import AppSettings, CurrentUser, Repo

logger = logging.getLogger(__name__)
from app.sessions.schemas import (
    PlaybackResponse,
    SessionCreate,
    SessionListResponse,
    SessionResponse,
    SessionStartResponse,
    TranscriptResponse,
    UploadChunkResponse,
)
from app.sessions.service import SessionService

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _runtime_id_from_arn(runtime_arn: str) -> str:
    """Extract AgentCore runtime ID from runtime ARN."""
    marker = ":runtime/"
    if marker not in runtime_arn:
        raise ValueError(f"Invalid AgentCore runtime ARN: {runtime_arn}")
    return runtime_arn.split(marker, 1)[1]


def _resolve_endpoint_name(
    settings: Settings,
    runtime_arn: str,
    configured_endpoint: str | None,
) -> tuple[str | None, dict[str, str]]:
    """Validate runtime/endpoint readiness and choose qualifier.

    Returns:
        (endpoint_name_to_use, diagnostics)
    """
    diagnostics: dict[str, str] = {}
    endpoint_name = configured_endpoint or None

    # Local mode uses mocked resources; skip AWS control-plane checks.
    if settings.is_local:
        return endpoint_name, diagnostics

    try:
        runtime_id = _runtime_id_from_arn(runtime_arn)
        diagnostics["runtime_id"] = runtime_id

        control = boto3.client(
            "bedrock-agentcore-control",
            region_name=settings.aws_region,
        )

        runtime = control.get_agent_runtime(agentRuntimeId=runtime_id)
        runtime_status = runtime.get("status", "")
        diagnostics["runtime_status"] = runtime_status

        if runtime_status and runtime_status != "READY":
            failure_reason = runtime.get("failureReason", "")
            raise HTTPException(
                status_code=503,
                detail=(
                    f"AgentCore runtime is {runtime_status}"
                    + (f": {failure_reason}" if failure_reason else "")
                ),
            )

        if endpoint_name:
            try:
                endpoint = control.get_agent_runtime_endpoint(
                    agentRuntimeId=runtime_id,
                    endpointName=endpoint_name,
                )
                endpoint_status = endpoint.get("status", "")
                diagnostics["endpoint_status"] = endpoint_status
                diagnostics["endpoint_name"] = endpoint_name

                # If qualifier endpoint exists but isn't ready, fall back to default.
                if endpoint_status and endpoint_status != "READY":
                    logger.warning(
                        "AgentCore endpoint %s is %s; falling back to default endpoint",
                        endpoint_name,
                        endpoint_status,
                    )
                    endpoint_name = None
            except control.exceptions.ResourceNotFoundException:
                logger.warning(
                    "AgentCore endpoint %s not found; falling back to default endpoint",
                    endpoint_name,
                )
                endpoint_name = None
    except HTTPException:
        raise
    except Exception:
        # Non-fatal: if readiness checks fail (e.g., IAM lag), continue with configured value.
        logger.exception("Unable to validate AgentCore runtime/endpoint readiness")

    return endpoint_name, diagnostics


@router.post("", response_model=SessionResponse, status_code=201)
async def create_session(
    data: SessionCreate, current_user: CurrentUser, repo: Repo, settings: AppSettings
):
    service = SessionService(repo, settings)
    return service.create(current_user["org_id"], current_user["sub"], data)


@router.get("", response_model=SessionListResponse)
async def list_sessions(
    current_user: CurrentUser,
    repo: Repo,
    settings: AppSettings,
    limit: int = 20,
    cursor: str | None = None,
    plan_id: str | None = None,
):
    service = SessionService(repo, settings)
    items, next_cursor = service.list(
        current_user["org_id"], limit=limit, cursor=cursor, plan_id=plan_id
    )
    return SessionListResponse(items=items, next_cursor=next_cursor)


@router.get("/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: str, current_user: CurrentUser, repo: Repo, settings: AppSettings
):
    service = SessionService(repo, settings)
    return service.get(current_user["org_id"], session_id)


@router.post("/{session_id}/start", response_model=SessionStartResponse)
async def start_session(
    session_id: str, current_user: CurrentUser, repo: Repo, settings: AppSettings
):
    service = SessionService(repo, settings)
    return service.start(current_user["org_id"], session_id)


@router.post("/{session_id}/end", response_model=SessionResponse)
async def end_session(
    session_id: str,
    current_user: CurrentUser,
    repo: Repo,
    settings: AppSettings,
    background_tasks: BackgroundTasks,
):
    service = SessionService(repo, settings)
    result = service.end(current_user["org_id"], session_id)

    # Trigger evaluation pipeline asynchronously
    from app.evaluations.pipeline import run_evaluation_pipeline

    background_tasks.add_task(
        run_evaluation_pipeline,
        repo=repo,
        settings=settings,
        org_id=current_user["org_id"],
        session_id=session_id,
        plan_id=result.plan_id,
    )
    return result


@router.post("/{session_id}/upload-chunk", response_model=UploadChunkResponse)
async def upload_chunk(
    session_id: str,
    current_user: CurrentUser,
    repo: Repo,
    settings: AppSettings,
    chunk_index: int = 0,
    content_type: str = "video/webm",
):
    service = SessionService(repo, settings)
    return service.get_upload_chunk_url(
        current_user["org_id"], session_id, chunk_index, content_type
    )


@router.get("/{session_id}/transcript", response_model=TranscriptResponse)
async def get_transcript(
    session_id: str, current_user: CurrentUser, repo: Repo, settings: AppSettings
):
    service = SessionService(repo, settings)
    # Verify the session belongs to this org
    service.get(current_user["org_id"], session_id)
    return service.get_transcript(current_user["org_id"], session_id)


@router.get("/{session_id}/recording")
async def get_recording(
    session_id: str, current_user: CurrentUser, repo: Repo, settings: AppSettings
):
    service = SessionService(repo, settings)
    service.get(current_user["org_id"], session_id)
    url = service.get_recording_url(current_user["org_id"], session_id)
    return {"recording_url": url}


@router.get("/{session_id}/playback", response_model=PlaybackResponse)
async def get_playback(
    session_id: str, current_user: CurrentUser, repo: Repo, settings: AppSettings
):
    service = SessionService(repo, settings)
    service.get(current_user["org_id"], session_id)
    recording_url = service.get_recording_url(current_user["org_id"], session_id)
    transcript = service.get_transcript(current_user["org_id"], session_id)
    return PlaybackResponse(recording_url=recording_url, transcript=transcript)


@router.post("/{session_id}/ws-url")
async def get_websocket_url(
    session_id: str,
    current_user: CurrentUser,
    repo: Repo,
    settings: AppSettings,
):
    """Generate a pre-signed WebSocket URL for direct connection to AgentCore Runtime.

    The pre-signed URL includes SigV4 credentials in query params so browsers
    can connect without custom headers. Valid for 5 minutes (AgentCore max).
    """
    runtime_arn = settings.agentcore_runtime_arn
    if not runtime_arn:
        raise HTTPException(
            status_code=503,
            detail="AgentCore Runtime ARN not configured",
        )

    # Verify session exists and belongs to user's org
    service = SessionService(repo, settings)
    session = service.get(current_user["org_id"], session_id)

    try:
        from bedrock_agentcore.runtime import AgentCoreRuntimeClient

        # Encode org_id and user_id into the AgentCore session_id so the
        # WebSocket handler can resolve them without a JWT token (SigV4
        # handles auth at the AgentCore proxy layer).
        # Use "__" as separator since AgentCore session IDs must be URL-safe.
        org_id = current_user["org_id"]
        user_id = current_user["sub"]
        composite_session_id = f"{org_id}__{user_id}__{session_id}"
        endpoint_name, diagnostics = _resolve_endpoint_name(
            settings=settings,
            runtime_arn=runtime_arn,
            configured_endpoint=settings.agentcore_endpoint,
        )

        client = AgentCoreRuntimeClient(region=settings.aws_region)
        try:
            presigned_url = client.generate_presigned_url(
                runtime_arn=runtime_arn,
                session_id=composite_session_id,
                endpoint_name=endpoint_name,
                expires=300,  # 5 min — AgentCore max
            )
        except Exception:
            # Retry once without qualifier in case endpoint routing is misconfigured.
            if endpoint_name:
                logger.exception(
                    "Failed to generate presigned URL with endpoint %s; retrying default endpoint",
                    endpoint_name,
                )
                endpoint_name = None
                presigned_url = client.generate_presigned_url(
                    runtime_arn=runtime_arn,
                    session_id=composite_session_id,
                    endpoint_name=None,
                    expires=300,
                )
            else:
                raise

        logger.info(
            "Generated pre-signed WS URL for session %s (expires 300s, endpoint=%s)",
            session_id,
            endpoint_name or "default",
        )

        return {
            "ws_url": presigned_url,
            "expires_in": 300,
            "session_id": session_id,
            "endpoint_name": endpoint_name,
            "runtime_status": diagnostics.get("runtime_status", ""),
            "endpoint_status": diagnostics.get("endpoint_status", ""),
        }

    except ImportError:
        logger.error("bedrock-agentcore SDK not installed")
        raise HTTPException(
            status_code=503,
            detail="AgentCore Runtime client not available",
        )
    except Exception as e:
        logger.error("Failed to generate pre-signed WS URL: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate WebSocket URL: {str(e)}",
        )
