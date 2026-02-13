#!/usr/bin/env python3
import os

import aws_cdk as cdk

from stacks.interview_pilot_stack import InterviewPilotStack

app = cdk.App()

env_name = app.node.try_get_context("env") or "dev"

InterviewPilotStack(
    app,
    f"InterviewPilot-{env_name}",
    env_name=env_name,
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "us-east-1"),
    ),
)

app.synth()
