from typing import Any

from pydantic import BaseModel


class CompetencyScore(BaseModel):
    name: str
    score: int
    strengths: list[str] = []
    concerns: list[str] = []
    evidence: list[str] = []


class EvaluationResponse(BaseModel):
    id: str
    session_id: str
    org_id: str
    overall_score: int
    recommendation: str
    competency_scores: list[dict[str, Any]]
    interviewer_notes: str
    ai_summary: str
    evidence_citations: list[dict[str, Any]]
    status: str
    generated_at: str


class EvaluationUpdate(BaseModel):
    overall_score: int | None = None
    recommendation: str | None = None
    competency_scores: list[dict[str, Any]] | None = None
    interviewer_notes: str | None = None


class EvaluationPdfResponse(BaseModel):
    pdf_url: str
