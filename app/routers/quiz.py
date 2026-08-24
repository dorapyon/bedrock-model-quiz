"""クイズの開始・正解発表を扱うルーター。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.quiz_engine import (
    NotEnoughModelsError,
    QuizMasterError,
    SessionNotFoundError,
    reveal_quiz,
    start_quiz,
)
from app.deps import AWS_REGION
from app.schemas import QuizRevealResponse, QuizStartRequest, QuizStartResponse
from app.session_store import get_session

router = APIRouter(prefix="/api/quiz", tags=["quiz"])

_MIN_LENGTH_HINT_CHARS = 50
_MAX_LENGTH_HINT_CHARS = 2000


def _clamp_length_hint_chars(value: int | None) -> int | None:
    """クライアント指定の length_hint_chars を安全な範囲にクランプする。"""
    if value is None:
        return None
    return max(_MIN_LENGTH_HINT_CHARS, min(value, _MAX_LENGTH_HINT_CHARS))


@router.post("/start", response_model=QuizStartResponse)
async def start(request: Request, body: QuizStartRequest) -> QuizStartResponse:
    state = request.app.state
    try:
        return await start_quiz(
            catalog=state.catalog,
            session=state.boto_session,
            region=getattr(state, "region", AWS_REGION),
            settings=state.settings,
            genre=body.genre,
            model_ids=body.model_ids,
            quiz_master_model_id=body.quiz_master_model_id,
            length_hint_chars=_clamp_length_hint_chars(body.length_hint_chars),
            custom_prompt=body.custom_prompt,
            prompt_template_index=body.prompt_template_index,
        )
    except NotEnoughModelsError:
        raise HTTPException(
            status_code=503, detail={"error": "not_enough_models_responded"}
        )
    except QuizMasterError as exc:
        raise HTTPException(status_code=500, detail={"error": "quiz_master_failed", "message": str(exc)})
    except KeyError as exc:
        raise HTTPException(status_code=400, detail={"error": "invalid_genre", "message": str(exc)})


@router.post("/{session_id}/reveal", response_model=QuizRevealResponse)
def reveal(request: Request, session_id: str) -> QuizRevealResponse:
    try:
        return reveal_quiz(session_id=session_id, catalog=request.app.state.catalog)
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail={"error": "session_not_found"})


@router.get("/{session_id}")
def get_quiz_status(session_id: str) -> dict:
    quiz_session = get_session(session_id)
    if quiz_session is None:
        raise HTTPException(status_code=404, detail={"error": "session_not_found"})
    return {
        "session_id": quiz_session.session_id,
        "genre": quiz_session.genre,
        "prompt_text": quiz_session.prompt_text,
        "num_answers": len(quiz_session.anon_map),
        "revealed": bool(quiz_session.explanations),
    }
