FROM public.ecr.aws/lambda/python:3.13

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency files first (for layer caching)
COPY pyproject.toml uv.lock ./

# Install production dependencies only
RUN uv pip install --system --no-cache \
    fastapi mangum uvicorn boto3 pydantic pydantic-settings \
    "python-jose[cryptography]" httpx ulid-py email-validator python-multipart \
    slowapi bedrock-agentcore \
    opentelemetry-api opentelemetry-sdk \
    opentelemetry-instrumentation-fastapi opentelemetry-instrumentation-botocore \
    opentelemetry-exporter-otlp-proto-http \
    opentelemetry-propagator-aws-xray opentelemetry-sdk-extension-aws

# Copy application code into Lambda task root
COPY src/ ${LAMBDA_TASK_ROOT}/

# Set the handler
CMD ["app.lambda_handler.handler"]
