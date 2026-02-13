import logging
from datetime import datetime, timezone

import ulid

from app.common.exceptions import ValidationError
from app.config import Settings
from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_history_table_name
from app.sessions.schemas import (
    SessionCreate,
    SessionResponse,
    SessionStartResponse,
    TranscriptResponse,
    TranscriptSegment,
    UploadChunkResponse,
)
from app.storage.s3 import S3Client

VALID_STATUSES = {"created", "live", "completed", "evaluated"}
logger = logging.getLogger(__name__)

# Valid state transitions
TRANSITIONS = {
    "created": {"live"},
    "live": {"completed"},
    "completed": {"evaluated"},
}


class SessionService:
    def __init__(self, repo: Repository, settings: Settings):
        self.repo = repo
        self.settings = settings
        self.table = get_history_table_name()

    def create(self, org_id: str, user_id: str, data: SessionCreate) -> SessionResponse:
        session_id = str(ulid.new())
        now = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_session_org(org_id),
            "SK": keys.sk_session(session_id),
            "GSI1PK": keys.gsi1pk_plan(data.plan_id),
            "id": session_id,
            "org_id": org_id,
            "plan_id": data.plan_id,
            "candidate_name": data.candidate_name,
            "candidate_email": data.candidate_email,
            "status": "created",
            "host_user_id": user_id,
            "scheduled_at": data.scheduled_at or "",
            "started_at": "",
            "ended_at": "",
            "duration_minutes": 0,
            "recording_s3_key": "",
            "transcript_s3_key": "",
            "created_at": now,
        }
        self.repo.put(self.table, item)
        return self._to_response(item)

    def get(self, org_id: str, session_id: str) -> SessionResponse:
        item = self.repo.get_or_raise(
            self.table,
            keys.pk_session_org(org_id),
            keys.sk_session(session_id),
            resource="Session",
        )
        return self._to_response(item)

    def list(
        self,
        org_id: str,
        limit: int = 20,
        cursor: str | None = None,
        plan_id: str | None = None,
    ) -> tuple[list[SessionResponse], str | None]:
        if plan_id:
            items, next_cursor = self.repo.query_gsi(
                self.table,
                "GSI1",
                keys.gsi1pk_plan(plan_id),
                limit=limit,
                cursor=cursor,
            )
        else:
            items, next_cursor = self.repo.query(
                self.table,
                keys.pk_session_org(org_id),
                sk_prefix="SESS#",
                limit=limit,
                cursor=cursor,
            )
        return [self._to_response(i) for i in items], next_cursor

    def start(self, org_id: str, session_id: str) -> SessionStartResponse:
        item = self.repo.get_or_raise(
            self.table,
            keys.pk_session_org(org_id),
            keys.sk_session(session_id),
            resource="Session",
        )
        self._validate_transition(item["status"], "live")

        now = datetime.now(timezone.utc).isoformat()
        recording_key = f"recordings/{org_id}/{session_id}"

        # Generate an AgentCore session ID for copilot memory continuity
        agentcore_session_id = f"ac-{session_id}"

        self.repo.update(
            self.table,
            keys.pk_session_org(org_id),
            keys.sk_session(session_id),
            {
                "status": "live",
                "started_at": now,
                "recording_s3_key": recording_key,
                "agentcore_session_id": agentcore_session_id,
            },
        )

        # Generate presigned upload URLs for recording chunks
        s3 = S3Client(self.settings)
        upload_urls = []
        for i in range(10):  # Pre-generate 10 chunk URLs
            url = s3.generate_presigned_upload_url(
                key=f"{recording_key}/chunk_{i:04d}.webm",
                content_type="video/webm",
                expires_in=7200,
            )
            upload_urls.append(url)

        return SessionStartResponse(
            session_id=session_id,
            upload_urls=upload_urls,
            agentcore_session_id=agentcore_session_id,
        )

    def end(self, org_id: str, session_id: str) -> SessionResponse:
        item = self.repo.get_or_raise(
            self.table,
            keys.pk_session_org(org_id),
            keys.sk_session(session_id),
            resource="Session",
        )
        self._validate_transition(item["status"], "completed")

        now = datetime.now(timezone.utc)
        started_at = item.get("started_at", "")
        duration = 0
        if started_at:
            try:
                start = datetime.fromisoformat(started_at)
                duration = int((now - start).total_seconds() / 60)
            except (ValueError, TypeError):
                pass

        transcript_key = f"transcripts/{org_id}/{session_id}/full.json"
        updated = self.repo.update(
            self.table,
            keys.pk_session_org(org_id),
            keys.sk_session(session_id),
            {
                "status": "completed",
                "ended_at": now.isoformat(),
                "duration_minutes": duration,
                "transcript_s3_key": transcript_key,
            },
        )
        return self._to_response(updated)

    def get_upload_chunk_url(
        self, org_id: str, session_id: str, chunk_index: int, content_type: str = "video/webm"
    ) -> UploadChunkResponse:
        item = self.repo.get_or_raise(
            self.table,
            keys.pk_session_org(org_id),
            keys.sk_session(session_id),
            resource="Session",
        )
        if item["status"] != "live":
            raise ValidationError("Session must be live to upload chunks")

        recording_key = item.get("recording_s3_key", f"recordings/{org_id}/{session_id}")
        s3 = S3Client(self.settings)
        url = s3.generate_presigned_upload_url(
            key=f"{recording_key}/chunk_{chunk_index:04d}.webm",
            content_type=content_type,
            expires_in=3600,
        )
        return UploadChunkResponse(upload_url=url, chunk_index=chunk_index)

    def get_transcript(self, org_id: str, session_id: str) -> TranscriptResponse:
        _ = org_id  # Session ownership is validated by router via service.get(...)
        # Fetch transcript segments from SESSION-HISTORY
        items, _ = self.repo.query(
            self.table,
            keys.pk_transcript(session_id),
            sk_prefix="TS#",
            limit=1000,
        )
        segments: list[TranscriptSegment] = []
        for item in items:
            segments.append(
                TranscriptSegment(
                    speaker=str(item.get("speaker", "unknown") or "unknown"),
                    text=str(item.get("text", "") or ""),
                    start_time=str(item.get("start_time", "") or ""),
                    end_time=str(item.get("end_time", "") or ""),
                    confidence=self._parse_confidence(item.get("confidence", 1.0)),
                    is_final=self._parse_bool(item.get("is_final", True), default=True),
                )
            )
        return TranscriptResponse(
            session_id=session_id,
            segments=segments,
            total_segments=len(segments),
        )

    def add_transcript_segment(
        self,
        session_id: str,
        speaker: str,
        text: str,
        start_time: str,
        end_time: str,
        confidence: float = 1.0,
        is_final: bool = True,
    ) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_transcript(session_id),
            "SK": keys.sk_transcript(timestamp),
            "session_id": session_id,
            "speaker": speaker,
            "text": text,
            "start_time": start_time,
            "end_time": end_time,
            "confidence": str(confidence),
            "is_final": is_final,
        }
        self.repo.put(self.table, item, condition=None)

    def get_recording_url(self, org_id: str, session_id: str) -> str | None:
        item = self.repo.get_or_raise(
            self.table,
            keys.pk_session_org(org_id),
            keys.sk_session(session_id),
            resource="Session",
        )
        recording_key = item.get("recording_s3_key", "")
        if not recording_key:
            return None
        s3 = S3Client(self.settings)
        return s3.generate_presigned_download_url(
            key=f"{recording_key}/recording.mp4",
            expires_in=3600,
        )

    def _validate_transition(self, current: str, target: str) -> None:
        allowed = TRANSITIONS.get(current, set())
        if target not in allowed:
            raise ValidationError(
                f"Cannot transition session from '{current}' to '{target}'"
            )

    def _parse_confidence(self, raw: object, default: float = 1.0) -> float:
        try:
            return float(raw)
        except (TypeError, ValueError):
            logger.warning("Invalid transcript confidence value %r; using %s", raw, default)
            return default

    def _parse_bool(self, raw: object, default: bool = True) -> bool:
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            normalized = raw.strip().lower()
            if normalized in {"true", "1", "yes", "y"}:
                return True
            if normalized in {"false", "0", "no", "n"}:
                return False
        if isinstance(raw, (int, float)):
            return bool(raw)
        return default

    def _to_response(self, item: dict) -> SessionResponse:
        return SessionResponse(
            id=item["id"],
            org_id=item["org_id"],
            plan_id=item["plan_id"],
            candidate_name=item["candidate_name"],
            candidate_email=item.get("candidate_email", ""),
            status=item["status"],
            host_user_id=item["host_user_id"],
            scheduled_at=item.get("scheduled_at") or None,
            started_at=item.get("started_at") or None,
            ended_at=item.get("ended_at") or None,
            duration_minutes=item.get("duration_minutes") or None,
            recording_s3_key=item.get("recording_s3_key") or None,
            transcript_s3_key=item.get("transcript_s3_key") or None,
            created_at=item["created_at"],
        )
