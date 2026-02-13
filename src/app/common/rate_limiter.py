import logging

from fastapi import Request, Response
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)


def _get_client_key(request: Request) -> str:
    """Extract client identifier for rate limiting.

    Uses the Authorization header's user identity if available,
    falling back to IP address.
    """
    auth = request.headers.get("authorization", "")
    if auth:
        # Use a hash of the token as the key to avoid storing full tokens
        import hashlib
        return hashlib.sha256(auth.encode()).hexdigest()[:16]
    return get_remote_address(request)


limiter = Limiter(key_func=_get_client_key)


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> Response:
    return JSONResponse(
        status_code=429,
        content={
            "detail": "Rate limit exceeded. Please try again later.",
            "retry_after": exc.detail,
        },
    )
