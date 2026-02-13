"""AgentCore Runtime container entrypoint.

This app serves:
- ``POST /invocations`` via AgentCore ``@entrypoint``
- real-time WebSocket copilot via AgentCore ``@websocket``
- health endpoints (``/ping``, ``/health``) for container probes
"""

from __future__ import annotations

import logging
import sys
from typing import Any

from starlette.responses import JSONResponse

from agentcore_app.websocket_handler import copilot_ws_fastapi
from app.ai.agent_core import AgentCoreClient
from app.config import get_settings
from app.db.client import create_dynamodb_resource

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stdout,
    force=True,
)
logger = logging.getLogger(__name__)

try:
    from bedrock_agentcore.runtime.app import BedrockAgentCoreApp
except ImportError:  # pragma: no cover - only used when SDK absent
    BedrockAgentCoreApp = None


def _ensure_dynamodb(app_obj) -> Any:
    if not hasattr(app_obj.state, "dynamodb"):
        app_obj.state.dynamodb = create_dynamodb_resource(get_settings())
    return app_obj.state.dynamodb


async def _handle_invocation_payload(payload: dict[str, Any]) -> dict[str, Any]:
    action = payload.get("action", "ping")
    if action == "ping":
        return {"status": "ok", "runtime": "agentcore"}

    settings = get_settings()
    agent = AgentCoreClient(settings)

    if action == "invoke":
        return agent.invoke_agent(
            input_text=payload.get("input_text", ""),
            session_id=payload.get("session_id", "default"),
            memory_id=payload.get("memory_id"),
            enable_trace=payload.get("enable_trace", False),
        )

    if action == "query_kb":
        return {
            "results": agent.retrieve_from_kb(
                query=payload.get("query", ""),
                top_k=payload.get("top_k", 5),
            )
        }

    return {"error": f"Unknown action: {action}"}


def create_app():
    if BedrockAgentCoreApp is not None:
        app = BedrockAgentCoreApp()

        @app.on_event("startup")
        async def startup() -> None:
            _ensure_dynamodb(app)

        @app.route("/ping", methods=["GET"])
        async def ping(_request):
            return JSONResponse({"status": "ok"})

        @app.route("/health", methods=["GET"])
        async def health(_request):
            return JSONResponse({"status": "ok"})

        @app.route("/", methods=["GET"])
        async def root(_request):
            return JSONResponse({"status": "ok"})

        @app.entrypoint
        async def handle_invocation(request, _context):
            try:
                payload = await request.json()
            except Exception:
                payload = {}
            return JSONResponse(await _handle_invocation_payload(payload))

        @app.websocket
        async def handle_websocket(websocket, context):
            dynamodb = _ensure_dynamodb(websocket.app)
            session_id_hint = getattr(context, "session_id", None)
            await copilot_ws_fastapi(
                websocket=websocket,
                dynamodb=dynamodb,
                session_id_hint=session_id_hint,
            )

        return app

    # Fallback app used mainly for local tests when SDK isn't available.
    from fastapi import FastAPI, Request, WebSocket

    app = FastAPI(title="Interview Pilot AgentCore Runtime")

    @app.on_event("startup")
    async def startup() -> None:
        _ensure_dynamodb(app)

    @app.get("/ping")
    @app.get("/health")
    @app.get("/")
    async def health():
        return {"status": "ok"}

    @app.post("/invocations")
    async def invocations(request: Request):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        return await _handle_invocation_payload(payload)

    @app.websocket("/ws")
    async def ws_handler(websocket: WebSocket):
        dynamodb = _ensure_dynamodb(websocket.app)
        await copilot_ws_fastapi(websocket=websocket, dynamodb=dynamodb)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="info")
