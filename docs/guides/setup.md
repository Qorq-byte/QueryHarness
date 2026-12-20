# QueryHarness setup and API examples

[Quick start](../../README.md#quick-start) · [Installation and configuration](#installation-and-configuration) · [Connect a real model](#connect-a-real-model) · [Create the SQLite sample](#create-the-sqlite-sample) · [Usage examples](#usage-examples) · [FAQ](#faq)

## Installation and configuration

### Install

```bash
python -m pip install -e ".[dev]" -c constraints.txt   # application + test and lint tooling
python -m pip install -e ".[snowflake]"               # optional Snowflake driver (not in constraints.txt)
```

The runtime does not need Node.js. Node 22+ is only used by `npm run build:frontend`, which compiles
`frontend_design/` into `frontend_dist/`; the FastAPI app serves those files.

### Environment variables

Use [.env.example](../../.env.example) for a new environment. It binds to loopback and disables debug. When variables are omitted, [Settings](../../app/config/settings.py) falls back to `APP_HOST=0.0.0.0`, `APP_DEBUG=true` and `MCP_SERVER_HOST=0.0.0.0`. Set these explicitly. The table shows the example values or runtime limits.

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

## Create the SQLite sample

Run the following block once in the project root on the server. It stops if `qh-demo.sqlite3` already exists. If you are using the workspace, return to the quick start after this step.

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

[Quick start](../../README.md#quick-start)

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

Use a system administrator token in a disposable single-worker environment. Run the following commands from the same directory. When `read` waits for input, paste only the `access_token` value. Each connection returns a new `db_id`. Use it for subsequent requests.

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
[shared catalog configuration and acceptance](../../docs/optimization/shared-metric-catalog.md).
See [v1 configuration and acceptance](../../docs/optimization/metric-query-v1.md).

Discover names/version with operator-only `GET /api/v1/metrics?domain=...&database=...`.
MCP also exposes `list_metrics` and `metric_query`; see [access and usage](../../docs/optimization/metric-discovery-mcp.md)
for HTTP Bearer authentication and explicit local-process trust. Independent stdio and loopback HTTP
transport evidence is recorded in [MCP transport acceptance](../../docs/optimization/metric-mcp-transports.md).

Scoped subagent requests use fixed natural-language or metric workflows. Bind the tenant, `db_id`
and allowed operator IDs. Execution defaults to off. [Subagent access](../../docs/optimization/subagent-rest-boundary.md)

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

Request fields and the full error contract are in [docs/usage.md](../../docs/usage.md) and
[docs/optimization/query-contract.md](../../docs/optimization/query-contract.md).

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
See [tenant operator setup](../../docs/usage.md#tenant-operator-setup).

**Why does the app refuse to start with a JWT error?**
Check that `JWT_SECRET` has 32 or more characters after trimming and `JWT_EXPIRE_MINUTES` is positive.

**How do I add a node or a plan?**
Read [CONTRIBUTING.md](../../CONTRIBUTING.md) and [docs/node-development.md](../../docs/node-development.md).
Nodes implement `setup_input → execute → update_context`; plans are YAML with a fixed `node_order`.

**Windows notes.**
Use `.\.venv\Scripts\Activate.ps1` in PowerShell and Git Bash for the Bash snippets. `tzdata` is installed on Windows.
