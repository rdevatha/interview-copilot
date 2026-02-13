from pydantic import BaseModel


class PlanCreate(BaseModel):
    title: str
    role_title: str
    job_description: str = ""
    framework_id: str | None = None
    total_time_minutes: int = 60


class PlanUpdate(BaseModel):
    title: str | None = None
    role_title: str | None = None
    job_description: str | None = None
    framework_id: str | None = None
    total_time_minutes: int | None = None
    status: str | None = None


class PlanResponse(BaseModel):
    id: str
    org_id: str
    creator_id: str
    title: str
    role_title: str
    job_description: str
    framework_id: str | None
    status: str
    total_time_minutes: int
    created_at: str
    updated_at: str


class PlanListResponse(BaseModel):
    items: list[PlanResponse]
    next_cursor: str | None = None
