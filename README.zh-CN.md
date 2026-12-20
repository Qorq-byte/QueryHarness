# QueryHarness

**用自然语言提问，查看生成的 SQL、引用的表结构和校验结果，再决定是否只读执行。**

[English](README.md) · **简体中文** · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md)

[![MVP checks](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml)
[![Real database acceptance](https://github.com/Qorq-byte/QueryHarness/actions/workflows/real-databases.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/real-databases.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3DA639.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?logo=fastapi&logoColor=white)](app/api/)
[![Node.js 22+](https://img.shields.io/badge/Node.js-22%2B-339933.svg?logo=nodedotjs&logoColor=white)](package.json)

[![SQL: read-only](https://img.shields.io/badge/SQL-read--only-0B7285.svg)](app/security/sql_policy.py)
[![Status: pre-1.0 MVP](https://img.shields.io/badge/status-pre--1.0%20MVP-F5C451.svg)](#项目现状)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-4C9A5A.svg)](CONTRIBUTING.md)
[![Security policy](https://img.shields.io/badge/security-policy-4B5563.svg)](SECURITY.md)

[快速开始](#快速开始) · [使用示例](#使用示例) · [项目现状](#项目现状) · [运行流程](#运行流程) · [文档](#文档) · [运行与测试](#运行与测试) · [常见问题](#常见问题)

## 项目简介

QueryHarness 将自然语言问题转换为 SQL，并列出所用表结构、假设和校验结果。YAML 计划固定节点顺序，模型负责生成内容，Harness 负责工具授权、调用预算、结果行数与只读检查。可以先预览候选 SQL，再决定是否执行。

当前为 pre-1.0 MVP，支持普通账号、系统管理员和由部署方开通的租户管理员。共享部署和外部服务的适用条件见[项目现状](#项目现状)。

![QueryHarness 工作台中的 SQL 和 SQLite 返回的三张表](docs/optimization/results/full-project/final-result.png)

图中展示的是实际 SQLite 示例库的表名查询。这类元数据问题无需调用模型。演示环境的其他生成请求使用模拟模型。 [工作台和移动端截图](docs/optimization/full-project-frontend.md)

## 核心特性

- **确定性控制流。** 所选计划固定节点顺序——默认 `request_query.yml` 为五个节点。节点之间互不调用，只通过
  `WorkflowContext` 通信；某个节点失败就中断，除非计划显式声明 `on_failure: skip`。默认计划的
  `max_retries` 为 `0`。
- **只读分层生效。** 单语句解析与 AST 检查；`execute_sql` 在接触数据库前阻断写入；SQLite 与
  ClickHouse 另有驱动侧守卫。部署时应使用数据库原生的只读账号。
- **给证据，不给置信度。** 每个候选记录结构来源、获取时间、方言、假设，以及逐项检查的通过 / 未通过 /
  未验证。`confidence` 按设计恒为 `0`，因为不存在经过校准的概率。
- **结构感知的生成。** 表、列、键、注释、业务术语表与领域规则，BM25 与向量检索经倒数排名融合
  （RRF）合并。
- **学习只做建议，不改写 SQL。** 审批通过的编辑规则会成为下一次匹配查询的提示与校验警告；
  `applied_rules` 说明本次用了哪些规则，SQL 仍要经过校验与只读执行，不会被静默改写。
- **7 个连接器有真库验收。** SQLite、DuckDB、PostgreSQL、MySQL、ClickHouse、Trino、StarRocks。
  Snowflake 已实现，但独立验收仍待完成。
- **一条流水线，三种出口。** Web 工作台、JSON/SSE 接口与 MCP 工具都调用同一个请求服务。JSON 与 SSE
  返回 `QueryResponse`；MCP 把相同的状态、标识、SQL 与错误投影为工具结果字典。
- **带硬预算的模型路由。** LiteLLM 可路由到 OpenAI、Anthropic、Google、DeepSeek、Qwen 或任意兼容
  OpenAI 的自建端点；`max_llm_calls_per_query`、重试、超时与并发由 Harness 强制执行。
- **两个 MCP 入口。** 工作台有数据库、知识、向量和学习 4 组本地目录，16 个工具中 7 个、8 个资源中 7 个已绑定本地处理器。启停只改变目录可用性。独立 FastMCP 服务提供 9 个工具和 4 个资源（3 个固定、1 个模板），工厂默认地址为 `127.0.0.1:8090`。需另行启动认证 HTTP 或受信任的 stdio 传输。`python main.py` 启动 FastAPI 和页面服务。

## 项目现状

[整体验收](docs/optimization/full-project-acceptance.md) · [支持矩阵](docs/support-matrix.md) · [API 与权限](docs/optimization/full-project-api.md) · [页面与接口映射](docs/optimization/full-project-interface-matrix.md) · [工作流与模型](docs/optimization/full-project-workflows.md) · [数据库与 RAG](docs/optimization/full-project-database.md)

项目包含 8 份 YAML 计划、13 种已注册节点，11 种方言中有 8 种实现连接驱动，7 种已通过本地或一次性实库测试。验收采用合成业务数据与确定性模型响应。真实模型质量、业务准确率、费用和部署容量需在目标环境单独评估。

| 领域 | 状态 |
|---|---|
| 固定五节点 `request_query` 流水线 | **已实现** —— JSON、SSE 与 MCP 均已接通 |
| 约束、权限与 SQL 策略执行 | **已实现** |
| Schema 链接、多阶段校验、混合检索 | **已实现** |
| 只读数据库连接器 | **7 个已通过实库验收**。Snowflake 已实现并通过本地策略测试，专用云环境验收待完成。[验收说明](docs/optimization/snowflake-acceptance.md) |
| 其他工作流计划 | **默认 5 个可执行** —— `gensql_agentic`、`ez_query`、`reflection`、`chat_agentic`、`explore`；`metric_query` 需配置指标目录，`candidate_review` 需显式启用预览 |
| 自动计划选择 | **已实现** —— `auto_plan=true` 依次走 L1 规则、L2 历史与能力过滤后的兜底；默认仍为 `request_query` |
| 指标工作流 | **已实现**。目录 v2 支持日、周、月分组和主键查找维度，已在 SQLite、MySQL 和 PostgreSQL 执行测试。[指标目录 v2](docs/optimization/remaining-implementation-roadmap-2026-11-20.md#m2-日历分组与查找表维度) |
| 候选复核与子 Agent | 固定候选复核可显式预览。子 Agent 按租户接入 REST、认证 MCP HTTP 和工作台，共享 worker 使用封存目录。[子 Agent 配置](docs/optimization/immutable-workers.md#封存共享-worker-的子-agent-目录) |
| 反馈驱动的规则学习 | **已实现** —— 审批通过的规则进入生成提示与校验，并在 `applied_rules` 回显；规则不自动改写 SQL |
| 多租户隔离 | **部分实现** —— 单 worker 和单机不可变多 worker 支持租户工作台、REST 和 MCP HTTP。双 worker 已在 MySQL 和 PostgreSQL 查询目标上验收数据源隔离、会话恢复和漂移拒绝。[部署与验收](docs/optimization/immutable-workers.md#v2-租户发布包) |
| 质量与容量验收 | 已实现冻结留出集评分、计划成对采集、分租户容量门槛及资源和账单核验，并通过合成场景测试。正式业务和生产验收需要目标数据及部署。[验收状态](docs/optimization/remaining-implementation-roadmap-2026-11-20.md#集中实施与正式验收状态) |

### 页面与权限

页面入口为 `/`、`/login`、`/register` 和 `/workspace`。工作台通过 `GET /api/v1/auth/workspace` 确认身份并过滤[可见控件](docs/optimization/results/full-project/ui-controls.md)。面板地址使用 `/workspace` 加片段，例如 `/workspace#query`。

- `account` 在 `#user` 管理本人资料。
- `tenant` 有 6 个面板。除 `#user` 外，还可以使用 `#query`、`#metrics`、`#schema`、`#domain`，以及用于本租户模型的 `#settings`。查询目标由部署方配置。
- `system` 有 11 个导航项和 `#user`。额外面板为 `#connect`、`#documents`、`#workbench`（直接 SQL）、`#workflow`、`#mcp` 和 `#learning`。`#settings` 包含系统设置。不可变发布模式下，受限配置变更须离线维护。

## 快速开始

[本地启动与部署恢复](docs/optimization/full-project-operations.md) · [配置项清单](docs/optimization/full-project-inventory-config.csv)

准备 Python 3.12+、构建页面用的 Node.js 22+ 和两个独立的 MySQL 8 库，分别存放账号与业务状态。以下命令使用 Bash。Windows PowerShell 将 `source .venv/bin/activate` 换成 `.\.venv\Scripts\Activate.ps1`。复制步骤仅在 `.env` 不存在时创建文件，已有配置会保留。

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

1. 新部署将生成值填入 `JWT_SECRET`，妥善保存并保持稳定。去除两端空白后至少 32 个字符，`JWT_EXPIRE_MINUTES` 必须为正。需要注册时单独设置邀请码 `REGISTRATION_TOKEN`，留空关闭注册。
2. 分别配置 `AUTH_MYSQL_*` 和 `MYSQL_*`，为各账号授予本库建表及迁移所需权限。将 `ADMIN_USER_IDS` 设为默认租户中获授权的用户 ID。示例 `[1]` 会授权 ID 为 1 的用户，请控制首个注册账号。
3. 本地演示先设 `LLM_MOCK_MODE=1` 和 `RAG_EMBEDDING_PROVIDER=mock`。使用新副本或独立索引路径。模拟 SQL 和向量可检查应用流程，无法证明语义准确率或提供可靠的业务答案。

离线演示时在终端环境中设置 `LITELLM_LOCAL_MODEL_COST_MAP=True`，让 LiteLLM 使用本地价格表。该变量属于依赖库，请勿写入应用的 `.env`。

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True LLM_MOCK_MODE=1 RAG_EMBEDDING_PROVIDER=mock python main.py
```

打开 <http://127.0.0.1:8001/register> 或 <http://127.0.0.1:8001/login>。[交互式 API 文档](http://127.0.0.1:8001/docs)位于 `/docs`。系统管理员在 `/workspace#connect` 连接目标库并确认表结构后，可在 `/workspace#query` 提问。下文示例使用独立 SQLite 测试库。

### 在工作台执行第一次查询

在第二个终端按[连接目标库](#连接目标库)中的 Python 代码创建 SQLite 示例库。只体验网页时，可以跳过后面的 curl 命令。

1. 用系统管理员账号登录，在[数据库连接](http://127.0.0.1:8001/workspace#connect)选择 SQLite，输入 `qh-demo.sqlite3`，先测试再连接。
2. 打开[数据表结构](http://127.0.0.1:8001/workspace#schema)，确认包含 `orders`、`products`、`users` 三张表。
3. 在 [SQL 工作台](http://127.0.0.1:8001/workspace#workbench)选中该库，执行下方 SQL。示例库的五笔订单中有四笔已完成，一笔已取消。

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

## 安装与配置

### 安装

```bash
python -m pip install -e ".[dev]" -c constraints.txt   # 应用 + 测试与 lint 工具
python -m pip install -e ".[snowflake]"               # 可选 Snowflake 驱动（不在 constraints.txt 快照内）
```

运行时不需要 Node.js。Node 22+ 只用于 `npm run build:frontend`，把 `frontend_design/` 编译到
`frontend_dist/`，再由 FastAPI 提供静态文件。

### 环境变量

新环境参考 [.env.example](.env.example)，示例绑定回环地址并关闭调试。省略变量时，[Settings](app/config/settings.py) 回退到 `APP_HOST=0.0.0.0`、`APP_DEBUG=true` 和 `MCP_SERVER_HOST=0.0.0.0`，请显式设置。下表列出示例值或运行时限制。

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

使用一次性单 worker 环境和系统管理员令牌。在服务器所在主机的同一项目目录执行以下 Bash 命令。`read` 等待输入时仅粘贴 `access_token` 的值。首条命令以独占方式创建 `qh-demo.sqlite3`，文件已存在时会报错，应停止操作并选择新的演示路径。后续请求使用连接响应中的 `db_id`，每次连接都会获得新 ID。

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
见[共享目录配置与验收](docs/optimization/shared-metric-catalog.md)。
详见 [配置与验收](docs/optimization/metric-query-v1.md)。

管理员可通过 `GET /api/v1/metrics?domain=...&database=...` 发现名称和版本。
MCP 也提供 `list_metrics`、`metric_query`；HTTP Bearer 认证与本地进程显式信任方式见
[访问与使用](docs/optimization/metric-discovery-mcp.md)。
独立 stdio 与回环 HTTP 传输验收见[指标 MCP 传输验收](docs/optimization/metric-mcp-transports.md)。

子 Agent 复用固定自然语言或指标工作流，配置绑定租户、`db_id` 和允许的 operator 用户 ID，执行默认关闭。
详见 [REST 边界](docs/optimization/subagent-rest-boundary.md)。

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

请求字段与完整错误契约见 [docs/usage.md](docs/usage.md) 和
[docs/optimization/query-contract.md](docs/optimization/query-contract.md)。

## 运行流程

<a href="assets/runtime-flow-static.svg"><img src="assets/runtime-flow.svg" width="1000" alt="紧凑运行流程图：启动行、入口与准入行、固定 request_query 计划、五个节点、响应卡，以及护栏与分支脚注"></a>

*生成式示意图，不是运行记录。[静态版](assets/runtime-flow-static.svg) · [图里画了什么](docs/runtime-flow.md)。*

本节示意图由 `scripts/render_runtime_flow.py` 生成，描述的是实际发布的链路，不是录制的运行轨迹。
图分四步：

- **启动** —— `main.py` → `create_app()` → lifespan 探测 → `:8001`。探测失败只降级命名组件；
  关闭按固定顺序等待释放。
- **进入与准入** —— 四种入口、操作员校验、请求校验、准入槽位、会话绑定与 120 秒截止时间。
- **计划与执行** —— `request_query.yml` 固定 `node_order`，`WorkflowRunner` 依次走五个节点。
  节点只写入 `WorkflowContext`。
- **响应** —— JSON 与 SSE 返回 `QueryResponse`，MCP 做投影；轨迹在回复前落盘。

护栏与失败分支收敛成图底两行脚注，不再单独占一段：

```text
入   Web 工作台 · JSON · SSE · MCP  →  认证 · 校验 · 绑定会话与目标库
计划 PlanLoader 读取 request_query.yml  →  WorkflowRunner 按 node_order 推进
执行 parse_nl → schema_linking → generate_sql → validate_sql → execute_sql
出   执行：只读结果  ·  跳过/阻断：明确状态  →  QueryResponse
闸门 PermissionManager · ConstraintEnforcer · SQL 策略 · LLM 预算（每步生效）
```

绘图说明、图中声明与重新生成命令见 [docs/runtime-flow.md](docs/runtime-flow.md)。

## 文档

[本地启动与部署恢复](docs/optimization/full-project-operations.md) · [工作台和移动端截图](docs/optimization/full-project-frontend.md) · [各测试套件结果](docs/optimization/results/full-project/test-summary.json) · [性能与资源对比](docs/optimization/full-project-performance.md) · [更新日志](CHANGELOG.md)

- [使用说明](docs/usage.md) —— 账号、目标库、请求字段、响应证据、其他接口。
- [架构](docs/architecture.md) —— Harness 不变量、分层、目录结构、设计取舍。
- [支持矩阵](docs/support-matrix.md) —— 特性状态、数据库、模型。
- [运行流程](docs/runtime-flow.md) —— 图里声称了什么，以及如何重新生成。
- [查询契约](docs/optimization/query-contract.md) —— 状态码与错误语义。
- [节点开发](docs/node-development.md) —— 节点生命周期与骨架代码。
- [部署与恢复](docs/optimization/immutable-workers.md) —— 固定配置多 worker 的约束。

历史工程计划 · [缺口收口计划](docs/optimization/gap-closure-plan-2026-11-16.md) · [完成路径与验收](docs/optimization/completion-path-2026-11-17.md)

## 运行与测试

### 本机验证记录 · 2026-12-20

离线回归 5181 项通过，1 项因平台跳过。175 项实库用例中，171 项已在隔离实例通过，4 项 Snowflake 用例需要专用账号。浏览器检查覆盖 12 个面板和 7 种视口。以上为本轮本机记录，主分支最新 CI 状态见页首徽章。

[各测试套件结果](docs/optimization/results/full-project/test-summary.json) · [性能与资源对比](docs/optimization/full-project-performance.md)

### 运行

```bash
python main.py
```

```bash
curl http://127.0.0.1:8001/health
curl http://127.0.0.1:8001/health/ready
```

初始化与关闭由 FastAPI lifespan 统一负责：节点、MCP 与 Agent 目录注册，存储、账号库、RAG 与持久化的
LLM 路由在启动时初始化；关闭时依次释放数据库连接、子 Agent、RAG 引擎与路由。

`/health` 检查存活。单 worker 的 `/health/ready` 需要初始化完成、账号库可用、模型路由处于非模拟状态且已有注册数据库。接口读取登记状态，不发起实时 SQL 或模型探测。模拟模式下此处通常返回 503。共享 worker 还检查业务存储、RAG 与当前发布包。缺少前端构建产物时，页面路由返回 `503 FRONTEND_NOT_BUILT`。

### 测试

在干净副本中使用临时存储和模拟模型。默认 CI 同时使用真实本地 SQLite、DuckDB、LanceDB、FTS5，以及合成模型响应和传输替身。MySQL 与 PostgreSQL 验收脚本需要 Docker，并会创建临时服务。与日常运行目录分开测试。

实库脚本使用 Docker 的 Linux 容器模式。请先缓存 `postgres:16` 和 `mysql:8.4`，脚本启动时使用 `--pull=never`。`--mysql-recovery` 会为恢复测试另启一个 MySQL 实例。

```bash
export LITELLM_LOCAL_MODEL_COST_MAP=True RAG_EMBEDDING_PROVIDER=mock
python -m pytest -m "not real_database"
python -m pytest tests/test_nodes/
python -m pytest -k "test_execute"
REPORT_DIR=$(mktemp -d)
python -m scripts.run_real_db_tests --mysql-recovery --timeout 3600 --output "${REPORT_DIR:?}/real-db.json"
```

### 质量门禁

```bash
ruff check .                            # 行宽 100、py312、E/F/I/N/W/UP/B/C4/SIM
mypy app/
npm run check:frontend                  # 页面编译与函数契约
npm run check:frontend:build            # 可重复构建；失败时保留旧产物
python -m scripts.check_dependencies    # 依赖与环境一致性
python scripts/check_readmes.py         # 章节、链接、截图、SQLite 示例和流程图
```

CI 运行 `mypy app/`、Ruff、前端检查和 `pytest -m "not real_database"`。
`real-databases.yml` 启动一次性 PostgreSQL 16 与 MySQL 8.4 服务并运行 `tests/real_db`。

### 评估与压测

每次运行使用新的私有输出目录。执行涉及真实模型的命令前，先核对所需清单和授权。

```bash
REPORT_DIR=$(mktemp -d)
python -m scripts.evaluate_sql_contracts --output "${REPORT_DIR:?}/sql.json"
python -m scripts.evaluate_quality --output "${REPORT_DIR:?}/retrieval.json"
python -m scripts.load_test --output "${REPORT_DIR:?}/load.json" --requests 20 --rows 1000
python -m scripts.run_synthetic_baseline --output "${REPORT_DIR:?}/synthetic/aggregate.json" --requests 20 --rows 1000
python -m scripts.run_nl2sql_acceptance --help
```

汇总入口会在一份报告中记录所有 fixture 哈希和分母。合成套件评的是契约匹配，不是业务正确性，
结果不构成生产容量或准确率基线。见[2026-11-18 范围与结果](docs/optimization/synthetic-quality-baseline-2026-11-18.md)。

## 目录结构

```text
app/api/             FastAPI 工厂，85 条 OpenAPI 路径、96 个操作，身份校验与静态页面
app/workflow/        请求服务、计划运行时与选择、QueryResponse 契约、8 个 YAML 计划
app/harness/         PlanLoader · WorkflowRunner · 权限 · 约束 · 会话
app/nodes/           13 个已注册节点；request_query 的五个是主链路
app/core/            NL 解析、提示构建、SQL 生成与校验
app/db/              连接、结构内省、方言适配、固定的查询目标
app/rag/             LanceDB 向量、BM25/FTS5、RRF 融合、索引维护
app/knowledge/       Schema 图、术语表、业务规则、检索原语
app/learning/        反馈收集、编辑模式分析、已审批规则存储
app/llm/             LiteLLM 路由、预算、完成策略、用量、Key 加密
app/auth/            JWT 签发、MySQL 用户库、管理员校验
app/mcp/             4 组本地目录、独立 FastMCP 服务与外部工具客户端
app/evaluation/      冻结验收集、契约套件、预测导出
assets/              运行流程图（动态与静态）
docs/                使用、架构、支持矩阵、逐阶段工程记录
frontend_design/     源页面，由 npm 编译到 frontend_dist/
scripts/             构建、评估、验收与绘图入口
tests/               单元、集成、e2e 与 real_db 套件
```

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
单 worker 和单机不可变多 worker 部署可按租户开放查询、领域和模型配置，由部署端预配数据源。不可变模式通过停服维护更新配置。系统管理由默认租户管理员操作。[配置说明](docs/usage.md#tenant-operator-setup)

**为什么启动时报 JWT 错误？**
请检查 `JWT_SECRET` 去除两端空白后是否至少 32 个字符，以及 `JWT_EXPIRE_MINUTES` 是否为正。

**怎么新增节点或计划？**
读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [docs/node-development.md](docs/node-development.md)。
节点实现 `setup_input → execute → update_context`；计划是带固定 `node_order` 的 YAML。

**Windows 上要注意什么？**
PowerShell 使用 `.\.venv\Scripts\Activate.ps1` 激活环境。Bash 示例请在 Git Bash 中运行。Windows 会自动安装 `tzdata`。

## 贡献

欢迎贡献，尤其是能钉住失败语义的测试。先读 [CONTRIBUTING.md](CONTRIBUTING.md)：环境、分支模型、
提交约定，以及新增节点 / 计划的骨架代码。参与即表示同意[行为准则](CODE_OF_CONDUCT.md)。

改查询链路时，请在同一次提交里跑完上面的门禁，并同步计划、流程图文案和四份语言的 README。

## 安全

请按 [SECURITY.md](SECURITY.md) 私下报告漏洞，不要在公开 Issue、PR 或讨论区里贴。报告里不要放
真实凭据、连接串或客户数据，请先脱敏。

与安全相关的默认设置：

- 只读 SQL 由单语句 AST 策略与 `execute_sql` 内部的独立写入检查共同强制；SQLite 与 ClickHouse 另有
  驱动侧守卫，部署时应使用数据库原生的只读账号。
- `JWT_SECRET` 去除两端空白后不足 32 个字符会中止启动。
- 通过工作台设置的提供方 Key 先经 AES-GCM 加密再落库，任何接口都不会回显。
- 可选用量审计默认不存问题文本，也不存 SQL。
- 未列出的工具由 `PermissionManager` 默认拒绝；行数、重试、超时与 LLM 调用上限不受模型控制。

支持版本、范围与披露流程见 [SECURITY.md](SECURITY.md)。

## 许可证

[MIT](LICENSE) © 2026 Majiaqi。
