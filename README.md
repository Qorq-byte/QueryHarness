# QueryHarness

[![MVP checks](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3DA639.svg)](LICENSE)

**English** · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md)

**Ask a question in plain language and review the SQL before you run it.**
QueryHarness shows which tables the query uses and what validation found. A fixed workflow enforces read-only execution and row limits in the web workspace and API.

[Quick start](#quick-start) · [Setup and API examples](docs/guides/setup.md) · [Supported databases](docs/support-matrix.md)

![QueryHarness lists the orders, products and users tables in SQLite alongside the SQL it ran](docs/optimization/results/full-project/final-result.png)

## Quick start

Use **Python 3.12+**, **Node.js 22+** and **MySQL 8** with separate schemas for accounts and application data. These commands use Bash. [PowerShell instructions](docs/optimization/full-project-operations.md)

```bash
git clone https://github.com/Qorq-byte/QueryHarness.git
cd QueryHarness
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]" -c constraints.txt
npm ci --ignore-scripts && npm run build:frontend
[ -e .env ] || cp .env.example .env
```

Edit `.env` before starting the local demo.

- Set `AUTH_MYSQL_*` for accounts and `MYSQL_*` for application data.
- Use a random `JWT_SECRET` of at least 32 characters and a separate `REGISTRATION_TOKEN` for invitations.
- Check `ADMIN_USER_IDS`. The default `[1]` grants administrator access to the first user on a fresh database.

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True LLM_MOCK_MODE=1 RAG_EMBEDDING_PROVIDER=mock python main.py
```

The demo uses a mock model and mock embeddings. To generate SQL for your own questions, [connect a model](docs/guides/setup.md#connect-a-real-model).

## Try a read-only query

1. In a second terminal, [create the SQLite sample](docs/guides/setup.md#create-the-sqlite-sample) in the project root.
2. [Register](http://127.0.0.1:8001/register) with the invitation token and [sign in](http://127.0.0.1:8001/login) as an administrator. In [Connections](http://127.0.0.1:8001/workspace#connect), choose SQLite and connect to `qh-demo.sqlite3`.
3. To reproduce the screenshot, ask `列出当前数据库中的所有表名` (list all tables) in [Query](http://127.0.0.1:8001/workspace#query) with read-only execution enabled. This metadata lookup works without a model.
4. In the [SQL workbench](http://127.0.0.1:8001/workspace#workbench), select the same database and count orders by status.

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

## Documentation

[API and MCP](docs/usage.md) · [Workflow diagram](docs/runtime-flow.md) · [Deployment](docs/optimization/full-project-operations.md) · [Troubleshooting](docs/guides/setup.md#faq)

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
