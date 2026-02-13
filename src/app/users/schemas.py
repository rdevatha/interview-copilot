from pydantic import BaseModel


class UserResponse(BaseModel):
    id: str
    email: str
    name: str
    org_id: str
    role: str
    created_at: str
