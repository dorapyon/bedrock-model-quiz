"""app/quiz_engine.py の主要ロジックのテスト。

invoke_model をモック化し、以下を確認する:
  a) 匿名化ラベルが A, B, C... で振られること
  b) レスポンス(QuizStartResponse/AnswerCard)に実モデルID/表示名が含まれないこと
  c) 一部モデルが status="error" でも他の結果は返ること
  d) 成功数が min_successful_models 未満なら例外になること
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from app.model_catalog import ModelCatalog, ModelInfo, ModelPricing
from app.bedrock_client import ModelInvocationResult
from app.quiz_engine import NotEnoughModelsError, _select_model_ids, reveal_quiz, start_quiz
from app.session_store import get_session

MODEL_IDS = ["vendor-a/model-1", "vendor-b/model-2", "vendor-c/model-3"]


def _make_catalog() -> ModelCatalog:
    models = {}
    for i, model_id in enumerate(MODEL_IDS):
        models[model_id] = ModelInfo(
            id=model_id,
            display_name=f"Model {i + 1}",
            vendor=f"Vendor {chr(ord('A') + i)}",
            pricing=ModelPricing(input_per_1m_usd=1.0, output_per_1m_usd=2.0),
        )
    models["quiz-master/model"] = ModelInfo(
        id="quiz-master/model",
        display_name="Quiz Master",
        vendor="Vendor Master",
        pricing=ModelPricing(input_per_1m_usd=1.0, output_per_1m_usd=2.0),
    )
    return ModelCatalog(
        quiz_master_model="quiz-master/model",
        default_answer_model_set=MODEL_IDS,
        models=models,
    )


def _make_settings(min_successful_models: int = 2) -> dict:
    return {
        "parallel": {
            "max_concurrency": 5,
            "per_model_timeout_seconds": 10,
        },
        "quiz": {
            "num_answer_models_per_round": len(MODEL_IDS),
            "min_successful_models": min_successful_models,
        },
    }


def _ok_result(
    model_id: str, text: str = "answer text", latency_seconds: float = 1.2
) -> ModelInvocationResult:
    return ModelInvocationResult(
        model_id=model_id,
        text=text,
        input_tokens=10,
        output_tokens=20,
        status="ok",
        latency_seconds=latency_seconds,
    )


def _error_result(model_id: str) -> ModelInvocationResult:
    return ModelInvocationResult(
        model_id=model_id,
        text=None,
        input_tokens=None,
        output_tokens=None,
        status="error",
        error_message="timeout",
    )


async def _fake_invoke_model_factory(result_map: dict[str, ModelInvocationResult]):
    async def _fake_invoke_model(
        session, region, model_id, prompt, timeout_seconds, max_output_tokens=None
    ):
        if model_id in result_map:
            return result_map[model_id]
        # 出題モデル(quiz_master_model)への呼び出し
        return ModelInvocationResult(
            model_id=model_id,
            text=json.dumps({label: f"{label}の解説です" for label in ["A", "B", "C"]}),
            input_tokens=50,
            output_tokens=60,
            status="ok",
        )

    return _fake_invoke_model


@pytest.mark.asyncio
async def test_start_quiz_all_success_labels_and_no_real_model_info():
    catalog = _make_catalog()
    settings = _make_settings(min_successful_models=2)
    result_map = {
        model_id: _ok_result(model_id, text=f"回答テキストその{i + 1}")
        for i, model_id in enumerate(MODEL_IDS)
    }
    fake_invoke = await _fake_invoke_model_factory(result_map)

    with patch("app.quiz_engine.invoke_model", new=AsyncMock(side_effect=fake_invoke)):
        response = await start_quiz(
            catalog=catalog,
            session=None,
            region="us-east-1",
            settings=settings,
            genre="coding",
            model_ids=MODEL_IDS,
        )

    # a) ラベルが A, B, C... で振られていること
    labels = [answer.anon_label for answer in response.answers]
    assert labels == sorted(labels)
    assert labels[: len(MODEL_IDS)] == list("ABC"[: len(MODEL_IDS)])

    # b) レスポンスに実モデルID/表示名が一切含まれないこと
    response_json = response.model_dump_json()
    for model_id in MODEL_IDS:
        assert model_id not in response_json
    for model_info in catalog.models.values():
        assert model_info.display_name not in response_json
        assert model_info.vendor not in response_json

    # answers に model_id/display_name/vendor 属性自体が存在しないこと
    for answer in response.answers:
        assert not hasattr(answer, "model_id")
        assert not hasattr(answer, "display_name")
        assert not hasattr(answer, "vendor")

    # session_store 側には実モデル対応が保存されていること
    quiz_session = get_session(response.session_id)
    assert quiz_session is not None
    stored_model_ids = {v["model_id"] for v in quiz_session.anon_map.values()}
    assert stored_model_ids == set(MODEL_IDS)


@pytest.mark.asyncio
async def test_start_quiz_partial_failure_still_returns_other_results():
    catalog = _make_catalog()
    settings = _make_settings(min_successful_models=1)
    result_map = {
        MODEL_IDS[0]: _ok_result(MODEL_IDS[0], text="ok answer 1"),
        MODEL_IDS[1]: _error_result(MODEL_IDS[1]),
        MODEL_IDS[2]: _ok_result(MODEL_IDS[2], text="ok answer 3"),
    }
    fake_invoke = await _fake_invoke_model_factory(result_map)

    with patch("app.quiz_engine.invoke_model", new=AsyncMock(side_effect=fake_invoke)):
        response = await start_quiz(
            catalog=catalog,
            session=None,
            region="us-east-1",
            settings=settings,
            genre="coding",
            model_ids=MODEL_IDS,
        )

    # c) 一部モデルが error でも、他の結果を含めて全件返ってくること
    assert len(response.answers) == len(MODEL_IDS)
    statuses = sorted(answer.status for answer in response.answers)
    assert statuses == ["error", "ok", "ok"]

    error_answers = [a for a in response.answers if a.status == "error"]
    assert len(error_answers) == 1
    assert error_answers[0].text is None
    assert error_answers[0].error_message is not None


@pytest.mark.asyncio
async def test_start_quiz_raises_when_not_enough_successful_models():
    catalog = _make_catalog()
    # min_successful_models=3 だが成功は1件だけ -> 例外になること
    settings = _make_settings(min_successful_models=3)
    result_map = {
        MODEL_IDS[0]: _ok_result(MODEL_IDS[0]),
        MODEL_IDS[1]: _error_result(MODEL_IDS[1]),
        MODEL_IDS[2]: _error_result(MODEL_IDS[2]),
    }
    fake_invoke = await _fake_invoke_model_factory(result_map)

    with patch("app.quiz_engine.invoke_model", new=AsyncMock(side_effect=fake_invoke)):
        with pytest.raises(NotEnoughModelsError):
            await start_quiz(
                catalog=catalog,
                session=None,
                region="us-east-1",
                settings=settings,
                genre="coding",
                model_ids=MODEL_IDS,
            )


@pytest.mark.asyncio
async def test_start_quiz_uses_specified_quiz_master_model_id():
    catalog = _make_catalog()
    settings = _make_settings(min_successful_models=2)
    result_map = {
        model_id: _ok_result(model_id, text=f"回答テキストその{i + 1}")
        for i, model_id in enumerate(MODEL_IDS)
    }
    fake_invoke = await _fake_invoke_model_factory(result_map)

    custom_master_model_id = "custom-master/model"
    called_model_ids: list[str] = []

    async def _tracking_invoke_model(
        session, region, model_id, prompt, timeout_seconds, max_output_tokens=None
    ):
        called_model_ids.append(model_id)
        return await fake_invoke(
            session, region, model_id, prompt, timeout_seconds, max_output_tokens
        )

    with patch(
        "app.quiz_engine.invoke_model", new=AsyncMock(side_effect=_tracking_invoke_model)
    ):
        await start_quiz(
            catalog=catalog,
            session=None,
            region="us-east-1",
            settings=settings,
            genre="coding",
            model_ids=MODEL_IDS,
            quiz_master_model_id=custom_master_model_id,
        )

    # 出題モデル呼び出しは回答候補モデルの後に呼ばれる想定なので、
    # 最後の呼び出しが指定したquiz_master_model_idであることを確認する
    assert called_model_ids[-1] == custom_master_model_id
    assert catalog.quiz_master_model not in called_model_ids


@pytest.mark.asyncio
async def test_reveal_quiz_returns_real_model_info_and_total_cost():
    catalog = _make_catalog()
    settings = _make_settings(min_successful_models=1)
    result_map = {model_id: _ok_result(model_id, text=f"{model_id}の回答") for model_id in MODEL_IDS}
    fake_invoke = await _fake_invoke_model_factory(result_map)

    with patch("app.quiz_engine.invoke_model", new=AsyncMock(side_effect=fake_invoke)):
        start_response = await start_quiz(
            catalog=catalog,
            session=None,
            region="us-east-1",
            settings=settings,
            genre="coding",
            model_ids=MODEL_IDS,
        )

    reveal_response = reveal_quiz(start_response.session_id, catalog)

    assert len(reveal_response.reveal) == len(MODEL_IDS)
    revealed_model_ids = {card.model_id for card in reveal_response.reveal}
    assert revealed_model_ids == set(MODEL_IDS)
    assert reveal_response.total_estimated_cost_usd > 0
    for card in reveal_response.reveal:
        assert card.explanation != ""

    # 応答時間はreveal(RevealCard)にのみ含まれ、開始時レスポンス(AnswerCard)には含まれないこと(匿名性方針)
    for card in reveal_response.reveal:
        assert card.latency_seconds == pytest.approx(1.2)
    for answer in start_response.answers:
        assert not hasattr(answer, "latency_seconds")


def test_select_model_ids_clamps_to_pool_size():
    """要求件数がプールサイズを超える場合、重複なくプールサイズ止まりで返ること。"""
    catalog = _make_catalog()
    pool_size = len(catalog.default_answer_model_set)
    num_requested = pool_size + 2
    settings = _make_settings()
    settings["quiz"]["num_answer_models_per_round"] = num_requested

    selected = _select_model_ids(catalog, settings, model_ids=None)
    assert len(selected) == pool_size
    assert len(set(selected)) == pool_size


def test_select_model_ids_manual_selection_used_as_is():
    """model_ids を手動指定した場合は、指定したモデルがそのまま使われること。"""
    catalog = _make_catalog()
    settings = _make_settings()

    selected = _select_model_ids(catalog, settings, model_ids=MODEL_IDS)

    assert selected == MODEL_IDS
