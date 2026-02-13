from unittest.mock import MagicMock

from botocore.exceptions import ClientError

from app.ai.bedrock import BedrockClient
from app.config import Settings


def test_resolve_text_model_falls_back_when_sonic_configured():
    settings = Settings(
        env="dev",
        bedrock_model_id="amazon.nova-sonic-v2:0",
        bedrock_text_model_id="amazon.nova-sonic-v2:0",
    )
    client = BedrockClient(settings)
    assert client._resolve_text_model_id() == "amazon.nova-pro-v1:0"


def test_invoke_model_retries_converse_with_fallback_model_on_validation_error():
    settings = Settings(
        env="dev",
        bedrock_model_id="amazon.nova-sonic-v2:0",
        bedrock_text_model_id="amazon.nova-pro-v1:0",
    )
    client = BedrockClient(settings)

    mock_runtime = MagicMock()
    mock_runtime.converse.side_effect = [
        ClientError(
            {"Error": {"Code": "ValidationException", "Message": "invalid request"}},
            "Converse",
        ),
        {"output": {"message": {"content": [{"text": "ok"}]}}},
    ]
    client._client = mock_runtime

    out = client.invoke_model(
        messages=[{"role": "user", "content": "hello"}],
        system_prompt="test",
        model_id="amazon.nova-lite-v1:0",
    )

    assert out == "ok"
    assert mock_runtime.converse.call_count == 2
    first_model = mock_runtime.converse.call_args_list[0].kwargs["modelId"]
    second_model = mock_runtime.converse.call_args_list[1].kwargs["modelId"]
    assert first_model == "amazon.nova-lite-v1:0"
    assert second_model == "amazon.nova-pro-v1:0"
