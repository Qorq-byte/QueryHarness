# QueryHarness 設定與 API 範例

[快速開始](../../README.zh-TW.md#快速開始) · [安裝與設定](#安裝與設定) · [連接實際模型](#連接實際模型) · [建立 SQLite 範例資料庫](#建立-sqlite-範例資料庫) · [使用範例](#使用範例) · [常見問題](#常見問題)

## 安裝與設定

### 安裝

```bash
python -m pip install -e ".[dev]" -c constraints.txt   # 應用程式 + 測試與 lint 工具
python -m pip install -e ".[snowflake]"               # 可選 Snowflake 驅動（不在 constraints.txt 快照內）
```

執行期不需要 Node.js。Node 22+ 只用於 `npm run build:frontend`，將 `frontend_design/` 編譯到
`frontend_dist/`，再由 FastAPI 提供靜態檔案。

### 環境變數

新環境請參考 [.env.example](../../.env.example)，範例繫結回環位址並關閉偵錯。省略變數時，[Settings](../../app/config/settings.py) 會採用 `APP_HOST=0.0.0.0`、`APP_DEBUG=true` 和 `MCP_SERVER_HOST=0.0.0.0`，請明確設定。下表列出範例值或執行階段限制。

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

## 建立 SQLite 範例資料庫

在伺服器的專案根目錄執行下列指令一次。如果 `qh-demo.sqlite3` 已存在，指令會停止。若只想使用網頁，完成這一步即可回到快速開始。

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

[快速開始](../../README.zh-TW.md#快速開始)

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

請在臨時的單一程序環境中使用系統管理員權杖，在同一目錄執行下列指令。`read` 等待輸入時只貼上 `access_token` 的值。每次連線都會取得新的 `db_id`，後續請求請沿用該 ID。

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
見[共用目錄設定與驗收](../../docs/optimization/shared-metric-catalog.md)。
詳見 [設定與驗收](../../docs/optimization/metric-query-v1.md)。

管理員可透過 `GET /api/v1/metrics?domain=...&database=...` 取得名稱和版本。
MCP 也提供 `list_metrics`、`metric_query`；HTTP Bearer 驗證與本機行程明確信任方式見
[存取與使用](../../docs/optimization/metric-discovery-mcp.md)。
獨立 stdio 與回環 HTTP 傳輸驗收見[指標 MCP 傳輸驗收](../../docs/optimization/metric-mcp-transports.md)。

子代理共用固定自然語言或指標工作流程，設定綁定租戶、`db_id` 和允許的 operator 使用者 ID，執行預設關閉。
詳見 [REST 邊界](../../docs/optimization/subagent-rest-boundary.md)。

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

請求欄位與完整錯誤契約見 [docs/usage.md](../../docs/usage.md) 和
[docs/optimization/query-contract.md](../../docs/optimization/query-contract.md)。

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
單 worker 和單機不可變多 worker 部署可按租戶開放查詢、領域和模型設定，由部署端預先設定資料來源。不可變模式透過停機維護更新設定。系統管理由預設租戶管理員操作。[設定說明](../../docs/usage.md#tenant-operator-setup)

**為什麼啟動時報 JWT 錯誤？**
請確認 `JWT_SECRET` 去除前後空白後至少有 32 個字元，且 `JWT_EXPIRE_MINUTES` 為正數。

**怎麼新增節點或計畫？**
讀 [CONTRIBUTING.md](../../CONTRIBUTING.md) 與 [docs/node-development.md](../../docs/node-development.md)。
節點實作 `setup_input → execute → update_context`；計畫是帶固定 `node_order` 的 YAML。

**Windows 要注意什麼？**
PowerShell 使用 `.\.venv\Scripts\Activate.ps1` 啟用環境。Bash 範例請在 Git Bash 中執行。Windows 會自動安裝 `tzdata`。
