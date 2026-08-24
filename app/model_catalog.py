"""config/models.yaml をロードし、pydanticでバリデーションするモジュール。"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError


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


class ModelCatalogError(Exception):
    """models.yaml の読み込み・バリデーション失敗時に送出する例外。"""


def load_model_catalog(path: str = "config/models.yaml") -> ModelCatalog:
    """models.yaml を読み込みModelCatalogとして返す。存在しない/不正な場合は例外を送出する。"""
    yaml_path = Path(path)
    if not yaml_path.is_file():
        raise ModelCatalogError(f"モデルカタログファイルが見つかりません: {yaml_path}")

    try:
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ModelCatalogError(f"models.yamlのYAML構文が不正です: {e}") from e

    if not isinstance(raw, dict):
        raise ModelCatalogError("models.yamlのトップレベルはマッピングである必要があります")

    # models.<id> の id フィールドをキーから補完してからバリデーションする
    models_section = raw.get("models")
    if isinstance(models_section, dict):
        for model_id, model_data in models_section.items():
            if isinstance(model_data, dict) and "id" not in model_data:
                model_data["id"] = model_id

    try:
        return ModelCatalog.model_validate(raw)
    except ValidationError as e:
        raise ModelCatalogError(f"models.yamlのスキーマが不正です: {e}") from e
