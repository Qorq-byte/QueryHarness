# QueryHarness 本地启动与部署核对

[支持范围](../support-matrix.md) · [接口和角色](full-project-api.md) · [设置键](full-project-inventory-config.csv) · [工作流](full-project-workflows.md) · [故障恢复](runtime-recovery.md)

## 新副本启动

使用独立工作目录与 Python 3.12+ 虚拟环境，Node.js 22+。本轮使用 Python 3.12.13 和 Node 24.16.0，CI 使用 Python 3.12 与 Node 22。以下 Windows PowerShell 示例从仓库根目录运行。

```powershell
py -3.12 -m venv .venv-qh
$python = (Resolve-Path .venv-qh/Scripts/python.exe).Path
& $python -m pip install -e ".[dev]" -c constraints.txt
& $python -m pip check
& $python -m scripts.check_dependencies
npm ci --ignore-scripts
npm run build:frontend
if (!(Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

先按下表完成配置。演示使用独立账号、空控制库、独立文件根和非生产模型。

| 配置 | 实际用途与验收条件 |
|---|---|
| `APP_HOST`、`APP_PORT`、`CORS_ORIGINS` | 本机使用 127.0.0.1、8001 和匹配的来源列表。默认前后端同源 |
| `JWT_SECRET`、`JWT_ALGORITHM`、`JWT_EXPIRE_MINUTES` | 用密码管理器生成随机值，去除首尾空白后至少 32 字符。默认 HS256、1440 分钟。各进程使用一致配置，妥善保管加密配置所需密钥 |
| `REGISTRATION_TOKEN`、`ADMIN_USER_IDS` | 空邀请关闭注册。首次注册需要邀请码。核对实际账号 ID 和授权，默认列表 [1] 仅适用于已确认首个账号身份的初始化环境 |
| `AUTH_MYSQL_*` | 认证库，账号与令牌状态。核对 HOST、PORT、DATABASE、USER、PASSWORD。连接故障影响登录及已有令牌校验 |
| `MYSQL_*` | 业务控制库，配置、历史和反馈。使用独立库名及适当权限。初始化尝试建库建表，事先核实对应权限。分析目标在工作台另行连接 |
| `LLM_MOCK_MODE=1`、`LITELLM_LOCAL_MODEL_COST_MAP=True` | 本机模拟与离线价格表。真实提供商需解除强制模拟并配置模型、URL、密钥及调用预算。以运行模型和返回标志为准，保存成功不保证提供商可访问 |
| `RAG_EMBEDDING_PROVIDER=mock` | 可离线验证真实 LanceDB 和 BM25 写读。真实模型需单独验证可达性、标识、维度与效果。切换时给 `RAG_LANCEDB_DIR` 和 `RAG_BM25_PATH` 设置全新配对路径 |
| `TENANT_ADMIN_USER_IDS`、`TENANT_LLM_ENDPOINTS`、`TENANT_QUERY_PROFILES_PATH` | 非默认租户需显式管理员、模型端点和授权目标。共享发布须遵循对应清单 |
| `LLM_AUDIT_PATH` | 可选，默认关闭。开启后核对位置、保留条数和候选摘要开关。轨迹、日志、历史和文档另行保护 |

```powershell
$env:LITELLM_LOCAL_MODEL_COST_MAP = 'True'
& $python main.py
```

浏览器依次访问 [首页](http://127.0.0.1:8001/)、[注册](http://127.0.0.1:8001/register)、[登录](http://127.0.0.1:8001/login)、[工作台](http://127.0.0.1:8001/workspace)。[Swagger UI](http://127.0.0.1:8001/docs)需浏览器能加载文档资源，[OpenAPI](http://127.0.0.1:8001/openapi.json)可直接取接口定义。独立 FastMCP 的 HTTP 或 stdio 进程需单独配置并启动，详见[使用说明](../usage.md)。

## 可重现的只读示例

在另一个 PowerShell 7 窗口、同一个隔离根目录创建 SQLite。同名文件存在时创建步骤会停止。先在网页注册一个具有系统管理权限的演示账号。

```powershell
$ErrorActionPreference = 'Stop'
$python = (Resolve-Path .venv-qh/Scripts/python.exe).Path
@"
from pathlib import Path
import sqlite3
db = Path("orders-demo.sqlite3")
db.touch(exist_ok=False)
with sqlite3.connect(db) as con:
    con.executescript(Path("tests/fixtures/test_schema.sql").read_text(encoding="utf-8"))
"@ | & $python -
if ($LASTEXITCODE) { throw '示例库创建失败' }
$api = 'http://127.0.0.1:8001/api/v1'
$credential = Get-Credential -Message '以测试账号邮箱作为用户名'
$body = @{email=$credential.UserName; password=$credential.GetNetworkCredential().Password}
$login = Invoke-RestMethod "$api/auth/login" -Method Post -ContentType 'application/json; charset=utf-8' -Body ($body | ConvertTo-Json)
$headers = @{Authorization="Bearer $($login.access_token)"}
Invoke-RestMethod "$api/auth/workspace" -Headers $headers
$source = @{db_type='sqlite';config=@{path='orders-demo.sqlite3'};alias='orders-demo'}
$conn = Invoke-RestMethod "$api/databases/connect" -Method Post -Headers $headers -ContentType application/json -Body ($source | ConvertTo-Json)
if (!$conn.db_id) { throw '未取得数据源 ID，已停止' }
$query = @{database=$conn.db_id;sql='SELECT id, name FROM users ORDER BY id';max_rows=3}
Invoke-RestMethod "$api/execute" -Method Post -Headers $headers -ContentType application/json -Body ($query | ConvertTo-Json)
$question = @{database=$conn.db_id;nl_text='列出当前数据库中的所有表名';execute=$true;dialect='sqlite';num_candidates=1}
Invoke-RestMethod "$api/query" -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body ($question | ConvertTo-Json)
Remove-Variable -Name credential,body,login,headers
```

示例的 users 表含 Alice、Bob、Charlie。元数据问题应返回 orders、products、users。上例保留示例连接供工作台检查，用完在“数据库连接”中断开。SSE 及 curl 示例另见[中文快速入门](../../README.zh-CN.md)。HTTP 200 之后还要检查业务状态、errors、validation 和 execution。流式请求到达终态再显示完成，中途断开时禁止隐式重放。

## 投用、诊断和回退

1. 在干净工作树执行依赖、构建、类型及回归检查。整体发布 `frontend_dist` 和对应后端版本。代理允许流式刷新，读超时匹配查询时限。长期缓存仅用于带内容哈希的资源。
2. [存活](http://127.0.0.1:8001/health)与[就绪](http://127.0.0.1:8001/health/ready)分别检查。模拟状态 llm=false 时就绪返回 503。存储、认证、RAG 和模型逐项看，连接数来自注册表。用只读实查和获准的模型探针验证实际依赖。
3. 普通可写部署使用单工作进程。重启后重新连接目标，先确认名称和实际 ID。系统设置中的 Schema 按库维护可重建已连接库。出现待刷新、旧目录无清单或维度不兼容时，保留完整旧目录和控制库备份，在新目录重建并核对命中、隔离与删除。
4. 单机多进程走[不可变发布](immutable-workers.md)，共享 MySQL，封存配置、目录和数据库绑定。维护前停止所有工作进程。按[租户回滚演练](tenant-mysql-migration.md)核对版本与备份，漂移时停止接流。
5. 回退以一组经过校验的源码、前端清单、配置和匹配的数据快照为单位。`scripts/state_backup.py` 覆盖其声明的 LanceDB、BM25 和可选用量审计。两个 MySQL 库、学习库、轨迹、上传文件、领域配置、头像、模型密钥、计划历史和 MCP 停用清单另行备份。停止写入，在新目录验证恢复，保留损坏现场。
6. 跨主机或在线发布需要分布式租约、身份和共享状态、文件与索引分发、版本屏障、排空、回退和故障注入环境。投入涉及多个子系统，先明确节点数、可用性目标、RPO/RTO 和延迟预算，再按双主机断网、时钟偏差、并发刷新和恢复演练验收。目前支持边界仍为单机。
