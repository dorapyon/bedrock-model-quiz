"""テスト用の共通セットアップ。

app/bedrock_client.py, app/pricing.py, app/model_catalog.py, app/deps.py は
別エージェントが並行して実装中のため、まだ存在しない場合はここで
インターフェース契約通りのフェイクモジュールを sys.modules に注入し、
app.quiz_engine 等が import できるようにする。

これらのファイル自体を app/ 配下に作成することは禁止されているため、
あくまでテストプロセス内の sys.modules 差し替えのみで対応する。
実ファイルが揃った時点で、このフェイクは使われなくなる
(importlib.util.find_spec が実ファイルを見つけるため)。
"""

from __future__ import annotations

import importlib.util
import sys
import types
from typing import Literal

from pydantic import BaseModel


def _module_exists(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


if not _module_exists("app.model_catalog"):
    model_catalog_module = types.ModuleType("app.model_catalog")

    class ModelPricing(BaseModel):
        input_per_1m_usd: float
        output_per_1m_usd: float

    class ModelInfo(BaseModel):
        id: str
        display_name: str
        vendor: str
        pricing: ModelPricing

    class ModelCatalog(BaseModel):
        quiz_master_model: str
        default_answer_model_set: list[str]
        models: dict[str, ModelInfo]

    def load_model_catalog(path: str = "config/models.yaml") -> ModelCatalog:
        raise NotImplementedError(
            "app.model_catalog はまだ実装されていません(フェイクモジュール)"
        )

    model_catalog_module.ModelPricing = ModelPricing
    model_catalog_module.ModelInfo = ModelInfo
    model_catalog_module.ModelCatalog = ModelCatalog
    model_catalog_module.load_model_catalog = load_model_catalog
    sys.modules["app.model_catalog"] = model_catalog_module


if not _module_exists("app.bedrock_client"):
    bedrock_client_module = types.ModuleType("app.bedrock_client")

    class ModelInvocationResult(BaseModel):
        model_id: str
        text: str | None
        input_tokens: int | None
        output_tokens: int | None
        status: Literal["ok", "error"]
        error_message: str | None = None
        truncated: bool = False

    async def invoke_model(
        session,
        region: str,
        model_id: str,
        prompt: str,
        timeout_seconds: float,
        max_output_tokens: int | None = None,
    ):
        raise NotImplementedError(
            "app.bedrock_client はまだ実装されていません(フェイクモジュール)"
        )

    bedrock_client_module.ModelInvocationResult = ModelInvocationResult
    bedrock_client_module.invoke_model = invoke_model
    sys.modules["app.bedrock_client"] = bedrock_client_module


if not _module_exists("app.pricing"):
    pricing_module = types.ModuleType("app.pricing")

    def calculate_cost_usd(model_info, input_tokens: int, output_tokens: int) -> float:
        return (
            input_tokens / 1_000_000 * model_info.pricing.input_per_1m_usd
            + output_tokens / 1_000_000 * model_info.pricing.output_per_1m_usd
        )

    pricing_module.calculate_cost_usd = calculate_cost_usd
    sys.modules["app.pricing"] = pricing_module


if not _module_exists("app.deps"):
    deps_module = types.ModuleType("app.deps")

    AWS_PROFILE = "bedrock-quiz"
    AWS_REGION = "us-east-1"

    def get_boto_session():
        raise NotImplementedError("app.deps はまだ実装されていません(フェイクモジュール)")

    deps_module.AWS_PROFILE = AWS_PROFILE
    deps_module.AWS_REGION = AWS_REGION
    deps_module.get_boto_session = get_boto_session
    sys.modules["app.deps"] = deps_module
