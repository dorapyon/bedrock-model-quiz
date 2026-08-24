"""bedrock_client.invoke_model のテスト（boto3クライアントをモック化しネットワーク非依存）。"""

from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from app.bedrock_client import invoke_model


@pytest.mark.asyncio
async def test_invoke_model_success():
    mock_response = {
        "output": {"message": {"content": [{"text": "これはテスト回答です"}]}},
        "usage": {"inputTokens": 10, "outputTokens": 20},
        "metrics": {"latencyMs": 1500},
    }
    mock_client = MagicMock()
    mock_client.converse.return_value = mock_response
    mock_session = MagicMock()
    mock_session.client.return_value = mock_client

    result = await invoke_model(
        session=mock_session,
        region="us-east-1",
        model_id="anthropic.claude-sonnet-4-5-20250929-v1:0",
        prompt="こんにちは",
        timeout_seconds=5.0,
    )

    assert result.status == "ok"
    assert result.text == "これはテスト回答です"
    assert result.input_tokens == 10
    assert result.output_tokens == 20
    assert result.error_message is None
    assert result.latency_seconds == pytest.approx(1.5)
    mock_session.client.assert_called_once()
    call_args = mock_session.client.call_args
    assert call_args.args == ("bedrock-runtime",)
    assert call_args.kwargs["region_name"] == "us-east-1"
    assert call_args.kwargs["config"].read_timeout == 5.0
    assert call_args.kwargs["config"].connect_timeout == 10


@pytest.mark.asyncio
async def test_invoke_model_success_without_metrics_has_none_latency():
    mock_response = {
        "output": {"message": {"content": [{"text": "これはテスト回答です"}]}},
        "usage": {"inputTokens": 10, "outputTokens": 20},
    }
    mock_client = MagicMock()
    mock_client.converse.return_value = mock_response
    mock_session = MagicMock()
    mock_session.client.return_value = mock_client

    result = await invoke_model(
        session=mock_session,
        region="us-east-1",
        model_id="anthropic.claude-sonnet-4-5-20250929-v1:0",
        prompt="こんにちは",
        timeout_seconds=5.0,
    )

    assert result.status == "ok"
    assert result.latency_seconds is None


@pytest.mark.asyncio
async def test_invoke_model_with_max_output_tokens_passes_inference_config():
    mock_response = {
        "output": {"message": {"content": [{"text": "これはテスト回答です"}]}},
        "usage": {"inputTokens": 10, "outputTokens": 20},
    }
    mock_client = MagicMock()
    mock_client.converse.return_value = mock_response
    mock_session = MagicMock()
    mock_session.client.return_value = mock_client

    result = await invoke_model(
        session=mock_session,
        region="us-east-1",
        model_id="anthropic.claude-sonnet-4-5-20250929-v1:0",
        prompt="こんにちは",
        timeout_seconds=5.0,
        max_output_tokens=334,
    )

    assert result.status == "ok"
    mock_client.converse.assert_called_once()
    call_kwargs = mock_client.converse.call_args.kwargs
    assert call_kwargs["inferenceConfig"] == {"maxTokens": 334}


@pytest.mark.asyncio
async def test_invoke_model_without_max_output_tokens_omits_inference_config():
    mock_response = {
        "output": {"message": {"content": [{"text": "これはテスト回答です"}]}},
        "usage": {"inputTokens": 10, "outputTokens": 20},
    }
    mock_client = MagicMock()
    mock_client.converse.return_value = mock_response
    mock_session = MagicMock()
    mock_session.client.return_value = mock_client

    result = await invoke_model(
        session=mock_session,
        region="us-east-1",
        model_id="anthropic.claude-sonnet-4-5-20250929-v1:0",
        prompt="こんにちは",
        timeout_seconds=5.0,
    )

    assert result.status == "ok"
    call_kwargs = mock_client.converse.call_args.kwargs
    assert "inferenceConfig" not in call_kwargs


@pytest.mark.asyncio
async def test_invoke_model_client_error():
    mock_client = MagicMock()
    mock_client.converse.side_effect = ClientError(
        error_response={"Error": {"Code": "ThrottlingException", "Message": "rate limited"}},
        operation_name="Converse",
    )
    mock_session = MagicMock()
    mock_session.client.return_value = mock_client

    result = await invoke_model(
        session=mock_session,
        region="us-east-1",
        model_id="amazon.nova-pro-v1:0",
        prompt="こんにちは",
        timeout_seconds=5.0,
    )

    assert result.status == "error"
    assert result.text is None
    assert result.input_tokens is None
    assert result.output_tokens is None
    assert result.error_message is not None
    assert result.latency_seconds is None
