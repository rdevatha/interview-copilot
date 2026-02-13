#!/usr/bin/env python3
"""Check AgentCore runtime/endpoint readiness from environment settings."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from app.config import get_settings


def _runtime_id_from_arn(runtime_arn: str) -> str:
    marker = ":runtime/"
    if marker not in runtime_arn:
        raise ValueError(f"Invalid AGENTCORE_RUNTIME_ARN: {runtime_arn}")
    return runtime_arn.split(marker, 1)[1]


def main() -> None:
    settings = get_settings()
    runtime_arn = settings.agentcore_runtime_arn
    endpoint_name = settings.agentcore_endpoint

    if not runtime_arn:
        raise SystemExit("AGENTCORE_RUNTIME_ARN is not set")

    runtime_id = _runtime_id_from_arn(runtime_arn)
    control = boto3.client("bedrock-agentcore-control", region_name=settings.aws_region)

    runtime = control.get_agent_runtime(agentRuntimeId=runtime_id)
    output = {
        "runtime_id": runtime_id,
        "runtime_arn": runtime_arn,
        "runtime_status": runtime.get("status"),
        "runtime_failure_reason": runtime.get("failureReason"),
        "endpoint_name": endpoint_name or None,
    }

    if endpoint_name:
        try:
            endpoint = control.get_agent_runtime_endpoint(
                agentRuntimeId=runtime_id,
                endpointName=endpoint_name,
            )
            output["endpoint_status"] = endpoint.get("status")
            output["endpoint_failure_reason"] = endpoint.get("failureReason")
            output["endpoint_live_version"] = endpoint.get("liveVersion")
            output["endpoint_target_version"] = endpoint.get("targetVersion")
            output["endpoint_id"] = endpoint.get("id")
        except control.exceptions.ResourceNotFoundException:
            output["endpoint_status"] = "NOT_FOUND"
            output["endpoint_failure_reason"] = "Endpoint name not found"

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
