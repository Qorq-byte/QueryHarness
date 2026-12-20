# QueryHarness

**自然言語で質問し、生成された SQL、参照したテーブル、検証結果を確認してから、読み取り専用で実行できます。**

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · **日本語**

[![MVP checks](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml)
[![Real database acceptance](https://github.com/Qorq-byte/QueryHarness/actions/workflows/real-databases.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/real-databases.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3DA639.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?logo=fastapi&logoColor=white)](app/api/)
[![Node.js 22+](https://img.shields.io/badge/Node.js-22%2B-339933.svg?logo=nodedotjs&logoColor=white)](package.json)

[![SQL: read-only](https://img.shields.io/badge/SQL-read--only-0B7285.svg)](app/security/sql_policy.py)
[![Status: pre-1.0 MVP](https://img.shields.io/badge/status-pre--1.0%20MVP-F5C451.svg)](#プロジェクトの状況)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-4C9A5A.svg)](CONTRIBUTING.md)
[![Security policy](https://img.shields.io/badge/security-policy-4B5563.svg)](SECURITY.md)

[クイックスタート](#クイックスタート) · [使用例](#使用例) · [プロジェクトの状況](#プロジェクトの状況) · [ランタイムフロー](#ランタイムフロー) · [ドキュメント](#ドキュメント) · [実行とテスト](#実行とテスト) · [よくある質問](#よくある質問)

## 概要

QueryHarness は自然言語の質問から SQL を生成し、参照したスキーマ、前提、検証結果を示します。YAML プランがノードの順序を定め、モデルは内容を生成します。Harness がツール権限、呼び出し予算、行数制限、読み取り専用の SQL ポリシーを適用します。候補 SQL を確認してから実行を選べます。

現在は pre-1.0 MVP です。一般アカウント、システム管理者、運用者が有効化したテナント管理者を区別します。共有環境や外部サービスの条件は[プロジェクトの状況](#プロジェクトの状況)をご覧ください。

![QueryHarness のワークスペースで SQL と SQLite の 3 テーブルを確認する画面](docs/optimization/results/full-project/final-result.png)

実際の SQLite サンプルでテーブル名を取得した画面です。このメタデータ照会ではモデルを呼び出しません。デモ環境では他の生成リクエストにモックモデルを使用します。 [ワークスペースとモバイルの画面](docs/optimization/full-project-frontend.md)

## 主な機能

- **決定的な制御フロー。** 選択したプランがノード順を固定します（既定の `request_query.yml` は五つ）。
  ノード同士は呼び出さず、`WorkflowContext` だけで通信します。失敗したノードは、プランが
  `on_failure: skip` を宣言しない限り中止します。既定プランの `max_retries` は `0` です。
- **多層の読み取り専用。** 単一ステートメントを解析して AST 検査します。`execute_sql` はデータベース
  に触れる前に書き込みを遮断します。SQLite と ClickHouse はドライバ側のガードを追加します。対象
  データベースではネイティブの読み取り専用アカウントを使用してください。
- **信頼度スコアではなくエビデンス。** 各候補は構造の出所、取得時刻、ダイアレクト、前提、検査ごとの
  合格 / 不合格 / 未検証を持ちます。校正済み確率が存在しないため、`confidence` は設計上 `0` です。
- **スキーマ認識の生成。** テーブル、カラム、キー、コメント、ビジネス用語集、ドメインルール。BM25 と
  ベクトル検索を逆順位融合（RRF）で統合します。
- **学習は提案のみ、SQL は書き換えない。** 承認済みの編集パターンは次に一致するクエリのプロンプトと
  検証警告になります。`applied_rules` が適用ルールを示し、SQL は検証と読み取り専用実行をそのまま
  経由します。
- **実データベースで受け入れ済みの七つのコネクタ。** SQLite、DuckDB、PostgreSQL、MySQL、ClickHouse、
  Trino、StarRocks。Snowflake は実装済みですが、独立した受け入れは未完了です。
- **一つのパイプライン、三つの出口。** Web ワークスペース、JSON/SSE API、MCP ツールは同じリクエスト
  サービスを呼びます。JSON と SSE は `QueryResponse` を返し、MCP は同じステータス、識別子、SQL、
  エラーをツール結果の辞書に投影します。
- **厳格な予算付きのプロバイダルーティング。** LiteLLM は OpenAI、Anthropic、Google、DeepSeek、Qwen、
  または OpenAI 互換の独自エンドポイントにルーティングします。`max_llm_calls_per_query`、リトライ、
  タイムアウト、同時実行はハーネスが強制します。
- **2 種類の MCP インターフェース。** ワークスペースにはデータベース、知識、ベクトル、学習の 4 件のローカルカタログ登録があります。16 ツール中 7 件、8 リソース中 7 件にローカル処理を実装しています。有効化と無効化はカタログ内の利用可否だけを変更します。独立した FastMCP サーバーは 9 ツールと 4 リソース（固定 3 件、テンプレート 1 件）を公開します。ファクトリの既定値は `127.0.0.1:8090` です。認証付き HTTP または信頼済みの stdio として別途起動します。`python main.py` は FastAPI と画面配信を起動します。

## プロジェクトの状況

[総合検証結果](docs/optimization/full-project-acceptance.md) · [サポート一覧](docs/support-matrix.md) · [API と権限](docs/optimization/full-project-api.md) · [画面と API の対応表](docs/optimization/full-project-interface-matrix.md) · [ワークフローとモデル](docs/optimization/full-project-workflows.md) · [データベースと RAG](docs/optimization/full-project-database.md)

YAML プランは 8 件、登録済みノードは 13 種類です。11 方言のうち 8 種類に接続ドライバーがあり、7 種類でローカルまたは使い捨ての実データベースによるテストに合格しました。検証には合成データと固定のモデル応答を使っています。実モデルの品質、業務上の正答率、費用、処理能力は対象環境で別途評価してください。

| 領域 | 状況 |
|---|---|
| 固定された五ノードの `request_query` パイプライン | **実装済み** —— JSON、SSE、MCP に接続 |
| 制約、権限、SQL ポリシーの適用 | **実装済み** |
| スキーマリンク、多段階検証、ハイブリッド検索 | **実装済み** |
| 読み取り専用データベースコネクタ | **七つが実機検証済み**。Snowflake は実装とローカルのポリシーテストを完了し、専用クラウド環境での受け入れを待っています。[検証手順](docs/optimization/snowflake-acceptance.md) |
| その他のワークフロープラン | **既定で五つが実行可能** —— `gensql_agentic`、`ez_query`、`reflection`、`chat_agentic`、`explore`。`metric_query` には指標カタログ、`candidate_review` には明示的なプレビュー設定が必要 |
| 自動プラン選択 | **実装済み** —— `auto_plan=true` で L1 ルール、L2 履歴、能力フィルタ後の既定の順に選択。既定は `request_query` |
| 指標ワークフロー | **実装済み**。カタログ v2 は日・週・月の集計と主キー参照ディメンションに対応し、SQLite、MySQL、PostgreSQL で実行を確認済み。[指標カタログ v2](docs/optimization/remaining-implementation-roadmap-2026-11-20.md#m2-日历分组与查找表维度) |
| 候補レビューとサブエージェント | 候補レビューはプレビューとして利用可能。テナント別サブエージェントは REST、認証済み MCP HTTP、ワークベンチに対応し、共有ワーカーでは封印済みカタログを使用。[サブエージェントの設定](docs/optimization/immutable-workers.md#封存共享-worker-的子-agent-目录) |
| フィードバック駆動のルール学習 | **実装済み** —— 承認済みルールは生成プロンプトと検証に反映され、`applied_rules` で返却。ルールが SQL を書き換えることはない |
| マルチテナント分離 | **一部実装** —— 単一ワーカーおよび単一ホストの固定構成で、テナント別のワークベンチ、REST、MCP HTTP をサポート。2 ワーカーで MySQL と PostgreSQL を対象に、接続先の分離、セッション復元、構成変更時の要求拒否を確認済み。[デプロイと検証](docs/optimization/immutable-workers.md#v2-租户发布包) |
| 品質と容量の受け入れ | 凍結したホールドアウトの採点、プランのペア別収集、テナント別の容量判定、リソースと請求の照合を実装し、合成データで検証済み。正式な受け入れには対象データとデプロイ環境が必要。[受け入れ状況](docs/optimization/remaining-implementation-roadmap-2026-11-20.md#集中实施与正式验收状态) |

### 画面と権限

入口は `/`、`/login`、`/register`、`/workspace` です。ワークスペースは `GET /api/v1/auth/workspace` で権限を取得し、[表示する操作項目](docs/optimization/results/full-project/ui-controls.md)を絞り込みます。各パネルには `/workspace#query` のようにフラグメントを付けてアクセスします。

- `account` は `#user` で本人の情報を管理できます。
- `tenant` は 6 パネルにアクセスできます。`#user` に加え、`#query`、`#metrics`、`#schema`、`#domain` とテナントのモデル設定用 `#settings` です。接続先は運用者が用意します。
- `system` は 11 個のメニュー項目と `#user` を利用できます。追加のパネルは `#connect`、`#documents`、`#workbench`（直接 SQL）、`#workflow`、`#mcp`、`#learning` です。`#settings` にはシステム設定も含まれます。イミュータブルな共有環境で制限される設定は停止中に変更します。

## クイックスタート

[起動と復旧](docs/optimization/full-project-operations.md) · [設定項目一覧](docs/optimization/full-project-inventory-config.csv)

Python 3.12 以上、画面ビルド用の Node.js 22 以上、アカウント用とアプリケーション用の独立した MySQL 8 スキーマを用意します。以下は Bash の例です。Windows PowerShell では `source .venv/bin/activate` の代わりに `.\.venv\Scripts\Activate.ps1` を実行します。コピー処理は `.env` が存在しない場合だけ新規作成します。

```bash
git clone https://github.com/Qorq-byte/QueryHarness.git
cd QueryHarness
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]" -c constraints.txt
npm ci --ignore-scripts
npm run build:frontend
python -c "from pathlib import Path; p=Path('.env'); p.exists() or p.open('xb').write(Path('.env.example').read_bytes())"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

1. 新規環境では生成した値を `JWT_SECRET` に設定し、安全に保管します。前後の空白を除いて 32 文字以上、`JWT_EXPIRE_MINUTES` は正の値が必要です。登録を許可する場合は別の招待コードを `REGISTRATION_TOKEN` に設定します。空欄なら登録は無効です。
2. `AUTH_MYSQL_*` と `MYSQL_*` を個別に設定し、各ユーザーに自身のスキーマでのテーブル作成と移行に必要な権限を与えます。`ADMIN_USER_IDS` に既定テナントの許可対象 ID を指定します。例の `[1]` は ID 1 に権限を与えるため、最初の登録者を管理してください。
3. ローカルデモでは起動前に `LLM_MOCK_MODE=1` と `RAG_EMBEDDING_PROVIDER=mock` を設定し、新しい作業コピーか専用のインデックスパスを使います。模擬 SQL とベクトルで確認できるのは処理の流れです。業務上の回答や意味検索の精度は実データで検証してください。

オフラインデモではシェルの環境変数に `LITELLM_LOCAL_MODEL_COST_MAP=True` を設定し、LiteLLM のローカル料金表を使います。この変数はライブラリ専用のため、アプリの `.env` には記載しないでください。

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True LLM_MOCK_MODE=1 RAG_EMBEDDING_PROVIDER=mock python main.py
```

<http://127.0.0.1:8001/register> または <http://127.0.0.1:8001/login> を開きます。[対話式 API ドキュメント](http://127.0.0.1:8001/docs)は `/docs` にあります。システム管理者は `/workspace#connect` で接続先を登録し、スキーマを確認してから `/workspace#query` で質問できます。下の例では専用の SQLite テストデータベースを使います。

### ワークスペースで最初のクエリを実行する

別のターミナルで[対象データベースへの接続](#対象データベースへの接続)にある Python コードを実行し、SQLite サンプルを作成します。ブラウザーで試す場合は後続の curl コマンドを省略できます。

1. システム管理者としてログインし、[データベース接続](http://127.0.0.1:8001/workspace#connect)で SQLite を選びます。`qh-demo.sqlite3` と入力して接続をテストし、接続します。
2. [スキーマ](http://127.0.0.1:8001/workspace#schema)で `orders`、`products`、`users` の 3 テーブルを確認します。
3. [SQL ワークベンチ](http://127.0.0.1:8001/workspace#workbench)で同じデータベースを選び、以下の SQL を実行します。サンプルの注文 5 件のうち、4 件が完了、1 件がキャンセルです。

```sql
SELECT status, COUNT(*) AS order_count
FROM orders
GROUP BY status
ORDER BY status;
```

```text
status     order_count
cancelled  1
completed  4
```

## インストールと設定

### インストール

```bash
python -m pip install -e ".[dev]" -c constraints.txt   # アプリケーション + テストと lint ツール
python -m pip install -e ".[snowflake]"               # 任意の Snowflake ドライバ（constraints.txt 外）
```

実行時に Node.js は不要です。Node 22+ は `npm run build:frontend` でのみ使われ、
`frontend_design/` を `frontend_dist/` にコンパイルします。FastAPI がその静的ファイルを配信します。

### 環境変数

新規環境では [.env.example](.env.example) を参照してください。サンプルはループバックにバインドし、デバッグを無効にします。変数を省くと [Settings](app/config/settings.py) は `APP_HOST=0.0.0.0`、`APP_DEBUG=true`、`MCP_SERVER_HOST=0.0.0.0` を使うため、明示的に設定してください。以下はサンプル値または実行時の上限です。

| 変数 | 設定例または上限 | 用途 |
|---|---|---|
| `APP_HOST` / `APP_PORT` / `APP_DEBUG` | `127.0.0.1` / `8001` / `false` | FastAPI のバインド先、ポート、デバッグ設定 |
| `AUTH_MYSQL_HOST`, `AUTH_MYSQL_PORT`, `AUTH_MYSQL_USER`, `AUTH_MYSQL_PASSWORD`, `AUTH_MYSQL_DATABASE` | `127.0.0.1:3306` / `nl2sql_auth` | MySQL のアカウント、テナント ID、トークンのバージョン |
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` | `127.0.0.1:3306` / `nl2sql_engine` | アプリの設定、ドメイン情報、フィードバックの保存先 |
| `DATABASE_URL` | `sqlite:///./data/app.db` | 旧設定。分析対象はワークスペースまたは接続 API で別途登録 |
| `TENANT_ADMIN_USER_IDS` / `TENANT_QUERY_PROFILES_PATH` | `{}` / 未設定 | テナント管理者の ID と運用者が指定する接続先 |
| `TENANT_LLM_ENDPOINTS` | `{}` | テナントごとに許可されたモデルのエンドポイント |
| `JWT_SECRET` | なし —— **必須** | 署名キー。32 文字未満またはデフォルト値のままだと起動を中止 |
| `REGISTRATION_TOKEN` | 空 | `POST /api/v1/auth/register` に必要な招待トークン。空なら登録を閉鎖 |
| `ADMIN_USER_IDS` | `[1]` | 既定テナントでシステム管理権限を持つユーザー ID |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` / `DEEPSEEK_API_KEY` | 空 | 起動時に読み込むプロバイダ認証情報 |
| `LLM_MOCK_MODE` | `false` | `1` で模擬言語モデルを強制。埋め込みサービスは別設定 |
| `LLM_MAX_CONCURRENCY` / `LLM_TIMEOUT_SECONDS` / `LLM_RATE_LIMIT_RPM` | `4` / `30` / `60` | プロセス単位の LLM 制限 |
| `QUERY_TIMEOUT_SECONDS` | `120` | クエリ一回の HTTP/SSE 期限 |
| `MAX_CONCURRENT_QUERIES` | `8` | 受け入れスロット。超過リクエストは `503` |
| `MAX_RESULT_ROWS` / `STATEMENT_TIMEOUT_MS` | `1000` / `30000` | 行数上限とステートメント単位のタイムアウト |
| `RAG_EMBEDDING_PROVIDER` | `ollama` | `ollama`、`openai`、`bge`、`mock` |
| `OLLAMA_BASE_URL` / `OLLAMA_EMBEDDING_MODEL` / `OLLAMA_EMBEDDING_DIM` | `http://127.0.0.1:11434` / `embeddinggemma` / `768` | ローカル埋め込みエンドポイント |
| `LLM_AUDIT_PATH` | 空 | 任意の利用監査ファイル。空なら永続化しない。デフォルトでは SQL を保存しない |
| `MCP_SERVER_HOST` / `MCP_SERVER_PORT` | `127.0.0.1` / `8080` | Settings の項目。独立した FastMCP のファクトリは独自のホストとポート引数を使用 |
| `RAG_LANCEDB_DIR` / `RAG_BM25_PATH` | `data/lancedb` / `data/bm25.db` | 埋め込みモデルや次元を変更する場合は両方に新しいパスを指定 |

両方の MySQL プレフィックスに `HOST`、`PORT`、`USER`、`PASSWORD`、`DATABASE` を組み合わせます。例の `root` と空のパスワードは各データベース専用の認証情報に置き換えます。クエリ対象にはデータベース側で読み取り専用のユーザーを用意してください。

### 宣言型設定

| ファイル | 役割 |
|---|---|
| `app/config/agent.yml` | プロバイダのデフォルト、ノード→ツール→権限の対応、厳格な制約 |
| `app/workflow/plans/request_query.yml` | 実行可能なプラン：`node_order`、`failure_policy`、評価指標 |
| `app/workflow/plans/*.yml` | 既定の追加五プラン、サーバー指標カタログの `metric_query`、明示的に有効化する `candidate_review` |
| `app/config/domains/*.yml` | ドメインごとの用語集、ビジネスルール、用語対応 |
| `app/config/subagents/*.yaml` | 範囲を限定したサブエージェント定義と配信先 |

プランのファイル名は YAML の `id` と一致させます。実行プランはファイルの更新日時に応じて再読み込みされます。管理カタログの基本情報は起動時のスナップショットです。カスタム登録は `query_executable=false` です。

### 実モデルの接続

既定テナントでは `DEEPSEEK_API_KEY` などの認証情報を設定し、`LLM_MOCK_MODE=0` にして再起動します。`/workspace#settings` でプロバイダーを有効にし、契約で利用可能なモデルを選びます。以下はリポジトリにある `deepseek-v4-flash` の例です。Bearer トークンを付けて `PUT /api/v1/settings/llm` に送ると、既存のキーを使ってモデルの選択を変更できます。

```json
{
  "default_model": "deepseek-v4-flash",
  "providers": {
    "deepseek": {
      "enabled": true,
      "models": [
        "deepseek-v4-flash",
        "deepseek-v4-pro"
      ]
    }
  }
}
```

画面から入力したキーは暗号化して MySQL に保存します。保存済みのキーが環境変数より優先されます。保存結果の `runtime_applied` と `persistence` を確認してください。`memory_only` の変更は再起動で失われます。`GET /api/v1/settings/llm` で `runtime.active_model` と `runtime.mock_mode` を確認し、承認されたデータと予算で実際の接続を検証します。テナント管理者には専用のキーと `TENANT_LLM_ENDPOINTS` で許可された HTTPS 接続先が必要です。埋め込みモデルは別途設定します。

## 使用例

### 登録とログイン

登録済みならログインだけで構いません。送信前にサンプルの値を置き換えます。パスワードをシェル履歴に残さず操作するには `/login` または `/docs` を利用してください。招待コードは `X-Registration-Token` ヘッダーで指定し、応答の `access_token` を Bearer トークンとして使います。

```bash
curl -X POST http://127.0.0.1:8001/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -H "X-Registration-Token: <.env の値>" \
  -d '{"username":"admin","email":"admin@example.com","password":"<強力なパスワード>"}'

curl -X POST http://127.0.0.1:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"<強力なパスワード>"}'
# → {"access_token":"…","token_type":"bearer","user":{…}}
```

### 対象データベースへの接続

使い捨ての単一ワーカー環境で、システム管理者のトークンを使います。サーバーと同じホストのプロジェクトディレクトリで以下の Bash コマンドを実行し、`read` が入力を待ったら `access_token` の値だけを貼り付けます。最初のコマンドは `qh-demo.sqlite3` を排他的に作成します。既存の場合は作業を止め、別のパスを選んでください。接続ごとに新しい ID が発行されるため、以降は応答に含まれる `db_id` を使います。

```bash
python - <<'PY'
import sqlite3
from pathlib import Path

path = Path("qh-demo.sqlite3")
path.touch(exist_ok=False)
db = sqlite3.connect(path)
try:
    db.executescript(Path("tests/fixtures/test_schema.sql").read_text(encoding="utf-8"))
finally:
    db.close()
PY
```

```bash
read -rs TOKEN
export TOKEN
API=http://127.0.0.1:8001/api/v1
curl -fsS "$API/auth/workspace" -H "Authorization: Bearer $TOKEN"
DB_ID=$(curl -fsS "$API/databases/connect" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"db_type":"sqlite","config":{"path":"qh-demo.sqlite3"},"alias":"demo"}' \
  | python -c "import json,sys; print(json.load(sys.stdin)['db_id'])")
test -n "$DB_ID" && export DB_ID
curl -fsS "$API/execute" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"database\":\"${DB_ID:?missing db_id}\",\"sql\":\"SELECT id FROM orders ORDER BY id\",\"max_rows\":3}"
```

テストデータには 5 件の注文があります。既定の上限で直接実行すると `rows=[[1],[2],[3]]` と `truncated=true` が返り、モデルから独立して SQLite の読み取りを確認できます。接続に失敗した場合は、空のデータベース ID で次のリクエストを送らないでください。

### 生成と検証

```bash
curl -sS "$API/query" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"注文 ID を昇順で 3 件表示\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false}"
```

既定プランでは `execute=false` で SQL をプレビューできます。実行前に `status`、`errors`、`warnings`、`primary_sql`、`validation` を確認してください。実モデルではプレビューでも料金が発生する場合があります。`execute=true` で読み取りに成功すると `columns`、`rows`、`row_count`、`truncated` が返ります。プランによってはデプロイ時の上限より小さい値が適用されます。

### ワークフロープランを選ぶ

固定プランは 8 件です。`auto_plan=true` が選ぶのは `request_query` と `ez_query` のみです。どのプランにも権限と実行制限が適用されます。検証・実行ノードの有無はプランによって異なります。

| プラン | ノードの順序 | 条件 |
|---|---|---|
| `request_query` | 解析 → リンク → 生成 → 検証 → 実行 | 既定プラン。実行は明示的に有効化 |
| `gensql_agentic` | リンク → 生成 → 検証 → 実行 | 専用の自然言語解析ノードなし |
| `ez_query` | リンク → 生成 → 実行 | 検証ノードなし。読み取り専用の検査は有効 |
| `reflection` | リンク → 生成 → 実行 → 振り返り | 修正が必要なら生成、実行、振り返りをもう一度実施 |
| `chat_agentic` | 解析 → 検索 → 生成 → 検証 → 応答 | SQL を実行せず回答と参照情報を返す |
| `explore` | 解析 → 検索 → 整形 | モデルや SQL 生成を使わずに参照情報を返す |
| `metric_query` | 指標解決 → 検証 → 実行 | サーバー管理の指標カタログを利用。モデル不要 |
| `candidate_review` | 解析 → リンク → 生成 → レビュー → 検証 → 実行 | `CANDIDATE_REVIEW_ENABLED=true`、接続先の明示、候補 1 件が必要 |

```bash
curl -sS "$API/query" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"注文 ID を昇順で 3 件表示\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false,\"plan_id\":\"ez_query\"}"
```

`reflection` は `execute: true` と `database` の両方が必要で、欠けるとセッション作成前に失敗します。
`metric_query` は解決 → 検証 → 実行の固定プランを使い、モデルを呼び出しません。
サーバー側の `METRIC_CATALOG_PATH`、明示的な指標名・バージョン・ドメイン・データベースと
`num_candidates: 1` が必要です。有効なカタログがない場合は `400 INVALID_REQUEST` です。
共有 worker には稼働中のリリースに封印されたカタログが必要です。
[共有カタログの設定と検証](docs/optimization/shared-metric-catalog.md)を参照してください。
[設定と受け入れ](docs/optimization/metric-query-v1.md)を参照してください。

管理者用 `GET /api/v1/metrics?domain=...&database=...` で指標名とバージョンを取得できます。
MCP も `list_metrics` と `metric_query` を提供します。HTTP Bearer 認証とローカルプロセスの明示的な信頼は
[アクセスと使用方法](docs/optimization/metric-discovery-mcp.md)を参照してください。
独立 stdio とループバック HTTP の検証は[メトリクス MCP トランスポート検証](docs/optimization/metric-mcp-transports.md)に記録しています。

サブエージェントは自然言語または指標用の固定ワークフローを使います。テナント、`db_id`、利用可能なユーザー ID を指定し、
実行は既定で無効です。[REST の範囲](docs/optimization/subagent-rest-boundary.md)を参照してください。

`"auto_plan"` を `true` にすると、能力で絞り込んだ選択器が `request_query` と `ez_query` の間で
選びます。応答には `plan_selection` が付き、`layer`（`L1` ルール、`L2` 履歴、`default`、
`filtered`）、`reason`、`confidence`、代替プランを含みます。`metric_query`、`reflection`、
`chat_agentic`、`explore` は選ばれず、集合外の判定は `request_query` に戻して理由を残します。
不要なときは無効のままにでき、リクエストは完全に決定的です。

承認済みの学習ルールは生成プロンプトに統合され、検証時に非ブロッキングのルール警告を出します。
応答の `applied_rules` が実際に適用したルールを示します。ルールが SQL を書き換えることはありません。

### SSE ストリーム

```bash
curl -N -sS "$API/query/stream" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"注文 ID を昇順で 3 件表示\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false}"
```

`workflow_start` と `stage` で進行状況を確認します。プランによって `parse`、`schema`、`sql`、`validation`、`execution` などのデータが届きます。ワークフローの失敗時は `error` の後に `done` が届く場合があります。基盤障害では `error` だけで終了することもあります。再試行前に最終状態を確認してください。

### Python クライアント

```python
import os

import httpx

response = httpx.post(
    "http://127.0.0.1:8001/api/v1/query",
    headers={"Authorization": "Bearer " + os.environ["TOKEN"]},
    json={
        "nl_text": "注文 ID を昇順で 3 件表示",
        "database": os.environ["DB_ID"],
        "dialect": "sqlite",
        "execute": False,
        "num_candidates": 1,
    },
    timeout=125,
    trust_env=False,
)
response.raise_for_status()
payload = response.json()
print(payload["status"], payload.get("primary_sql"), payload.get("validation"))
print(payload.get("warnings"), payload.get("errors"))
```

デモが終わったら `curl -fsS -X DELETE "$API/databases/$DB_ID" -H "Authorization: Bearer $TOKEN"` で今回の接続を閉じ、`unset TOKEN DB_ID` を実行します。SQLite ファイルはディスクに残ります。

### 直接 SQL とその他のエンドポイント

| エンドポイント | メソッド | 用途 |
|---|---|---|
| `/api/v1/execute` | POST | システム管理者による読み取り専用 SQL の直接実行 |
| `/api/v1/query/generate` | POST | 生成のみ。スキーマリンク、検証、実行はしない |
| `/api/v1/schema/{db_id}` | GET | スキーマのスナップショット。`POST /api/v1/schema/{db_id}/refresh` で再取得 |
| `/api/v1/settings/llm` | GET/PUT | プロバイダとデフォルトモデル。キーは返さない |
| `/api/v1/settings/harness` | GET | 適用中のポリシーを参照。書き込みは 409 |
| `/api/v1/settings/rag` | GET/PUT | 融合の重みを設定し、適用値を確認 |
| `/health`、`/health/ready` | GET | 生存と準備完了（初期化、認証、非 mock モデル、接続済み DB） |

### 応答の意味

- **`status`** は `completed` または `failed`。業務上の失敗でも HTTP 200 を返し、判定は状態と
  `errors[]` が担います。
- **インフラ障害**は 4xx/5xx と機械可読な `detail.code`（`QUERY_TIMEOUT`、`QUERY_CAPACITY`、
  `SESSION_CONFLICT`、`SHARED_STATE_UNAVAILABLE`、`INTERNAL_ERROR`）を返し、待機が有効な場合は
  `Retry-After` を付けます。
- **`confidence` は常に `0`。** 代わりに `evidence` を読んでください。構造の出所、前提、確認要求、
  検査ごとの状態が入っています。
- **`execution: null` は何も実行していないことを意味します。** `execute=false`、接続先なし、検査に
  よる遮断のいずれかです。警告とノードトレースがどれかを示します。
- **`validation.score` は診断値。** 遮断的な失敗では `0`、それ以外は診断件数を反映するだけで、
  正しさを表すものではありません。

リクエストフィールドと完全なエラー契約は [docs/usage.md](docs/usage.md) と
[docs/optimization/query-contract.md](docs/optimization/query-contract.md) にあります。

## ランタイムフロー

<a href="assets/runtime-flow-static.svg"><img src="assets/runtime-flow.svg" width="1000" alt="簡潔なランタイムフロー：起動行、入口と受け入れの行、固定された request_query プラン、五つのノード、応答カード、ガードと分岐の脚注"></a>

*生成された図であり、実行記録ではありません。[静止版](assets/runtime-flow-static.svg) · [図が示す内容](docs/runtime-flow.md)。*

この図は `scripts/render_runtime_flow.py` が生成し、実際に出荷される経路を説明するもので、記録された
トレースではありません。四つの段階で読めます：

- **起動** —— `main.py` → `create_app()` → lifespan のプローブ → `:8001`。プローブ失敗は名前付き
  コンポーネントの縮退にとどまり、終了時は固定順で解放を待ちます。
- **入口と受け入れ** —— 四つの入口、オペレーターゲート、リクエスト検証、受け入れスロット、セッション
  結合、120 秒の期限。
- **プランと実行** —— `request_query.yml` が `node_order` を固定し、`WorkflowRunner` が五つのノードを
  順に実行します。ノードは `WorkflowContext` にだけ書き込みます。
- **応答** —— JSON と SSE は `QueryResponse` を返し、MCP はそれを投影します。トレースは応答前に
  永続化されます。

ガードと失敗分岐は図下部の二行の脚注にまとめています：

```text
入   Web ワークスペース · JSON · SSE · MCP  →  認証 · 検証 · セッションと対象の結合
計画 PlanLoader が request_query.yml を読む  →  WorkflowRunner が node_order を所有
実行 parse_nl → schema_linking → generate_sql → validate_sql → execute_sql
出   実行：読み取り専用の行  ·  スキップ/遮断：明示的な状態  →  QueryResponse
ゲート PermissionManager · ConstraintEnforcer · SQL ポリシー · LLM 予算（各ステップ）
```

描画の説明、図が主張する内容、再生成コマンドは [docs/runtime-flow.md](docs/runtime-flow.md) にあります。

## ドキュメント

[起動と復旧](docs/optimization/full-project-operations.md) · [ワークスペースとモバイルの画面](docs/optimization/full-project-frontend.md) · [テスト別の集計](docs/optimization/results/full-project/test-summary.json) · [処理時間とリソースの比較](docs/optimization/full-project-performance.md) · [変更履歴](CHANGELOG.md)

- [使用法](docs/usage.md) —— アカウント、接続先、リクエストフィールド、応答の根拠、エンドポイント。
- [アーキテクチャ](docs/architecture.md) —— ハーネスの不変条件、レイヤー、リポジトリ構成、設計判断。
- [サポートマトリクス](docs/support-matrix.md) —— 機能状況、データベース、モデル。
- [ランタイムフロー](docs/runtime-flow.md) —— 図が何を主張するか、再生成の方法。
- [クエリ契約](docs/optimization/query-contract.md) —— ステータスコードとエラーの意味。
- [ノード開発](docs/node-development.md) —— ノードのライフサイクルと雛形。
- [デプロイと復旧](docs/optimization/immutable-workers.md) —— 固定構成ワーカーの制約。

過去の開発計画 · [ギャップ収束計画](docs/optimization/gap-closure-plan-2026-11-16.md) · [完成経路と受け入れ](docs/optimization/completion-path-2026-11-17.md)

## 実行とテスト

### ローカル検証記録 · 2026-12-20

オフラインテストは 5181 件が成功し、環境依存の 1 件をスキップしました。実データベースのテスト 175 件のうち 171 件が隔離環境で成功し、Snowflake の 4 件には専用アカウントが必要です。ブラウザーでは 12 パネルを 7 種類の画面サイズで確認しました。最新の main ブランチの CI 結果はページ上部のバッジから確認できます。

[テスト別の集計](docs/optimization/results/full-project/test-summary.json) · [処理時間とリソースの比較](docs/optimization/full-project-performance.md)

### 実行

```bash
python main.py
```

```bash
curl http://127.0.0.1:8001/health
curl http://127.0.0.1:8001/health/ready
```

初期化と終了は FastAPI の lifespan が一元管理します。カタログ、ストレージ、認証、RAG、永続化された
LLM ルーターを起動時に初期化し、終了時には接続、サブエージェント、RAG エンジン、ルーターを閉じます。

`/health` はプロセスの生存を確認します。単一ワーカーの `/health/ready` には初期化完了、認証ストア、実モデル用ルーター、登録済みデータベースが必要です。登録状態を参照するため、SQL 実行やモデルへの接続確認は行いません。模擬モードでは通常ここで 503 が返ります。共有ワーカーはアプリのストレージ、RAG、稼働中のリリースも確認します。画面のビルド成果物がないと、ページの URL は `503 FRONTEND_NOT_BUILT` を返します。

### テスト

新しい作業コピーで、使い捨てのストレージと模擬モデルを利用します。標準 CI はローカルの SQLite、DuckDB、LanceDB、FTS5 を使い、モデル応答や一部の通信を模擬します。MySQL と PostgreSQL の検証スクリプトには Docker が必要です。稼働中の環境とは別のディレクトリで実行してください。

検証スクリプトは Docker の Linux コンテナを使います。`--pull=never` で起動するため、あらかじめ `postgres:16` と `mysql:8.4` を用意します。`--mysql-recovery` は復旧テスト用にもう 1 台の MySQL を起動します。

```bash
export LITELLM_LOCAL_MODEL_COST_MAP=True RAG_EMBEDDING_PROVIDER=mock
python -m pytest -m "not real_database"
python -m pytest tests/test_nodes/
python -m pytest -k "test_execute"
REPORT_DIR=$(mktemp -d)
python -m scripts.run_real_db_tests --mysql-recovery --timeout 3600 --output "${REPORT_DIR:?}/real-db.json"
```

### 品質ゲート

```bash
ruff check .                            # 行幅 100、py312、E/F/I/N/W/UP/B/C4/SIM
mypy app/
npm run check:frontend                  # ページのコンパイルと関数契約
npm run check:frontend:build            # 再現可能なビルド。失敗時は旧成果物を保持
python -m scripts.check_dependencies    # 依存関係と環境の整合性
python scripts/check_readmes.py         # 章、リンク、画像、SQLite 例とフロー図
```

CI は `mypy app/`、Ruff、フロントエンド検査、`pytest -m "not real_database"` を実行します。
`real-databases.yml` は使い捨ての PostgreSQL 16 と MySQL 8.4 を起動し、`tests/real_db` を実行します。

### 評価と負荷プローブ

実行ごとに新しい非公開の出力ディレクトリを使用します。実モデルを使う場合は事前にマニフェストと権限を確認してください。

```bash
REPORT_DIR=$(mktemp -d)
python -m scripts.evaluate_sql_contracts --output "${REPORT_DIR:?}/sql.json"
python -m scripts.evaluate_quality --output "${REPORT_DIR:?}/retrieval.json"
python -m scripts.load_test --output "${REPORT_DIR:?}/load.json" --requests 20 --rows 1000
python -m scripts.run_synthetic_baseline --output "${REPORT_DIR:?}/synthetic/aggregate.json" --requests 20 --rows 1000
python -m scripts.run_nl2sql_acceptance --help
```

集約入口はすべての fixture ハッシュと分母を一つのレポートに記録します。合成スイートは契約一致を評価するもので、
業務上の正しさではなく、本番の容量や精度のベースラインにはなりません。詳細は[2026-11-18 の範囲と結果](docs/optimization/synthetic-quality-baseline-2026-11-18.md)を参照してください。

## リポジトリ構成

```text
app/api/             FastAPI ファクトリ、85 の OpenAPI パスと 96 操作、権限検査と画面配信
app/workflow/        リクエストサービス、プラン実行と選択、QueryResponse 契約、8 つの YAML プラン
app/harness/         PlanLoader · WorkflowRunner · 権限 · 制約 · セッション
app/nodes/           登録済み 13 ノード。request_query の五つが主経路
app/core/            NL 解析、プロンプト構築、SQL 生成と検証
app/db/              接続、スキーマ内省、ダイアレクトアダプタ、固定クエリターゲット
app/rag/             LanceDB ベクトル、BM25/FTS5、RRF 融合、インデックス保守
app/knowledge/       スキーマグラフ、用語集、ビジネスルール、検索プリミティブ
app/learning/        フィードバック収集、編集パターン分析、承認済みルールストア
app/llm/             LiteLLM ルーター、予算、完了ポリシー、利用量、キー暗号化
app/auth/            JWT 発行、MySQL ユーザーストア、管理者ゲート
app/mcp/             4 件のローカルカタログ登録、独立した FastMCP サーバーと外部ツールクライアント
app/evaluation/      固定受け入れセット、契約スイート、予測エクスポート
assets/              ランタイムフロー図（アニメーションと静止）
docs/                使用法、アーキテクチャ、サポートマトリクス、段階ごとの記録
frontend_design/     ソースページ。npm で frontend_dist/ にコンパイル
scripts/             ビルド、評価、受け入れ、作図の入口
tests/               ユニット、統合、e2e、real_db スイート
```

## よくある質問

### 起動時のトラブルシューティング

| 現象 | 確認方法 |
|---|---|
| `FRONTEND_NOT_BUILT` が返る | サーバーを実行するリポジトリのルートで `npm ci --ignore-scripts` と `npm run build:frontend` を順に実行します。 |
| 登録できない、または個人設定しか開けない | `REGISTRATION_TOKEN` と `GET /api/v1/auth/workspace` のロール、管理者 ID を確認します。 |
| `/health` は 200、`/health/ready` は 503 | `components` と `connected_database_count` を確認します。モックモデルでは準備完了になりません。登録件数だけでは接続の有効性はわかりません。 |
| 保存したモデルと実行中のモデルが違う | `runtime.active_model`、`runtime.mock_mode`、キー、有効化の設定、永続化の結果を確認します。 |
| 再起動後にインデックスの更新が必要 | データベース ID を確認し、両方のインデックスをバックアップして対象ごとに再構築します。埋め込みモデルを変更する場合は新しいパスを使います。 |

**有料のモデルキーは必要ですか？**
ローカルデモでは `LLM_MOCK_MODE=1` と `RAG_EMBEDDING_PROVIDER=mock` を指定できます。承認済みモデルのないテナントがシステムのルーターを流用することはできません。

**MySQL は必須ですか？**
ログインと設定の永続化には MySQL が必要です。単一ワーカーでは MySQL 障害時も起動を続けられます。アカウント用ストアの障害時は認証できません。アプリ用ストアや保存済みモデル設定を読み込めないと、起動時のルーターは模擬モードになります。

**なぜ `confidence` は常に `0` なのですか？**
校正済みの確率を測っていないからです。数値を出せば精度を捏造することになります。各候補の
`evidence` を読んでください。

**`status` が `completed` なのに `execution` が `null` なのはバグですか？**
いいえ。`execute=false`、`db_id` なし、実行ノードのスキップで起こります。ノードの結果は `skipped`、
実行オブジェクトは `null` のままで、警告が欠けた対象を示します。

**実際に検証済みのデータベースはどれですか？**
SQLite、DuckDB、PostgreSQL、MySQL、ClickHouse、Trino、StarRocks が読み取り専用の受け入れ済みです。
Snowflake は実装済みですが独立した受け入れ待ち、BigQuery、Redshift、Databricks はダイアレクト定義
のみです。

**複数のチームで一つのデプロイを共有できますか？**
単一ワーカーおよび単一ホストの固定構成では、データソースを登録してテナント別のクエリ、ドメイン、モデル設定を有効化できます。固定構成の設定は停止中に更新します。システム管理は既定テナントの管理者が利用できます。[設定手順](docs/usage.md#tenant-operator-setup)

**起動時に JWT エラーが出るのはなぜですか？**
`JWT_SECRET` が前後の空白を除いて 32 文字以上で、`JWT_EXPIRE_MINUTES` が正の値であることを確認してください。

**ノードやプランを追加するには？**
[CONTRIBUTING.md](CONTRIBUTING.md) と [docs/node-development.md](docs/node-development.md) を読んで
ください。ノードは `setup_input → execute → update_context` を実装し、プランは固定 `node_order` を
持つ YAML です。

**Windows での注意点は？**
PowerShell では `.\.venv\Scripts\Activate.ps1` で仮想環境を有効化します。Bash 用の例は Git Bash で実行します。Windows では `tzdata` が自動的に入ります。

## コントリビュート

貢献を歓迎します。特に失敗の意味を固定するテストを歓迎します。まず
[CONTRIBUTING.md](CONTRIBUTING.md) を読んでください。環境、ブランチモデル、コミット規約、新しい
ノード / プランの雛形があります。参加は[行動規範](CODE_OF_CONDUCT.md)の対象です。

クエリ経路を変更する場合は、上記のゲートを実行し、プラン、図のラベル、四つの言語の README を同じ
コミットで更新してください。

## セキュリティ

脆弱性は [SECURITY.md](SECURITY.md) から非公開で報告してください。公開 Issue、PR、ディスカッションには
書かないでください。報告に実在の認証情報、接続文字列、顧客データを貼らず、伏せ字にしてください。

セキュリティに関わるデフォルト：

- 読み取り専用 SQL は単一ステートメントの AST ポリシーと `execute_sql` 内の独立した書き込み検査で
  強制されます。SQLite と ClickHouse はドライバ側のガードを追加し、デプロイではネイティブの読み取り
  専用アカウントを使うべきです。
- `JWT_SECRET` が前後の空白を除いて 32 文字未満だと起動を中止します。
- ワークスペースで設定したプロバイダキーは保存前に AES-GCM で暗号化され、どのエンドポイントからも
  返されません。
- 任意の利用監査は、デフォルトで質問文も SQL も保存しません。
- 未登録のツールは `PermissionManager` が拒否します。行数、リトライ、タイムアウト、LLM 呼び出しの
  上限はモデルの制御外で適用されます。

サポートバージョン、範囲、開示プロセスは [SECURITY.md](SECURITY.md) にあります。

## ライセンス

[MIT](LICENSE) © 2026 Majiaqi。
