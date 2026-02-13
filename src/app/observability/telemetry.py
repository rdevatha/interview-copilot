import logging

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.botocore import BotocoreInstrumentor
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.propagators.aws import AwsXRayPropagator
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

from app.config import Settings

logger = logging.getLogger(__name__)


def setup_telemetry(settings: Settings) -> TracerProvider | None:
    """Initialize OpenTelemetry with AWS Distro (ADOT) configuration.

    Configures:
    - X-Ray compatible trace propagation
    - OTLP HTTP exporter (to ADOT collector or local collector)
    - Botocore auto-instrumentation (DynamoDB, S3, Bedrock calls)
    - Resource attributes for service identification
    """
    if not settings.otel_enabled:
        logger.info("OpenTelemetry disabled (OTEL_ENABLED=false)")
        return None

    resource = Resource.create({
        "service.name": settings.otel_service_name,
        "service.version": "0.1.0",
        "deployment.environment": settings.env,
        "cloud.provider": "aws",
        "cloud.region": settings.aws_region,
    })

    provider = TracerProvider(resource=resource)

    # OTLP exporter targeting ADOT collector
    otlp_exporter = OTLPSpanExporter(
        endpoint=f"{settings.otel_exporter_endpoint}/v1/traces",
    )
    provider.add_span_processor(BatchSpanProcessor(otlp_exporter))

    # Console exporter for local debugging
    if settings.is_local:
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)

    # Set AWS X-Ray propagator for trace context propagation
    from opentelemetry import propagate
    propagate.set_global_textmap(AwsXRayPropagator())

    # Auto-instrument botocore (covers DynamoDB, S3, Bedrock calls)
    BotocoreInstrumentor().instrument()

    logger.info(
        "OpenTelemetry initialized: service=%s, env=%s, endpoint=%s",
        settings.otel_service_name,
        settings.env,
        settings.otel_exporter_endpoint,
    )
    return provider


def instrument_fastapi(app, settings: Settings) -> None:
    """Instrument a FastAPI app with OpenTelemetry."""
    if not settings.otel_enabled:
        return

    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls="health",
        tracer_provider=trace.get_tracer_provider(),
    )
    logger.info("FastAPI instrumented with OpenTelemetry")


def get_tracer(name: str = "interview-pilot"):
    """Get an OpenTelemetry tracer for manual span creation."""
    return trace.get_tracer(name)
