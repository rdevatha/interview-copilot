from app.config import Settings
from app.observability.telemetry import setup_telemetry


def test_telemetry_disabled_returns_none():
    settings = Settings(env="local", otel_enabled=False)
    result = setup_telemetry(settings)
    assert result is None


def test_telemetry_enabled_returns_provider():
    settings = Settings(
        env="local",
        otel_enabled=True,
        otel_exporter_endpoint="http://localhost:4318",
        otel_service_name="test-service",
    )
    provider = setup_telemetry(settings)
    assert provider is not None
    provider.shutdown()
