from typing import Any, TypedDict


class UserItem(TypedDict, total=False):
    PK: str
    SK: str
    GSI1PK: str
    id: str
    email: str
    name: str
    role: str  # admin, interviewer, viewer
    org_id: str
    cognito_sub: str
    created_at: str
    settings: dict[str, Any]


class OrganizationItem(TypedDict, total=False):
    PK: str
    SK: str
    id: str
    name: str
    plan: str  # free, pro, enterprise
    max_seats: int
    settings: dict[str, Any]
    created_at: str


class PlanItem(TypedDict, total=False):
    PK: str
    SK: str
    GSI1PK: str
    id: str
    org_id: str
    creator_id: str
    title: str
    role_title: str
    job_description: str
    framework_id: str
    questions: list[str]  # question IDs
    status: str  # draft, active, archived
    total_time_minutes: int
    created_at: str
    updated_at: str


class QuestionItem(TypedDict, total=False):
    PK: str
    SK: str
    GSI1PK: str
    id: str
    org_id: str
    question: str
    category: str
    difficulty: str  # easy, medium, hard
    expected_answer: str
    eval_criteria: list[str]
    scoring_rubric: dict[str, str]
    time_estimate_min: int
    follow_up_probes: list[str]
    usage_count: int
    tags: list[str]
    created_at: str
    updated_at: str


class FrameworkItem(TypedDict, total=False):
    PK: str
    SK: str
    GSI1PK: str
    id: str
    org_id: str
    name: str
    type: str  # technical, behavioral, custom
    competencies: list[dict[str, Any]]
    is_template: bool
    created_at: str
    updated_at: str


class TaskItem(TypedDict, total=False):
    PK: str
    SK: str
    id: str
    org_id: str
    task_type: str
    status: str  # pending, running, completed, failed
    result: dict[str, Any] | None
    error: str | None
    created_at: str
    updated_at: str


class SessionItem(TypedDict, total=False):
    PK: str
    SK: str
    GSI1PK: str
    id: str
    org_id: str
    plan_id: str
    candidate_name: str
    candidate_email: str
    status: str  # created, live, completed, evaluated
    host_user_id: str
    scheduled_at: str
    started_at: str
    ended_at: str
    duration_minutes: int
    recording_s3_key: str
    transcript_s3_key: str
    created_at: str


class EvaluationItem(TypedDict, total=False):
    PK: str
    SK: str
    GSI1PK: str
    id: str
    session_id: str
    overall_score: int
    recommendation: str  # strong_hire, hire, no_hire, strong_no_hire
    competency_scores: dict[str, Any]
    interviewer_notes: str
    ai_summary: str
    evidence_citations: list[dict[str, Any]]
    status: str  # draft, finalized
    generated_at: str
