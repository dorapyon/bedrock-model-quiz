"""トークン数からUSDコストを計算するモジュール。"""

from app.model_catalog import ModelInfo


def calculate_cost_usd(model_info: ModelInfo, input_tokens: int, output_tokens: int) -> float:
    """入力/出力トークン数とper 1Mあたりの単価からコスト(USD)を計算する。"""
    input_cost = input_tokens / 1_000_000 * model_info.pricing.input_per_1m_usd
    output_cost = output_tokens / 1_000_000 * model_info.pricing.output_per_1m_usd
    return input_cost + output_cost
