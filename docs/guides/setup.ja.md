# QueryHarness の設定と API の使用例

[クイックスタート](../../README.ja.md#クイックスタート) · [インストールと設定](#インストールと設定) · [実モデルの接続](#実モデルの接続) · [SQLite サンプルの作成](#sqlite-サンプルの作成) · [使用例](#使用例) · [よくある質問](#よくある質問)

## インストールと設定

### インストール

```bash
python -m pip install -e ".[dev]" -c constraints.txt   # アプリケーション + テストと lint ツール
python -m pip install -e ".[snowflake]"               # 任意の Snowflake ドライバ（constraints.txt 外）
```

実行時に Node.js は不要です。Node 22+ は `npm run build:frontend` でのみ使われ、
`frontend_design/` を `frontend_dist/` にコンパイルします。FastAPI がその静的ファイルを配信します。

### 環境変数

新規環境では [.env.example](../../.env.example) を参照してください。サンプルはループバックにバインドし、デバッグを無効にします。変数を省くと [Settings](../../app/config/settings.py) は `APP_HOST=0.0.0.0`、`APP_DEBUG=true`、`MCP_SERVER_HOST=0.0.0.0` を使うため、明示的に設定してください。以下はサンプル値または実行時の上限です。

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

## SQLite サンプルの作成

サーバー上のプロジェクトルートで次のコマンドを一度実行します。`qh-demo.sqlite3` がすでに存在する場合は処理が停止します。ブラウザーで試す場合は、ここでクイックスタートに戻ってください。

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

[クイックスタート](../../README.ja.md#クイックスタート)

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

一時的なシングルワーカー環境で、システム管理者のトークンを使います。同じディレクトリで以下を実行し、`read` が入力を待ったら `access_token` の値だけを貼り付けます。接続ごとに新しい `db_id` が発行されるので、以降のリクエストにはその ID を使います。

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
[共有カタログの設定と検証](../../docs/optimization/shared-metric-catalog.md)を参照してください。
[設定と受け入れ](../../docs/optimization/metric-query-v1.md)を参照してください。

管理者用 `GET /api/v1/metrics?domain=...&database=...` で指標名とバージョンを取得できます。
MCP も `list_metrics` と `metric_query` を提供します。HTTP Bearer 認証とローカルプロセスの明示的な信頼は
[アクセスと使用方法](../../docs/optimization/metric-discovery-mcp.md)を参照してください。
独立 stdio とループバック HTTP の検証は[メトリクス MCP トランスポート検証](../../docs/optimization/metric-mcp-transports.md)に記録しています。

サブエージェントは自然言語または指標用の固定ワークフローを使います。テナント、`db_id`、利用可能なユーザー ID を指定し、
実行は既定で無効です。[REST の範囲](../../docs/optimization/subagent-rest-boundary.md)を参照してください。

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

リクエストフィールドと完全なエラー契約は [docs/usage.md](../../docs/usage.md) と
[docs/optimization/query-contract.md](../../docs/optimization/query-contract.md) にあります。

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
単一ワーカーおよび単一ホストの固定構成では、データソースを登録してテナント別のクエリ、ドメイン、モデル設定を有効化できます。固定構成の設定は停止中に更新します。システム管理は既定テナントの管理者が利用できます。[設定手順](../../docs/usage.md#tenant-operator-setup)

**起動時に JWT エラーが出るのはなぜですか？**
`JWT_SECRET` が前後の空白を除いて 32 文字以上で、`JWT_EXPIRE_MINUTES` が正の値であることを確認してください。

**ノードやプランを追加するには？**
[CONTRIBUTING.md](../../CONTRIBUTING.md) と [docs/node-development.md](../../docs/node-development.md) を読んで
ください。ノードは `setup_input → execute → update_context` を実装し、プランは固定 `node_order` を
持つ YAML です。

**Windows での注意点は？**
PowerShell では `.\.venv\Scripts\Activate.ps1` で仮想環境を有効化します。Bash 用の例は Git Bash で実行します。Windows では `tzdata` が自動的に入ります。
