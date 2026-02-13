import logging
import time
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException
from jose import JWTError, jwt, jwk
from jose.utils import base64url_decode

from app.config import Settings

logger = logging.getLogger(__name__)

ALGORITHM = "HS256"

# -------------------------------------------------------
# JWKS cache for Cognito token validation
# -------------------------------------------------------
_jwks_cache: dict = {}
_jwks_cache_ttl = 3600  # 1 hour


def _get_jwks_url(settings: Settings) -> str:
    region = settings.aws_region
    pool_id = settings.cognito_user_pool_id
    return f"https://cognito-idp.{region}.amazonaws.com/{pool_id}/.well-known/jwks.json"


def _get_issuer(settings: Settings) -> str:
    return f"https://cognito-idp.{settings.aws_region}.amazonaws.com/{settings.cognito_user_pool_id}"


async def _fetch_jwks(settings: Settings) -> dict:
    """Fetch and cache Cognito JWKS keys."""
    global _jwks_cache

    cache_key = settings.cognito_user_pool_id
    cached = _jwks_cache.get(cache_key)
    if cached and (time.time() - cached["fetched_at"]) < _jwks_cache_ttl:
        return cached["keys"]

    url = _get_jwks_url(settings)
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        keys_data = resp.json()

    _jwks_cache[cache_key] = {
        "keys": keys_data,
        "fetched_at": time.time(),
    }
    logger.info("Fetched Cognito JWKS for pool %s", settings.cognito_user_pool_id)
    return keys_data


def _find_signing_key(jwks: dict, kid: str) -> dict | None:
    """Find the JWK matching the token's key ID."""
    for key in jwks.get("keys", []):
        if key["kid"] == kid:
            return key
    return None


# -------------------------------------------------------
# Local token helpers (dev mode with HS256)
# -------------------------------------------------------


def create_local_token(
    user_id: str,
    email: str,
    org_id: str,
    role: str,
    secret: str,
    expires_minutes: int = 60,
) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "org_id": org_id,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=expires_minutes),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_local_token(token: str, secret: str) -> dict:
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM])
        return {
            "sub": payload["sub"],
            "email": payload["email"],
            "org_id": payload["org_id"],
            "role": payload.get("role", "interviewer"),
        }
    except JWTError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")


# -------------------------------------------------------
# Cognito token validation (RS256 via JWKS)
# -------------------------------------------------------


async def decode_cognito_token(token: str, settings: Settings) -> dict:
    """Validate a Cognito JWT (access or ID token) and return user claims.

    Returns ``{sub, email, org_id, role}``. Because Cognito tokens don't
    carry ``org_id`` / ``role``, we return empty defaults here.  The caller
    (``get_current_user``) is responsible for enriching from DynamoDB when
    those fields are empty.
    """
    if not settings.cognito_user_pool_id or not settings.cognito_client_id:
        raise HTTPException(
            status_code=500,
            detail="Cognito not configured (missing pool ID or client ID)",
        )

    # Get the token header to find the key ID
    try:
        unverified_header = jwt.get_unverified_header(token)
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token header")

    kid = unverified_header.get("kid")
    if not kid:
        raise HTTPException(status_code=401, detail="Token missing key ID")

    # Fetch JWKS and find matching key
    jwks = await _fetch_jwks(settings)
    signing_key = _find_signing_key(jwks, kid)
    if not signing_key:
        # Key not found — maybe keys rotated. Force refresh and retry once.
        _jwks_cache.pop(settings.cognito_user_pool_id, None)
        jwks = await _fetch_jwks(settings)
        signing_key = _find_signing_key(jwks, kid)
        if not signing_key:
            raise HTTPException(status_code=401, detail="Unable to find signing key")

    # Construct the public key
    try:
        public_key = jwk.construct(signing_key)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid signing key")

    issuer = _get_issuer(settings)

    try:
        # Cognito access tokens use "client_id" claim, ID tokens use "aud"
        # Try access token validation first (token_use=access)
        payload = jwt.decode(
            token,
            signing_key,
            algorithms=["RS256"],
            issuer=issuer,
            options={
                "verify_aud": False,  # access tokens don't have 'aud'
                "verify_exp": True,
                "verify_iss": True,
            },
        )
    except JWTError as e:
        raise HTTPException(status_code=401, detail=f"Invalid Cognito token: {e}")

    # Validate token_use — accept both access and id tokens
    token_use = payload.get("token_use")
    if token_use not in ("access", "id"):
        raise HTTPException(status_code=401, detail="Invalid token_use claim")

    # Validate client_id (access token) or aud (ID token)
    if token_use == "access":
        if payload.get("client_id") != settings.cognito_client_id:
            raise HTTPException(status_code=401, detail="Token client_id mismatch")
    else:
        aud = payload.get("aud")
        if aud != settings.cognito_client_id:
            raise HTTPException(status_code=401, detail="Token audience mismatch")

    # Extract claims — Cognito sub is the user's Cognito UUID
    email = payload.get("email", "")
    cognito_sub = payload.get("sub", "")
    name = payload.get("name", "")
    # Access tokens use "username" instead of "name"/"email"
    username = payload.get("username", "")

    return {
        "sub": cognito_sub,
        "email": email,
        "name": name,
        "username": username,
        "org_id": "",   # Must be enriched from DynamoDB by caller
        "role": "",     # Must be enriched from DynamoDB by caller
        "cognito_sub": cognito_sub,
    }
