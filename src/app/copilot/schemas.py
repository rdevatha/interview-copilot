from typing import Any, Literal

from pydantic import BaseModel


# --- WebSocket message types (client → server) ---

class TranscriptEvent(BaseModel):
    """Incoming transcript segment from Transcribe Streaming or client."""
    type: Literal["transcript"] = "transcript"
    speaker: str
    text: str
    start_time: str
    end_time: str
    confidence: float = 1.0
    is_final: bool = True


class AudioChunkEvent(BaseModel):
    """Raw PCM audio chunk from client microphone / system audio.

    The WebSocket handler forwards these to Amazon Transcribe Streaming
    for real-time speech-to-text with speaker diarization.
    """
    type: Literal["audio"] = "audio"
    channel: str = "interviewer"  # "interviewer" (mic) or "candidate" (system audio)
    data: str  # base64-encoded PCM bytes
    sample_rate: int = 16000


class ActionEvent(BaseModel):
    """Client action - e.g. acknowledging a suggestion, requesting next question."""
    type: Literal["action"] = "action"
    action: str  # "next_question", "dismiss", "request_follow_up", "mark_asked", "request_suggestion"
    payload: dict[str, Any] = {}


# --- WebSocket message types (server → client) ---

class SuggestionEvent(BaseModel):
    """Server -> client: a copilot suggestion from AgentCore."""
    type: Literal["suggestion"] = "suggestion"
    suggestion_type: str  # "next_question", "follow_up_probe", "eval_signal", "progress_update"
    content: str
    question_ref: str = ""  # Reference to planned question ID (e.g. "Q-001")
    rationale: str = ""  # Why this suggestion was generated
    metadata: dict[str, Any] = {}


class ProgressEvent(BaseModel):
    """Server -> client: interview progress update (sent every ~2 min)."""
    type: Literal["progress"] = "progress"
    elapsed_minutes: int = 0
    questions_asked: int = 0
    total_questions: int = 0
    competencies_covered: list[str] = []
    time_elapsed_min: float = 0.0
    pace_status: str = ""  # "on_track", "behind", "ahead"
    message: str = ""


class ErrorEvent(BaseModel):
    """Server -> client: error notification."""
    type: Literal["error"] = "error"
    message: str
    code: str = "unknown"


# --- Persistence models ---

class CopilotLogEntry(BaseModel):
    """A persisted copilot log item stored in SESSION-HISTORY."""
    session_id: str
    timestamp: str
    event_type: str
    speaker: str = ""
    text: str = ""
    suggestion_type: str = ""
    content: str = ""
    question_ref: str = ""
    rationale: str = ""
    accepted: bool | None = None  # True if interviewer acted on it
    dismissed_reason: str = ""  # Why suggestion was dismissed
    latency_ms: int = 0  # Time from transcript batch to suggestion delivery
    model_tokens_used: int = 0  # Token consumption for cost tracking
    metadata: dict[str, Any] = {}
