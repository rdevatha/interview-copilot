from typing import Any

from pydantic import BaseModel


class CompetencySchema(BaseModel):
    name: str
    weight: int
    description: str
    behavioral_anchors: dict[str, str] = {}


class FrameworkCreate(BaseModel):
    name: str
    type: str = "custom"  # technical, behavioral, custom
    competencies: list[CompetencySchema]


class FrameworkUpdate(BaseModel):
    name: str | None = None
    competencies: list[CompetencySchema] | None = None


class FrameworkResponse(BaseModel):
    id: str
    org_id: str
    name: str
    type: str
    competencies: list[dict[str, Any]]
    is_template: bool
    created_at: str
    updated_at: str


class FrameworkListResponse(BaseModel):
    items: list[FrameworkResponse]
    next_cursor: str | None = None
