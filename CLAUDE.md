# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# セットアップ（初回のみ）
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# 起動（ブラウザで http://localhost:8000 を開く）
.venv/bin/uvicorn app.main:app --reload

# テスト（全件）
.venv/bin/pytest tests/ -v

# 単一テストファイル / 単一テスト関数
.venv/bin/pytest tests/test_quiz_engine.py -v
.venv/bin/pytest tests/test_quiz_engine.py::test_start_quiz_partial_failure_still_returns_other_results -v
```

AWS認証はプロファイル `bedrock-quiz` / リージョン `us-east-1` を使う。シェルの`AWS_PROFILE`環境変数には影響されず、`.env`ファイルで明示指定しない限り常に`bedrock-quiz`が使われる（`app/deps.py`が意図的にそう作ってある。過去に周辺環境変数に引きずられてMFA待ちになった経緯があるための設計）。

## アーキテクチャ

複数のAWS Bedrockモデルに同じお題を投げ、匿名化した回答を見て「どのモデルの出力か」を当てるローカルWebアプリ（FastAPI + vanilla HTML/JS、DBなし）。

### リクエストフロー（`POST /api/quiz/start` → `POST /api/quiz/{id}/reveal`）

1. `app/quiz_engine.py:start_quiz` が `config/quiz_prompts.yaml` からジャンルに応じたお題を1つ選ぶ
2. `config/models.yaml` の `default_answer_model_set` からモデルを抽選し、`app/bedrock_client.py:invoke_model` を `asyncio.gather` で並列呼び出し（Bedrock Converse API）
3. 結果をシャッフルしA,B,C...のラベルを付与。**実モデルID・表示名・ベンダー名はクライアントに一切返さず**、`app/session_store.py` のプロセス内メモリ（`dict[str, QuizSession]`、DBなし）にのみ保持する
4. `catalog.quiz_master_model`（出題専用・回答候補には登場しない）に全回答＋実モデル名を1回のプロンプトで渡し、reveal時に見せる解説文をこの時点でまとめて生成しておく（revealのレイテンシをゼロにするため）
5. `POST /api/quiz/{id}/reveal` で `session_store` から実モデル情報・解説文・料金を引いて開示する

匿名性を破らないことがこのアプリの核心的な制約。`AnswerCard`/`QuizStartResponse`にモデル情報を追加する変更は要注意。

### 料金・トークン集計

Bedrock Converse APIレスポンスの`usage.inputTokens`/`outputTokens`を`app/bedrock_client.py`で取得し、`app/pricing.py:calculate_cost_usd`が`config/models.yaml`の静的レート（per 1M USD）と掛け合わせて計算する。Bedrock APIからは料金は取得できないため、レートは概算値・要手動更新（レート更新時は該当プロバイダの公開料金ページを確認すること）。

### エラーハンドリング方針

- 個別の回答候補モデルの呼び出し失敗は例外を伝播させず`ModelInvocationResult(status="error", ...)`として返す（`app/bedrock_client.py`内で全例外を捕捉）。1モデルの失敗が他モデルをブロックしない
- 成功数が`config/settings.yaml`の`quiz.min_successful_models`未満なら`start_quiz`全体を`NotEnoughModelsError`で失敗させる（HTTP 503）
- 出題モデル(`quiz_master_model`)自体の失敗はクイズ全体を継続不能にするため`QuizMasterError`（HTTP 500）として扱う。回答候補モデルの失敗とは別扱い

### `config/models.yaml` のモデル選定について

`default_answer_model_set` / `quiz_master_model` は、このAWSアカウント・`bedrock-quiz`プロファイルで実際に`converse`呼び出しが通ることを個別に疎通確認済みのIDのみを採用している（コメントに記載）。モデルを追加・変更する際は必ず`aws bedrock list-foundation-models --profile bedrock-quiz --region us-east-1`と実際の`converse`呼び出しで疎通確認すること。ハマりどころ:

- 一部のAnthropic/Metaモデルはon-demand呼び出し非対応で、クロスリージョン推論プロファイルID（`us.`プレフィックス、`aws bedrock list-inference-profiles`で確認）が必要
- `anthropic.claude-3-haiku-20240307-v1:0`や`cohere.command-r*`はこのアカウントではアクセス不可/レガシー扱いで呼び出し不可だった
- reasoning系モデル（gpt-oss等）はConverseレスポンスの`content[0]`が`reasoningContent`ブロックで、実際の回答テキストは後続のブロックに入ることがある。`app/bedrock_client.py`は`"text"`キーを持つ最初のブロックを探す実装になっている（`content[0]`決め打ちにしないこと）

### ファイル追加時のスコープ

`config/quiz_prompts.yaml`にジャンル・お題テンプレートを追加する場合、既存の5ジャンル（コーディング／創作文／倫理的ジレンマ／ユーモア／自己言及）は「モデルの個性が出やすい」という選定基準で決めている。新ジャンル追加時もこの基準を踏襲すること。

## 未実装（MVP対象外として意図的に見送り）

- ファイルアップロードによる自前クイズ出題機能
- セッションの永続化（プロセス再起動でクイズ状態は消える。意図的な設計）
