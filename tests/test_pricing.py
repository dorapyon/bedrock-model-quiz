"""pricing.calculate_cost_usd のテスト。"""

import pytest

from app.model_catalog import ModelInfo, ModelPricing
from app.pricing import calculate_cost_usd


def test_calculate_cost_usd_basic():
    model_info = ModelInfo(
        id="test-model",
        display_name="Test Model",
        vendor="Test",
        pricing=ModelPricing(input_per_1m_usd=3.0, output_per_1m_usd=15.0),
    )

    cost = calculate_cost_usd(model_info, input_tokens=1000, output_tokens=500)

    # (1000/1_000_000 * 3.0) + (500/1_000_000 * 15.0) = 0.003 + 0.0075 = 0.0105
    assert cost == pytest.approx(0.0105)


def test_calculate_cost_usd_zero_tokens():
    model_info = ModelInfo(
        id="test-model",
        display_name="Test Model",
        vendor="Test",
        pricing=ModelPricing(input_per_1m_usd=3.0, output_per_1m_usd=15.0),
    )

    cost = calculate_cost_usd(model_info, input_tokens=0, output_tokens=0)

    assert cost == 0.0


def test_calculate_cost_usd_realistic_values():
    # amazon.nova-pro相当の単価で、入力2000トークン・出力300トークン
    model_info = ModelInfo(
        id="amazon.nova-pro-v1:0",
        display_name="Amazon Nova Pro",
        vendor="Amazon",
        pricing=ModelPricing(input_per_1m_usd=0.8, output_per_1m_usd=3.2),
    )

    cost = calculate_cost_usd(model_info, input_tokens=2000, output_tokens=300)

    # (2000/1_000_000 * 0.8) + (300/1_000_000 * 3.2) = 0.0016 + 0.00096 = 0.00256
    assert cost == pytest.approx(0.00256)
