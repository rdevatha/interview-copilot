import os

import boto3
import pytest
from moto import mock_aws

# Force local settings before any app imports
os.environ["ENV"] = "local"
os.environ["AWS_ACCESS_KEY_ID"] = "testing"
os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
os.environ["AWS_DEFAULT_REGION"] = "us-east-1"
os.environ["LOCAL_AUTH_SECRET"] = "test-secret"
os.environ["SESSION_PREP_TABLE"] = "SESSION-PREP"
os.environ["SESSION_HISTORY_TABLE"] = "SESSION-HISTORY"


SESSION_PREP_SCHEMA = {
    "TableName": "SESSION-PREP",
    "KeySchema": [
        {"AttributeName": "PK", "KeyType": "HASH"},
        {"AttributeName": "SK", "KeyType": "RANGE"},
    ],
    "AttributeDefinitions": [
        {"AttributeName": "PK", "AttributeType": "S"},
        {"AttributeName": "SK", "AttributeType": "S"},
        {"AttributeName": "GSI1PK", "AttributeType": "S"},
    ],
    "GlobalSecondaryIndexes": [
        {
            "IndexName": "GSI1",
            "KeySchema": [
                {"AttributeName": "GSI1PK", "KeyType": "HASH"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        }
    ],
    "BillingMode": "PAY_PER_REQUEST",
}

SESSION_HISTORY_SCHEMA = {
    "TableName": "SESSION-HISTORY",
    "KeySchema": [
        {"AttributeName": "PK", "KeyType": "HASH"},
        {"AttributeName": "SK", "KeyType": "RANGE"},
    ],
    "AttributeDefinitions": [
        {"AttributeName": "PK", "AttributeType": "S"},
        {"AttributeName": "SK", "AttributeType": "S"},
        {"AttributeName": "GSI1PK", "AttributeType": "S"},
    ],
    "GlobalSecondaryIndexes": [
        {
            "IndexName": "GSI1",
            "KeySchema": [
                {"AttributeName": "GSI1PK", "KeyType": "HASH"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        }
    ],
    "BillingMode": "PAY_PER_REQUEST",
}


@pytest.fixture
def aws_mock():
    with mock_aws():
        yield


@pytest.fixture
def dynamodb(aws_mock):
    resource = boto3.resource("dynamodb", region_name="us-east-1")
    resource.create_table(**SESSION_PREP_SCHEMA)
    resource.create_table(**SESSION_HISTORY_SCHEMA)
    return resource


@pytest.fixture
def repo(dynamodb):
    from app.db.repository import Repository
    return Repository(dynamodb)


@pytest.fixture
def settings():
    from app.config import Settings
    return Settings(
        env="local",
        aws_region="us-east-1",
        session_prep_table="SESSION-PREP",
        session_history_table="SESSION-HISTORY",
        local_auth_secret="test-secret",
    )


@pytest.fixture
def auth_token(settings):
    from app.auth.jwt import create_local_token
    return create_local_token(
        user_id="test-user-id",
        email="test@example.com",
        org_id="test-org-id",
        role="admin",
        secret=settings.local_auth_secret,
    )


@pytest.fixture
def auth_headers(auth_token):
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture
def client(dynamodb, settings):
    from fastapi.testclient import TestClient
    from app.main import create_app

    app = create_app()
    # Override the DynamoDB resource with our mocked one
    app.state.dynamodb = dynamodb
    return TestClient(app)


@pytest.fixture
def authed_client(client, auth_headers):
    """TestClient that automatically includes auth headers."""
    client.headers.update(auth_headers)
    return client


@pytest.fixture
def agentcore_client(dynamodb, settings):
    """TestClient for the AgentCore Runtime container app (WebSocket/AI)."""
    from fastapi.testclient import TestClient
    from agentcore_app.main import create_app as create_agentcore_app

    app = create_agentcore_app()
    app.state.dynamodb = dynamodb
    return TestClient(app)
