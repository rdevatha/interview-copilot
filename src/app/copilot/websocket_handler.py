import asyncio
import base64
import json
import logging
import time

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.config import get_settings
from app.copilot.schemas import ErrorEvent, ProgressEvent
from app.copilot.suggestion_engine import SuggestionEngine
from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_prep_table_name
from app.sessions.service import SessionService

logger = logging.getLogger(__name__)

router = APIRouter()

# Transcript batching interval — segments are accumulated and sent to
# AgentCore every 15-20 seconds per spec.
SUGGESTION_INTERVAL_SECONDS = 18

# Progress update interval — sent every ~2 minutes
PROGRESS_INTERVAL_SECONDS = 120


async def _authenticate_ws(token: str) -> dict | None:
    """Validate a JWT token for WebSocket auth. Returns user dict or None."""
    settings = get_settings()
    try:
        if settings.is_local:
            from app.auth.jwt import decode_local_token
            return decode_local_token(token, settings.local_auth_secret)
        else:
            from app.auth.jwt import decode_cognito_token
            return await decode_cognito_token(token, settings)
    except Exception:
        logger.exception("WebSocket auth failed")
        return None


def _load_plan_and_questions(repo: Repository, org_id: str, plan_id: str) -> tuple[dict, list[dict]]:
    """Fetch plan and its questions from DynamoDB."""
    prep_table = get_prep_table_name()
    plan_item = repo.get_or_raise(
        prep_table,
        keys.pk_org(org_id),
        keys.sk_plan(plan_id),
        resource="Plan",
    )
    questions, _ = repo.query(
        prep_table,
        keys.pk_org(org_id),
        sk_prefix="Q#",
        limit=100,
    )
    scoped = [q for q in questions if (q.get("plan_id") or "") == plan_id]
    return plan_item, scoped


@router.websocket("/ws/copilot/{session_id}")
async def copilot_ws(
    websocket: WebSocket,
    session_id: str,
    token: str = Query(...),
):
    """WebSocket endpoint for real-time copilot during an interview session.

    Supports three inbound message types:
    - ``transcript``: Finalized transcript segments (from Transcribe or client)
    - ``audio``:      Raw PCM audio chunks forwarded to Transcribe Streaming
    - ``action``:     Client actions (mark_asked, dismiss, request_suggestion)

    Outbound messages:
    - ``suggestion``:  Copilot suggestions from AgentCore
    - ``progress``:    Interview progress updates (every ~2 min)
    - ``error``:       Error notifications
    """
    user = await _authenticate_ws(token)
    if not user:
        await websocket.close(code=4001, reason="Authentication failed")
        return

    await websocket.accept()

    settings = get_settings()
    dynamodb = websocket.app.state.dynamodb
    repo = Repository(dynamodb)

    # Verify session exists and is live
    session_service = SessionService(repo, settings)
    try:
        session = session_service.get(user["org_id"], session_id)
    except Exception:
        await websocket.send_json(ErrorEvent(message="Session not found", code="session_not_found").model_dump())
        await websocket.close(code=4004, reason="Session not found")
        return

    if session.status != "live":
        await websocket.send_json(ErrorEvent(message="Session is not live", code="session_not_live").model_dump())
        await websocket.close(code=4003, reason="Session not live")
        return

    # Load plan & questions for the suggestion engine
    try:
        plan_item, questions = _load_plan_and_questions(repo, user["org_id"], session.plan_id)
    except Exception:
        await websocket.send_json(ErrorEvent(message="Failed to load plan data", code="plan_load_error").model_dump())
        await websocket.close(code=4005, reason="Plan load error")
        return

    engine = SuggestionEngine(
        repo=repo,
        settings=settings,
        session_id=session_id,
        org_id=user["org_id"],
        user_id=user["sub"],
        plan=plan_item,
        questions=questions,
    )

    segments_since_suggestion = 0
    suggestion_task: asyncio.Task | None = None
    progress_task: asyncio.Task | None = None
    session_start_time = time.time()

    async def periodic_suggestion():
        """Batch transcript segments every 15-20 s and generate suggestions via AgentCore."""
        nonlocal segments_since_suggestion
        while True:
            await asyncio.sleep(SUGGESTION_INTERVAL_SECONDS)
            if segments_since_suggestion >= 1:
                suggestion = engine.generate_suggestion()
                if suggestion:
                    try:
                        await websocket.send_json(suggestion.model_dump())
                    except Exception:
                        break
                segments_since_suggestion = 0

    async def periodic_progress():
        """Send progress updates every ~2 minutes per spec."""
        while True:
            await asyncio.sleep(PROGRESS_INTERVAL_SECONDS)
            elapsed = (time.time() - session_start_time) / 60
            total_q = len(questions)
            asked = len(engine.questions_asked)

            # Determine pacing
            if total_q > 0:
                expected_pct = elapsed / max(
                    1,
                    plan_item.get("total_time_minutes", plan_item.get("duration_minutes", 60)),
                )
                actual_pct = asked / total_q
                if actual_pct >= expected_pct - 0.1:
                    pace = "on_track"
                elif actual_pct < expected_pct - 0.2:
                    pace = "behind"
                else:
                    pace = "ahead"
            else:
                pace = "on_track"

            try:
                await websocket.send_json(ProgressEvent(
                    elapsed_minutes=int(elapsed),
                    questions_asked=asked,
                    total_questions=total_q,
                    competencies_covered=engine.competencies_covered,
                    time_elapsed_min=round(elapsed, 1),
                    pace_status=pace,
                    message=f"{asked}/{total_q} questions asked, pacing: {pace}",
                ).model_dump())
            except Exception:
                break

    try:
        # Start background loops
        suggestion_task = asyncio.create_task(periodic_suggestion())
        progress_task = asyncio.create_task(periodic_progress())

        # Send initial progress
        await websocket.send_json(ProgressEvent(
            total_questions=len(questions),
            message="Copilot connected. Listening for transcript...",
        ).model_dump())
        initial_suggestion = engine.generate_suggestion()
        if initial_suggestion:
            await websocket.send_json(initial_suggestion.model_dump())

        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json(ErrorEvent(message="Invalid JSON", code="invalid_json").model_dump())
                continue

            msg_type = data.get("type", "")

            if msg_type == "transcript":
                engine.add_segment(
                    speaker=data.get("speaker", "unknown"),
                    text=data.get("text", ""),
                    start_time=data.get("start_time", ""),
                    end_time=data.get("end_time", ""),
                )
                # Persist transcript segment
                session_service.add_transcript_segment(
                    session_id=session_id,
                    speaker=data.get("speaker", "unknown"),
                    text=data.get("text", ""),
                    start_time=data.get("start_time", ""),
                    end_time=data.get("end_time", ""),
                    confidence=data.get("confidence", 1.0),
                    is_final=data.get("is_final", True),
                )
                segments_since_suggestion += 1

            elif msg_type == "audio":
                # Raw PCM audio — in production this is forwarded to
                # Amazon Transcribe Streaming via a separate connection.
                # Transcribe results come back as "transcript" events.
                # In local mode, audio chunks are ignored (client sends
                # pre-transcribed text directly).
                _channel = data.get("channel", "interviewer")
                _audio_data = data.get("data", "")
                if _audio_data and not settings.is_local:
                    # TODO: Forward to Transcribe Streaming connection
                    logger.debug(
                        "Audio chunk received: channel=%s, bytes=%d",
                        _channel,
                        len(base64.b64decode(_audio_data)),
                    )

            elif msg_type == "action":
                action = data.get("action", "")
                payload = data.get("payload", {})

                if action == "request_suggestion":
                    suggestion = engine.generate_suggestion()
                    if suggestion:
                        await websocket.send_json(suggestion.model_dump())

                elif action == "mark_asked":
                    question_text = (
                        payload.get("question")
                        or payload.get("question_ref")
                        or payload.get("question_id")
                        or ""
                    )
                    engine.mark_question_asked(
                        question_text,
                        payload.get("competency", ""),
                    )
                    await websocket.send_json(ProgressEvent(
                        questions_asked=len(engine.questions_asked),
                        total_questions=len(questions),
                        competencies_covered=engine.competencies_covered,
                        message="Question marked as asked.",
                    ).model_dump())
                    next_suggestion = engine.generate_suggestion()
                    if next_suggestion:
                        await websocket.send_json(next_suggestion.model_dump())

                elif action == "dismiss":
                    engine.dismiss_suggestion(
                        payload.get("suggestion_type") or payload.get("question_ref", ""),
                        payload.get("reason", ""),
                    )

                else:
                    await websocket.send_json(ErrorEvent(
                        message=f"Unknown action: {action}",
                        code="unknown_action",
                    ).model_dump())

            else:
                await websocket.send_json(ErrorEvent(message=f"Unknown message type: {msg_type}", code="unknown_type").model_dump())

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected for session %s", session_id)
    except Exception:
        logger.exception("WebSocket error for session %s", session_id)
    finally:
        if suggestion_task and not suggestion_task.done():
            suggestion_task.cancel()
        if progress_task and not progress_task.done():
            progress_task.cancel()
