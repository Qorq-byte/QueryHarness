# QueryHarness 配置与 API 示例

[快速开始](../../README.zh-CN.md#快速开始) · [安装与配置](#安装与配置) · [接入真实模型](#接入真实模型) · [创建 SQLite 示例库](#创建-sqlite-示例库) · [使用示例](#使用示例) · [常见问题](#常见问题)

## 安装与配置

### 安装

```bash
python -m pip install -e ".[dev]" -c constraints.txt   # 应用 + 测试与 lint 工具
python -m pip install -e ".[snowflake]"               # 可选 Snowflake 驱动（不在 constraints.txt 快照内）
```

运行时不需要 Node.js。Node 22+ 只用于 `npm run build:frontend`，把 `frontend_design/` 编译到
`frontend_dist/`，再由 FastAPI 提供静态文件。

### 环境变量

新环境参考 [.env.example](../../.env.example)，示例绑定回环地址并关闭调试。省略变量时，[Settings](../../app/config/settings.py) 回退到 `APP_HOST=0.0.0.0`、`APP_DEBUG=true` 和 `MCP_SERVER_HOST=0.0.0.0`，请显式设置。下表列出示例值或运行时限制。

| 变量 | 示例值或限制 | 作用 |
|---|---|---|
| `APP_HOST` / `APP_PORT` / `APP_DEBUG` | `127.0.0.1` / `8001` / `false` | FastAPI 监听地址、端口和调试开关 |
| `AUTH_MYSQL_HOST`, `AUTH_MYSQL_PORT`, `AUTH_MYSQL_USER`, `AUTH_MYSQL_PASSWORD`, `AUTH_MYSQL_DATABASE` | `127.0.0.1:3306` / `nl2sql_auth` | MySQL 账号、租户身份与令牌版本 |
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` | `127.0.0.1:3306` / `nl2sql_engine` | 存放设置、领域记录与反馈的业务库 |
| `DATABASE_URL` | `sqlite:///./data/app.db` | 旧配置。分析目标通过工作台或连接 API 注册 |
| `TENANT_ADMIN_USER_IDS` / `TENANT_QUERY_PROFILES_PATH` | `{}` / 未配置 | 租户管理员 ID 与部署方预置的查询目标 |
| `TENANT_LLM_ENDPOINTS` | `{}` | 每个租户获准使用的模型端点 |
| `JWT_SECRET` | 无 —— **必填** | 签名密钥；少于 32 位或保留默认值会中止启动 |
| `REGISTRATION_TOKEN` | 空 | `POST /api/v1/auth/register` 需要的邀请码；留空即关闭注册 |
| `ADMIN_USER_IDS` | `[1]` | 默认租户中获授系统管理员权限的用户 ID |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` / `DEEPSEEK_API_KEY` | 空 | 启动时读取的提供方凭据 |
| `LLM_MOCK_MODE` | `false` | 设为 `1` 强制使用模拟语言模型。嵌入服务独立配置 |
| `LLM_MAX_CONCURRENCY` / `LLM_TIMEOUT_SECONDS` / `LLM_RATE_LIMIT_RPM` | `4` / `30` / `60` | 单进程 LLM 限制 |
| `QUERY_TIMEOUT_SECONDS` | `120` | 单次查询的 HTTP/SSE 截止时间 |
| `MAX_CONCURRENT_QUERIES` | `8` | 准入槽位；超出返回 `503` |
| `MAX_RESULT_ROWS` / `STATEMENT_TIMEOUT_MS` | `1000` / `30000` | 行数上限与单语句超时 |
| `RAG_EMBEDDING_PROVIDER` | `ollama` | `ollama`、`openai`、`bge` 或 `mock` |
| `OLLAMA_BASE_URL` / `OLLAMA_EMBEDDING_MODEL` / `OLLAMA_EMBEDDING_DIM` | `http://127.0.0.1:11434` / `embeddinggemma` / `768` | 本地嵌入服务 |
| `LLM_AUDIT_PATH` | 空 | 可选用量审计文件；留空即不落盘。默认不存 SQL |
| `MCP_SERVER_HOST` / `MCP_SERVER_PORT` | `127.0.0.1` / `8080` | Settings 字段。独立 FastMCP 工厂另有主机和端口参数 |
| `RAG_LANCEDB_DIR` / `RAG_BM25_PATH` | `data/lancedb` / `data/bm25.db` | 切换嵌入模型或维度时，成对指定新的索引路径 |

两组 MySQL 前缀分别接 `HOST`、`PORT`、`USER`、`PASSWORD` 和 `DATABASE`。将示例中的 `root` 与空密码换成各库专用凭据。查询目标应使用数据库原生只读账号。

### 声明式配置

| 文件 | 作用 |
|---|---|
| `app/config/agent.yml` | 提供方默认值、节点→工具→权限映射、硬约束 |
| `app/workflow/plans/request_query.yml` | 可执行计划：`node_order`、`failure_policy`、评估指标 |
| `app/workflow/plans/*.yml` | 其他默认 5 个计划、服务端目录启用的 `metric_query` 和可选的 `candidate_review` 预览 |
| `app/config/domains/*.yml` | 按领域的术语表、业务规则与术语映射 |
| `app/config/subagents/*.yaml` | 限定范围的子 Agent 定义与交付目标 |

计划文件名必须与 YAML 的 `id` 一致。执行计划按文件修改时间刷新，管理目录的基础信息来自启动快照。自定义登记项为 `query_executable=false`。

### 接入真实模型

默认租户可配置 `DEEPSEEK_API_KEY` 等凭据，设 `LLM_MOCK_MODE=0` 后重启。在 `/workspace#settings` 启用提供商，选择该账号可用的模型。以下使用仓库列出的 `deepseek-v4-flash` 举例。也可以携带 Bearer 令牌，向 `PUT /api/v1/settings/llm` 提交下列配置，沿用已有密钥并更新模型选择。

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

页面输入的密钥加密后写入 MySQL，已保存的密钥优先于环境变量。保存时核对 `runtime_applied` 和 `persistence`，`memory_only` 会在重启后丢失。再用 `GET /api/v1/settings/llm` 检查 `runtime.active_model` 与 `runtime.mock_mode`。确认真实模型能否工作，仍需在获准的数据及费用范围内发起实测。租户管理员需使用本租户密钥和 `TENANT_LLM_ENDPOINTS` 中批准的 HTTPS 地址。嵌入模型独立配置。

## 创建 SQLite 示例库

在服务端的项目根目录运行一次以下命令。若 `qh-demo.sqlite3` 已存在，命令会停止。只想体验网页的话，完成这一步即可返回快速开始。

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

[快速开始](../../README.zh-CN.md#快速开始)

## 使用示例

### 注册与登录

已有账号直接登录即可。发送前请替换示例字段。交互登录可使用 `/login` 或 `/docs`，避免在终端历史里留下密码。邀请码放在 `X-Registration-Token` 请求头。将返回的 `access_token` 用作 Bearer 令牌。

```bash
curl -X POST http://127.0.0.1:8001/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -H "X-Registration-Token: <来自 .env 的值>" \
  -d '{"username":"admin","email":"admin@example.com","password":"<强密码>"}'

curl -X POST http://127.0.0.1:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"<强密码>"}'
# → {"access_token":"…","token_type":"bearer","user":{…}}
```

### 连接目标库

请在临时的单进程环境中使用系统管理员令牌，在同一目录执行以下命令。`read` 等待输入时仅粘贴 `access_token` 的值。每次连接都会返回新的 `db_id`，后续请求使用该 ID。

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

夹具含五笔订单。默认限制下，直接查询返回 `rows=[[1],[2],[3]]` 和 `truncated=true`，可独立验证真实 SQLite 读取。连接失败时请停止，避免使用空数据库 ID 发送请求。

### 生成与校验

```bash
curl -sS "$API/query" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"按升序列出前 3 个订单 ID\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false}"
```

默认计划中，`execute=false` 用于预览 SQL。请求执行前先检查 `status`、`errors`、`warnings`、`primary_sql` 和 `validation`。真实模型在预览时也可能产生费用。设为 `execute=true` 且读取成功时，执行对象包含 `columns`、`rows`、`row_count` 与 `truncated`。计划可进一步收紧部署上限。

### 选择工作流计划

请求服务支持 8 份固定计划。`auto_plan=true` 只在 `request_query` 和 `ez_query` 之间选择。各计划均受权限与执行限制约束，是否含校验或执行节点取决于计划。

| 计划 | 节点顺序 | 条件 |
|---|---|---|
| `request_query` | 解析 → 链接 → 生成 → 校验 → 执行 | 默认计划，执行需显式开启 |
| `gensql_agentic` | 链接 → 生成 → 校验 → 执行 | 无独立自然语言解析节点 |
| `ez_query` | 链接 → 生成 → 执行 | 无校验节点，保留只读检查 |
| `reflection` | 链接 → 生成 → 执行 → 反射 | 需要修正时可再走一次生成、执行与反射 |
| `chat_agentic` | 解析 → 检索 → 生成 → 校验 → 回复 | 返回答复和引用，不执行 SQL |
| `explore` | 解析 → 检索 → 格式化 | 返回检索引用，无需模型，不生成 SQL |
| `metric_query` | 指标解析 → 校验 → 执行 | 使用服务端指标目录，无需模型 |
| `candidate_review` | 解析 → 链接 → 生成 → 复核 → 校验 → 执行 | 需设 `CANDIDATE_REVIEW_ENABLED=true`，显式指定数据库且只用一个候选 |

```bash
curl -sS "$API/query" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"按升序列出前 3 个订单 ID\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false,\"plan_id\":\"ez_query\"}"
```

`reflection` 必须同时给出 `execute: true` 与 `database`，否则在创建会话之前就会失败。
`metric_query` 使用固定的解析 → 校验 → 执行计划，不调用模型。
需配置服务端 `METRIC_CATALOG_PATH`，显式给出指标名、版本、域、数据库和 `num_candidates: 1`。
未配置有效目录时返回 `400 INVALID_REQUEST`。共享 worker 必须在活跃发布包内显式封存目录，
见[共享目录配置与验收](../../docs/optimization/shared-metric-catalog.md)。
详见 [配置与验收](../../docs/optimization/metric-query-v1.md)。

管理员可通过 `GET /api/v1/metrics?domain=...&database=...` 发现名称和版本。
MCP 也提供 `list_metrics`、`metric_query`；HTTP Bearer 认证与本地进程显式信任方式见
[访问与使用](../../docs/optimization/metric-discovery-mcp.md)。
独立 stdio 与回环 HTTP 传输验收见[指标 MCP 传输验收](../../docs/optimization/metric-mcp-transports.md)。

子 Agent 复用固定自然语言或指标工作流，配置绑定租户、`db_id` 和允许的 operator 用户 ID，执行默认关闭。
详见 [REST 边界](../../docs/optimization/subagent-rest-boundary.md)。

把 `"auto_plan"` 设为 `true`，则由能力过滤后的选择器在 `request_query` 与 `ez_query` 之间选择。
响应会带 `plan_selection`：`layer`（`L1` 规则、`L2` 历史、`default` 或 `filtered`）、`reason`、
`confidence` 与备选计划。选择器不会选 `metric_query`、`reflection`、`chat_agentic` 或 `explore`；
若它的判决落在集合之外，会回退到 `request_query` 并在原因里说明。不需要时保持关闭，请求仍然完全确定。

审批通过的学习规则会合并进生成提示，并在校验时产生非阻断的规则警告；响应用 `applied_rules`
列出本次实际应用的规则。规则不会改写 SQL。

### SSE 流式调用

```bash
curl -N -sS "$API/query/stream" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"按升序列出前 3 个订单 ID\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false}"
```

先读取 `workflow_start` 和 `stage` 生命周期事件，再按计划处理 `parse`、`schema`、`sql`、`validation`、`execution` 等数据帧。工作流失败可能先发 `error` 再发 `done`，基础设施故障可能只发 `error`。重试前请检查终态。

### Python 客户端

```python
import os

import httpx

response = httpx.post(
    "http://127.0.0.1:8001/api/v1/query",
    headers={"Authorization": "Bearer " + os.environ["TOKEN"]},
    json={
        "nl_text": "按升序列出前 3 个订单 ID",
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

演示结束后，执行 `curl -fsS -X DELETE "$API/databases/$DB_ID" -H "Authorization: Bearer $TOKEN"` 断开本次连接，再执行 `unset TOKEN DB_ID`。断开连接后 SQLite 文件仍保留在磁盘上。

### 直接执行 SQL 与其他接口

| 接口 | 方法 | 用途 |
|---|---|---|
| `/api/v1/execute` | POST | 系统管理员直接执行只读 SQL |
| `/api/v1/query/generate` | POST | 只生成；不链接结构、不校验、不执行 |
| `/api/v1/schema/{db_id}` | GET | 结构快照。用 `POST /api/v1/schema/{db_id}/refresh` 刷新 |
| `/api/v1/settings/llm` | GET/PUT | 提供方与默认模型；Key 永不回显 |
| `/api/v1/settings/harness` | GET | 查看生效策略，写入返回 409 |
| `/api/v1/settings/rag` | GET/PUT | 设置融合权重并核对生效值 |
| `/health`、`/health/ready` | GET | 存活与就绪（初始化、账号库、非 mock 模型、至少一个已连库） |

### 响应语义

- **`status`** 为 `completed` 或 `failed`。业务失败仍返回 HTTP 200，结论由状态与 `errors[]` 承载。
- **基础设施失败**返回 4xx/5xx，并带机器可读的 `detail.code`（`QUERY_TIMEOUT`、`QUERY_CAPACITY`、
  `SESSION_CONFLICT`、`SHARED_STATE_UNAVAILABLE`、`INTERNAL_ERROR`），能重试时附 `Retry-After`。
- **`confidence` 恒为 `0`。** 请读 `evidence`：结构来源、假设、澄清请求与逐项检查状态。
- **`execution: null` 表示什么都没跑。** 可能是 `execute=false`、没有连接目标，或检查被阻断。警告与
  节点轨迹会说明是哪一种。
- **`validation.score` 是诊断值。** 阻断性失败时为 `0`；其余情况反映诊断数量，不代表正确性。

请求字段与完整错误契约见 [docs/usage.md](../../docs/usage.md) 和
[docs/optimization/query-contract.md](../../docs/optimization/query-contract.md)。

## 常见问题

### 启动排查

| 现象 | 检查方法 |
|---|---|
| 页面返回 `FRONTEND_NOT_BUILT` | 在运行服务的仓库根目录依次执行 `npm ci --ignore-scripts` 和 `npm run build:frontend`。 |
| 注册关闭或只能看到个人设置 | 核对 `REGISTRATION_TOKEN`。用 `GET /api/v1/auth/workspace` 确认当前身份，再核对管理员 ID 配置。 |
| `/health` 为 200，`/health/ready` 为 503 | 查看 `components` 和 `connected_database_count`。模拟模型会使就绪检查失败。注册表数量无法证明连接可用。 |
| 保存的模型与运行模型不同 | 核对 `runtime.active_model`、`runtime.mock_mode`、密钥、启用开关及保存状态。 |
| 重启后索引提示待刷新 | 先确认数据库 ID。备份两套索引后按库重建。更换嵌入模型时使用新目录。 |

**必须有付费模型 Key 吗？**
本地演示可设 `LLM_MOCK_MODE=1` 和 `RAG_EMBEDDING_PROVIDER=mock`。租户缺少已批准模型时，不能借用系统路由。

**必须装 MySQL 吗？**
登录和持久化设置需要 MySQL。单 worker 可在 MySQL 故障时继续启动。账号库不可用会阻断认证，业务存储启动失败或无法读取模型设置时，启动路由会进入模拟模式。

**为什么 `confidence` 恒为 `0`？**
因为没有测过经过校准的概率，报一个数就是编造精度。请看每个候选的 `evidence`。

**`status` 是 `completed`，但 `execution` 是 `null`，是 bug 吗？**
不是。`execute=false`、没有 `db_id`，或执行节点被跳过都会这样。节点结果是 `skipped`，执行对象保持
`null`，警告会说明缺的是哪一环。

**哪些数据库真的验证过？**
SQLite、DuckDB、PostgreSQL、MySQL、ClickHouse、Trino、StarRocks 有只读验收。Snowflake 有实现但
待独立验收；BigQuery、Redshift、Databricks 只有方言定义。

**一套部署能给多个团队共用吗？**
单 worker 和单机不可变多 worker 部署可按租户开放查询、领域和模型配置，由部署端预配数据源。不可变模式通过停服维护更新配置。系统管理由默认租户管理员操作。[配置说明](../../docs/usage.md#tenant-operator-setup)

**为什么启动时报 JWT 错误？**
请检查 `JWT_SECRET` 去除两端空白后是否至少 32 个字符，以及 `JWT_EXPIRE_MINUTES` 是否为正。

**怎么新增节点或计划？**
读 [CONTRIBUTING.md](../../CONTRIBUTING.md) 与 [docs/node-development.md](../../docs/node-development.md)。
节点实现 `setup_input → execute → update_context`；计划是带固定 `node_order` 的 YAML。

**Windows 上要注意什么？**
PowerShell 使用 `.\.venv\Scripts\Activate.ps1` 激活环境。Bash 示例请在 Git Bash 中运行。Windows 会自动安装 `tzdata`。
