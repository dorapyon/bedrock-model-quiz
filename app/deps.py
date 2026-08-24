"""環境変数(.env優先)からAWSプロファイル/リージョンを読み、boto3.Sessionを提供する。"""

import os
from pathlib import Path

DEFAULT_AWS_PROFILE = "bedrock-quiz"
DEFAULT_AWS_REGION = "us-east-1"


def _load_dotenv(path: str = ".env") -> dict:
    """.envファイルがあれば読み込んでdictで返す（os.environは変更しない）。"""
    env_path = Path(path)
    if not env_path.is_file():
        return {}
    values = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


# このアプリは常にbedrock-quizプロファイルを使う専用ツールのため、
# シェルの周辺環境変数(AWS_PROFILE等)には影響されず、.envファイルの明示指定 > 既定値の順で解決する
_dotenv_values = _load_dotenv()

AWS_PROFILE = _dotenv_values.get("AWS_PROFILE", DEFAULT_AWS_PROFILE)
AWS_REGION = _dotenv_values.get("AWS_REGION", DEFAULT_AWS_REGION)


def get_boto_session() -> "boto3.Session":
    """bedrock-quizプロファイルを明示指定したboto3.Sessionを返す。

    FastAPIのlifespanでapp.state.boto_session等に保持して使う想定。
    """
    import boto3

    return boto3.Session(profile_name=AWS_PROFILE)
