from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from app.config import Settings, get_settings
from app.db.repository import Repository


def get_dynamodb(request: Request):
    return request.app.state.dynamodb


def get_repository(dynamodb=Depends(get_dynamodb)) -> Repository:
    return Repository(dynamodb)


async def get_current_user(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
    repo: Repository = Depends(get_repository),
) -> dict:
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing authorization header")

    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing token")

    if settings.is_local:
        from app.auth.jwt import decode_local_token
        return decode_local_token(token, settings.local_auth_secret)
    else:
        from app.auth.jwt import decode_cognito_token
        claims = await decode_cognito_token(token, settings)

        # Cognito tokens don't carry org_id/role — enrich from DynamoDB
        if not claims.get("org_id"):
            claims = await _enrich_cognito_claims(claims, repo)

        return claims


async def _enrich_cognito_claims(claims: dict, repo: Repository) -> dict:
    """Look up user in DynamoDB by email to get org_id and role.

    If the user doesn't exist yet (first Cognito login), auto-provision
    a DynamoDB record so the user isn't blocked.
    """
    from datetime import datetime, timezone

    import ulid

    from app.db import keys
    from app.db.tables import get_prep_table_name

    email = claims.get("email", "")
    # Cognito access tokens don't carry "email" but may use "username"
    # which equals the email for email-based sign-in pools.
    if not email:
        email = claims.get("username", "")
    if not email:
        raise HTTPException(status_code=401, detail="Token missing email claim")

    table_name = get_prep_table_name()
    users, _ = repo.query_gsi(
        table_name, "GSI1", keys.gsi1pk_email(email), limit=1
    )

    if users:
        user = users[0]
    else:
        # Auto-provision: Cognito user exists but no DynamoDB record yet.
        user_id = str(ulid.new())
        org_id = str(ulid.new())
        now = datetime.now(timezone.utc).isoformat()
        name = claims.get("name", email.split("@")[0])

        # Create organization
        repo.put(table_name, {
            "PK": keys.pk_org(org_id),
            "SK": keys.sk_org_meta(),
            "id": org_id,
            "name": f"{name}'s Organization",
            "plan": "free",
            "max_seats": 5,
            "settings": {},
            "created_at": now,
        })

        # Create user
        user = {
            "PK": keys.pk_user(user_id),
            "SK": keys.sk_user_profile(),
            "GSI1PK": keys.gsi1pk_email(email),
            "id": user_id,
            "email": email,
            "name": name,
            "role": "admin",
            "org_id": org_id,
            "password_hash": "",
            "created_at": now,
            "settings": {},
        }
        repo.put(table_name, user)

    claims["sub"] = user["id"]  # Use our internal user ID, not Cognito sub
    claims["org_id"] = user["org_id"]
    claims["role"] = user.get("role", "interviewer")
    return claims


CurrentUser = Annotated[dict, Depends(get_current_user)]
Repo = Annotated[Repository, Depends(get_repository)]
AppSettings = Annotated[Settings, Depends(get_settings)]
