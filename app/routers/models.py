"""モデル一覧・ジャンル一覧を返すルーター。"""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.quiz_engine import load_quiz_prompts
from app.schemas import GenreInfo, ModelCatalogEntry

router = APIRouter(prefix="/api", tags=["models"])


@router.get("/models")
def list_models(request: Request) -> dict:
    catalog = request.app.state.catalog
    default_answer_set = set(catalog.default_answer_model_set)
    models = [
        ModelCatalogEntry(
            id=model_id,
            display_name=model_info.display_name,
            vendor=model_info.vendor,
            input_per_1m_usd=model_info.pricing.input_per_1m_usd,
            output_per_1m_usd=model_info.pricing.output_per_1m_usd,
            is_default_answer_candidate=model_id in default_answer_set,
            is_quiz_master_default=model_id == catalog.quiz_master_model,
        )
        for model_id, model_info in catalog.models.items()
    ]
    return {
        "quiz_master_model": catalog.quiz_master_model,
        "default_answer_model_set": catalog.default_answer_model_set,
        "models": models,
    }


@router.get("/quiz/genres")
def list_genres() -> dict:
    prompts = load_quiz_prompts()
    genres = prompts["genres"]
    return {
        "genres": [
            GenreInfo(
                key=key,
                label=value["label"],
                description=value["description"],
                prompt_templates=value["prompt_templates"],
            )
            for key, value in genres.items()
        ]
    }
