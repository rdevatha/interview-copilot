import logging

import boto3

from app.config import Settings

logger = logging.getLogger(__name__)


class EmailClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        if not settings.is_local:
            self._client = boto3.client("ses", region_name=settings.aws_region)
        else:
            self._client = None

    def send_session_invite(
        self,
        to_email: str,
        candidate_name: str,
        role_title: str,
        scheduled_at: str,
        interviewer_name: str,
    ) -> None:
        subject = f"Interview Scheduled: {role_title}"
        body = (
            f"Hello {candidate_name},\n\n"
            f"Your interview for the {role_title} position has been scheduled.\n"
            f"Date: {scheduled_at}\n"
            f"Interviewer: {interviewer_name}\n\n"
            f"Best regards,\nInterview Copilot"
        )
        self._send(to_email, subject, body)

    def send_evaluation_ready(
        self,
        to_email: str,
        candidate_name: str,
        session_id: str,
    ) -> None:
        subject = f"Evaluation Ready: {candidate_name}"
        body = (
            f"The AI-generated evaluation for {candidate_name} is ready for review.\n\n"
            f"Session ID: {session_id}\n\n"
            f"Please review and finalize the evaluation in Interview Copilot."
        )
        self._send(to_email, subject, body)

    def _send(self, to_email: str, subject: str, body: str) -> None:
        if self.settings.is_local:
            logger.info(f"[LOCAL] Email to {to_email}: {subject}")
            return

        self._client.send_email(
            Source="noreply@interviewcopilot.com",
            Destination={"ToAddresses": [to_email]},
            Message={
                "Subject": {"Data": subject},
                "Body": {"Text": {"Data": body}},
            },
        )
