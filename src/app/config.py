from typing import Literal

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    env: Literal["local", "dev", "staging", "prod"] = "local"
    aws_region: str = "us-east-1"

    # DynamoDB
    dynamodb_endpoint: str | None = None
    session_prep_table: str = "SESSION-PREP"
    session_history_table: str = "SESSION-HISTORY"

    # S3
    data_bucket: str = "interview-pilot-data"
    vectors_bucket: str = "interview-pilot-vectors"

    # Cognito
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""

    # Bedrock Foundation Model
    bedrock_model_id: str = "amazon.nova-sonic-v2:0"
    bedrock_text_model_id: str = "amazon.nova-pro-v1:0"

    # Bedrock Knowledge Base (RAG)
    bedrock_kb_id: str = ""

    # Bedrock AgentCore Runtime
    bedrock_agent_id: str = ""
    bedrock_agent_alias_id: str = "TSTALIASID"
    agentcore_endpoint: str = ""
    agentcore_runtime_arn: str = ""
    agentcore_memory_enabled: bool = True
    agentcore_memory_ttl_days: int = 90
    agentcore_container_port: int = 8080

    # CloudFront (unified entry point)
    cloudfront_domain: str = ""

    # WebSocket
    websocket_idle_timeout_seconds: int = 3600

    # Amazon Transcribe Streaming
    transcribe_language_code: str = "en-US"
    transcribe_media_encoding: str = "pcm"
    transcribe_sample_rate: int = 16000
    transcribe_enable_speaker_diarization: bool = True
    transcribe_max_speaker_labels: int = 2

    # OpenTelemetry / ADOT
    otel_enabled: bool = False
    otel_exporter_endpoint: str = "http://localhost:4318"
    otel_service_name: str = "interview-pilot"
    xray_tracing_enabled: bool = True

    # Rate limiting
    rate_limit_default: str = "60/minute"
    rate_limit_auth: str = "10/minute"

    # Local auth (used when env=local instead of Cognito)
    local_auth_secret: str = "local-dev-secret-key-change-in-production"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    @property
    def is_local(self) -> bool:
        return self.env == "local"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
