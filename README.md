# QueryHarness

**Ask a question, inspect the SQL and its schema references, then run a read-only query.**

**English** · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md)

[![MVP checks](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml)
[![Real database acceptance](https://github.com/Qorq-byte/QueryHarness/actions/workflows/real-databases.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/real-databases.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3DA639.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?logo=fastapi&logoColor=white)](app/api/)
[![Node.js 22+](https://img.shields.io/badge/Node.js-22%2B-339933.svg?logo=nodedotjs&logoColor=white)](package.json)

[![SQL: read-only](https://img.shields.io/badge/SQL-read--only-0B7285.svg)](app/security/sql_policy.py)
[![Status: pre-1.0 MVP](https://img.shields.io/badge/status-pre--1.0%20MVP-F5C451.svg)](#project-status)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-4C9A5A.svg)](CONTRIBUTING.md)
[![Security policy](https://img.shields.io/badge/security-policy-4B5563.svg)](SECURITY.md)

[Quick start](#quick-start) · [Usage examples](#usage-examples) · [Project status](#project-status) · [Runtime flow](#runtime-flow) · [Documentation](#documentation) · [Running and testing](#running-and-testing) · [FAQ](#faq)

## Overview

QueryHarness turns a question into SQL with evidence about the schema, assumptions and checks. A YAML plan sets the node order. The model generates content while the Harness enforces tool permissions, query budgets, row limits and read-only SQL. Preview the candidate before requesting execution.

This pre-1.0 MVP supports personal accounts, system administrators and explicitly enrolled tenant administrators. Check [project status](#project-status) for the limits on shared deployments and external services.

![SQL and three table names returned by the QueryHarness SQLite workspace](docs/optimization/results/full-project/final-result.png)

The workspace lists the tables in a real SQLite fixture. This metadata request runs without a model call. The demo uses mock models for other requests. [Workspace and mobile screenshots](docs/optimization/full-project-frontend.md)

## Core features

- **Deterministic control flow.** The selected plan fixes the node order — five nodes on the default
  `request_query.yml`. Nodes never
  call one another and communicate only through `WorkflowContext`; a failed node aborts instead of
  rerouting unless the plan declares `on_failure: skip`. `max_retries` is `0` on the default plan.
- **Read-only in layers.** One statement, parsed and AST-checked; `execute_sql` blocks writes before
  touching a database; SQLite and ClickHouse add driver-side guards. Deploy with a native read-only
  account on the target.
- **Evidence instead of a confidence score.** Every candidate carries its structure source, capture
  time, dialect, assumptions and a pass/fail/unverified state per check. `confidence` is `0` by design
  because no calibrated probability exists.
- **Schema-aware generation.** Tables, columns, keys, comments, a business glossary and domain rules,
  with BM25 and vector retrieval fused by reciprocal rank fusion.
- **Learning recommends, it never rewrites.** Approved edit patterns become prompt guidance and
  non-blocking rule warnings for the next matching query; `applied_rules` reports what was used, and
  SQL still goes through validation and read-only execution unchanged.
- **Seven connectors with real-database acceptance.** SQLite, DuckDB, PostgreSQL, MySQL, ClickHouse,
  Trino and StarRocks. Snowflake is implemented but its standalone acceptance is still pending.
- **One pipeline, three surfaces.** The web workspace, the JSON/SSE API and the MCP tool all call
  the same request service. JSON and SSE return `QueryResponse`; MCP projects the same status,
  identifiers, SQL and errors into a tool-result dictionary.
- **Provider routing with hard budgets.** LiteLLM routes across OpenAI, Anthropic, Google, DeepSeek,
  Qwen or a custom OpenAI-compatible endpoint; `max_llm_calls_per_query`, retries, timeouts and
  concurrency are enforced by the harness.
- **Two MCP interfaces.** The workspace has 4 local catalog entries for databases, knowledge, vectors and learning. Local handlers cover 7 of 16 tools and 7 of 8 resources. Toggling an entry changes catalog availability only. The separate FastMCP server exposes 9 tools and 4 resources (3 fixed and 1 template). Its factory defaults to `127.0.0.1:8090`. Launch it separately for authenticated HTTP or trusted stdio. `python main.py` starts FastAPI and the UI.

## Project status

[Acceptance report](docs/optimization/full-project-acceptance.md) · [Support matrix](docs/support-matrix.md) · [API and permissions](docs/optimization/full-project-api.md) · [UI to API map](docs/optimization/full-project-interface-matrix.md) · [Workflows and models](docs/optimization/full-project-workflows.md) · [Databases and RAG](docs/optimization/full-project-database.md)

The application ships 8 YAML plans, 13 registered node types and 8 database drivers across 11 named dialects. Seven drivers passed local or disposable database tests. These results cover fixture data and deterministic model responses. Real model quality, business accuracy, cost and deployment capacity require separate evaluation.

| Area | Status |
|---|---|
| Fixed five-node `request_query` pipeline | **Implemented** — wired through JSON, SSE and MCP |
| Constraint, permission and SQL-policy enforcement | **Implemented** |
| Schema linking, multi-stage validation, hybrid retrieval | **Implemented** |
| Read-only database connectors | **Seven accepted**. Snowflake is implemented and has local policy tests, with dedicated cloud acceptance pending. [Snowflake acceptance](docs/optimization/snowflake-acceptance.md) |
| Other workflow plans | **Five available by default** — `gensql_agentic`, `ez_query`, `reflection`, `chat_agentic`, `explore`; `metric_query` requires a catalog, and `candidate_review` requires explicit preview enablement |
| Automatic plan selection | **Implemented** — `auto_plan=true` routes through L1 rules, L2 history and a filtered default; off by default |
| Metrics | **Implemented**. Catalog v2 supports day, week and month grouping and primary-key lookup dimensions. SQLite, MySQL and PostgreSQL have fixture-based execution evidence. [Metric catalog v2](docs/optimization/remaining-implementation-roadmap-2026-11-20.md#m2-日历分组与查找表维度) |
| Candidate review and subagents | Fixed candidate review is available as a preview. Tenant-scoped subagents run through REST, authenticated MCP HTTP and the workbench, with sealed catalogs on shared workers. [Subagent configuration](docs/optimization/immutable-workers.md#封存共享-worker-的子-agent-目录) |
| Feedback-driven rule learning | **Implemented** — approved rules reach the generation prompt and validation, and are echoed in `applied_rules`; rules never rewrite SQL |
| Multi-tenant isolation | **Partial** — tenant workbench, REST and MCP HTTP on single-worker and single-host immutable deployments. Two-worker acceptance covered MySQL and PostgreSQL query targets, session recovery and drift rejection. [Deployment and evidence](docs/optimization/immutable-workers.md#v2-租户发布包) |
| Quality and capacity acceptance | Frozen holdout scoring, paired plan capture, tenant capacity gates and resource and billing review are implemented and tested with fixtures. Business and production acceptance require the target datasets and deployment. [Acceptance status](docs/optimization/remaining-implementation-roadmap-2026-11-20.md#集中实施与正式验收状态) |

### Pages and access

Visit `/`, `/login`, `/register` or `/workspace`. The workspace checks `GET /api/v1/auth/workspace` and filters the [controls](docs/optimization/results/full-project/ui-controls.md) by role. Append the fragment to `/workspace`, for example `/workspace#query`.

- `account` can manage its own profile at `#user`.
- `tenant` has six panels. In addition to `#user` it can use `#query`, `#metrics`, `#schema`, `#domain` and `#settings` for its own models. The host provisions query targets.
- `system` has 11 navigation items and `#user`. Additional panels are `#connect`, `#documents`, `#workbench` (direct SQL), `#workflow`, `#mcp` and `#learning`. `#settings` includes system controls. Immutable releases restrict configuration changes to offline maintenance.

## Quick start

[Run locally or restore a deployment](docs/optimization/full-project-operations.md) · [Configuration inventory](docs/optimization/full-project-inventory-config.csv)

Use Python 3.12+, Node.js 22+ for the UI build, and two dedicated MySQL 8 schemas for accounts and application storage. The commands below use Bash. On Windows PowerShell, replace `source .venv/bin/activate` with `.\.venv\Scripts\Activate.ps1`. The copy step creates `.env` exclusively and preserves any existing file.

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

1. In a fresh deployment, save the generated value as `JWT_SECRET`. Keep it private and stable. Startup requires at least 32 characters after trimming and a positive `JWT_EXPIRE_MINUTES`. Use a separate `REGISTRATION_TOKEN` to enable invitations. Leaving it blank disables registration.
2. Configure `AUTH_MYSQL_*` and `MYSQL_*` separately. Give each account the table setup and migration rights it needs in its own schema. Set `ADMIN_USER_IDS` to the intended default-tenant user IDs. The example `[1]` grants access to ID 1, so control who registers first.
3. For a local demo, set `LLM_MOCK_MODE=1` and `RAG_EMBEDDING_PROVIDER=mock` before starting. Use a fresh checkout or separate index paths. Mock SQL and vectors exercise the application flow. They cannot establish semantic accuracy or answer business questions.

For the offline demo, set `LITELLM_LOCAL_MODEL_COST_MAP=True` in the shell environment so LiteLLM reads its local price table. Keep this library-specific variable out of the application `.env`.

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True LLM_MOCK_MODE=1 RAG_EMBEDDING_PROVIDER=mock python main.py
```

Open <http://127.0.0.1:8001/register> or <http://127.0.0.1:8001/login>. The [interactive API](http://127.0.0.1:8001/docs) is at `/docs`. As a system administrator, connect a query target in `/workspace#connect` and inspect its schema before opening `/workspace#query`. The sample below creates a small SQLite target.

### First query in the workspace

In a second terminal, create the sample database using the [SQLite setup](#connect-a-target) below. Run just the Python block if you prefer the browser.

1. Sign in as a system administrator. Under [Connections](http://127.0.0.1:8001/workspace#connect), select SQLite and enter `qh-demo.sqlite3`. Test the connection and connect.
2. Open [Schema](http://127.0.0.1:8001/workspace#schema). Expect `orders`, `products` and `users`.
3. In the [SQL workbench](http://127.0.0.1:8001/workspace#workbench), select that database and run the query below. The five orders include four completed orders and one cancelled order.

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

## Installation and configuration

### Install

```bash
python -m pip install -e ".[dev]" -c constraints.txt   # application + test and lint tooling
python -m pip install -e ".[snowflake]"               # optional Snowflake driver (not in constraints.txt)
```

The runtime does not need Node.js. Node 22+ is only used by `npm run build:frontend`, which compiles
`frontend_design/` into `frontend_dist/`; the FastAPI app serves those files.

### Environment variables

Use [.env.example](.env.example) for a new environment. It binds to loopback and disables debug. When variables are omitted, [Settings](app/config/settings.py) falls back to `APP_HOST=0.0.0.0`, `APP_DEBUG=true` and `MCP_SERVER_HOST=0.0.0.0`. Set these explicitly. The table shows the example values or runtime limits.

| Variable | Example or limit | Purpose |
|---|---|---|
| `APP_HOST` / `APP_PORT` / `APP_DEBUG` | `127.0.0.1` / `8001` / `false` | FastAPI bind address, port and debug flag |
| `AUTH_MYSQL_HOST`, `AUTH_MYSQL_PORT`, `AUTH_MYSQL_USER`, `AUTH_MYSQL_PASSWORD`, `AUTH_MYSQL_DATABASE` | `127.0.0.1:3306` / `nl2sql_auth` | MySQL accounts, tenant identity and token versions |
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` | `127.0.0.1:3306` / `nl2sql_engine` | Application storage for settings, domain records and feedback |
| `DATABASE_URL` | `sqlite:///./data/app.db` | Legacy setting. Register analysis targets through the workspace or connection API |
| `TENANT_ADMIN_USER_IDS` / `TENANT_QUERY_PROFILES_PATH` | `{}` / unset | Tenant administrator IDs and host-provisioned query profiles |
| `TENANT_LLM_ENDPOINTS` | `{}` | Approved model endpoints per tenant |
| `JWT_SECRET` | none — **required** | Signing key; fewer than 32 characters or the default value aborts startup |
| `REGISTRATION_TOKEN` | empty | Invitation required by `POST /api/v1/auth/register`; empty closes registration |
| `ADMIN_USER_IDS` | `[1]` | Allowed administrator IDs in the default tenant |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` / `DEEPSEEK_API_KEY` | empty | Provider credentials read at startup |
| `LLM_MOCK_MODE` | `false` | Set to `1` to force the mock language model. Embeddings have their own provider |
| `LLM_MAX_CONCURRENCY` / `LLM_TIMEOUT_SECONDS` / `LLM_RATE_LIMIT_RPM` | `4` / `30` / `60` | Per-process LLM limits |
| `QUERY_TIMEOUT_SECONDS` | `120` | HTTP/SSE deadline for one query |
| `MAX_CONCURRENT_QUERIES` | `8` | Admission slots; excess requests receive `503` |
| `MAX_RESULT_ROWS` / `STATEMENT_TIMEOUT_MS` | `1000` / `30000` | Row cap and per-statement timeout |
| `RAG_EMBEDDING_PROVIDER` | `ollama` | `ollama`, `openai`, `bge` or `mock` |
| `OLLAMA_BASE_URL` / `OLLAMA_EMBEDDING_MODEL` / `OLLAMA_EMBEDDING_DIM` | `http://127.0.0.1:11434` / `embeddinggemma` / `768` | Local embedding endpoint |
| `LLM_AUDIT_PATH` | empty | Optional usage audit file; empty disables persistence. Stores no SQL by default |
| `MCP_SERVER_HOST` / `MCP_SERVER_PORT` | `127.0.0.1` / `8080` | Settings fields. The independent FastMCP factory has its own host and port arguments |
| `RAG_LANCEDB_DIR` / `RAG_BM25_PATH` | `data/lancedb` / `data/bm25.db` | Choose new paths together when changing embedding models or dimensions |

Each MySQL prefix takes `HOST`, `PORT`, `USER`, `PASSWORD` and `DATABASE`. Replace the example `root` accounts and empty passwords with separate credentials. Use a native read-only account for the query target.

### Declarative configuration

| File | Role |
|---|---|
| `app/config/agent.yml` | Provider defaults, node→tool→permission mapping, hard constraints |
| `app/workflow/plans/request_query.yml` | The executable plan: `node_order`, `failure_policy`, evaluation metrics |
| `app/workflow/plans/*.yml` | Five additional plans available by default, server-owned `metric_query` catalogs and the opt-in `candidate_review` preview |
| `app/config/domains/*.yml` | Glossary, business rules and term mappings per domain |
| `app/config/subagents/*.yaml` | Scoped sub-agent definitions and delivery targets |

A plan file name must match its YAML `id`. Executable plans are refreshed by modification time. Catalog metadata is a startup snapshot, and custom registrations have `query_executable=false`.

### Connect a real model

For the default tenant, configure a credential such as `DEEPSEEK_API_KEY`, set `LLM_MOCK_MODE=0` and restart. In `/workspace#settings` enable the provider and choose a model that the account can use. The repository lists `deepseek-v4-flash` as one example. The same change can be submitted to `PUT /api/v1/settings/llm` with a Bearer token. This example reads the existing key and changes the model selection.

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

Keys entered in the UI are encrypted before MySQL storage. A stored key takes precedence over the environment. Check `runtime_applied` and `persistence` in the save result. `memory_only` is lost on restart. Confirm `runtime.active_model` and `runtime.mock_mode` via `GET /api/v1/settings/llm`. A configured model still needs a live test with approved data and a cost budget. Tenant administrators need their own keys and approved HTTPS endpoints in `TENANT_LLM_ENDPOINTS`. Embeddings are configured separately.

## Usage examples

### Register and sign in

Existing users can skip registration. Replace the sample fields before sending a request. For an interactive login, use `/login` or `/docs` to keep passwords out of shell history. The invitation belongs in `X-Registration-Token`. Use the returned `access_token` as a Bearer token.

```bash
curl -X POST http://127.0.0.1:8001/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -H "X-Registration-Token: <value from .env>" \
  -d '{"username":"admin","email":"admin@example.com","password":"<strong-password>"}'

curl -X POST http://127.0.0.1:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"<strong-password>"}'
# → {"access_token":"…","token_type":"bearer","user":{…}}
```

### Connect a target

Use a disposable single-worker environment and a system administrator token. Run the Bash commands in the same project directory and on the same host as the server. Paste only the `access_token` value when `read` waits for input. The first command creates `qh-demo.sqlite3` exclusively and stops if the file already exists. Use the returned `db_id` throughout the session. Every connection gets a new ID.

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

The fixture has five orders. With the default limits the direct read returns `rows=[[1],[2],[3]]` and `truncated=true`. This checks a real SQLite read independently of SQL generation. If the connection step fails, stop before sending a request with an empty database ID.

### Generate and validate

```bash
curl -sS "$API/query" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"List the first 3 order IDs in ascending order\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false}"
```

On the default plan, `execute=false` previews SQL. Inspect `status`, `errors`, `warnings`, `primary_sql` and `validation` before asking for execution. A real model may incur charges even in preview. With `execute=true`, a successful read includes `columns`, `rows`, `row_count` and `truncated`. Plan limits can reduce the deployment cap.

### Choose a workflow plan

The request service supports 8 fixed plans. `auto_plan=true` selects only `request_query` or `ez_query`. All paths enforce permissions and execution limits. A plan can omit a validation or execution node.

| Plan | Node sequence | Conditions |
|---|---|---|
| `request_query` | parse → link → generate → validate → execute | Default. Execution is opt-in |
| `gensql_agentic` | link → generate → validate → execute | No separate NL parse |
| `ez_query` | link → generate → execute | No validation node. Read-only checks still apply |
| `reflection` | link → generate → execute → reflect | A revision can repeat generate → execute → reflect once |
| `chat_agentic` | parse → search → generate → validate → respond | Returns text and references without execution |
| `explore` | parse → search → format | Retrieves references without a model or SQL generation |
| `metric_query` | resolve → validate → execute | Server-owned catalog, no model |
| `candidate_review` | parse → link → generate → review → validate → execute | Requires `CANDIDATE_REVIEW_ENABLED=true`, one candidate and an explicit database |

```bash
curl -sS "$API/query" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"List the first 3 order IDs in ascending order\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false,\"plan_id\":\"ez_query\"}"
```

`reflection` requires `execute: true` and a `database`; without them the request fails before a
session is created. `metric_query` uses a fixed resolve → validate → execute plan with no model calls.
It requires a server-owned `METRIC_CATALOG_PATH`, explicit names/version/domain/database and
`num_candidates: 1`. Without a valid catalog it returns `400 INVALID_REQUEST`.
Shared workers require an explicitly sealed catalog in the active release; see
[shared catalog configuration and acceptance](docs/optimization/shared-metric-catalog.md).
See [v1 configuration and acceptance](docs/optimization/metric-query-v1.md).

Discover names/version with operator-only `GET /api/v1/metrics?domain=...&database=...`.
MCP also exposes `list_metrics` and `metric_query`; see [access and usage](docs/optimization/metric-discovery-mcp.md)
for HTTP Bearer authentication and explicit local-process trust. Independent stdio and loopback HTTP
transport evidence is recorded in [MCP transport acceptance](docs/optimization/metric-mcp-transports.md).

Scoped subagent requests use fixed natural-language or metric workflows. Bind the tenant, `db_id`
and allowed operator IDs. Execution defaults to off. [Subagent access](docs/optimization/subagent-rest-boundary.md)

Set `"auto_plan": true` to let the capability-filtered selector choose between `request_query` and
`ez_query`. The response then carries a `plan_selection` object with `layer` (`L1` rule, `L2`
history, `default`, or `filtered`), `reason`, `confidence` and the alternatives. Selection never
picks `metric_query`, `reflection`, `chat_agentic` or `explore`; a verdict outside that set falls
back to `request_query` and says so. Leave it off to keep the request fully deterministic.

Approved learning rules are merged into the generation prompt and produce non-blocking rule
warnings during validation; the response lists what was applied in `applied_rules`. Rules never
rewrite SQL.

### Stream over SSE

```bash
curl -N -sS "$API/query/stream" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"List the first 3 order IDs in ascending order\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false}"
```

Look for `workflow_start` and `stage` lifecycle events. Depending on the plan, payload events can include `parse`, `schema`, `sql`, `validation` and `execution`. An `error` can precede a final `done` response. Infrastructure failures may end with `error` alone. Inspect the final status before retrying.

### Python client

```python
import os

import httpx

response = httpx.post(
    "http://127.0.0.1:8001/api/v1/query",
    headers={"Authorization": "Bearer " + os.environ["TOKEN"]},
    json={
        "nl_text": "List the first 3 order IDs in ascending order",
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

When finished, disconnect this demo target with `curl -fsS -X DELETE "$API/databases/$DB_ID" -H "Authorization: Bearer $TOKEN"` and run `unset TOKEN DB_ID`. Disconnecting leaves the SQLite file on disk.

### Direct SQL and other endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/v1/execute` | POST | Direct read-only SQL for system administrators |
| `/api/v1/query/generate` | POST | Generate only — no schema linking, validation or execution |
| `/api/v1/schema/{db_id}` | GET | Schema snapshot. Use `POST /api/v1/schema/{db_id}/refresh` to refresh |
| `/api/v1/settings/llm` | GET/PUT | Providers and default model; keys are never echoed |
| `/api/v1/settings/harness` | GET | Read effective policy. Writes return 409 |
| `/api/v1/settings/rag` | GET/PUT | Set fusion weights and compare effective values |
| `/health`, `/health/ready` | GET | Liveness vs. readiness (initialized, auth, non-mock model, a connected database) |

### Response semantics

- **`status`** is `completed` or `failed`. A business failure still returns HTTP 200; the status and
  `errors[]` carry the verdict.
- **Infrastructure failures** return 4xx/5xx with a machine-readable `detail.code`
  (`QUERY_TIMEOUT`, `QUERY_CAPACITY`, `SESSION_CONFLICT`, `SHARED_STATE_UNAVAILABLE`,
  `INTERNAL_ERROR`) and `Retry-After` where waiting helps.
- **`confidence` is always `0`.** Read `evidence` instead: structure source, assumptions, clarification
  requests and per-check states.
- **`execution: null` means nothing ran.** `execute=false`, no connected target, or a blocked check.
  Warnings and the node trace say which.
- **`validation.score` is a diagnostic.** It is `0` on a blocking failure; otherwise it reflects
  diagnostic counts, not correctness.

Request fields and the full error contract are in [docs/usage.md](docs/usage.md) and
[docs/optimization/query-contract.md](docs/optimization/query-contract.md).

## Runtime flow

<a href="assets/runtime-flow-static.svg"><img src="assets/runtime-flow.svg" width="1000" alt="Compact runtime flow: boot line, entry and admission row, fixed request_query plan, five nodes, response card, and guard and branch footnotes"></a>

*Generated illustration, not telemetry. [Static version](assets/runtime-flow-static.svg) · [what the diagram claims](docs/runtime-flow.md).*

This diagram is generated by `scripts/render_runtime_flow.py` and describes the shipped
path, not a recorded trace. It reads in four steps:

- **Boot** — `main.py` → `create_app()` → lifespan probes → `:8001`. A failed probe degrades a named
  component; shutdown is awaited in a fixed order.
- **Enter and admit** — four surfaces, the operator gate, request validation, admission slots,
  session binding and the 120-second deadline.
- **Plan and run** — `request_query.yml` fixes `node_order`; `WorkflowRunner` walks the five nodes.
  Nodes write only into `WorkflowContext`.
- **Respond** — JSON and SSE return `QueryResponse`; MCP projects it. The trace is persisted before
  the reply.

Guards and failure branches are summarised in the two footnotes rather than drawn as separate lanes:

```text
in    web workspace · JSON · SSE · MCP  →  auth · validate · bind session and target
plan  PlanLoader reads request_query.yml  →  WorkflowRunner owns node_order
run   parse_nl → schema_linking → generate_sql → validate_sql → execute_sql
out   executed: read-only rows  ·  skipped/blocked: explicit status  →  QueryResponse
gate  PermissionManager · ConstraintEnforcer · SQL policy · LLM budget (every step)
```

The rendering notes, the exact claims and the regeneration command are in
[docs/runtime-flow.md](docs/runtime-flow.md).

## Documentation

[Run locally or restore a deployment](docs/optimization/full-project-operations.md) · [Workspace and mobile screenshots](docs/optimization/full-project-frontend.md) · [Test results by suite](docs/optimization/results/full-project/test-summary.json) · [Timing and resource measurements](docs/optimization/full-project-performance.md) · [Change log](CHANGELOG.md)

- [Usage](docs/usage.md) — accounts, targets, request fields, response evidence, endpoints.
- [Architecture](docs/architecture.md) — the harness invariant, layers, repository layout, decisions.
- [Support matrix](docs/support-matrix.md) — feature status, databases, models.
- [Runtime flow](docs/runtime-flow.md) — what the diagram claims and how to regenerate it.
- [Query contract](docs/optimization/query-contract.md) — status codes and error semantics.
- [Node development](docs/node-development.md) — the node lifecycle and a skeleton.
- [Deployment and recovery](docs/optimization/immutable-workers.md) — fixed-configuration workers.

Historical engineering plans · [Gap closure plan](docs/optimization/gap-closure-plan-2026-11-16.md) · [Completion path and acceptance](docs/optimization/completion-path-2026-11-17.md)

## Running and testing

### Local verification · 2026-12-20

5,181 offline tests passed with one platform skip. Disposable services covered 171 of 175 database tests. The four Snowflake cases need a dedicated account. The browser pass covered 12 panels at seven viewport sizes. These counts describe the recorded local run. The badges above track the current main branch.

[Test results by suite](docs/optimization/results/full-project/test-summary.json) · [Timing and resource measurements](docs/optimization/full-project-performance.md)

### Run

```bash
python main.py
```

```bash
curl http://127.0.0.1:8001/health
curl http://127.0.0.1:8001/health/ready
```

Initialization and shutdown are owned by the FastAPI lifespan: catalogs, storage, auth, RAG and the
persisted LLM router are initialized there, and connections, sub-agents, the RAG engine and the router
are closed on shutdown.

`/health` checks liveness. In single-worker mode `/health/ready` needs initialization, authentication storage, a non-mock router and a registered database. It reports registry state without running a live SQL or model probe. Mock mode normally returns 503 here. Shared workers also check storage, RAG and the active release. Missing UI bundles return `503 FRONTEND_NOT_BUILT` on page routes.

### Tests

Use a clean checkout with disposable storage and mock models. The default CI suite uses real local SQLite, DuckDB, LanceDB and FTS5 alongside synthetic model responses and transport substitutes. The MySQL and PostgreSQL runner needs Docker and creates disposable services. Keep this separate from a working installation.

The disposable runner uses Docker in Linux container mode. Cache `postgres:16` and `mysql:8.4` beforehand. The runner uses `--pull=never`. `--mysql-recovery` starts a second MySQL instance for recovery tests.

```bash
export LITELLM_LOCAL_MODEL_COST_MAP=True RAG_EMBEDDING_PROVIDER=mock
python -m pytest -m "not real_database"
python -m pytest tests/test_nodes/
python -m pytest -k "test_execute"
REPORT_DIR=$(mktemp -d)
python -m scripts.run_real_db_tests --mysql-recovery --timeout 3600 --output "${REPORT_DIR:?}/real-db.json"
```

### Quality gates

```bash
ruff check .                            # line length 100, py312, E/F/I/N/W/UP/B/C4/SIM
mypy app/
npm run check:frontend                  # page compilation and function contracts
npm run check:frontend:build            # reproducible asset build; keeps the previous output on failure
python -m scripts.check_dependencies    # dependency and environment consistency
python scripts/check_readmes.py         # sections, links, images, SQLite example and diagram
```

CI runs `mypy app/`, Ruff, frontend checks and `pytest -m "not real_database"`.
`real-databases.yml` starts disposable PostgreSQL 16 and MySQL 8.4 services and runs `tests/real_db`.

### Evaluation and load probes

Use a fresh, private output directory for every run. Inspect required manifests and permissions before executing model-backed commands.

```bash
REPORT_DIR=$(mktemp -d)
python -m scripts.evaluate_sql_contracts --output "${REPORT_DIR:?}/sql.json"
python -m scripts.evaluate_quality --output "${REPORT_DIR:?}/retrieval.json"
python -m scripts.load_test --output "${REPORT_DIR:?}/load.json" --requests 20 --rows 1000
python -m scripts.run_synthetic_baseline --output "${REPORT_DIR:?}/synthetic/aggregate.json" --requests 20 --rows 1000
python -m scripts.run_nl2sql_acceptance --help
```

The aggregate runner records all fixture hashes and denominators in one report. The synthetic suites
score contract matching, not business accuracy; results are not a production capacity or accuracy
baseline. See [the 2026-11-18 scope and results](docs/optimization/synthetic-quality-baseline-2026-11-18.md).

## Repository layout

```text
app/api/             FastAPI factory, 96 operations on 85 OpenAPI paths, role checks and static UI
app/workflow/        request service, plan runtime and selection, QueryResponse contract, 8 YAML plans
app/harness/         PlanLoader · WorkflowRunner · permissions · constraints · sessions
app/nodes/           13 registered nodes; the five request_query nodes are the main path
app/core/            NL parsing, prompt building, SQL generation and validation
app/db/              connections, schema introspection, dialect adapter, pinned query targets
app/rag/             LanceDB vectors, BM25/FTS5, RRF fusion, index maintenance
app/knowledge/       schema graph, glossary, business rules, retrieval primitives
app/learning/        feedback collector, pattern analyzer, approved-rule store
app/llm/             LiteLLM router, budget, completion policy, usage, key encryption
app/auth/            JWT issuing, MySQL user store, administrator gate
app/mcp/             4 local catalog entries, independent FastMCP service and external client
app/evaluation/      frozen acceptance sets, contract suites, prediction export
assets/              runtime-flow diagrams (animated and static)
docs/                usage, architecture, support matrix, per-stage engineering record
frontend_design/     source pages compiled into frontend_dist/ by npm
scripts/             build, evaluation, acceptance and diagram entry points
tests/               unit, integration, e2e and real_db suites
```

## FAQ

### Startup checks

| Symptom | What to check |
|---|---|
| Page returns `FRONTEND_NOT_BUILT` | Run `npm ci --ignore-scripts` and `npm run build:frontend` from the checkout serving the site. |
| Registration is closed or only the account page opens | Set `REGISTRATION_TOKEN` to invite a user. Verify their role with `GET /api/v1/auth/workspace` and check the administrator ID list. |
| `/health` returns 200 and `/health/ready` returns 503 | Inspect `components` and `connected_database_count`. A mock model keeps readiness false. The registry count alone does not test a connection. |
| The selected model differs from the running model | Read `runtime.active_model` and `runtime.mock_mode`. Check the provider key, enabled flag and persistence status. |
| An index requires refresh after a restart | Confirm the database ID. Back up both indexes before rebuilding the affected source. Use new paths for a different embedding model. |

**Do I need a paid model key?**
Use `LLM_MOCK_MODE=1` for a local demonstration and `RAG_EMBEDDING_PROVIDER=mock` for synthetic embeddings. A tenant with no approved model cannot use the system router.

**Do I need MySQL?**
Yes for login and durable settings. Single-worker startup can continue after a MySQL failure. Account storage failure blocks authentication. Unavailable application storage or unreadable persisted settings cause the startup router to enter mock mode.

**Why is `confidence` always `0`?**
Because no calibrated probability has been measured. Reporting one would be invented precision. Read
the per-candidate `evidence` instead.

**`status` is `completed` but `execution` is `null` — is that a bug?**
No. `execute=false`, no `db_id`, or a skipped execution node produce this. The node outcome is
`skipped`, the execution object stays `null` and a warning explains the missing target.

**Which databases are actually verified?**
SQLite, DuckDB, PostgreSQL, MySQL, ClickHouse, Trino and StarRocks have read-only acceptance.
Snowflake has an implementation but awaits standalone acceptance; BigQuery, Redshift and Databricks
are dialect definitions only.

**Can several teams share one deployment?**
Single-worker and single-host immutable deployments can opt into tenant-scoped queries, domain
knowledge and model settings with host-provisioned data sources. Immutable deployments update
configuration during stopped maintenance. System administration requires a default-tenant operator.
See [tenant operator setup](docs/usage.md#tenant-operator-setup).

**Why does the app refuse to start with a JWT error?**
Check that `JWT_SECRET` has 32 or more characters after trimming and `JWT_EXPIRE_MINUTES` is positive.

**How do I add a node or a plan?**
Read [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/node-development.md](docs/node-development.md).
Nodes implement `setup_input → execute → update_context`; plans are YAML with a fixed `node_order`.

**Windows notes.**
Use `.\.venv\Scripts\Activate.ps1` in PowerShell and Git Bash for the Bash snippets. `tzdata` is installed on Windows.

## Contributing

Contributions are welcome, especially tests that pin down failure semantics. Start with
[CONTRIBUTING.md](CONTRIBUTING.md): environment, branch model, commit conventions and skeletons for a
new node or plan. Participation is covered by the [Code of Conduct](CODE_OF_CONDUCT.md).

For changes to the query path, run the gates above and update the plan, the diagram labels and all
four README languages in the same commit.

## Security

Report vulnerabilities privately through [SECURITY.md](SECURITY.md) — never in a public issue, pull
request or discussion. Do not paste credentials, connection strings or customer data into a report;
redact them.

Security-relevant defaults:

- Read-only SQL is enforced by a single-statement AST policy and a separate write check inside
  `execute_sql`; SQLite and ClickHouse add driver-side guards, and the deployment should use a native
  read-only account.
- Startup requires at least 32 characters in `JWT_SECRET` after trimming.
- Provider keys set through the workspace are AES-GCM encrypted before storage and never returned.
- The optional usage audit stores no question text and no SQL by default.
- Unlisted tools are denied by `PermissionManager`; row, retry, timeout and LLM-call caps are
  enforced outside the model's control.

Supported versions, scope and the disclosure process are in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) © 2026 Majiaqi.
