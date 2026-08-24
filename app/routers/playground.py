"""フリースペース(単発プロンプト送信)用のルーター。

匿名性の制約はクイズ機能のみに適用されるため、ここでは実モデルID・
表示名・ベンダー名をそのままレスポンスに含めてよい。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.bedrock_client import invoke_model
from app.deps import AWS_REGION
from app.pricing import calculate_cost_usd
from app.schemas import PlaygroundInvokeRequest, PlaygroundInvokeResponse

router = APIRouter(prefix="/api/playground", tags=["playground"])


@router.post("/invoke", response_model=PlaygroundInvokeResponse)
async def invoke(request: Request, body: PlaygroundInvokeRequest) -> PlaygroundInvokeResponse:
    state = request.app.state
    catalog = state.catalog
    model_info = catalog.models.get(body.model_id)
    if model_info is None:
        raise HTTPException(status_code=400, detail={"error": "unknown_model_id"})

    result = await invoke_model(
        session=state.boto_session,
        region=getattr(state, "region", AWS_REGION),
        model_id=body.model_id,
        prompt=body.prompt,
        timeout_seconds=state.settings["parallel"]["per_model_timeout_seconds"],
    )

    estimated_cost_usd: float | None = None
    if (
        result.status == "ok"
        and result.input_tokens is not None
        and result.output_tokens is not None
    ):
        estimated_cost_usd = calculate_cost_usd(
            model_info, result.input_tokens, result.output_tokens
        )

    return PlaygroundInvokeResponse(
        model_id=body.model_id,
        display_name=model_info.display_name,
        vendor=model_info.vendor,
        text=result.text,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        estimated_cost_usd=estimated_cost_usd,
        latency_seconds=result.latency_seconds,
        status=result.status,
        error_message=result.error_message,
    )
