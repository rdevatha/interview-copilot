from pydantic import BaseModel, EmailStr


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    name: str
    org_name: str | None = None


class CognitoRegisterRequest(BaseModel):
    """Registration payload for Cognito-authenticated users.

    Cognito handles passwords — this just creates the DynamoDB user record.
    """
    email: EmailStr
    name: str
    org_name: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
