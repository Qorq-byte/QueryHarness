# QueryHarness

**用自然語言提問，查看產生的 SQL、引用的資料表結構與驗證結果，再決定是否以唯讀方式執行。**

[English](README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [日本語](README.ja.md)

[![MVP checks](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml)
[![Real database acceptance](https://github.com/Qorq-byte/QueryHarness/actions/workflows/real-databases.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/real-databases.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3DA639.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?logo=fastapi&logoColor=white)](app/api/)
[![Node.js 22+](https://img.shields.io/badge/Node.js-22%2B-339933.svg?logo=nodedotjs&logoColor=white)](package.json)

[![SQL: read-only](https://img.shields.io/badge/SQL-read--only-0B7285.svg)](app/security/sql_policy.py)
[![Status: pre-1.0 MVP](https://img.shields.io/badge/status-pre--1.0%20MVP-F5C451.svg)](#專案現況)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-4C9A5A.svg)](CONTRIBUTING.md)
[![Security policy](https://img.shields.io/badge/security-policy-4B5563.svg)](SECURITY.md)

[快速開始](#快速開始) · [使用範例](#使用範例) · [專案現況](#專案現況) · [執行流程](#執行流程) · [文件](#文件) · [執行與測試](#執行與測試) · [常見問題](#常見問題)

## 專案簡介

QueryHarness 將自然語言問題轉為 SQL，並列出資料表結構、假設和驗證結果。YAML 計畫固定節點順序，模型負責產生內容，Harness 管理工具授權、呼叫配額、回傳列數與唯讀檢查。可先預覽候選 SQL，再決定是否執行。

目前為 pre-1.0 MVP，支援一般帳號、系統管理員和由部署端開通的租戶管理員。共用部署及外部服務的適用條件見[專案現況](#專案現況)。

![QueryHarness 工作區中的 SQL 和 SQLite 傳回的三張資料表](docs/optimization/results/full-project/final-result.png)

畫面顯示實際 SQLite 範例資料庫的資料表名稱。這類中繼資料查詢無須呼叫模型。示範環境的其他產生請求使用模擬模型。 [工作區與行動版截圖](docs/optimization/full-project-frontend.md)

## 核心特性

- **確定性的控制流程。** 所選計畫固定節點順序——預設 `request_query.yml` 為五個節點。節點之間互不呼叫，只透過
  `WorkflowContext` 溝通；節點失敗就中止，除非計畫明確宣告 `on_failure: skip`。預設計畫的
  `max_retries` 為 `0`。
- **分層唯讀。** 單一語句解析與 AST 檢查；`execute_sql` 在接觸資料庫前阻擋寫入；SQLite 與
  ClickHouse 另有驅動端防護。部署時請使用目標資料庫原生的唯讀帳號。
- **提供證據，不提供信心分數。** 每個候選 SQL 都記錄結構來源、取得時間、方言、假設，以及逐項
  檢查的通過 / 未通過 / 未驗證。`confidence` 依設計恆為 `0`，因為沒有經過校正的機率。
- **結構感知的產生。** 資料表、欄位、鍵、註解、業務詞彙表與領域規則，BM25 與向量檢索再以
  倒數排名融合（RRF）合併。
- **學習只做建議，不改寫 SQL。** 審查通過的編輯規則會成為下一次匹配查詢的提示與驗證警告；
  `applied_rules` 說明本次用了哪些規則，SQL 仍須經過驗證與唯讀執行，不會被悄悄改寫。
- **七個連接器已通過實庫驗收。** SQLite、DuckDB、PostgreSQL、MySQL、ClickHouse、Trino、StarRocks。
  Snowflake 已實作，但獨立驗收仍待完成。
- **一條流水線，三種出口。** Web 工作區、JSON/SSE API 與 MCP 工具都呼叫同一個請求服務。JSON 與
  SSE 回傳 `QueryResponse`；MCP 將相同狀態、識別碼、SQL 與錯誤投影為工具結果字典。
- **具硬性預算的提供者路由。** LiteLLM 可路由至 OpenAI、Anthropic、Google、DeepSeek、Qwen 或
  相容 OpenAI 的自建端點；`max_llm_calls_per_query`、重試、逾時與併發由 Harness 強制執行。
- **兩個 MCP 入口。** 工作區有資料庫、知識、向量和學習 4 組本機目錄，16 個工具中有 7 個、8 個資源中有 7 個已繫結本機處理常式。啟停只改變目錄的可用性。獨立 FastMCP 服務提供 9 個工具和 4 個資源（3 個固定資源、1 個範本），工廠預設位址為 `127.0.0.1:8090`。請另行啟動經驗證的 HTTP 或受信任的 stdio 傳輸。`python main.py` 會啟動 FastAPI 和網頁服務。

## 專案現況

[整體驗收](docs/optimization/full-project-acceptance.md) · [支援矩陣](docs/support-matrix.md) · [API 與權限](docs/optimization/full-project-api.md) · [頁面與介面對照](docs/optimization/full-project-interface-matrix.md) · [工作流程與模型](docs/optimization/full-project-workflows.md) · [資料庫與 RAG](docs/optimization/full-project-database.md)

專案包含 8 份 YAML 計畫、13 種已註冊節點，11 種方言中有 8 種實作了連線驅動程式，7 種通過本機或一次性實際資料庫測試。驗收採用合成業務資料與固定的模型回應。實際模型品質、業務準確率、費用及部署容量需在目標環境另行評估。

| 領域 | 狀態 |
|---|---|
| 固定的五節點 `request_query` 流水線 | **已實作** —— JSON、SSE 與 MCP 均已接通 |
| 約束、權限與 SQL 策略執行 | **已實作** |
| Schema 連結、多階段驗證、混合檢索 | **已實作** |
| 唯讀資料庫連接器 | **七個已通過實庫驗收**。Snowflake 已實作並通過本機策略測試，專用雲端環境驗收待完成。[驗收說明](docs/optimization/snowflake-acceptance.md) |
| 其他工作流程計畫 | **預設五個可執行** —— `gensql_agentic`、`ez_query`、`reflection`、`chat_agentic`、`explore`；`metric_query` 需設定指標目錄，`candidate_review` 需明確啟用預覽 |
| 自動計畫選擇 | **已實作** —— `auto_plan=true` 依序走 L1 規則、L2 歷史與能力過濾後的預設；預設仍為 `request_query` |
| 指標工作流程 | **已實作**。目錄 v2 支援日、週、月分組與主鍵查找維度，已在 SQLite、MySQL 和 PostgreSQL 執行測試。[指標目錄 v2](docs/optimization/remaining-implementation-roadmap-2026-11-20.md#m2-日历分组与查找表维度) |
| 候選複核與子代理 | 固定候選複核可明確預覽。子代理依租戶使用 REST、認證 MCP HTTP 和工作台，共用 worker 使用封存目錄。[子代理設定](docs/optimization/immutable-workers.md#封存共享-worker-的子-agent-目录) |
| 回饋驅動的規則學習 | **已實作** —— 審查通過的規則進入生成提示與驗證，並在 `applied_rules` 回顯；規則不會自動改寫 SQL |
| 多租戶隔離 | **部分實作** —— 單 worker 和單機不可變多 worker 支援租戶工作台、REST 和 MCP HTTP。雙 worker 已在 MySQL 和 PostgreSQL 查詢目標驗收資料來源隔離、工作階段復原與拒絕設定漂移。[部署與驗收](docs/optimization/immutable-workers.md#v2-租户发布包) |
| 品質與容量驗收 | 已實作凍結保留集評分、計畫配對擷取、租戶容量門檻及資源與帳單核驗，並通過合成情境測試。正式業務和生產驗收需要目標資料及部署。[驗收狀態](docs/optimization/remaining-implementation-roadmap-2026-11-20.md#集中实施与正式验收状态) |

### 頁面與權限

頁面入口為 `/`、`/login`、`/register` 和 `/workspace`。工作區透過 `GET /api/v1/auth/workspace` 確認身分並篩選[可見控制項](docs/optimization/results/full-project/ui-controls.md)。面板網址由 `/workspace` 加上片段組成，例如 `/workspace#query`。

- `account` 可在 `#user` 管理自己的資料。
- `tenant` 有 6 個面板。除了 `#user`，還可使用 `#query`、`#metrics`、`#schema`、`#domain`，以及用於租戶模型的 `#settings`。查詢目標由部署端設定。
- `system` 有 11 個導覽項目及 `#user`。額外面板為 `#connect`、`#documents`、`#workbench`（直接 SQL）、`#workflow`、`#mcp` 和 `#learning`。`#settings` 包含系統設定。不可變部署模式下，受限的設定變更需離線維護。

## 快速開始

[本機啟動與部署復原](docs/optimization/full-project-operations.md) · [設定項目清單](docs/optimization/full-project-inventory-config.csv)

請準備 Python 3.12+、建置頁面用的 Node.js 22+，以及兩個獨立的 MySQL 8 資料庫，分別存放帳號與應用程式狀態。以下命令使用 Bash。Windows PowerShell 請將 `source .venv/bin/activate` 換成 `.\.venv\Scripts\Activate.ps1`。複製步驟僅在 `.env` 不存在時建立檔案，會保留現有設定。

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

1. 全新部署請將產生的值填入 `JWT_SECRET`，妥善保管並保持穩定。去除前後空白後至少須有 32 個字元，`JWT_EXPIRE_MINUTES` 必須為正。若需註冊，請另設邀請碼 `REGISTRATION_TOKEN`，留空即停用註冊。
2. 分別設定 `AUTH_MYSQL_*` 和 `MYSQL_*`，為各帳號授予在其資料庫建表及移轉所需的權限。將 `ADMIN_USER_IDS` 設為預設租戶中獲授權的使用者 ID。範例 `[1]` 會授權 ID 為 1 的使用者，請控管第一個註冊帳號。
3. 本機示範先設 `LLM_MOCK_MODE=1` 和 `RAG_EMBEDDING_PROVIDER=mock`。請使用新副本或獨立的索引路徑。模擬 SQL 與向量可驗證應用程式流程，無法證明語意準確率或提供可靠的業務答案。

離線示範時請在終端機環境設定 `LITELLM_LOCAL_MODEL_COST_MAP=True`，讓 LiteLLM 使用本機價格表。這是相依套件的變數，請勿寫入應用程式的 `.env`。

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True LLM_MOCK_MODE=1 RAG_EMBEDDING_PROVIDER=mock python main.py
```

開啟 <http://127.0.0.1:8001/register> 或 <http://127.0.0.1:8001/login>。[互動式 API 文件](http://127.0.0.1:8001/docs)位於 `/docs`。系統管理員可在 `/workspace#connect` 連接目標資料庫並確認資料表結構，再至 `/workspace#query` 提問。下方範例使用獨立的 SQLite 測試資料庫。

### 在工作區執行第一次查詢

在另一個終端機依照[連接目標](#連接目標)中的 Python 程式碼建立 SQLite 範例資料庫。只使用網頁時，可略過後面的 curl 指令。

1. 以系統管理員身分登入，在[資料庫連線](http://127.0.0.1:8001/workspace#connect)選擇 SQLite，輸入 `qh-demo.sqlite3`，先測試再連線。
2. 開啟[資料表結構](http://127.0.0.1:8001/workspace#schema)，確認有 `orders`、`products`、`users` 三張資料表。
3. 在 [SQL 工作區](http://127.0.0.1:8001/workspace#workbench)選取該資料庫，執行下方 SQL。範例資料庫的五筆訂單中有四筆已完成，一筆已取消。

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

## 安裝與設定

### 安裝

```bash
python -m pip install -e ".[dev]" -c constraints.txt   # 應用程式 + 測試與 lint 工具
python -m pip install -e ".[snowflake]"               # 可選 Snowflake 驅動（不在 constraints.txt 快照內）
```

執行期不需要 Node.js。Node 22+ 只用於 `npm run build:frontend`，將 `frontend_design/` 編譯到
`frontend_dist/`，再由 FastAPI 提供靜態檔案。

### 環境變數

新環境請參考 [.env.example](.env.example)，範例繫結回環位址並關閉偵錯。省略變數時，[Settings](app/config/settings.py) 會採用 `APP_HOST=0.0.0.0`、`APP_DEBUG=true` 和 `MCP_SERVER_HOST=0.0.0.0`，請明確設定。下表列出範例值或執行階段限制。

| 變數 | 範例值或限制 | 用途 |
|---|---|---|
| `APP_HOST` / `APP_PORT` / `APP_DEBUG` | `127.0.0.1` / `8001` / `false` | FastAPI 監聽位址、連接埠與偵錯開關 |
| `AUTH_MYSQL_HOST`, `AUTH_MYSQL_PORT`, `AUTH_MYSQL_USER`, `AUTH_MYSQL_PASSWORD`, `AUTH_MYSQL_DATABASE` | `127.0.0.1:3306` / `nl2sql_auth` | MySQL 帳號、租戶身分及權杖版本 |
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` | `127.0.0.1:3306` / `nl2sql_engine` | 儲存設定、領域記錄與回饋的應用程式資料庫 |
| `DATABASE_URL` | `sqlite:///./data/app.db` | 舊設定。分析目標由工作區或連線 API 註冊 |
| `TENANT_ADMIN_USER_IDS` / `TENANT_QUERY_PROFILES_PATH` | `{}` / 未設定 | 租戶管理員 ID 與部署端預先設定的查詢目標 |
| `TENANT_LLM_ENDPOINTS` | `{}` | 各租戶獲准使用的模型端點 |
| `JWT_SECRET` | 無 —— **必填** | 簽章金鑰；少於 32 字元或保留預設值會中止啟動 |
| `REGISTRATION_TOKEN` | 空 | `POST /api/v1/auth/register` 需要的邀請碼；留空即關閉註冊 |
| `ADMIN_USER_IDS` | `[1]` | 預設租戶中具有系統管理員權限的使用者 ID |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` / `DEEPSEEK_API_KEY` | 空 | 啟動時讀取的提供者憑證 |
| `LLM_MOCK_MODE` | `false` | 設為 `1` 強制使用模擬語言模型。嵌入服務另行設定 |
| `LLM_MAX_CONCURRENCY` / `LLM_TIMEOUT_SECONDS` / `LLM_RATE_LIMIT_RPM` | `4` / `30` / `60` | 單一行程的 LLM 限制 |
| `QUERY_TIMEOUT_SECONDS` | `120` | 單次查詢的 HTTP/SSE 截止時間 |
| `MAX_CONCURRENT_QUERIES` | `8` | 准入槽位；超出請求會收到 `503` |
| `MAX_RESULT_ROWS` / `STATEMENT_TIMEOUT_MS` | `1000` / `30000` | 資料列上限與單語句逾時 |
| `RAG_EMBEDDING_PROVIDER` | `ollama` | `ollama`、`openai`、`bge` 或 `mock` |
| `OLLAMA_BASE_URL` / `OLLAMA_EMBEDDING_MODEL` / `OLLAMA_EMBEDDING_DIM` | `http://127.0.0.1:11434` / `embeddinggemma` / `768` | 本機嵌入服務 |
| `LLM_AUDIT_PATH` | 空 | 可選用量稽核檔案；留空即不落盤。預設不存 SQL |
| `MCP_SERVER_HOST` / `MCP_SERVER_PORT` | `127.0.0.1` / `8080` | Settings 欄位。獨立 FastMCP 工廠另有主機與連接埠參數 |
| `RAG_LANCEDB_DIR` / `RAG_BM25_PATH` | `data/lancedb` / `data/bm25.db` | 切換嵌入模型或維度時，成對指定新的索引路徑 |

兩組 MySQL 前綴分別搭配 `HOST`、`PORT`、`USER`、`PASSWORD` 與 `DATABASE`。請將範例中的 `root` 及空密碼換成各資料庫專用的認證資訊。查詢目標應使用資料庫原生的唯讀帳號。

### 宣告式設定

| 檔案 | 作用 |
|---|---|
| `app/config/agent.yml` | 提供者預設值、節點→工具→權限對應、硬性約束 |
| `app/workflow/plans/request_query.yml` | 可執行計畫：`node_order`、`failure_policy`、評估指標 |
| `app/workflow/plans/*.yml` | 其他預設五個計畫、伺服器目錄啟用的 `metric_query` 與可選的 `candidate_review` 預覽 |
| `app/config/domains/*.yml` | 依領域的詞彙表、業務規則與術語對應 |
| `app/config/subagents/*.yaml` | 限定範圍的子代理定義與交付目標 |

計畫檔名必須與 YAML 的 `id` 一致。執行計畫依檔案修改時間重新載入，管理目錄的基本資訊來自啟動快照。自訂登錄項目為 `query_executable=false`。

### 連接實際模型

預設租戶可設定 `DEEPSEEK_API_KEY` 等認證資訊，將 `LLM_MOCK_MODE` 設為 `0` 後重新啟動。在 `/workspace#settings` 啟用供應商，選擇該帳號可用的模型。以下以專案列出的 `deepseek-v4-flash` 為例。也可攜帶 Bearer 權杖，向 `PUT /api/v1/settings/llm` 提交下列設定，沿用現有金鑰並更新模型選擇。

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

從網頁輸入的金鑰會加密後寫入 MySQL，已儲存的金鑰優先於環境變數。儲存時請檢查 `runtime_applied` 與 `persistence`，`memory_only` 在重新啟動後會遺失。再用 `GET /api/v1/settings/llm` 確認 `runtime.active_model` 與 `runtime.mock_mode`。要確認實際模型可用，仍須在核准的資料與費用範圍內測試。租戶管理員需使用本租戶金鑰和 `TENANT_LLM_ENDPOINTS` 核准的 HTTPS 位址。嵌入模型需另外設定。

## 使用範例

### 註冊與登入

已有帳號可直接登入。送出前請替換範例欄位。互動登入可使用 `/login` 或 `/docs`，避免密碼留在終端機歷史記錄中。邀請碼填入 `X-Registration-Token` 標頭。將傳回的 `access_token` 用作 Bearer 權杖。

```bash
curl -X POST http://127.0.0.1:8001/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -H "X-Registration-Token: <來自 .env 的值>" \
  -d '{"username":"admin","email":"admin@example.com","password":"<強密碼>"}'

curl -X POST http://127.0.0.1:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"<強密碼>"}'
# → {"access_token":"…","token_type":"bearer","user":{…}}
```

### 連接目標

請使用一次性單 worker 環境與系統管理員權杖。在伺服器所在主機的同一專案目錄執行下列 Bash 命令。`read` 等待輸入時只貼上 `access_token` 的值。第一條命令以獨佔方式建立 `qh-demo.sqlite3`，若檔案已存在，請停止並選擇新的示範路徑。後續請求沿用連線回應中的 `db_id`，每次連線都會取得新 ID。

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

測試資料有五筆訂單。預設限制下，直接查詢會傳回 `rows=[[1],[2],[3]]` 和 `truncated=true`，可獨立驗證實際的 SQLite 讀取。若連線失敗請停止，避免使用空的資料庫 ID 發送請求。

### 產生與驗證

```bash
curl -sS "$API/query" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"依遞增順序列出前 3 個訂單 ID\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false}"
```

預設計畫中，`execute=false` 用於預覽 SQL。要求執行前先檢查 `status`、`errors`、`warnings`、`primary_sql` 與 `validation`。實際模型在預覽時也可能產生費用。設為 `execute=true` 且讀取成功時，執行物件會包含 `columns`、`rows`、`row_count` 與 `truncated`。計畫可進一步縮小部署上限。

### 選擇工作流程計畫

請求服務支援 8 份固定計畫。`auto_plan=true` 只在 `request_query` 和 `ez_query` 之間選擇。各計畫均受權限與執行限制約束，是否包含驗證或執行節點視計畫而定。

| 計畫 | 節點順序 | 條件 |
|---|---|---|
| `request_query` | 解析 → 連結 → 產生 → 驗證 → 執行 | 預設計畫，需明確啟用執行 |
| `gensql_agentic` | 連結 → 產生 → 驗證 → 執行 | 無獨立的自然語言解析節點 |
| `ez_query` | 連結 → 產生 → 執行 | 無驗證節點，保留唯讀檢查 |
| `reflection` | 連結 → 產生 → 執行 → 反思 | 需要修正時可再進行一次產生、執行與反思 |
| `chat_agentic` | 解析 → 檢索 → 產生 → 驗證 → 回覆 | 回傳答覆和引用，不執行 SQL |
| `explore` | 解析 → 檢索 → 格式化 | 回傳檢索引用，無需模型，不產生 SQL |
| `metric_query` | 指標解析 → 驗證 → 執行 | 使用伺服器的指標目錄，無需模型 |
| `candidate_review` | 解析 → 連結 → 產生 → 複核 → 驗證 → 執行 | 須設定 `CANDIDATE_REVIEW_ENABLED=true`，明確指定資料庫且只有一個候選 |

```bash
curl -sS "$API/query" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"依遞增順序列出前 3 個訂單 ID\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false,\"plan_id\":\"ez_query\"}"
```

`reflection` 必須同時提供 `execute: true` 與 `database`，否則會在建立工作階段前就失敗。
`metric_query` 使用固定的解析 → 驗證 → 執行計畫，不呼叫模型。
需設定伺服器 `METRIC_CATALOG_PATH`，明確指定指標名稱、版本、領域、資料庫和 `num_candidates: 1`。
未設定有效目錄時回傳 `400 INVALID_REQUEST`。共用 worker 必須在啟用的發布套件內明確封存目錄，
見[共用目錄設定與驗收](docs/optimization/shared-metric-catalog.md)。
詳見 [設定與驗收](docs/optimization/metric-query-v1.md)。

管理員可透過 `GET /api/v1/metrics?domain=...&database=...` 取得名稱和版本。
MCP 也提供 `list_metrics`、`metric_query`；HTTP Bearer 驗證與本機行程明確信任方式見
[存取與使用](docs/optimization/metric-discovery-mcp.md)。
獨立 stdio 與回環 HTTP 傳輸驗收見[指標 MCP 傳輸驗收](docs/optimization/metric-mcp-transports.md)。

子代理共用固定自然語言或指標工作流程，設定綁定租戶、`db_id` 和允許的 operator 使用者 ID，執行預設關閉。
詳見 [REST 邊界](docs/optimization/subagent-rest-boundary.md)。

把 `"auto_plan"` 設為 `true`，則由能力過濾後的選擇器在 `request_query` 與 `ez_query` 之間選擇。
回應會帶 `plan_selection`：`layer`（`L1` 規則、`L2` 歷史、`default` 或 `filtered`）、`reason`、
`confidence` 與備選計畫。選擇器不會選 `metric_query`、`reflection`、`chat_agentic` 或 `explore`；
若判決落在集合之外，會回退到 `request_query` 並在原因中說明。不需要時保持關閉，請求仍完全確定。

審查通過的學習規則會合併進生成提示，並在驗證時產生非阻斷的規則警告；回應以 `applied_rules`
列出本次實際套用的規則。規則不會改寫 SQL。

### SSE 串流

```bash
curl -N -sS "$API/query/stream" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"nl_text\":\"依遞增順序列出前 3 個訂單 ID\",\"database\":\"${DB_ID:?missing db_id}\",\"dialect\":\"sqlite\",\"num_candidates\":1,\"execute\":false}"
```

先讀取 `workflow_start` 和 `stage` 生命週期事件，再依計畫處理 `parse`、`schema`、`sql`、`validation`、`execution` 等資料。工作流程失敗可能先送出 `error` 再送出 `done`，基礎設施故障可能只送出 `error`。重試前請先檢查最終狀態。

### Python 用戶端

```python
import os

import httpx

response = httpx.post(
    "http://127.0.0.1:8001/api/v1/query",
    headers={"Authorization": "Bearer " + os.environ["TOKEN"]},
    json={
        "nl_text": "依遞增順序列出前 3 個訂單 ID",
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

示範完成後，執行 `curl -fsS -X DELETE "$API/databases/$DB_ID" -H "Authorization: Bearer $TOKEN"` 中斷這次連線，再執行 `unset TOKEN DB_ID`。中斷連線後 SQLite 檔案仍會保留在磁碟上。

### 直接 SQL 與其他端點

| 端點 | 方法 | 用途 |
|---|---|---|
| `/api/v1/execute` | POST | 系統管理員直接執行唯讀 SQL |
| `/api/v1/query/generate` | POST | 只產生；不連結結構、不驗證、不執行 |
| `/api/v1/schema/{db_id}` | GET | 結構快照。使用 `POST /api/v1/schema/{db_id}/refresh` 重新整理 |
| `/api/v1/settings/llm` | GET/PUT | 提供者與預設模型；金鑰永不回顯 |
| `/api/v1/settings/harness` | GET | 檢視生效的政策，寫入會傳回 409 |
| `/api/v1/settings/rag` | GET/PUT | 設定融合權重並檢查生效值 |
| `/health`、`/health/ready` | GET | 存活與就緒（初始化、帳號庫、非 mock 模型、至少一個已連線資料庫） |

### 回應語意

- **`status`** 為 `completed` 或 `failed`。業務失敗仍回傳 HTTP 200；結論由狀態與 `errors[]` 承載。
- **基礎設施失敗**回傳 4xx/5xx，並帶機器可讀的 `detail.code`（`QUERY_TIMEOUT`、`QUERY_CAPACITY`、
  `SESSION_CONFLICT`、`SHARED_STATE_UNAVAILABLE`、`INTERNAL_ERROR`），能重試時附 `Retry-After`。
- **`confidence` 恆為 `0`。** 請讀 `evidence`：結構來源、假設、澄清請求與逐項檢查狀態。
- **`execution: null` 表示什麼都沒跑。** 可能是 `execute=false`、沒有連線目標，或檢查被阻擋。
  警告與節點軌跡會說明是哪一種。
- **`validation.score` 是診斷值。** 阻擋性失敗時為 `0`；其餘情況反映診斷數量，不代表正確性。

請求欄位與完整錯誤契約見 [docs/usage.md](docs/usage.md) 和
[docs/optimization/query-contract.md](docs/optimization/query-contract.md)。

## 執行流程

<a href="assets/runtime-flow-static.svg"><img src="assets/runtime-flow.svg" width="1000" alt="精簡執行流程圖：啟動列、入口與准入列、固定 request_query 計畫、五個節點、回應卡，以及護欄與分支腳註"></a>

*生成式示意圖，不是執行紀錄。[靜態版](assets/runtime-flow-static.svg) · [圖中畫了什麼](docs/runtime-flow.md)。*

本節示意圖由 `scripts/render_runtime_flow.py` 產生，描述的是實際發布的鏈路，不是錄製的執行軌跡。
圖分四步：

- **啟動** —— `main.py` → `create_app()` → lifespan 探測 → `:8001`。探測失敗只降級命名元件；
  關閉時依固定順序等待釋放。
- **進入與准入** —— 四種入口、操作員檢查、請求驗證、准入槽位、工作階段綁定與 120 秒截止時間。
- **計畫與執行** —— `request_query.yml` 固定 `node_order`，`WorkflowRunner` 依序走五個節點。
  節點只寫入 `WorkflowContext`。
- **回應** —— JSON 與 SSE 回傳 `QueryResponse`，MCP 做投影；軌跡在回覆前落盤。

護欄與失敗分支收斂成圖底兩行腳註，不再單獨佔一段：

```text
入   Web 工作區 · JSON · SSE · MCP  →  認證 · 驗證 · 綁定工作階段與目標庫
計畫 PlanLoader 讀取 request_query.yml  →  WorkflowRunner 依 node_order 推進
執行 parse_nl → schema_linking → generate_sql → validate_sql → execute_sql
出   執行：唯讀結果  ·  跳過/阻擋：明確狀態  →  QueryResponse
閘門 PermissionManager · ConstraintEnforcer · SQL 策略 · LLM 預算（每步生效）
```

繪圖說明、圖中聲明與重新產生命令見 [docs/runtime-flow.md](docs/runtime-flow.md)。

## 文件

[本機啟動與部署復原](docs/optimization/full-project-operations.md) · [工作區與行動版截圖](docs/optimization/full-project-frontend.md) · [各測試套件結果](docs/optimization/results/full-project/test-summary.json) · [效能與資源比較](docs/optimization/full-project-performance.md) · [更新日誌](CHANGELOG.md)

- [使用說明](docs/usage.md) —— 帳號、目標、請求欄位、回應證據、端點。
- [架構](docs/architecture.md) —— Harness 不變量、分層、目錄結構、設計取捨。
- [支援矩陣](docs/support-matrix.md) —— 功能狀態、資料庫、模型。
- [執行流程](docs/runtime-flow.md) —— 圖中聲明了什麼，以及如何重新產生。
- [查詢契約](docs/optimization/query-contract.md) —— 狀態碼與錯誤語意。
- [節點開發](docs/node-development.md) —— 節點生命週期與骨架。
- [部署與復原](docs/optimization/immutable-workers.md) —— 固定設定多 worker 的約束。

歷史工程計畫 · [缺口收口計畫](docs/optimization/gap-closure-plan-2026-11-16.md) · [完成路徑與驗收](docs/optimization/completion-path-2026-11-17.md)

## 執行與測試

### 本機驗證紀錄 · 2026-12-20

離線回歸測試通過 5181 項，1 項因平台限制略過。175 項實際資料庫測試中，171 項已在隔離環境通過，4 項 Snowflake 測試需要專用帳號。瀏覽器檢查涵蓋 12 個面板及 7 種檢視區大小。以上為本機測試紀錄，主分支最新 CI 狀態請見頁首徽章。

[各測試套件結果](docs/optimization/results/full-project/test-summary.json) · [效能與資源比較](docs/optimization/full-project-performance.md)

### 執行

```bash
python main.py
```

```bash
curl http://127.0.0.1:8001/health
curl http://127.0.0.1:8001/health/ready
```

初始化與關閉由 FastAPI lifespan 統一負責：目錄註冊、儲存、帳號庫、RAG 與持久化的 LLM 路由在啟動
時初始化；關閉時釋放連線、子代理、RAG 引擎與路由。

`/health` 檢查存活。單 worker 的 `/health/ready` 需要初始化完成、帳號庫可用、模型路由處於非模擬狀態且已有註冊的資料庫。介面讀取登錄狀態，不會即時執行 SQL 或呼叫模型。模擬模式下此處通常傳回 503。共用 worker 另檢查應用程式儲存、RAG 與目前的發行套件。缺少前端建置產物時，頁面路由傳回 `503 FRONTEND_NOT_BUILT`。

### 測試

請在乾淨副本使用暫存空間與模擬模型。預設 CI 使用本機的 SQLite、DuckDB、LanceDB、FTS5，搭配合成模型回應和模擬傳輸。MySQL 與 PostgreSQL 驗收腳本需要 Docker，並會建立暫時服務。請與日常執行目錄分開測試。

實際資料庫驗收腳本使用 Docker 的 Linux 容器模式。請先快取 `postgres:16` 與 `mysql:8.4`，腳本啟動時使用 `--pull=never`。`--mysql-recovery` 會為復原測試另啟一個 MySQL 執行個體。

```bash
export LITELLM_LOCAL_MODEL_COST_MAP=True RAG_EMBEDDING_PROVIDER=mock
python -m pytest -m "not real_database"
python -m pytest tests/test_nodes/
python -m pytest -k "test_execute"
REPORT_DIR=$(mktemp -d)
python -m scripts.run_real_db_tests --mysql-recovery --timeout 3600 --output "${REPORT_DIR:?}/real-db.json"
```

### 品質閘門

```bash
ruff check .                            # 行寬 100、py312、E/F/I/N/W/UP/B/C4/SIM
mypy app/
npm run check:frontend                  # 頁面編譯與函式契約
npm run check:frontend:build            # 可重現建置；失敗時保留舊產物
python -m scripts.check_dependencies    # 依賴與環境一致性
python scripts/check_readmes.py         # 章節、連結、截圖、SQLite 範例及流程圖
```

CI 執行 `mypy app/`、Ruff、前端檢查與 `pytest -m "not real_database"`。
`real-databases.yml` 啟動一次性 PostgreSQL 16 與 MySQL 8.4 服務並執行 `tests/real_db`。

### 評估與壓測

每次執行請使用新的私有輸出目錄。執行會呼叫實際模型的指令前，先確認所需清單和授權。

```bash
REPORT_DIR=$(mktemp -d)
python -m scripts.evaluate_sql_contracts --output "${REPORT_DIR:?}/sql.json"
python -m scripts.evaluate_quality --output "${REPORT_DIR:?}/retrieval.json"
python -m scripts.load_test --output "${REPORT_DIR:?}/load.json" --requests 20 --rows 1000
python -m scripts.run_synthetic_baseline --output "${REPORT_DIR:?}/synthetic/aggregate.json" --requests 20 --rows 1000
python -m scripts.run_nl2sql_acceptance --help
```

彙總入口會在單一報告記錄所有 fixture 雜湊與分母。合成套件評估的是契約一致，不是業務正確性，
結果不構成生產容量或準確率基線。見[2026-11-18 範圍與結果](docs/optimization/synthetic-quality-baseline-2026-11-18.md)。

## 目錄結構

```text
app/api/             FastAPI 工廠，85 條 OpenAPI 路徑、96 個操作，身分驗證與靜態頁面
app/workflow/        請求服務、計畫執行期與選擇、QueryResponse 契約、8 個 YAML 計畫
app/harness/         PlanLoader · WorkflowRunner · 權限 · 約束 · 工作階段
app/nodes/           13 個已註冊節點；request_query 的五個是主鏈路
app/core/            NL 解析、提示建構、SQL 產生與驗證
app/db/              連線、結構內省、方言適配器、固定的查詢目標
app/rag/             LanceDB 向量、BM25/FTS5、RRF 融合、索引維護
app/knowledge/       Schema 圖、詞彙表、業務規則、檢索原語
app/learning/        回饋收集、編輯模式分析、已審查規則儲存
app/llm/             LiteLLM 路由、預算、完成策略、用量、金鑰加密
app/auth/            JWT 簽發、MySQL 使用者庫、管理員閘門
app/mcp/             4 組本機目錄、獨立 FastMCP 服務與外部工具用戶端
app/evaluation/      凍結驗收集、契約套件、預測匯出
assets/              執行流程圖（動態與靜態）
docs/                使用、架構、支援矩陣、逐階段工程紀錄
frontend_design/     來源頁面，由 npm 編譯到 frontend_dist/
scripts/             建置、評估、驗收與繪圖入口
tests/               單元、整合、e2e 與 real_db 套件
```

## 常見問題

### 啟動疑難排解

| 現象 | 檢查方式 |
|---|---|
| 頁面傳回 `FRONTEND_NOT_BUILT` | 在執行服務的儲存庫根目錄依序執行 `npm ci --ignore-scripts` 及 `npm run build:frontend`。 |
| 註冊關閉或只能查看個人設定 | 核對 `REGISTRATION_TOKEN`。以 `GET /api/v1/auth/workspace` 確認身分，再核對管理員 ID。 |
| `/health` 為 200，`/health/ready` 為 503 | 查看 `components` 與 `connected_database_count`。模擬模型會使就緒檢查失敗。登錄數量無法證明連線可用。 |
| 儲存的模型與執行中的模型不同 | 核對 `runtime.active_model`、`runtime.mock_mode`、金鑰、啟用開關及儲存狀態。 |
| 重新啟動後索引顯示待重新整理 | 確認資料庫 ID，備份兩套索引後依資料庫重建。更換嵌入模型時請用新目錄。 |

**需要付費模型金鑰嗎？**
本機示範可設 `LLM_MOCK_MODE=1` 和 `RAG_EMBEDDING_PROVIDER=mock`。租戶缺少獲准模型時，無法借用系統路由。

**一定要安裝 MySQL 嗎？**
登入及持久化設定需要 MySQL。單 worker 可在 MySQL 故障時繼續啟動。帳號庫無法使用會阻擋驗證，應用程式儲存啟動失敗或無法讀取模型設定時，啟動路由會進入模擬模式。

**為什麼 `confidence` 恆為 `0`？**
因為沒有測過經校正的機率，報一個數字就是編造精度。請看每個候選的 `evidence`。

**`status` 是 `completed`，但 `execution` 是 `null`，是 bug 嗎？**
不是。`execute=false`、沒有 `db_id`，或執行節點被跳過都會這樣。節點結果是 `skipped`，執行物件
保持 `null`，警告會說明缺少哪一環。

**哪些資料庫真的驗證過？**
SQLite、DuckDB、PostgreSQL、MySQL、ClickHouse、Trino、StarRocks 有唯讀驗收。Snowflake 有實作
但待獨立驗收；BigQuery、Redshift、Databricks 只有方言定義。

**一套部署能給多個團隊共用嗎？**
單 worker 和單機不可變多 worker 部署可按租戶開放查詢、領域和模型設定，由部署端預先設定資料來源。不可變模式透過停機維護更新設定。系統管理由預設租戶管理員操作。[設定說明](docs/usage.md#tenant-operator-setup)

**為什麼啟動時報 JWT 錯誤？**
請確認 `JWT_SECRET` 去除前後空白後至少有 32 個字元，且 `JWT_EXPIRE_MINUTES` 為正數。

**怎麼新增節點或計畫？**
讀 [CONTRIBUTING.md](CONTRIBUTING.md) 與 [docs/node-development.md](docs/node-development.md)。
節點實作 `setup_input → execute → update_context`；計畫是帶固定 `node_order` 的 YAML。

**Windows 要注意什麼？**
PowerShell 使用 `.\.venv\Scripts\Activate.ps1` 啟用環境。Bash 範例請在 Git Bash 中執行。Windows 會自動安裝 `tzdata`。

## 貢獻

歡迎貢獻，尤其是能鎖定失敗語意的測試。先讀 [CONTRIBUTING.md](CONTRIBUTING.md)：環境、分支模型、
提交慣例，以及新增節點 / 計畫的骨架。參與即表示同意[行為準則](CODE_OF_CONDUCT.md)。

修改查詢鏈路時，請在同一次提交跑完上述閘門，並同步計畫、流程圖文案與四份語言的 README。

## 安全性

請依 [SECURITY.md](SECURITY.md) 私下回報漏洞，不要在公開 Issue、PR 或討論區張貼。回報中不要放
真實憑證、連線字串或客戶資料，請先脫敏。

與安全相關的預設：

- 唯讀 SQL 由單一語句 AST 策略與 `execute_sql` 內部的獨立寫入檢查共同強制；SQLite 與 ClickHouse
  另有驅動端防護，部署時應使用資料庫原生的唯讀帳號。
- `JWT_SECRET` 去除前後空白後不足 32 個字元會中止啟動。
- 透過工作區設定的提供者金鑰先經 AES-GCM 加密再落庫，任何端點都不會回顯。
- 可選用量稽核預設不存問題文字，也不存 SQL。
- 未列出的工具由 `PermissionManager` 預設拒絕；資料列、重試、逾時與 LLM 呼叫上限不受模型控制。

支援版本、範圍與揭露流程見 [SECURITY.md](SECURITY.md)。

## 授權條款

[MIT](LICENSE) © 2026 Majiaqi。
