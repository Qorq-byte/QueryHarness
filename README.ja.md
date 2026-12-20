# QueryHarness

[![MVP checks](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3DA639.svg)](LICENSE)

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · **日本語**

**自然言語で質問し、生成された SQL を確認してから実行できます。**
QueryHarness は参照先のテーブルと検証結果を表示します。Web 画面と API は共通のワークフローで読み取り専用の SQL だけを許可し、結果の行数を制限します。

[クイックスタート](#クイックスタート) · [設定と API の使用例](docs/guides/setup.ja.md) · [対応データベース](docs/support-matrix.md)

![QueryHarness が SQLite のテーブル名を取得する SQL とその結果 orders、products、users を表示した画面](docs/optimization/results/full-project/final-result.png)

## クイックスタート

**Python 3.12+**、**Node.js 22+**、**MySQL 8** を用意し、アカウント用とアプリケーション用に別々のスキーマを作成します。以下は Bash 用です。[PowerShell の手順](docs/optimization/full-project-operations.md)もあります。

```bash
git clone https://github.com/Qorq-byte/QueryHarness.git
cd QueryHarness
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]" -c constraints.txt
npm ci --ignore-scripts && npm run build:frontend
[ -e .env ] || cp .env.example .env
```

ローカルデモの起動前に `.env` を編集します。

- `AUTH_MYSQL_*` にアカウント用、`MYSQL_*` にアプリケーション用の接続情報を設定します。
- `JWT_SECRET` に 32 文字以上のランダムな値を指定し、招待コード用の `REGISTRATION_TOKEN` には別の値を設定します。
- `ADMIN_USER_IDS` を確認します。初期値の `[1]` では、新規のアカウント用データベースに最初に登録したユーザーが管理者になります。

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True LLM_MOCK_MODE=1 RAG_EMBEDDING_PROVIDER=mock python main.py
```

デモでは言語モデルと埋め込みの両方にモックを使います。独自の質問から SQL を生成するには、[実際のモデルを接続してください](docs/guides/setup.ja.md#実モデルの接続)。

## 読み取り専用クエリを試す

1. 別のターミナルを開き、プロジェクトのルートで [SQLite サンプルを作成します](docs/guides/setup.ja.md#sqlite-サンプルの作成)。
2. 招待コードで[登録](http://127.0.0.1:8001/register)し、管理者として[ログイン](http://127.0.0.1:8001/login)します。[データベース接続](http://127.0.0.1:8001/workspace#connect)で SQLite を選び、`qh-demo.sqlite3` に接続します。
3. [クエリ画面](http://127.0.0.1:8001/workspace#query)で読み取り専用の実行を有効にし、`列出当前数据库中的所有表名`（すべてのテーブル名を表示）と入力します。画像のようなテーブル名の取得にはモデルを使いません。
4. [SQL ワークベンチ](http://127.0.0.1:8001/workspace#workbench)で同じデータベースを選び、ステータス別に注文数を集計します。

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

## ドキュメント

[API と MCP](docs/usage.md) · [ワークフロー図](docs/runtime-flow.md) · [デプロイ](docs/optimization/full-project-operations.md) · [よくある質問](docs/guides/setup.ja.md#よくある質問)

[貢献ガイド](CONTRIBUTING.md) · [セキュリティ](SECURITY.md) · [MIT ライセンス](LICENSE)
