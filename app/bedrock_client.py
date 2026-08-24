"""Bedrock Converse APIを非同期に呼び出すラッパー。"""

import asyncio
from typing import Literal

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from pydantic import BaseModel


class ModelInvocationResult(BaseModel):
    model_id: str
    text: str | None
    input_tokens: int | None
    output_tokens: int | None
    status: Literal["ok", "error"]
    error_message: str | None = None
    latency_seconds: float | None = None
    truncated: bool = False


def _invoke_sync(
    session: boto3.Session,
    region: str,
    model_id: str,
    prompt: str,
    timeout_seconds: float,
    max_output_tokens: int | None = None,
) -> dict:
    """boto3クライアントで同期的にConverse APIを呼び出す（to_threadでラップされる想定）。

    botocoreのデフォルトread_timeoutは60秒であり、これを明示指定しないと
    呼び出し元のasyncio.wait_for(timeout_seconds)より先にbotocore側が
    タイムアウトしてしまう（例: timeout_secondsを90秒に設定していても、
    応答が60秒を超えるモデルはbotocoreのデフォルト値で先に打ち切られる）。
    そのため read_timeout を timeout_seconds に合わせて明示的に設定する。

    max_output_tokens が None の場合は inferenceConfig 自体を渡さず、
    モデルデフォルトの上限のままにする。
    """
    client = session.client(
        "bedrock-runtime",
        region_name=region,
        config=Config(read_timeout=timeout_seconds, connect_timeout=10),
    )
    kwargs: dict = {
        "modelId": model_id,
        "messages": [{"role": "user", "content": [{"text": prompt}]}],
    }
    if max_output_tokens is not None:
        kwargs["inferenceConfig"] = {"maxTokens": max_output_tokens}
    return client.converse(**kwargs)


async def invoke_model(
    session: boto3.Session,
    region: str,
    model_id: str,
    prompt: str,
    timeout_seconds: float,
    max_output_tokens: int | None = None,
) -> ModelInvocationResult:
    """1モデルにプロンプトを投げ、結果を返す。失敗しても例外は投げずerror結果を返す。"""
    try:
        response = await asyncio.wait_for(
            asyncio.to_thread(
                _invoke_sync, session, region, model_id, prompt, timeout_seconds, max_output_tokens
            ),
            timeout=timeout_seconds,
        )
        # reasoning系モデル(gpt-oss等)はcontent[0]がreasoningContentで、
        # 実際の回答テキストは後続のブロックに入ることがあるため、
        # "text"キーを持つ最初のブロックを探す
        content_blocks = response["output"]["message"]["content"]
        text = next(
            (block["text"] for block in content_blocks if "text" in block),
            "",
        )
        usage = response.get("usage", {})
        metrics = response.get("metrics", {})
        latency_ms = metrics.get("latencyMs")
        stop_reason = response.get("stopReason")
        return ModelInvocationResult(
            model_id=model_id,
            text=text,
            input_tokens=usage.get("inputTokens"),
            output_tokens=usage.get("outputTokens"),
            status="ok",
            latency_seconds=latency_ms / 1000 if latency_ms is not None else None,
            truncated=stop_reason == "max_tokens",
        )
    except asyncio.TimeoutError:
        return ModelInvocationResult(
            model_id=model_id,
            text=None,
            input_tokens=None,
            output_tokens=None,
            status="error",
            error_message=f"timeout after {timeout_seconds}s",
        )
    except ClientError as e:
        return ModelInvocationResult(
            model_id=model_id,
            text=None,
            input_tokens=None,
            output_tokens=None,
            status="error",
            error_message=str(e),
        )
    except Exception as e:  # noqa: BLE001 - 個別モデル失敗が他モデルをブロックしないよう全例外を捕捉
        return ModelInvocationResult(
            model_id=model_id,
            text=None,
            input_tokens=None,
            output_tokens=None,
            status="error",
            error_message=str(e),
        )
