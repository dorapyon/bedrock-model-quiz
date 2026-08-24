"""model_catalog.load_model_catalog のテスト。"""

from pathlib import Path

import pytest

from app.model_catalog import ModelCatalogError, load_model_catalog

CONFIG_PATH = str(Path(__file__).resolve().parent.parent / "config" / "models.yaml")


def test_load_model_catalog_success():
    catalog = load_model_catalog(CONFIG_PATH)

    assert catalog.quiz_master_model == "amazon.nova-micro-v1:0"
    assert len(catalog.default_answer_model_set) == 13
    # quiz_master_modelは回答候補セットに含まれない
    assert catalog.quiz_master_model not in catalog.default_answer_model_set

    # quiz_master_model含め、14モデル分の情報がすべて登録されていること
    assert len(catalog.models) == 14
    for model_id in [*catalog.default_answer_model_set, catalog.quiz_master_model]:
        assert model_id in catalog.models
        info = catalog.models[model_id]
        assert info.id == model_id
        assert info.display_name
        assert info.vendor
        assert info.pricing.input_per_1m_usd >= 0
        assert info.pricing.output_per_1m_usd >= 0


def test_load_model_catalog_missing_file():
    with pytest.raises(ModelCatalogError):
        load_model_catalog("config/does_not_exist.yaml")


def test_load_model_catalog_invalid_schema(tmp_path):
    bad_yaml = tmp_path / "bad_models.yaml"
    bad_yaml.write_text(
        """
quiz_master_model: "foo"
default_answer_model_set: []
models:
  foo:
    display_name: "Foo"
    # vendorとpricingが欠落している
""",
        encoding="utf-8",
    )
    with pytest.raises(ModelCatalogError):
        load_model_catalog(str(bad_yaml))
