"""ルーティング定義の妥当性を確認する軽量テスト。

FastAPI起動確認(app/main.py経由)は基盤・フロントエンド統合後にメインセッションが
行うため、ここでは app.routers.quiz / app.routers.models を単体のFastAPIアプリに
マウントして、パスの重複・優先順位などの配線が正しいことのみ確認する。
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import models, playground, quiz


def _make_dummy_catalog():
    from app.model_catalog import ModelCatalog, ModelInfo, ModelPricing

    return ModelCatalog(
        quiz_master_model="vendor-a/master",
        default_answer_model_set=["vendor-a/model-1"],
        models={
            "vendor-a/master": ModelInfo(
                id="vendor-a/master",
                display_name="Master Model",
                vendor="Vendor A",
                pricing=ModelPricing(input_per_1m_usd=1.0, output_per_1m_usd=2.0),
            ),
            "vendor-a/model-1": ModelInfo(
                id="vendor-a/model-1",
                display_name="Model 1",
                vendor="Vendor A",
                pricing=ModelPricing(input_per_1m_usd=1.0, output_per_1m_usd=2.0),
            ),
            "vendor-b/model-2": ModelInfo(
                id="vendor-b/model-2",
                display_name="Model 2",
                vendor="Vendor B",
                pricing=ModelPricing(input_per_1m_usd=3.0, output_per_1m_usd=4.0),
            ),
        },
    )


def _make_client() -> TestClient:
    app = FastAPI()
    # モデル一覧・ジャンル一覧のルーターを先に登録しないと、
    # quiz.router の GET /api/quiz/{session_id} に "genres" が食われてしまう。
    app.include_router(models.router)
    app.include_router(quiz.router)
    app.include_router(playground.router)
    # reveal/start は request.app.state.catalog を参照するため、
    # 本物のカタログの代わりに空のダミーカタログを積んでおく。
    from app.model_catalog import ModelCatalog

    app.state.catalog = ModelCatalog(
        quiz_master_model="dummy-master",
        default_answer_model_set=[],
        models={},
    )
    return TestClient(app)


def _make_client_with_models() -> TestClient:
    app = FastAPI()
    app.include_router(models.router)
    app.include_router(quiz.router)
    app.include_router(playground.router)
    app.state.catalog = _make_dummy_catalog()
    app.state.boto_session = None
    app.state.settings = {"parallel": {"per_model_timeout_seconds": 10}}
    return TestClient(app)


def test_genres_route_is_not_shadowed_by_session_id_route():
    client = _make_client()
    response = client.get("/api/quiz/genres")
    assert response.status_code == 200
    body = response.json()
    keys = {item["key"] for item in body["genres"]}
    assert "coding" in keys
    assert "humor" in keys


def test_session_status_route_returns_404_for_unknown_session():
    client = _make_client()
    response = client.get("/api/quiz/some-unknown-session-id")
    assert response.status_code == 404
    assert response.json()["detail"]["error"] == "session_not_found"


def test_reveal_route_returns_404_for_unknown_session():
    client = _make_client()
    response = client.post("/api/quiz/some-unknown-session-id/reveal")
    assert response.status_code == 404
    assert response.json()["detail"]["error"] == "session_not_found"


def test_list_models_returns_all_models_with_flags():
    client = _make_client_with_models()
    response = client.get("/api/models")
    assert response.status_code == 200
    body = response.json()

    assert body["quiz_master_model"] == "vendor-a/master"
    assert body["default_answer_model_set"] == ["vendor-a/model-1"]

    models_by_id = {m["id"]: m for m in body["models"]}
    assert set(models_by_id.keys()) == {"vendor-a/master", "vendor-a/model-1", "vendor-b/model-2"}

    assert models_by_id["vendor-a/master"]["is_quiz_master_default"] is True
    assert models_by_id["vendor-a/master"]["is_default_answer_candidate"] is False

    assert models_by_id["vendor-a/model-1"]["is_default_answer_candidate"] is True
    assert models_by_id["vendor-a/model-1"]["is_quiz_master_default"] is False

    assert models_by_id["vendor-b/model-2"]["is_default_answer_candidate"] is False
    assert models_by_id["vendor-b/model-2"]["is_quiz_master_default"] is False
    assert models_by_id["vendor-b/model-2"]["input_per_1m_usd"] == 3.0
    assert models_by_id["vendor-b/model-2"]["output_per_1m_usd"] == 4.0


def test_playground_invoke_returns_unknown_model_id_error():
    client = _make_client_with_models()
    response = client.post(
        "/api/playground/invoke",
        json={"model_id": "does-not-exist", "prompt": "hello"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error"] == "unknown_model_id"


def test_playground_invoke_returns_ok_response_with_cost():
    from app.bedrock_client import ModelInvocationResult

    client = _make_client_with_models()
    fake_result = ModelInvocationResult(
        model_id="vendor-a/model-1",
        text="hello world",
        input_tokens=100,
        output_tokens=200,
        status="ok",
        latency_seconds=2.3,
    )
    with patch(
        "app.routers.playground.invoke_model", new=AsyncMock(return_value=fake_result)
    ):
        response = client.post(
            "/api/playground/invoke",
            json={"model_id": "vendor-a/model-1", "prompt": "hello"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["model_id"] == "vendor-a/model-1"
    assert body["display_name"] == "Model 1"
    assert body["vendor"] == "Vendor A"
    assert body["text"] == "hello world"
    assert body["status"] == "ok"
    # 100/1_000_000 * 1.0 + 200/1_000_000 * 2.0 = 0.0001 + 0.0004 = 0.0005
    assert body["estimated_cost_usd"] == pytest.approx(0.0005)
    assert body["latency_seconds"] == pytest.approx(2.3)


def test_playground_invoke_returns_error_response_without_cost():
    from app.bedrock_client import ModelInvocationResult

    client = _make_client_with_models()
    fake_result = ModelInvocationResult(
        model_id="vendor-a/model-1",
        text=None,
        input_tokens=None,
        output_tokens=None,
        status="error",
        error_message="timeout after 10s",
    )
    with patch(
        "app.routers.playground.invoke_model", new=AsyncMock(return_value=fake_result)
    ):
        response = client.post(
            "/api/playground/invoke",
            json={"model_id": "vendor-a/model-1", "prompt": "hello"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "error"
    assert body["estimated_cost_usd"] is None
    assert body["error_message"] == "timeout after 10s"
