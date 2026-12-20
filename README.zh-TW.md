# QueryHarness

[![MVP checks](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3DA639.svg)](LICENSE)

[English](README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [日本語](README.ja.md)

**用自然語言提問，先檢視 SQL，再決定是否執行。**
QueryHarness 會列出查詢引用的資料表與驗證結果。網頁工作區和 API 都透過固定的工作流程檢查唯讀權限，並限制回傳的資料筆數。

[快速開始](#快速開始) · [設定與 API 範例](docs/guides/setup.zh-TW.md) · [支援的資料庫](docs/support-matrix.md)

![QueryHarness 顯示查詢 SQLite 資料表名稱的 SQL，以及回傳的 orders、products、users 三張資料表](docs/optimization/results/full-project/final-result.png)

## 快速開始

請準備 **Python 3.12+**、**Node.js 22+** 和 **MySQL 8**。在 MySQL 中分別為帳號與應用程式資料建立資料庫。以下指令使用 Bash，也可參考 [PowerShell 步驟](docs/optimization/full-project-operations.md)。

```bash
git clone https://github.com/Qorq-byte/QueryHarness.git
cd QueryHarness
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]" -c constraints.txt
npm ci --ignore-scripts && npm run build:frontend
[ -e .env ] || cp .env.example .env
```

啟動本機示範前，請編輯 `.env`。

- 用 `AUTH_MYSQL_*` 設定帳號資料庫，用 `MYSQL_*` 設定應用程式資料庫。
- 將 `JWT_SECRET` 設為至少 32 個字元的隨機值，另設 `REGISTRATION_TOKEN` 作為註冊邀請碼。
- 確認 `ADMIN_USER_IDS`。在全新的帳號資料庫中，預設值 `[1]` 會將管理員權限授予第一位註冊者。

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True LLM_MOCK_MODE=1 RAG_EMBEDDING_PROVIDER=mock python main.py
```

示範使用模擬語言模型和模擬向量。若要針對自己的業務問題產生 SQL，請先[連接實際模型](docs/guides/setup.zh-TW.md#連接實際模型)。

## 試用唯讀查詢

1. 開啟另一個終端機，在專案根目錄[建立 SQLite 範例資料庫](docs/guides/setup.zh-TW.md#建立-sqlite-範例資料庫)。
2. 使用邀請碼[註冊](http://127.0.0.1:8001/register)，以管理員身分[登入](http://127.0.0.1:8001/login)。在[資料庫連線](http://127.0.0.1:8001/workspace#connect)中選擇 SQLite，連線至 `qh-demo.sqlite3`。
3. 在[智慧查詢](http://127.0.0.1:8001/workspace#query)勾選「只讀執行」，輸入 `列出当前数据库中的所有表名`，即可看到截圖中的結果。查詢資料表名稱無須呼叫模型。
4. 在 [SQL 工作台](http://127.0.0.1:8001/workspace#workbench)選擇同一個資料庫，依狀態統計訂單筆數。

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

## 文件

[API 與 MCP](docs/usage.md) · [工作流程圖](docs/runtime-flow.md) · [部署指南](docs/optimization/full-project-operations.md) · [常見問題](docs/guides/setup.zh-TW.md#常見問題)

[參與貢獻](CONTRIBUTING.md) · [安全性政策](SECURITY.md) · [MIT 授權條款](LICENSE)
