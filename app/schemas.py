"""Pydantic schemas used by the FastAPI API layer.

クライアントに返すレスポンス(QuizStartResponse, AnswerCard)には
実モデルのID・表示名・ベンダー名を一切含めないこと。匿名性が最重要。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class QuizStartRequest(BaseModel):
    genre: str
    model_ids: list[str] | None = None
    quiz_master_model_id: str | None = None
    length_hint_chars: int | None = None  # 回答の目安文字数。Noneなら長さ指示なし
    custom_prompt: str | None = None
    prompt_template_index: int | None = None  # ジャンル内でユーザーが選んだお題のインデックス(未指定ならランダム)


class AnswerCard(BaseModel):
    anon_label: str
    text: str | None
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: float | None
    status: Literal["ok", "error"]
    error_message: str | None = None
    truncated: bool = False


class QuizStartResponse(BaseModel):
    session_id: str
    prompt_text: str
    genre: str
    answers: list[AnswerCard]


class RevealCard(BaseModel):
    anon_label: str
    model_id: str
    display_name: str
    vendor: str
    explanation: str
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: float | None
    latency_seconds: float | None
    truncated: bool = False


class QuizRevealResponse(BaseModel):
    session_id: str
    reveal: list[RevealCard]
    total_estimated_cost_usd: float


class GenreInfo(BaseModel):
    key: str
    label: str
    description: str
    prompt_templates: list[str]


class ModelCatalogEntry(BaseModel):
    id: str
    display_name: str
    vendor: str
    input_per_1m_usd: float
    output_per_1m_usd: float
    is_default_answer_candidate: bool
    is_quiz_master_default: bool


class PlaygroundInvokeRequest(BaseModel):
    model_id: str
    prompt: str


class PlaygroundInvokeResponse(BaseModel):
    model_id: str
    display_name: str
    vendor: str
    text: str | None
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: float | None
    latency_seconds: float | None
    status: Literal["ok", "error"]
    error_message: str | None = None
