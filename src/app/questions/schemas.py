
from pydantic import BaseModel


class QuestionCreate(BaseModel):
    question: str
    plan_id: str | None = None
    category: str
    difficulty: str = "medium"
    expected_answer: str = ""
    eval_criteria: list[str] = []
    scoring_rubric: dict[str, str] = {}
    time_estimate_min: int = 5
    follow_up_probes: list[str] = []
    tags: list[str] = []


class QuestionUpdate(BaseModel):
    question: str | None = None
    plan_id: str | None = None
    category: str | None = None
    difficulty: str | None = None
    expected_answer: str | None = None
    eval_criteria: list[str] | None = None
    scoring_rubric: dict[str, str] | None = None
    time_estimate_min: int | None = None
    follow_up_probes: list[str] | None = None
    tags: list[str] | None = None


class QuestionResponse(BaseModel):
    id: str
    org_id: str
    plan_id: str | None = None
    question: str
    category: str
    difficulty: str
    expected_answer: str
    eval_criteria: list[str]
    scoring_rubric: dict[str, str]
    time_estimate_min: int
    follow_up_probes: list[str]
    usage_count: int
    tags: list[str]
    created_at: str
    updated_at: str


class QuestionListResponse(BaseModel):
    items: list[QuestionResponse]
    next_cursor: str | None = None
