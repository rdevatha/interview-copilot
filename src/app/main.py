import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from slowapi.errors import RateLimitExceeded

from app.common.error_handlers import register_error_handlers
from app.common.middleware import CorrelationIdMiddleware
from app.common.rate_limiter import limiter, rate_limit_exceeded_handler
from app.config import get_settings
from app.db.client import create_dynamodb_resource

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.dynamodb = create_dynamodb_resource(settings)

    # Initialize OpenTelemetry
    from app.observability.telemetry import setup_telemetry
    provider = setup_telemetry(settings)
    app.state.otel_provider = provider

    yield

    # Shutdown telemetry
    if provider:
        provider.shutdown()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Interview Copilot API",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Rate limiting
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    app.add_middleware(CorrelationIdMiddleware)
    register_error_handlers(app)

    # Instrument FastAPI with OpenTelemetry
    from app.observability.telemetry import instrument_fastapi
    instrument_fastapi(app, settings)

    @app.get("/api/health")
    async def health():
        return {"status": "ok"}

    # Routers are registered here as they are built
    from app.auth.router import router as auth_router
    from app.users.router import router as users_router
    from app.plans.router import router as plans_router
    from app.questions.router import router as questions_router
    from app.frameworks.router import router as frameworks_router
    from app.tasks.router import router as tasks_router
    from app.sessions.router import router as sessions_router
    from app.evaluations.router import router as evaluations_router
    # NOTE: copilot WebSocket is now in the AgentCore Runtime container
    # (agentcore_app/websocket_handler.py), not in this Lambda app.

    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(plans_router)
    app.include_router(questions_router)
    app.include_router(frameworks_router)
    app.include_router(tasks_router)
    app.include_router(sessions_router)
    app.include_router(evaluations_router)

    return app
