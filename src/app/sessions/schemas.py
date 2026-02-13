from pydantic import BaseModel


class SessionCreate(BaseModel):
    plan_id: str
    candidate_name: str
    candidate_email: str = ""
    scheduled_at: str | None = None


class SessionResponse(BaseModel):
    id: str
    org_id: str
    plan_id: str
    candidate_name: str
    candidate_email: str
    status: str
    host_user_id: str
    scheduled_at: str | None
    started_at: str | None
    ended_at: str | None
    duration_minutes: int | None
    recording_s3_key: str | None
    transcript_s3_key: str | None
    created_at: str


class SessionListResponse(BaseModel):
    items: list[SessionResponse]
    next_cursor: str | None = None


class SessionStartResponse(BaseModel):
    session_id: str
    upload_urls: list[str]
    agentcore_session_id: str = ""  # AgentCore session for copilot memory


class UploadChunkResponse(BaseModel):
    upload_url: str
    chunk_index: int


class TranscriptSegment(BaseModel):
    speaker: str
    text: str
    start_time: str
    end_time: str
    confidence: float = 1.0
    is_final: bool = True


class TranscriptResponse(BaseModel):
    session_id: str
    segments: list[TranscriptSegment]
    total_segments: int


class PlaybackResponse(BaseModel):
    recording_url: str | None
    transcript: TranscriptResponse
