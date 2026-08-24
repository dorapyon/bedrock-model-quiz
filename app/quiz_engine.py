"""クイズのコアロジック。

お題選定 → 匿名化 → 複数モデル並列呼び出し → 解説文生成 → 正解発表、
という一連のフローを提供する。

クライアントに返す QuizStartResponse / AnswerCard には実モデルの
ID・表示名・ベンダー名を一切含めない。実モデルとの対応関係は
app.session_store にのみ保持する。
"""

from __future__ import annotations

import asyncio
import json
import random
import re
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.bedrock_client import invoke_model
from app.model_catalog import ModelCatalog
from app.pricing import calculate_cost_usd
from app.schemas import AnswerCard, QuizRevealResponse, QuizStartResponse, RevealCard
from app.session_store import AnonAnswer, create_session, get_session

QUIZ_PROMPTS_PATH = "config/quiz_prompts.yaml"

ANON_LABELS = [chr(ord("A") + i) for i in range(26)]


class NotEnoughModelsError(Exception):
    """回答モデルの成功件数が min_successful_models を下回った場合。"""


class QuizMasterError(Exception):
    """解説モデル(quiz_master_model)自体の呼び出しに失敗した場合。"""


class SessionNotFoundError(Exception):
    """指定された session_id が存在しない場合。"""


@lru_cache(maxsize=8)
def _load_quiz_prompts_cached(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_quiz_prompts(path: str = QUIZ_PROMPTS_PATH) -> dict[str, Any]:
    """config/quiz_prompts.yaml を読み込む。genres: {key: {label, description, prompt_templates}}"""
    return _load_quiz_prompts_cached(path)


def _pick_prompt(
    genres: dict[str, Any], genre: str, prompt_template_index: int | None = None
) -> tuple[str, str]:
    """genre に対応する prompt_templates から1つ選ぶ。

    genre == "random" の場合は全ジャンルからランダムに選ぶ(この場合ジャンル自体が
    ランダムなので prompt_template_index は無視し、テンプレートもランダムに選ぶ)。
    genre が具体的に指定されている場合のみ prompt_template_index を見る。
    0 <= index < len(templates) の範囲内ならそのテンプレートを使い、
    Noneまたは範囲外なら安全に random.choice() へフォールバックする。
    戻り値は (実際に選ばれたジャンルキー, プロンプト文字列)。
    """
    is_random_genre = genre == "random"
    if is_random_genre:
        genre = random.choice(list(genres.keys()))
    if genre not in genres:
        raise KeyError(f"unknown genre: {genre}")
    templates = genres[genre]["prompt_templates"]
    if (
        not is_random_genre
        and prompt_template_index is not None
        and 0 <= prompt_template_index < len(templates)
    ):
        prompt_text = templates[prompt_template_index]
    else:
        prompt_text = random.choice(templates)
    return genre, prompt_text


def _select_model_ids(
    catalog: ModelCatalog,
    settings: dict[str, Any],
    model_ids: list[str] | None,
) -> list[str]:
    """回答候補モデルを選ぶ。

    model_ids が指定されている場合(手動選択)はそのまま使う。
    そうでなければ default_answer_model_set からランダムに重複なく選ぶ。
    """
    if model_ids:
        return list(model_ids)
    num = settings["quiz"]["num_answer_models_per_round"]
    pool = list(catalog.default_answer_model_set)
    num = min(num, len(pool))
    return random.sample(pool, num)


def _parse_explanations(raw_text: str | None, labels: list[str]) -> dict[str, str]:
    """解説モデルからのJSONレスポンスをパースする。失敗時は空文字でフォールバック。"""
    fallback = {label: "" for label in labels}
    if not raw_text:
        return fallback
    text = raw_text.strip()
    # ```json ... ``` のようなコードフェンスを剥がす
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return fallback
    try:
        parsed = json.loads(match.group(0))
    except (json.JSONDecodeError, ValueError):
        return fallback
    if not isinstance(parsed, dict):
        return fallback
    result = dict(fallback)
    for label in labels:
        value = parsed.get(label)
        if isinstance(value, str):
            result[label] = value
    return result


def _build_explanation_prompt(
    prompt_text: str,
    labeled_answers: list[tuple[str, str, str]],
) -> str:
    """解説モデルに渡す、解説文生成用のプロンプトを組み立てる。

    labeled_answers: [(anon_label, model_id, answer_text), ...]
    """
    lines = [
        "以下は、あるお題に対して複数のAIモデルが回答したものです。",
        f"お題: {prompt_text}",
        "",
        "各回答と、実際にそれを生成したモデル名は次の通りです。",
    ]
    for label, model_id, answer_text in labeled_answers:
        lines.append(f"[{label}] モデル名: {model_id}")
        lines.append(f"回答: {answer_text}")
        lines.append("")
    lines.append(
        "各回答についてなぜそのモデルらしいか2-3文で解説してください、"
        'JSON形式で {"A": "解説文...", "B": "..."} のように返してください。'
        "JSON以外の説明文は不要です。"
    )
    return "\n".join(lines)


async def start_quiz(
    catalog: ModelCatalog,
    session: Any,
    region: str,
    settings: dict[str, Any],
    genre: str,
    model_ids: list[str] | None = None,
    quiz_master_model_id: str | None = None,
    length_hint_chars: int | None = None,
    custom_prompt: str | None = None,
    prompt_template_index: int | None = None,
) -> QuizStartResponse:
    trimmed_custom_prompt = (custom_prompt or "").strip()
    if trimmed_custom_prompt:
        # custom_prompt が最優先。この場合 prompt_template_index は無視する。
        resolved_genre = "custom"
        prompt_text = trimmed_custom_prompt
    else:
        prompts = load_quiz_prompts()
        genres = prompts["genres"]
        resolved_genre, prompt_text = _pick_prompt(genres, genre, prompt_template_index)

    # 文字数指示は主にプロンプトで行い、トークン上限は暴走防止のセーフティネットとする
    # (maxTokensでの強制打ち切りは文の途中で不自然に切れたり、reasoning系モデルが
    # 本文前にトークンを使い切って空回答になりやすいため)
    if length_hint_chars is not None:
        model_prompt = f"{prompt_text}\n\n(回答は{length_hint_chars}字程度で簡潔にまとめてください)"
        safety_net_max_tokens = max(length_hint_chars * 4, 300)
    else:
        model_prompt = prompt_text
        safety_net_max_tokens = None

    selected_model_ids = _select_model_ids(catalog, settings, model_ids)
    timeout_seconds = settings["parallel"]["per_model_timeout_seconds"]
    min_successful_models = settings["quiz"]["min_successful_models"]

    tasks = [
        invoke_model(
            session=session,
            region=region,
            model_id=model_id,
            prompt=model_prompt,
            timeout_seconds=timeout_seconds,
            max_output_tokens=safety_net_max_tokens,
        )
        for model_id in selected_model_ids
    ]
    raw_results = await asyncio.gather(*tasks, return_exceptions=True)

    results: list[dict[str, Any]] = []
    for model_id, raw in zip(selected_model_ids, raw_results):
        if isinstance(raw, BaseException):
            results.append(
                {
                    "model_id": model_id,
                    "text": None,
                    "input_tokens": None,
                    "output_tokens": None,
                    "status": "error",
                    "error_message": str(raw),
                    "latency_seconds": None,
                    "truncated": False,
                }
            )
        else:
            results.append(
                {
                    "model_id": raw.model_id,
                    "text": raw.text,
                    "input_tokens": raw.input_tokens,
                    "output_tokens": raw.output_tokens,
                    "status": raw.status,
                    "error_message": raw.error_message,
                    "latency_seconds": raw.latency_seconds,
                    "truncated": raw.truncated,
                }
            )

    success_count = sum(1 for r in results if r["status"] == "ok")
    if success_count < min_successful_models:
        raise NotEnoughModelsError(
            f"成功したモデルが{success_count}件しかありません"
            f"(min_successful_models={min_successful_models})"
        )

    shuffled = list(results)
    random.shuffle(shuffled)
    labels = ANON_LABELS[: len(shuffled)]

    anon_map: dict[str, AnonAnswer] = {}
    answer_cards: list[AnswerCard] = []
    for label, result in zip(labels, shuffled):
        model_info = catalog.models.get(result["model_id"])
        estimated_cost_usd: float | None = None
        if (
            result["status"] == "ok"
            and model_info is not None
            and result["input_tokens"] is not None
            and result["output_tokens"] is not None
        ):
            estimated_cost_usd = calculate_cost_usd(
                model_info, result["input_tokens"], result["output_tokens"]
            )

        anon_map[label] = {
            "model_id": result["model_id"],
            "text": result["text"],
            "input_tokens": result["input_tokens"],
            "output_tokens": result["output_tokens"],
            "status": result["status"],
            "error_message": result["error_message"],
            "latency_seconds": result["latency_seconds"],
            "truncated": result["truncated"],
        }
        answer_cards.append(
            AnswerCard(
                anon_label=label,
                text=result["text"],
                input_tokens=result["input_tokens"],
                output_tokens=result["output_tokens"],
                estimated_cost_usd=estimated_cost_usd,
                status=result["status"],
                error_message=result["error_message"],
                truncated=result["truncated"],
            )
        )

    session_id = str(uuid.uuid4())
    quiz_session = create_session(
        session_id=session_id,
        genre=resolved_genre,
        prompt_text=prompt_text,
        anon_map=anon_map,
    )

    ok_labeled_answers = [
        (
            label,
            catalog.models[answer["model_id"]].display_name
            if answer["model_id"] in catalog.models
            else answer["model_id"],
            answer["text"],
        )
        for label, answer in anon_map.items()
        if answer["status"] == "ok" and answer["text"]
    ]
    if ok_labeled_answers:
        explanation_prompt = _build_explanation_prompt(prompt_text, ok_labeled_answers)
        try:
            master_result = await invoke_model(
                session=session,
                region=region,
                model_id=quiz_master_model_id or catalog.quiz_master_model,
                prompt=explanation_prompt,
                timeout_seconds=timeout_seconds,
            )
        except Exception as exc:  # noqa: BLE001 - 解説モデルの失敗はクイズ全体を止める
            raise QuizMasterError(f"解説モデルの呼び出しに失敗しました: {exc}") from exc

        if master_result.status != "ok":
            raise QuizMasterError(
                f"解説モデルの呼び出しに失敗しました: {master_result.error_message}"
            )

        explanations = _parse_explanations(master_result.text, [label for label, _, _ in ok_labeled_answers])
    else:
        explanations = {}

    quiz_session.explanations = explanations

    return QuizStartResponse(
        session_id=session_id,
        prompt_text=prompt_text,
        genre=resolved_genre,
        answers=answer_cards,
    )


def reveal_quiz(session_id: str, catalog: ModelCatalog) -> QuizRevealResponse:
    quiz_session = get_session(session_id)
    if quiz_session is None:
        raise SessionNotFoundError(f"session not found: {session_id}")

    reveal_cards: list[RevealCard] = []
    total_cost = 0.0
    for label, answer in quiz_session.anon_map.items():
        model_id = answer["model_id"]
        model_info = catalog.models.get(model_id)
        display_name = model_info.display_name if model_info else model_id
        vendor = model_info.vendor if model_info else ""

        estimated_cost_usd: float | None = None
        if (
            answer["status"] == "ok"
            and model_info is not None
            and answer["input_tokens"] is not None
            and answer["output_tokens"] is not None
        ):
            estimated_cost_usd = calculate_cost_usd(
                model_info, answer["input_tokens"], answer["output_tokens"]
            )
            total_cost += estimated_cost_usd

        reveal_cards.append(
            RevealCard(
                anon_label=label,
                model_id=model_id,
                display_name=display_name,
                vendor=vendor,
                explanation=quiz_session.explanations.get(label, ""),
                input_tokens=answer["input_tokens"],
                output_tokens=answer["output_tokens"],
                estimated_cost_usd=estimated_cost_usd,
                latency_seconds=answer.get("latency_seconds"),
                truncated=answer.get("truncated", False),
            )
        )

    return QuizRevealResponse(
        session_id=session_id,
        reveal=reveal_cards,
        total_estimated_cost_usd=total_cost,
    )
