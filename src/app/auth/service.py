from datetime import datetime, timezone

import ulid

from app.auth.jwt import create_local_token
from app.auth.schemas import AuthResponse, CognitoRegisterRequest, LoginRequest, RegisterRequest
from app.common.exceptions import AuthorizationError, ConflictError
from app.config import Settings
from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_prep_table_name


class AuthService:
    def __init__(self, repo: Repository, settings: Settings):
        self.repo = repo
        self.settings = settings
        self.table = get_prep_table_name()

    def register(self, data: RegisterRequest) -> AuthResponse:
        # Check if email already exists
        existing, _ = self.repo.query_gsi(
            self.table, "GSI1", keys.gsi1pk_email(data.email), limit=1
        )
        if existing:
            raise ConflictError("A user with this email already exists")

        user_id = str(ulid.new())
        org_id = str(ulid.new())
        org_name = data.org_name or f"{data.name}'s Organization"
        now = datetime.now(timezone.utc).isoformat()

        # Create organization
        org_item = {
            "PK": keys.pk_org(org_id),
            "SK": keys.sk_org_meta(),
            "id": org_id,
            "name": org_name,
            "plan": "free",
            "max_seats": 5,
            "settings": {},
            "created_at": now,
        }
        self.repo.put(self.table, org_item)

        # Create user
        user_item = {
            "PK": keys.pk_user(user_id),
            "SK": keys.sk_user_profile(),
            "GSI1PK": keys.gsi1pk_email(data.email),
            "id": user_id,
            "email": data.email,
            "name": data.name,
            "role": "admin",
            "org_id": org_id,
            "password_hash": self._hash_password(data.password),
            "created_at": now,
            "settings": {},
        }
        self.repo.put(self.table, user_item)

        access_token = create_local_token(
            user_id=user_id,
            email=data.email,
            org_id=org_id,
            role="admin",
            secret=self.settings.local_auth_secret,
        )
        refresh_token = create_local_token(
            user_id=user_id,
            email=data.email,
            org_id=org_id,
            role="admin",
            secret=self.settings.local_auth_secret,
            expires_minutes=60 * 24 * 7,
        )

        return AuthResponse(
            access_token=access_token,
            refresh_token=refresh_token,
        )

    def register_cognito_user(self, data: CognitoRegisterRequest) -> dict:
        """Create a DynamoDB user record for a Cognito-authenticated user.

        Cognito handles auth/passwords — this just provisions the database
        record so the user has an org_id, role, and internal ID.
        """
        # Check if email already exists
        existing, _ = self.repo.query_gsi(
            self.table, "GSI1", keys.gsi1pk_email(data.email), limit=1
        )
        if existing:
            # User already registered — return the existing record
            user = existing[0]
            return {
                "id": user["id"],
                "email": user["email"],
                "name": user.get("name", data.name),
                "org_id": user["org_id"],
                "role": user.get("role", "interviewer"),
            }

        user_id = str(ulid.new())
        org_id = str(ulid.new())
        org_name = data.org_name or f"{data.name}'s Organization"
        now = datetime.now(timezone.utc).isoformat()

        # Create organization
        org_item = {
            "PK": keys.pk_org(org_id),
            "SK": keys.sk_org_meta(),
            "id": org_id,
            "name": org_name,
            "plan": "free",
            "max_seats": 5,
            "settings": {},
            "created_at": now,
        }
        self.repo.put(self.table, org_item)

        # Create user (no password hash — Cognito owns auth)
        user_item = {
            "PK": keys.pk_user(user_id),
            "SK": keys.sk_user_profile(),
            "GSI1PK": keys.gsi1pk_email(data.email),
            "id": user_id,
            "email": data.email,
            "name": data.name,
            "role": "admin",
            "org_id": org_id,
            "password_hash": "",
            "created_at": now,
            "settings": {},
        }
        self.repo.put(self.table, user_item)

        return {
            "id": user_id,
            "email": data.email,
            "name": data.name,
            "org_id": org_id,
            "role": "admin",
        }

    def login(self, data: LoginRequest) -> AuthResponse:
        users, _ = self.repo.query_gsi(
            self.table, "GSI1", keys.gsi1pk_email(data.email), limit=1
        )
        if not users:
            raise AuthorizationError("Invalid email or password")

        user = users[0]
        if not self._verify_password(data.password, user.get("password_hash", "")):
            raise AuthorizationError("Invalid email or password")

        access_token = create_local_token(
            user_id=user["id"],
            email=user["email"],
            org_id=user["org_id"],
            role=user.get("role", "interviewer"),
            secret=self.settings.local_auth_secret,
        )
        refresh_token = create_local_token(
            user_id=user["id"],
            email=user["email"],
            org_id=user["org_id"],
            role=user.get("role", "interviewer"),
            secret=self.settings.local_auth_secret,
            expires_minutes=60 * 24 * 7,
        )

        return AuthResponse(
            access_token=access_token,
            refresh_token=refresh_token,
        )

    def refresh(self, refresh_token: str) -> AuthResponse:
        from app.auth.jwt import decode_local_token

        claims = decode_local_token(refresh_token, self.settings.local_auth_secret)
        access_token = create_local_token(
            user_id=claims["sub"],
            email=claims["email"],
            org_id=claims["org_id"],
            role=claims["role"],
            secret=self.settings.local_auth_secret,
        )
        new_refresh = create_local_token(
            user_id=claims["sub"],
            email=claims["email"],
            org_id=claims["org_id"],
            role=claims["role"],
            secret=self.settings.local_auth_secret,
            expires_minutes=60 * 24 * 7,
        )
        return AuthResponse(access_token=access_token, refresh_token=new_refresh)

    def _hash_password(self, password: str) -> str:
        import hashlib
        return hashlib.sha256(password.encode()).hexdigest()

    def _verify_password(self, password: str, hashed: str) -> bool:
        return self._hash_password(password) == hashed
