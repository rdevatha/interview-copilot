from unittest.mock import MagicMock

from app.common.rate_limiter import _get_client_key


def test_rate_limit_key_from_auth_header():
    request = MagicMock()
    request.headers = {"authorization": "Bearer test-token-123"}
    key = _get_client_key(request)
    assert len(key) == 16  # SHA256 truncated to 16 chars


def test_rate_limit_key_different_tokens_different_keys():
    req1 = MagicMock()
    req1.headers = {"authorization": "Bearer token-a"}
    req2 = MagicMock()
    req2.headers = {"authorization": "Bearer token-b"}
    assert _get_client_key(req1) != _get_client_key(req2)


def test_rate_limit_key_falls_back_to_ip():
    request = MagicMock()
    request.headers = {}
    request.client = MagicMock()
    request.client.host = "192.168.1.1"
    key = _get_client_key(request)
    assert key == "192.168.1.1"
