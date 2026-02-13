"""AgentCore Runtime standard HTTP invocation endpoint.

``POST /invocations`` is the standard HTTP endpoint that AgentCore Runtime
expects containers to expose for synchronous invocations (tool calls,
health pings, agent queries).
"""

import logging
from typing import Any

from fastapi import APIRouter, Request

from app.ai.agent_core import AgentCoreClient
from app.config import get_settings

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/invocations")
async def invocations(request: Request) -> dict[str, Any]:
    """Handle AgentCore Runtime HTTP invocations.

    Supports action types:
    - ``ping``: Health/readiness check
    - ``invoke``: Synchronous agent invocation (tool call)
    - ``query_kb``: Knowledge base retrieval
    """
    body = await request.json()
    action = body.get("action", "ping")
    logger.info("AgentCore invocation received: action=%s", action)

    if action == "ping":
        logger.info("AgentCore ping handled")
        return {"status": "ok", "runtime": "agentcore"}

    settings = get_settings()

    if action == "invoke":
        agent = AgentCoreClient(settings)
        session_id = body.get("session_id", "default")
        result = agent.invoke_agent(
            input_text=body.get("input_text", ""),
            session_id=session_id,
            memory_id=body.get("memory_id"),
            enable_trace=body.get("enable_trace", False),
        )
        logger.info("AgentCore invoke handled: session_id=%s", session_id)
        return result

    if action == "query_kb":
        agent = AgentCoreClient(settings)
        query = body.get("query", "")
        results = agent.retrieve_from_kb(
            query=query,
            top_k=body.get("top_k", 5),
        )
        logger.info("AgentCore query_kb handled: query_len=%s", len(query))
        return {"results": results}

    logger.warning("AgentCore invocation unknown action: %s", action)
    return {"error": f"Unknown action: {action}"}
