"""インメモリのクイズセッションストア。

プロセス内グローバルの dict にセッション状態を保持する。DB・Redisは使わない。
実モデルとの対応関係(anon_map)はここにのみ保持し、クライアントへは絶対に
返却しないこと(app/schemas.py の AnswerCard/QuizStartResponse を参照)。
"""

from __future__ import annotations

from typing import TypedDict


class AnonAnswer(TypedDict):
    model_id: str
    text: str | None
    input_tokens: int | None
    output_tokens: int | None
    status: str
    error_message: str | None
    latency_seconds: float | None


class QuizSession:
    def __init__(
        self,
        session_id: str,
        genre: str,
        prompt_text: str,
        anon_map: dict[str, AnonAnswer],
    ) -> None:
        self.session_id = session_id
        self.genre = genre
        self.prompt_text = prompt_text
        self.anon_map: dict[str, AnonAnswer] = anon_map
        self.explanations: dict[str, str] = {}


# モジュールレベルのグローバルなインメモリストア
_SESSIONS: dict[str, QuizSession] = {}


def create_session(
    session_id: str,
    genre: str,
    prompt_text: str,
    anon_map: dict[str, AnonAnswer],
) -> QuizSession:
    session = QuizSession(
        session_id=session_id,
        genre=genre,
        prompt_text=prompt_text,
        anon_map=anon_map,
    )
    _SESSIONS[session_id] = session
    return session


def get_session(session_id: str) -> QuizSession | None:
    return _SESSIONS.get(session_id)
