"""AgentCore Runtime native WebSocket handler for real-time copilot.

This module handles bidirectional WebSocket connections at ``/ws``.
It replaces the Lambda-based WebSocket handler
(``app/copilot/websocket_handler.py``) by running natively inside
the AgentCore Runtime container on port 8080.

Key differences from the Lambda version:
- Endpoint is ``/ws``; AgentCore proxy passes session context via headers
- DynamoDB resource comes from FastAPI app.state (set in lifespan)
- Audio chunks are forwarded to Amazon Transcribe Streaming in-process
  via ``TranscribeStreamingClient`` (instead of returning a URL to the client)
"""

import asyncio
import json
import logging
import time
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from app.config import get_settings
from app.copilot.schemas import ErrorEvent, ProgressEvent
from app.copilot.suggestion_engine import SuggestionEngine
from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_prep_table_name
from app.sessions.service import SessionService

logger = logging.getLogger(__name__)

# Transcript batching interval — 15-20 s per spec
SUGGESTION_INTERVAL_SECONDS = 18

# Progress update interval — every ~2 minutes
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


def _load_plan_and_questions(
    repo: Repository, org_id: str, plan_id: str
) -> tuple[dict, list[dict]]:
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
    # Keep suggestions scoped to the active plan when questions are plan-linked.
    scoped = [q for q in questions if (q.get("plan_id") or "") == plan_id]
    return plan_item, scoped


def _transcript_event(
    speaker: str,
    text: str,
    start_time: str,
    end_time: str,
    confidence: float = 1.0,
    is_final: bool = True,
) -> dict[str, Any]:
    return {
        "type": "transcript",
        "speaker": speaker,
        "text": text,
        "start_time": start_time,
        "end_time": end_time,
        "confidence": confidence,
        "is_final": is_final,
    }


def _handle_transcript(
    engine: SuggestionEngine,
    session_service: SessionService,
    session_id: str,
    speaker: str,
    text: str,
    start_time: str,
    end_time: str,
) -> dict[str, Any]:
    """Callback invoked when Transcribe Streaming produces a finalized segment."""
    engine.add_segment(speaker, text, start_time, end_time)
    session_service.add_transcript_segment(
        session_id=session_id,
        speaker=speaker,
        text=text,
        start_time=start_time,
        end_time=end_time,
    )
    return _transcript_event(
        speaker=speaker,
        text=text,
        start_time=start_time,
        end_time=end_time,
    )


async def copilot_ws_fastapi(
    websocket,
    dynamodb,
    session_id_hint: str | None = None,
    token_hint: str | None = None,
):
    """WebSocket handler for FastAPI (matching AWS sample repo pattern).

    AgentCore strips query params and passes the session ID via the
    ``X-Amzn-Bedrock-AgentCore-Runtime-Session-Id`` header.

    The pre-signed URL endpoint encodes ``org_id__user_id__session_id``
    into the AgentCore session ID.

    Args:
        websocket: FastAPI/Starlette WebSocket.
        dynamodb: boto3 DynamoDB resource.
    """
    try:
        settings = get_settings()
    except Exception as exc:
        await websocket.accept()
        print(f"[WS] get_settings() failed: {exc}", flush=True)
        await websocket.send_json(
            {"type": "error", "code": "config_error", "message": f"Config error: {exc}"}
        )
        await websocket.close(code=1011)
        return

    # --- Resolve identity from AgentCore session header, explicit hints,
    #     or local query params (for tests/local dev) ---
    query_params = getattr(websocket, "query_params", {})
    header_session_id = websocket.headers.get(
        "x-amzn-bedrock-agentcore-runtime-session-id", ""
    )
    raw_session = (
        session_id_hint
        or header_session_id
        or query_params.get("session_id", "")
    )
    token = token_hint or query_params.get("token", "")

    # Reject invalid token before accepting the socket (local/test auth mode).
    authed_user: dict | None = None
    if token:
        authed_user = await _authenticate_ws(token)
        if not authed_user:
            await websocket.close(code=4001, reason="Authentication failed")
            return

    await websocket.accept()
    print(f"[WS] accepted", flush=True)
    print(f"[WS] raw session_id: {raw_session}", flush=True)

    if raw_session and "__" in raw_session:
        parts = raw_session.split("__", 2)
        if len(parts) != 3:
            await websocket.send_json(
                ErrorEvent(
                    message="Invalid composite session format",
                    code="invalid_session",
                ).model_dump()
            )
            await websocket.close(code=4000, reason="Invalid session format")
            return
        org_id, user_id, session_id = parts
        user = {"sub": user_id, "org_id": org_id}
    elif authed_user:
        user = authed_user
        session_id = raw_session
    elif settings.is_local:
        user = {"sub": "local-dev-user", "org_id": "default"}
        session_id = raw_session or "local"
    else:
        await websocket.send_json(
            ErrorEvent(message="Authentication required", code="auth_required").model_dump()
        )
        await websocket.close(code=4001, reason="Authentication required")
        return

    if not session_id:
        await websocket.send_json(
            ErrorEvent(message="Missing session_id", code="missing_session").model_dump()
        )
        await websocket.close(code=4000, reason="Missing session_id")
        return

    print(f"[WS] session={session_id} org={user['org_id']} user={user['sub']}", flush=True)
    logger.info(
        "WebSocket connected: session=%s org=%s user=%s",
        session_id,
        user["org_id"],
        user["sub"],
    )

    try:
        repo = Repository(dynamodb)
    except Exception as exc:
        print(f"[WS] Repository() failed: {exc}", flush=True)
        await websocket.send_json(
            {"type": "error", "code": "db_error", "message": f"DB init error: {exc}"}
        )
        await websocket.close(code=1011)
        return

    # Verify session exists and is live
    session_service = SessionService(repo, settings)
    try:
        session = session_service.get(user["org_id"], session_id)
        print(f"[WS] session found: status={session.status}", flush=True)
    except Exception as exc:
        print(f"[WS] session lookup failed: {exc}", flush=True)
        await websocket.send_json(
            ErrorEvent(message="Session not found", code="session_not_found").model_dump()
        )
        await websocket.close(code=4004, reason="Session not found")
        return

    if session.status != "live":
        await websocket.send_json(
            ErrorEvent(message=f"Session is {session.status}, not live", code="session_not_live").model_dump()
        )
        await websocket.close(code=4003, reason="Session not live")
        return

    # Load plan & questions for the suggestion engine
    try:
        plan_item, questions = _load_plan_and_questions(
            repo, user["org_id"], session.plan_id
        )
    except Exception:
        logger.exception("Failed to load plan for session %s", session_id)
        await websocket.send_json(
            ErrorEvent(message="Failed to load plan data", code="plan_load_error").model_dump()
        )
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
    transcript_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    warned_no_transcribe_client = False

    # Initialize Transcribe Streaming client (for audio → text)
    transcribe_clients: dict[str, Any] = {}
    if not settings.is_local:
        try:
            from agentcore_app.transcribe_client import TranscribeStreamingClient

            def _on_transcript(channel_label: str, speaker: str, text: str, start: str, end: str) -> None:
                nonlocal segments_since_suggestion
                transcript_event = _handle_transcript(
                    engine,
                    session_service,
                    session_id,
                    channel_label or speaker,
                    text,
                    start,
                    end,
                )
                transcript_queue.put_nowait(transcript_event)
                segments_since_suggestion += 1

            # Capture interviewer mic and candidate tab/system audio as two streams.
            transcribe_clients = {
                "interviewer": TranscribeStreamingClient(
                    settings=settings,
                    speaker_hint="interviewer",
                    on_transcript=lambda speaker, text, start, end: _on_transcript(
                        "interviewer", speaker, text, start, end
                    ),
                ),
                "candidate": TranscribeStreamingClient(
                    settings=settings,
                    speaker_hint="candidate",
                    on_transcript=lambda speaker, text, start, end: _on_transcript(
                        "candidate", speaker, text, start, end
                    ),
                ),
            }
            logger.info(
                "Initialized Transcribe clients for channels: %s",
                ", ".join(sorted(transcribe_clients.keys())),
            )
        except Exception:
            logger.exception("Failed to initialize Transcribe Streaming client")
    else:
        logger.warning(
            "ENV=local in runtime; server-side Transcribe disabled for session %s",
            session_id,
        )

    suggestion_task: asyncio.Task | None = None
    progress_task: asyncio.Task | None = None
    transcript_task: asyncio.Task | None = None
    transcribe_tasks: list[asyncio.Task] = []
    session_start_time = time.time()

    async def periodic_suggestion():
        """Batch transcript every 18s and generate suggestions."""
        nonlocal segments_since_suggestion
        while True:
            await asyncio.sleep(SUGGESTION_INTERVAL_SECONDS)
            if segments_since_suggestion >= 1:
                suggestion = engine.generate_suggestion()
                if suggestion:
                    try:
                        logger.info(
                            "Sending periodic suggestion: session=%s type=%s",
                            session_id,
                            suggestion.suggestion_type,
                        )
                        await websocket.send_json(suggestion.model_dump())
                    except Exception:
                        break
                segments_since_suggestion = 0

    async def periodic_progress():
        """Send progress updates every ~2 minutes."""
        while True:
            await asyncio.sleep(PROGRESS_INTERVAL_SECONDS)
            elapsed = (time.time() - session_start_time) / 60
            total_q = len(questions)
            asked = len(engine.questions_asked)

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
                await websocket.send_json(
                    ProgressEvent(
                        elapsed_minutes=int(elapsed),
                        questions_asked=asked,
                        total_questions=total_q,
                        competencies_covered=engine.competencies_covered,
                        time_elapsed_min=round(elapsed, 1),
                        pace_status=pace,
                        message=f"{asked}/{total_q} questions asked, pacing: {pace}",
                    ).model_dump()
                )
            except Exception:
                break

    async def forward_transcript_events():
        """Forward server-side transcript segments to the browser UI."""
        while True:
            event = await transcript_queue.get()
            try:
                await websocket.send_json(event)
            except Exception:
                break

    try:
        # Start background loops
        suggestion_task = asyncio.create_task(periodic_suggestion())
        progress_task = asyncio.create_task(periodic_progress())
        transcript_task = asyncio.create_task(forward_transcript_events())

        # Start Transcribe Streaming connections (interviewer + candidate channels)
        for client in transcribe_clients.values():
            transcribe_tasks.append(asyncio.create_task(client.start()))
        if not transcribe_clients:
            logger.warning(
                "No Transcribe clients available; audio events will be ignored (session=%s)",
                session_id,
            )

        # Send initial progress
        await websocket.send_json(
            ProgressEvent(
                total_questions=len(questions),
                message="Copilot connected. Listening for transcript...",
            ).model_dump()
        )
        logger.info("Sent initial progress for session %s", session_id)
        initial_suggestion = engine.generate_suggestion()
        if initial_suggestion:
            logger.info(
                "Sending initial suggestion: session=%s type=%s",
                session_id,
                initial_suggestion.suggestion_type,
            )
            await websocket.send_json(initial_suggestion.model_dump())

        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json(
                    ErrorEvent(message="Invalid JSON", code="invalid_json").model_dump()
                )
                continue

            msg_type = data.get("type", "")
            logger.info("Received WS message: session=%s type=%s", session_id, msg_type)

            if msg_type == "transcript":
                event = _handle_transcript(
                    engine=engine,
                    session_service=session_service,
                    session_id=session_id,
                    speaker=data.get("speaker", "unknown"),
                    text=data.get("text", ""),
                    start_time=data.get("start_time", ""),
                    end_time=data.get("end_time", ""),
                )
                await websocket.send_json(event)
                segments_since_suggestion += 1

            elif msg_type == "audio":
                audio_data = data.get("data", "")
                channel = str(data.get("channel", "interviewer")).strip().lower()
                if channel not in transcribe_clients:
                    channel = "interviewer"
                transcribe_client = transcribe_clients.get(channel)
                if transcribe_client and audio_data:
                    await transcribe_client.send_audio(audio_data, channel)
                elif audio_data and not warned_no_transcribe_client:
                    warned_no_transcribe_client = True
                    logger.error(
                        "Received audio but no active Transcribe client (session=%s, channel=%s)",
                        session_id,
                        channel,
                    )
                    await websocket.send_json(
                        ErrorEvent(
                            message="Transcription backend is unavailable for this session.",
                            code="transcribe_unavailable",
                        ).model_dump()
                    )

            elif msg_type == "action":
                action = data.get("action", "")
                payload = data.get("payload", {})

                if action == "request_suggestion":
                    suggestion = engine.generate_suggestion()
                    if suggestion:
                        logger.info(
                            "Sending requested suggestion: session=%s type=%s",
                            session_id,
                            suggestion.suggestion_type,
                        )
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
                    await websocket.send_json(
                        ProgressEvent(
                            questions_asked=len(engine.questions_asked),
                            total_questions=len(questions),
                            competencies_covered=engine.competencies_covered,
                            message="Question marked as asked.",
                        ).model_dump()
                    )
                    next_suggestion = engine.generate_suggestion()
                    if next_suggestion:
                        logger.info(
                            "Sending post-mark suggestion: session=%s type=%s",
                            session_id,
                            next_suggestion.suggestion_type,
                        )
                        await websocket.send_json(next_suggestion.model_dump())

                elif action == "dismiss":
                    engine.dismiss_suggestion(
                        payload.get("suggestion_type") or payload.get("question_ref", ""),
                        payload.get("reason", ""),
                    )

                else:
                    await websocket.send_json(
                        ErrorEvent(
                            message=f"Unknown action: {action}",
                            code="unknown_action",
                        ).model_dump()
                    )

            else:
                await websocket.send_json(
                    ErrorEvent(
                        message=f"Unknown message type: {msg_type}",
                        code="unknown_type",
                    ).model_dump()
                )

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected for session %s", session_id)
    except Exception:
        logger.exception("WebSocket error for session %s", session_id)
    finally:
        if suggestion_task and not suggestion_task.done():
            suggestion_task.cancel()
        if progress_task and not progress_task.done():
            progress_task.cancel()
        if transcript_task and not transcript_task.done():
            transcript_task.cancel()
        for task in transcribe_tasks:
            if not task.done():
                task.cancel()
        for client in transcribe_clients.values():
            await client.close()
