# Bedrock モデル当てクイズ

複数のAWS Bedrockモデルに同じお題を投げ、匿名化した回答を見て「どのモデルの出力か」を当てるローカルWebアプリ。

> **⚠️ 注意: このアプリはAWS Bedrockの実際のAPIを呼び出します。**
> クイズを1回開始するごとに複数モデルへのAPI呼び出しが発生し、**AWSアカウントに実際の利用料金が課金されます**。金額は概算で表示されますが、最新の正確な料金は必ず[AWS Bedrock公式料金ページ](https://aws.amazon.com/jp/bedrock/pricing/)でご確認ください。

## 遊び方

1. トップ画面でジャンル(コーディング／創作文／倫理的ジレンマ／ユーモア／自己言及)を選ぶか、「自由入力でお題を決める」からオリジナルのお題を入力する
2. 「クイズ開始」を押すと、複数のBedrockモデルに同じお題を投げ、回答がA・B・C…と匿名化されて表示される(実モデル名は伏せられる)
3. 各回答を読み比べて「どのモデルの回答か」を推理する
4. 「正解を見る」を押すと、実際のモデル名・ベンダー・解説・トークン数・概算コストが開示される

詳細設定(任意)から以下もカスタマイズできる:
- 回答モデルを手動指定(未選択ならランダム自動選択、最大4件)
- 出題ジャンル内の具体的なお題を選択(未選択ならランダム)
- 解説モデルの指定
- 回答の長さの目安(短め/標準/長め/制限なし)

「フリースペース」タブでは、匿名化なしで任意のモデルに直接プロンプトを投げて試すこともできる。

## セットアップ

事前にAWSアカウントでAmazon Bedrockの利用が有効化され、使いたいモデルへのアクセス権限が付与されていること、およびローカルにAWS CLIの認証プロファイルが設定されていることが前提。

```bash
git clone <このリポジトリのURL>
cd bedrock-model-quiz
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

AWS認証は既定でプロファイル `bedrock-quiz` / リージョン `us-east-1` を使用する(`app/deps.py`)。別のプロファイル・リージョンを使いたい場合は、`.env.example`を`.env`にコピーして値を書き換える:

```bash
cp .env.example .env
# .env を編集して AWS_PROFILE / AWS_REGION を自分の環境に合わせる
```

シェルの`AWS_PROFILE`環境変数には影響されず、`.env`ファイルでの明示指定 > 既定値、の優先順位で解決される。

## 起動

```bash
.venv/bin/uvicorn app.main:app --reload
```

`http://localhost:8000` をブラウザで開く。

### 停止方法

起動したターミナルで `Ctrl + C` を押す。

バックグラウンドで起動した場合など、そのターミナルが手元にない場合は以下の1行で止められる(`--reload`は親子2プロセスになるが、まとめて止まる。何も起動していなければ何も起きない):

```bash
lsof -ti :8000 | xargs kill 2>/dev/null
```

## テスト

```bash
.venv/bin/pytest tests/ -v
```

## モデルカタログについて

`config/models.yaml` の `default_answer_model_set` / `quiz_master_model` は、開発時に使用していたAWSアカウントで実際に疎通確認済みのモデルIDのみを採用している。**モデルへのアクセス権限はAWSアカウントごとに異なる**ため、そのまま起動しても一部モデルが自分のアカウントでは使えない可能性がある。

- 一部のAnthropic/Metaモデルはon-demand呼び出し非対応のため、クロスリージョン推論プロファイルID（`us.`/`global.`プレフィックス）を使う必要がある
- `anthropic.claude-3-haiku-20240307-v1:0` や `cohere.command-r*` は開発時のアカウントではアクセス不可/レガシー扱いのため候補から除外した(自分のアカウントでは使える場合もある)
- モデル・アクセス権限を確認・変更する場合は `aws bedrock list-foundation-models` / `list-inference-profiles --region <リージョン>` で使えるIDを確認し、`config/models.yaml` を編集すること
- 料金（`pricing.input_per_1m_usd` / `output_per_1m_usd`）はすべて概算値・特定時点でのスナップショット。最新の正確な料金は必ず[AWS Bedrock公式料金ページ](https://aws.amazon.com/jp/bedrock/pricing/)を確認すること

## ライセンス

[MIT License](./LICENSE)
